"""Exportação de candidaturas (exportar.py) e a data da inscrição (fila.aplicado_em).

Dados FICTÍCIOS, arquivos temporários.
"""

import http.client
import io
import json
import os
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from datetime import date
from xml.etree import ElementTree

import exportar
import fila
import negativas
from tests.test_servidor import BaseServidor
from tests.test_vaga_por_link import AGORA, adicionar

NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
D1, D2, D3 = "2026-12-05T10:00:00-03:00", "2026-12-09T15:00:00-03:00", "2026-12-12T09:00:00-03:00"


def fila_exemplo():
    f = fila.vazia()
    chaves = []
    for i, (empresa, cargo) in enumerate([("Alfa Pagamentos", "Product Manager, Cartões"),
                                          ("Beta Varejo", "Senior PM, Checkout"),
                                          ("Gama", "Group PM"), ("Delta", "PM Dados")]):
        f, k, _ = adicionar(f, f"https://x.invalid/{i}", empresa=empresa, cargo=cargo)
        chaves.append(k)
    f = fila.marcar(f, chaves[0], "Aplicado", "indicação de um amigo, ligar dia 20", D1)
    f = fila.marcar(f, chaves[1], "Aplicado", "", D1)
    f = fila.marcar(f, chaves[1], "Reprovado", "Negativa por e-mail em 2026-12-09: «x»", D2)
    f = fila.marcar(f, chaves[2], "Descartado", "não gostei", D2, motivo=fila.MOTIVOS_DESCARTE[0])
    return f, chaves  # Delta fica "A revisar" e não é exportada


EXTERNAS = {"candidaturas_externas": {
    "omega:123456": {"empresa": "Ômega", "cargo": "Sr PM", "id": "123456", "status": "reprovada",
                     "data": "2026-12-10T06:00:00Z", "aplicada_em": "2026-11-20T18:00:00Z"}}}


def ler_planilha(caminho):
    with zipfile.ZipFile(caminho) as z:
        raiz = ElementTree.fromstring(z.read("xl/worksheets/sheet1.xml"))
        ElementTree.fromstring(z.read("xl/workbook.xml"))  # XML válido
        ElementTree.fromstring(z.read("xl/styles.xml"))
    linhas = []
    for row in raiz.find("m:sheetData", NS):
        linha = {}
        for c in row:
            ref = "".join(ch for ch in c.get("r") if ch.isalpha())
            t = c.find("m:is/m:t", NS)
            v = c.find("m:v", NS)
            linha[ref] = t.text if t is not None else (int(v.text) if v is not None else None)
        linhas.append(linha)
    return linhas


class TestDataDaInscricao(unittest.TestCase):
    def setUp(self):
        self.f, self.k = fila_exemplo()

    def test_aplicado_guarda_o_dia_e_reprovado_mantem(self):
        self.assertEqual(self.f["vagas"][self.k[0]]["aplicado_em"], D1)
        self.assertEqual(self.f["vagas"][self.k[1]]["aplicado_em"], D1)  # reprovada em D2
        self.assertEqual(fila.data_da_inscricao(self.f["vagas"][self.k[1]]), D1)

    def test_editar_observacao_nao_muda_a_data(self):
        f = fila.marcar(self.f, self.k[0], "Aplicado", "nova nota", D3)
        self.assertEqual(f["vagas"][self.k[0]]["aplicado_em"], D1)

    def test_desfazer_apaga_e_descartar_depois_de_aplicar_mantem(self):
        f = fila.marcar(self.f, self.k[0], "A revisar", "", D3)
        self.assertIsNone(f["vagas"][self.k[0]]["aplicado_em"])
        f = fila.marcar(self.f, self.k[0], "Descartado", "", D3)
        self.assertEqual(f["vagas"][self.k[0]]["aplicado_em"], D1)

    def test_fila_antiga_sem_o_campo_usa_marcado_em_do_aplicado(self):
        v = {"status": "Aplicado", "marcado_em": D1}
        self.assertEqual(fila.data_da_inscricao(v), D1)
        self.assertIsNone(fila.data_da_inscricao({"status": "Reprovado", "marcado_em": D2}))

    def test_confirmacao_por_email_usa_a_data_do_email(self):
        f, k = self.f, self.k
        e = {"id": "m1", "data": "2026-12-03T12:00:00Z", "de": "no-reply@delta.invalid",
             "nome_remetente": "Delta", "assunto": "Recebemos sua candidatura",
             "texto": "Recebemos sua candidatura para a vaga de PM Dados. Link: https://x.invalid/3"}
        _, estado, _ = negativas.processar(f, [e], None, D3)
        nova, _, feitos, erros = negativas.confirmar(f, estado, ["m1"], D3)
        self.assertEqual(erros, [])
        self.assertEqual(nova["vagas"][k[3]]["aplicado_em"], "2026-12-03T12:00:00Z")


class TestSelecao(unittest.TestCase):
    def test_itens_status_datas_e_sem_observacao(self):
        f, k = fila_exemplo()
        linhas = {r["id"]: r for r in exportar.itens(f, EXTERNAS)}
        self.assertEqual(set(linhas), {k[0], k[1], k[2], "email:omega:123456"})
        self.assertEqual(linhas[k[0]]["inscricao"], date(2026, 12, 5))
        self.assertEqual((linhas[k[1]]["inscricao"], linhas[k[1]]["reprovacao"]),
                         (date(2026, 12, 5), date(2026, 12, 9)))
        self.assertEqual(linhas[k[1]]["motivo"], "Negativa recebida por e-mail")
        self.assertEqual((linhas[k[2]]["descarte"], linhas[k[2]]["motivo"]),
                         (date(2026, 12, 9), fila.MOTIVOS_DESCARTE[0]))
        ext = linhas["email:omega:123456"]
        self.assertEqual((ext["status"], ext["inscricao"]), ("Reprovado", date(2026, 11, 20)))
        self.assertIn("ID 123456", ext["origem"])
        self.assertNotIn("amigo", json.dumps(linhas, default=str))  # observação livre não sai

    def test_novidades_mudancas_e_tudo(self):
        f, k = fila_exemplo()
        linhas = exportar.itens(f, {})
        primeira = exportar.selecionar(linhas, {})
        self.assertEqual({r["novidade"] for r in primeira}, {exportar.NOVA})
        estado = {"enviadas": {r["id"]: {"status": r["status"]} for r in primeira}}
        self.assertEqual(exportar.selecionar(linhas, estado), [])
        f = fila.marcar(f, k[0], "Reprovado", "", D3)
        f = fila.marcar(f, k[3], "Aplicado", "", D3)
        segunda = {r["id"]: r["novidade"] for r in exportar.selecionar(exportar.itens(f, {}), estado)}
        self.assertEqual(segunda, {k[0]: "Mudou: Aplicado → Reprovado", k[3]: exportar.NOVA})
        tudo = exportar.selecionar(exportar.itens(f, {}), estado, tudo=True)
        self.assertEqual(exportar.contar(tudo), {"novas": 1, "mudaram": 1, "ja_enviadas": 2, "total": 4})


class TestArquivo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        with open(os.path.join(self.d, negativas.ARQUIVO_ESTADO), "w", encoding="utf-8") as arq:
            json.dump(EXTERNAS, arq)

    def tearDown(self):
        self.tmp.cleanup()

    def test_primeira_e_segunda_exportacao(self):
        f, k = fila_exemplo()
        r = exportar.exportar(self.d, f, D3)
        self.assertEqual((r["total"], r["novas"]), (4, 4))
        linhas = ler_planilha(r["caminho"])
        self.assertEqual(linhas[0]["A"], "Novidade")
        alfa = next(x for x in linhas if x.get("B") == "Alfa Pagamentos")
        self.assertEqual(alfa["E"], (date(2026, 12, 5) - date(1899, 12, 30)).days)  # data de verdade
        self.assertEqual(alfa["M"], k[0])
        # Nada mudou: nenhum arquivo novo, estado igual.
        estado = exportar.carregar_estado(self.d)
        r2 = exportar.exportar(self.d, f, D3)
        self.assertIsNone(r2["arquivo"])
        self.assertEqual(exportar.carregar_estado(self.d), estado)
        self.assertEqual(len(os.listdir(os.path.join(self.d, exportar.PASTA))), 1)
        # Uma reprovação nova: só ela sai.
        f = fila.marcar(f, k[0], "Reprovado", "", "2026-12-14T09:00:00-03:00")
        r3 = exportar.exportar(self.d, f, "2026-12-14T10:00:00-03:00")
        self.assertEqual((r3["total"], r3["mudaram"]), (1, 1))
        self.assertEqual(ler_planilha(r3["caminho"])[1]["A"], "Mudou: Aplicado → Reprovado")
        self.assertEqual(len(exportar.carregar_estado(self.d)["historico"]), 2)

    def test_simular_nao_grava_e_linha_de_comando(self):
        f, _ = fila_exemplo()
        fila.salvar(os.path.join(self.d, "fila_status.json"), f)
        saida = io.StringIO()
        with redirect_stdout(saida):
            self.assertEqual(exportar.main(["--dados", self.d, "--simular"], relogio=lambda: D3), 0)
        self.assertIn("sairiam 4", saida.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.d, exportar.ARQUIVO_ESTADO)))
        with redirect_stdout(io.StringIO()):
            self.assertEqual(exportar.main(["--dados", self.d], relogio=lambda: D3), 0)
        self.assertTrue(os.path.exists(os.path.join(self.d, exportar.ARQUIVO_ESTADO)))

    def test_texto_com_caracteres_especiais_vira_xml_valido(self):
        f, k = fila_exemplo()
        f["vagas"][k[0]]["cargo"] = "PM <Cartões> & \"Pix\" \x01"
        r = exportar.exportar(self.d, f, D3)
        cargos = [x.get("C") for x in ler_planilha(r["caminho"])]
        self.assertIn('PM <Cartões> & "Pix" ', cargos)


class TestTelaExportar(BaseServidor):
    def test_exportar_e_baixar(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Aplicado", "observacao": ""})
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual((tela["exportacao"]["novas"], tela["exportacao"]["ultima"]), (1, None))
        codigo, resp, _ = self.pedir("POST", "/api/exportar", {})
        self.assertEqual(codigo, 200)
        nome = resp["exportado"]["arquivo"]
        self.assertEqual((resp["exportado"]["total"], resp["exportacao"]["novas"]), (1, 0))
        con = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=10)
        con.request("GET", "/api/exportacoes/" + nome, headers={"Host": f"127.0.0.1:{self.porta}"})
        r = con.getresponse()
        conteudo = r.read()
        con.close()
        self.assertEqual(r.status, 200)
        self.assertIn("attachment", r.getheader("Content-Disposition"))
        self.assertTrue(zipfile.is_zipfile(io.BytesIO(conteudo)))
        for ruim in ["../fila_status.json", "..%2Ffila_status.json", "candidaturas_x.xlsx"]:
            with self.subTest(ruim=ruim):
                self.assertEqual(self.pedir("GET", "/api/exportacoes/" + ruim)[0], 404)
        # Sem o cabeçalho da tela, exportar é recusado.
        self.assertEqual(self.pedir("POST", "/api/exportar", {}, tela=False)[0], 403)


if __name__ == "__main__":
    unittest.main()
