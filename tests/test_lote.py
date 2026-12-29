"""Lote do dia (lote.py). Dados FICTÍCIOS, sem rede."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import zipfile

import fila
import lote
import servidor
from conectores import Fonte
from tests.test_aderencia import CRITERIOS

FONTES = [Fonte("Empresa Um", "greenhouse", "um", chave="greenhouse:um")]
AGORA = "2026-12-24T08:00:00-03:00"


def job(n, cargo="Senior Product Manager", texto="Evoluir o marketplace e as assinaturas."):
    return {"id": n, "title": cargo, "location": {"name": "Brasil"}, "content": f"<p>{texto}</p>",
            "absolute_url": f"https://exemplo.invalid/{n}"}


def vaga(k, forca="alta", **extra):
    return {"chave": k, "status": fila.A_REVISAR, "situacao_busca": fila.PRESENTE, "situacao": "nova",
            "forca": forca, "eliminatorios": [], **extra}


class TestSeparar(unittest.TestCase):
    def test_ordem_tamanho_e_restantes(self):
        vagas = [vaga("a", "baixa"), vaga("b", "a confirmar"), vaga("c", "média"), vaga("d"), vaga("e"),
                 vaga("f", status=fila.APLICADO)]
        escolhidas, fora, restantes = lote.separar(vagas, 3)
        self.assertEqual([v["chave"] for v in escolhidas], ["d", "e", "c"])
        self.assertEqual((fora, restantes), ([], 2))

    def test_o_que_pede_decisao_antes_fica_fora_com_motivo(self):
        afirmativa = [{"tipo": "afirmativa", "nivel": "obrigatorio", "texto": "x"}]
        vagas = [vaga("a", eliminatorios=afirmativa), vaga("b", situacao_busca=fila.AUSENTE),
                 vaga("c", situacao=lote.equivalencia.EQUIVALENTE), vaga("d")]
        escolhidas, fora, _ = lote.separar(vagas)
        self.assertEqual([v["chave"] for v in escolhidas], ["d"])
        self.assertEqual([v["motivo_fora"] for v in fora],
                         ["vaga afirmativa", "não apareceu na última busca", "equivalente a uma vaga já aplicada"])


class TestDetalhar(unittest.TestCase):
    def test_leva_a_faixa_que_a_fonte_informou(self):
        faixa = {"min": 1, "max": 2, "moeda": "USD", "periodo": "hora"}
        v = {"chave": "himalayas:BR:a/pm", "fonte": "himalayas:BR", "id": "a/pm", "link": "https://a.invalid"}
        for faixas, esperada in (({v["chave"]: faixa}, faixa), ({}, None)):
            with self.subTest(faixas=faixas):
                self.assertEqual(lote.detalhar(v, {}, {v["chave"]: "texto"}, faixas, None)["faixa"], esperada)


class TestLinhaDeComando(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d, self.pedidos = tmp.name, []
        self.jobs = [job(1), job(2)]
        with open(os.path.join(self.d, "criterios.json"), "w", encoding="utf-8") as f:
            json.dump(CRITERIOS, f)

    def abrir(self, url, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        return 200, json.dumps({"questions": [
            {"label": "English&nbsp;level?", "required": True, "fields": [{"values": [{"label": "C1"}, {"label": "B2"}]}]},
            {"label": "Cover Letter", "required": False, "fields": [{"values": []}]}]})

    def rodar(self, *args):
        def criar(dados, criterios, config_curriculos=None, abrir_url=None):
            return servidor.App(dados, criterios, buscar=lambda f: {"jobs": self.jobs}, fontes=FONTES,
                                relogio=lambda: AGORA, config_curriculos=config_curriculos, abrir_url=self.abrir)
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
            codigo = lote.main(["--dados", self.d, "--perfil", self.d, *args], criar_app=criar)
        return codigo, saida.getvalue()

    def fila(self):
        return fila.carregar(os.path.join(self.d, "fila_status.json"))["vagas"]

    def test_grava_o_lote_sem_mudar_status_nem_mandar_dados(self):
        codigo, texto = self.rodar("--tamanho", "1")
        self.assertEqual(codigo, 0, texto)
        with open(os.path.join(self.d, "lotes", "2026-12-24.json"), encoding="utf-8") as f:
            r = json.load(f)
        self.assertEqual((len(r["vagas"]), r["restantes"]), (1, 1))
        v = r["vagas"][0]
        self.assertIn("marketplace", v["descricao"])
        self.assertEqual(v["perguntas"], [
            {"pergunta": "English level?", "obrigatoria": True, "opcoes": ["C1", "B2"]},
            {"pergunta": "Cover Letter", "obrigatoria": False, "opcoes": []}])
        self.assertEqual({e["status"] for e in self.fila().values()}, {fila.A_REVISAR})
        self.assertEqual(self.pedidos, [
            (f"https://boards-api.greenhouse.io/v1/boards/um/jobs/{v['chave'].split(':')[-1]}?questions=true", None)])

    def test_faz_a_copia_do_dia_antes_de_mexer_na_fila(self):
        self.rodar()
        antes = open(os.path.join(self.d, "fila_status.json"), encoding="utf-8").read()
        with tempfile.TemporaryDirectory() as destino:
            os.makedirs(os.path.join(self.d, "perfil"))
            with open(os.path.join(self.d, "perfil", "copia_seguranca.json"), "w", encoding="utf-8") as f:
                json.dump({"destinos": [destino]}, f)
            self.jobs.append(job(3))
            self.assertIn("Cópia de segurança:", self.rodar()[1])
            self.assertEqual(len(self.fila()), 3)
            with zipfile.ZipFile(os.path.join(destino, os.listdir(destino)[0])) as z:
                self.assertEqual(z.read("fila_status.json").decode("utf-8").replace("\r\n", "\n"), antes)
            self.assertNotIn("Cópia de segurança", self.rodar()[1])  # uma por dia

    def test_marcar_grava_so_a_vaga_pedida_e_mantem_a_observacao(self):
        self.rodar()
        k = "greenhouse:um:1"
        self.assertEqual(self.rodar("--marcar", k, "A revisar", "--observacao", "ver depois")[0], 0)
        codigo, texto = self.rodar("--marcar", k, "Aplicado")
        self.assertEqual((codigo, texto.strip()), (0, "Aplicado: Senior Product Manager · Empresa Um"))
        self.assertEqual((self.fila()[k]["status"], self.fila()[k]["observacao"]), ("Aplicado", "ver depois"))
        self.assertEqual(self.fila()["greenhouse:um:2"]["status"], "A revisar")

    def test_marcar_vaga_ou_status_invalido_nao_muda_nada(self):
        self.rodar()
        antes = self.fila()
        self.assertEqual(self.rodar("--marcar", "greenhouse:um:9", "Aplicado")[0], 1)
        self.assertEqual(self.rodar("--marcar", "greenhouse:um:1", "Enviado")[0], 1)
        self.assertEqual(self.fila(), antes)

    def test_perguntas_indisponiveis_nao_derrubam_o_lote(self):
        self.abrir = lambda url, cabecalhos=None: (500, "")
        self.assertEqual(self.rodar()[0], 0)

    def test_fila_ilegivel_e_erro_sem_sobrescrever(self):
        caminho = os.path.join(self.d, "fila_status.json")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("{quebrado")
        self.assertEqual(self.rodar()[0], 1)
        with open(caminho, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{quebrado")


if __name__ == "__main__":
    unittest.main()
