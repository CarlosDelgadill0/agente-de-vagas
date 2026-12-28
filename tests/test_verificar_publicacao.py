"""Verificação antes de publicar (verificar_publicacao.py). Segredos e dados INVENTADOS.

Os exemplos são montados em pedaços para o próprio arquivo não ser barrado pela verificação.
"""

import contextlib
import io
import os
import subprocess
import tempfile
import unittest

import verificar_publicacao as vp

CHAVE = "gh" + "p_" + "a1B2" * 6
CPF = "529.982." + "247-25"  # número de exemplo, com dígitos verificadores certos


class TestLinha(unittest.TestCase):
    def test_acha_cada_tipo(self):
        for linha, tipo in ((f"x = {CHAVE}", "chave ou token"), ("api_key" + ' = "abcdef1234567890"', "senha ou segredo"),
                            (f"doc {CPF}", "CPF"), (CPF.replace(".", "").replace("-", ""), "CPF"),
                            ("ligue (11) 9" + "8765-4321", "telefone"), ("fulana@" + "provedor.com", "e-mail"),
                            ("C:\\" + "Users\\Fulana\\x", "caminho com nome de usuário")):
            with self.subTest(tipo=tipo):
                self.assertIn(tipo, vp.problemas_da_linha(linha))

    def test_texto_comum_passa(self):
        for linha in ("Nubank: 12345678901 vagas", "de: rh@ses-mail.inhire.app", "a@exemplo.invalid",
                      "Co-Authored-By: X <noreply@anthropic.com>", "%LOCALAPPDATA%/Programs", "2026-12-28 1234567890",
                      "token = ler()", '"token": "ifoodcarreiras"', "C:/Users/<nome>/x", "111.111.111-11"):
            with self.subTest(linha=linha):
                self.assertEqual(vp.problemas_da_linha(linha), [])

    def test_linha_liberada_de_proposito(self):
        self.assertEqual(vp.problemas_da_linha(f"{CPF}  # {vp.LIBERADA}"), [])


class TestRepositorio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = tmp.name
        self.git("init", "-q")

    def git(self, *args):
        subprocess.run(["git", "-C", self.d, *args], check=True, capture_output=True)

    def gravar(self, nome, texto, juntar=True):
        caminho = os.path.join(self.d, nome)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(texto)
        if juntar:
            self.git("add", "-f", nome)

    def rodar(self, *args):
        erro = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(erro):
            return vp.main(list(args), raiz=self.d), erro.getvalue()

    def test_barra_sem_mostrar_o_conteudo(self):
        self.gravar("a.py", f"ok\nx = '{CHAVE}'\n")
        codigo, erro = self.rodar("--preparados")
        self.assertEqual((codigo, "a.py:2: chave ou token" in erro, CHAVE in erro), (1, True, False))

    def test_confere_o_que_vai_no_commit_e_nao_o_disco(self):
        self.gravar("a.py", CPF)
        self.gravar("a.py", "limpo agora", juntar=False)
        self.assertEqual(self.rodar("--preparados")[0], 1)

    def test_arquivo_pessoal_e_barrado_mesmo_vazio(self):
        for nome in ("perfil/x.txt", "fila_status.json", "negativas_entrada.json", "curriculo.pdf", ".env"):
            with self.subTest(nome=nome):
                self.gravar(nome, "")
                self.assertIn(nome, self.rodar("--tudo")[1])

    def test_termo_privado_sem_acento_e_por_palavra_inteira(self):
        self.gravar("perfil/termos_privados.txt", "# comentário\nRua das Acácias\nZeta\n", juntar=False)
        self.gravar("a.md", "alfabetizeta passa")
        self.assertEqual(self.rodar("--tudo")[0], 0)
        self.gravar("b.md", "moro na RUA DAS ACACIAS")
        self.assertIn("b.md:1: termo privado", self.rodar("--tudo")[1])

    def test_mensagem_do_commit(self):
        self.gravar("m.txt", "Corrige a busca\n# comentário com fulana@" + "provedor.com\n", juntar=False)
        self.assertEqual(self.rodar("--mensagem", os.path.join(self.d, "m.txt"))[0], 0)
        self.gravar("m.txt", "fala com fulana@" + "provedor.com\n", juntar=False)
        self.assertEqual(self.rodar("--mensagem", os.path.join(self.d, "m.txt"))[0], 1)

    def test_fora_de_um_repositorio_bloqueia(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(vp.main(["--tudo"], raiz=os.path.join(d, "nada")), 1)

    def test_teste_que_falha_bloqueia(self):
        self.gravar("tests/__init__.py", "")
        self.gravar("tests/test_a.py", "import unittest\nclass A(unittest.TestCase):\n    def test(self): self.fail('x')\n")
        self.assertIn("tests.test_a", self.rodar("--testes")[1])
        self.gravar("tests/test_a.py", "import unittest\nclass A(unittest.TestCase):\n    def test(self): pass\n")
        self.assertEqual(self.rodar("--testes")[0], 0)


if __name__ == "__main__":
    unittest.main()
