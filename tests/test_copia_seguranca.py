"""Cópia de segurança (copia_seguranca.py). Dados FICTÍCIOS, só em pastas temporárias."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import zipfile
from datetime import datetime

import copia_seguranca as cs

DIA = datetime(2026, 12, 28, 9, 0, 0)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz, self.destino = os.path.join(tmp.name, "projeto"), os.path.join(tmp.name, "copias")
        self.gravar("fila_status.json", '{"vagas": {}}')
        self.gravar("perfil/criterios.json", "{}")
        self.gravar("perfil/lotes/á.md", "ação")
        self.gravar("agente_vagas.py", "código não entra")

    def gravar(self, nome, texto):
        caminho = os.path.join(self.raiz, nome)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(texto)

    def configurar(self, **extra):
        self.gravar("perfil/copia_seguranca.json", json.dumps({"destinos": [self.destino], **extra}))

    def rodar(self, *args):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = cs.main(list(args), raiz=self.raiz, agora=DIA)
        return codigo, saida.getvalue(), erro.getvalue()


class TestCopia(Base):
    def test_copia_confere_e_restaura_igual(self):
        caminho, total, _ = cs.fazer(self.raiz, self.destino, DIA)
        self.assertEqual((total, cs.conferir(caminho)), (3, 3))
        volta = os.path.join(self.destino, "volta")
        self.assertEqual(cs.restaurar(caminho, volta), 3)
        with open(os.path.join(volta, "perfil", "lotes", "á.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "ação")
        self.assertFalse(os.path.exists(os.path.join(volta, "agente_vagas.py")))

    def test_restaurar_nao_escreve_por_cima(self):
        caminho, *_ = cs.fazer(self.raiz, self.destino, DIA)
        with self.assertRaises(cs.CopiaInvalida):
            cs.restaurar(caminho, self.raiz)

    def test_copia_alterada_e_recusada(self):
        caminho, *_ = cs.fazer(self.raiz, self.destino, DIA)
        with zipfile.ZipFile(caminho, "a") as z:
            z.writestr("../fora.txt", "x")
        with self.assertRaises(cs.CopiaInvalida):
            cs.conferir(caminho)
        with open(caminho, "wb") as f:
            f.write(b"quebrado")
        with self.assertRaises(cs.CopiaInvalida):
            cs.conferir(caminho)

    def test_so_as_copias_deste_programa_saem(self):
        os.makedirs(self.destino)
        for nome in ("agente-de-vagas-anotacoes.zip", "foto.zip"):
            with open(os.path.join(self.destino, nome), "w") as f:
                f.write("da pessoa")
        for d in range(1, 5):
            cs.fazer(self.raiz, self.destino, datetime(2026, 12, d), manter=2)
        self.assertEqual(sorted(os.listdir(self.destino)),
                         ["agente-de-vagas-2026-12-03-000000.zip", "agente-de-vagas-2026-12-04-000000.zip",
                          "agente-de-vagas-anotacoes.zip", "foto.zip"])

    def test_destino_dentro_do_projeto_e_recusado(self):
        for destino in (self.raiz, os.path.join(self.raiz, "perfil", "copias")):
            with self.subTest(destino=destino), self.assertRaises(cs.CopiaInvalida):
                cs.fazer(self.raiz, destino, DIA)


class TestConfiguracao(Base):
    def test_uma_por_dia_em_cada_destino(self):
        self.configurar()
        self.assertEqual(len(cs.diaria(self.raiz, DIA)), 1)
        self.assertEqual(cs.diaria(self.raiz, DIA.replace(hour=20)), [])
        self.assertEqual(len(cs.diaria(self.raiz, DIA.replace(day=29))), 1)
        self.assertEqual(len(cs.copias(self.destino)), 2)

    def test_sem_configuracao_nada_acontece(self):
        self.assertEqual(cs.diaria(self.raiz, DIA), [])
        self.assertEqual(self.rodar()[0], 1)

    def test_configuracao_ruim_so_avisa(self):
        for ruim in ('{"destinos": []}', '{"destinos": ["relativo"]}', "não é json", '{"destinos": ["C:/x"], "manter": 1}'):
            with self.subTest(ruim=ruim):
                self.gravar("perfil/copia_seguranca.json", ruim)
                self.assertIn("[AVISO]", cs.diaria(self.raiz, DIA)[0])

    def test_linha_de_comando(self):
        self.configurar(manter=3)
        codigo, saida, _ = self.rodar()
        self.assertEqual((codigo, "conferida" in saida), (0, True))
        copia = os.path.join(self.destino, cs.copias(self.destino)[0])
        self.assertIn("4 arquivos", self.rodar("--conferir", copia)[1])


if __name__ == "__main__":
    unittest.main()
