"""Etapa 7: regras da fila (fila.py). Dados FICTÍCIOS, sem rede, arquivos temporários."""

import io
import json
import os
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

import agente_vagas
import fila
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_resumo import BLOQ, FONTES, UM, job

T1, T2, T3 = "2026-12-04T10:00:00-03:00", "2026-12-05T08:00:00-03:00", "2026-12-06T08:00:00-03:00"
FORTE = "&lt;p&gt;Evoluir o marketplace e as assinaturas com LLM.&lt;/p&gt;"
VETADA = "&lt;p&gt;Salário R$ 5.000 por mês, CLT.&lt;/p&gt;"


class BaseFila(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.estado = os.path.join(self.d, "e.json")
        self.csv = os.path.join(self.d, "v.csv")
        self.fila = fila.vazia()

    def tearDown(self):
        self.tmp.cleanup()

    def buscar(self, respostas, agora):
        """Roda o motor de verdade e junta o resultado com a fila atual."""
        r = agente_vagas.executar(self.estado, self.csv, CRITERIOS, buscar_falso(respostas),
                                  FONTES, agora)
        self.fila = fila.juntar(self.fila, r["finais"], r["avaliacoes"], r["chaves_novas"],
                                r["relatorio"], r["situacao"], r["agora"])
        return self.fila

    def vaga(self, k):
        return self.fila["vagas"][k]


class TestJuntar(BaseFila):

    def test_primeira_busca_poe_elegiveis_como_a_revisar_e_vetadas_fora(self):
        f = self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.assertEqual(sorted(f["vagas"]), sorted(f"um:{i}" for i in range(1, 8)))
        self.assertTrue(all(v["status"] == fila.A_REVISAR for v in f["vagas"].values()))
        self.assertNotIn("um:8", f["vagas"])     # vetada por salário
        self.assertNotIn("bloq:50", f["vagas"])  # vetada por contratante
        b = f["ultima_busca"]
        self.assertEqual((b["completa"], b["elegiveis"], b["vetadas"]), (True, 7, 2))
        self.assertEqual(b["primeira_consulta"], ["Empresa Um", "Empresa Bloqueada"])
        v = self.vaga("um:1")
        self.assertEqual((v["empresa"], v["link"], v["ordem"]), ("Empresa Um", "https://exemplo.invalid/vaga/1", 1))
        self.assertTrue(v["motivos"] and v["motivos"][0].startswith(("assinaturas («", "marketplace («")))

    def test_marcacao_e_observacao_sobrevivem_a_nova_busca(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.fila = fila.marcar(self.fila, "um:3", fila.APLICADO, "enviei pelo site", T1)
        self.fila = fila.marcar(self.fila, "um:4", fila.DESCARTADO, "", T1)
        self.buscar({"um": UM, "bloq": BLOQ}, T2)
        self.assertEqual((self.vaga("um:3")["status"], self.vaga("um:3")["observacao"]),
                         (fila.APLICADO, "enviei pelo site"))
        self.assertEqual(self.vaga("um:4")["status"], fila.DESCARTADO)

    def test_vaga_nova_entra_como_a_revisar_sem_mexer_nas_outras(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.fila = fila.marcar(self.fila, "um:1", fila.APLICADO, "x", T1)
        um2 = {"jobs": UM["jobs"] + [job(11, FORTE)]}
        f = self.buscar({"um": um2, "bloq": BLOQ}, T2)
        self.assertEqual(self.vaga("um:11")["status"], fila.A_REVISAR)
        self.assertTrue(self.vaga("um:11")["nova"])
        self.assertFalse(self.vaga("um:2")["nova"])
        self.assertEqual(self.vaga("um:1")["status"], fila.APLICADO)
        self.assertEqual((f["ultima_busca"]["novas"], f["ultima_busca"]["entraram_na_fila"]), (1, 1))

    def test_vaga_que_some_fica_na_fila_sem_ser_dada_como_fechada(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.fila = fila.marcar(self.fila, "um:2", fila.APLICADO, "", T1)
        um2 = {"jobs": [j for j in UM["jobs"] if j["id"] != 2]}
        self.buscar({"um": um2, "bloq": BLOQ}, T2)
        v = self.vaga("um:2")
        self.assertEqual((v["status"], v["situacao_busca"]), (fila.APLICADO, fila.AUSENTE))
        self.assertIn("um:2", [x["chave"] for x in fila.listar(self.fila)])
        self.assertEqual(fila.listar(self.fila)[-1]["chave"], "um:2")  # depois das presentes

    def test_fonte_que_falha_nao_apaga_nem_fecha_e_busca_fica_parcial(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.fila = fila.marcar(self.fila, "um:5", fila.APLICADO, "obs", T1)
        erro = urllib.error.HTTPError("u", 503, "Service Unavailable", None, None)
        f = self.buscar({"um": erro, "bloq": BLOQ}, T2)
        self.assertEqual(len(f["vagas"]), 7)
        self.assertTrue(all(v["situacao_busca"] == fila.FONTE_FALHOU for v in f["vagas"].values()))
        self.assertEqual((self.vaga("um:5")["status"], self.vaga("um:5")["observacao"]),
                         (fila.APLICADO, "obs"))
        self.assertFalse(f["ultima_busca"]["completa"])
        self.assertEqual(f["ultima_busca"]["problemas"],
                         [{"empresa": "Empresa Um", "erro": "HTTP 503 Service Unavailable"}])

    def test_resposta_vazia_suspeita_conta_como_falha_e_nao_como_vaga_sumida(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        f = self.buscar({"um": {"jobs": []}, "bloq": BLOQ}, T2)
        self.assertEqual(self.vaga("um:1")["situacao_busca"], fila.FONTE_FALHOU)
        self.assertFalse(f["ultima_busca"]["completa"])
        self.assertIn("respondeu com 0 vagas", f["ultima_busca"]["problemas"][0]["erro"])

    def test_vaga_que_passa_a_ser_vetada_some_da_lista_mas_guarda_a_marcacao(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.fila = fila.marcar(self.fila, "um:1", fila.APLICADO, "guardar", T1)
        um2 = {"jobs": [job(1, VETADA)] + UM["jobs"][1:]}
        self.buscar({"um": um2, "bloq": BLOQ}, T2)
        self.assertNotIn("um:1", [x["chave"] for x in fila.listar(self.fila)])
        self.assertEqual(self.vaga("um:1")["status"], fila.APLICADO)
        self.assertEqual(fila.contagens(self.fila), {fila.A_REVISAR: 6, fila.EM_ESPERA: 0, fila.APLICADO: 0, fila.REPROVADO: 0,
                                                     fila.DESCARTADO: 0})

    def test_juntar_nao_altera_a_fila_original(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        antes = json.dumps(self.fila, sort_keys=True)
        original = self.fila
        self.buscar({"um": {"jobs": UM["jobs"] + [job(11, FORTE)]}, "bloq": BLOQ}, T2)
        self.assertEqual(json.dumps(original, sort_keys=True), antes)

    def test_listar_segue_a_ordem_de_preparo(self):
        self.buscar({"um": {"jobs": UM["jobs"] + [job(11, FORTE)]}, "bloq": BLOQ}, T1)
        self.assertEqual([v["chave"] for v in fila.listar(self.fila)][:2], ["um:11", "um:1"])


class TestMarcar(BaseFila):

    def setUp(self):
        super().setUp()
        self.buscar({"um": UM, "bloq": BLOQ}, T1)

    def test_status_invalido_nao_muda_nada(self):
        antes = json.dumps(self.fila, sort_keys=True)
        for status in ("aplicado", "Enviado", "", None):
            with self.assertRaises(ValueError):
                fila.marcar(self.fila, "um:1", status, "", T2)
        self.assertEqual(json.dumps(self.fila, sort_keys=True), antes)

    def test_observacao_longa_ou_vaga_inexistente_sao_recusadas(self):
        with self.assertRaises(ValueError):
            fila.marcar(self.fila, "um:1", fila.APLICADO, "x" * 2001, T2)
        with self.assertRaises(ValueError):
            fila.marcar(self.fila, "um:999", fila.APLICADO, "", T2)
        with self.assertRaises(ValueError):
            fila.marcar(self.fila, "um:8", fila.APLICADO, "", T2)  # vetada: não está na fila

    def test_marcar_registra_quando(self):
        f = fila.marcar(self.fila, "um:1", fila.DESCARTADO, "  longe demais  ", T2)
        self.assertEqual((f["vagas"]["um:1"]["observacao"], f["vagas"]["um:1"]["marcado_em"]),
                         ("longe demais", T2))
        self.assertIsNone(self.vaga("um:1")["marcado_em"])  # a original não muda


class TestMotivoDeDescarte(BaseFila):

    def setUp(self):
        super().setUp()
        self.buscar({"um": UM, "bloq": BLOQ}, T1)

    def test_descartar_com_motivo_observacao_so_um_ou_nenhum(self):
        casos = [("Vaga duplicada", "igual à um:2"), ("Outro", ""), (None, "só observação"), ("", "")]
        for motivo, obs in casos:
            f = fila.marcar(self.fila, "um:1", fila.DESCARTADO, obs, T2, motivo)
            v = f["vagas"]["um:1"]
            self.assertEqual((v["status"], v["motivo_descarte"], v["observacao"]),
                             (fila.DESCARTADO, motivo or None, obs))

    def test_os_sete_motivos_combinados(self):
        self.assertEqual(fila.MOTIVOS_DESCARTE, [
            "Remuneração abaixo do mínimo", "Local ou frequência presencial inviável",
            "Escopo pouco aderente", "Requisito obrigatório que não atendo",
            "Vaga encerrada ou link indisponível", "Vaga duplicada", "Outro"])

    def test_motivo_fora_da_lista_ou_em_outro_status_e_recusado(self):
        antes = json.dumps(self.fila, sort_keys=True)
        with self.assertRaises(ValueError):
            fila.marcar(self.fila, "um:1", fila.DESCARTADO, "", T2, "Salário desconhecido")
        for status in (fila.A_REVISAR, fila.APLICADO):
            with self.assertRaises(ValueError):
                fila.marcar(self.fila, "um:1", status, "", T2, "Vaga duplicada")
        self.assertEqual(json.dumps(self.fila, sort_keys=True), antes)

    def test_voltar_para_a_revisar_apaga_o_motivo_e_mantem_a_observacao(self):
        f = fila.marcar(self.fila, "um:1", fila.DESCARTADO, "presencial 5x", T2,
                        "Local ou frequência presencial inviável")
        f = fila.marcar(f, "um:1", fila.A_REVISAR, "presencial 5x", T3)
        v = f["vagas"]["um:1"]
        self.assertEqual((v["status"], v["motivo_descarte"], v["observacao"]),
                         (fila.A_REVISAR, None, "presencial 5x"))

    def test_motivo_sobrevive_a_nova_busca_e_ao_arquivo(self):
        self.fila = fila.marcar(self.fila, "um:2", fila.DESCARTADO, "", T1, "Escopo pouco aderente")
        self.buscar({"um": UM, "bloq": BLOQ}, T2)
        self.assertEqual(self.vaga("um:2")["motivo_descarte"], "Escopo pouco aderente")
        caminho = os.path.join(self.d, "fila.json")
        fila.salvar(caminho, self.fila)
        self.assertEqual(fila.carregar(caminho)["vagas"]["um:2"]["motivo_descarte"],
                         "Escopo pouco aderente")

    def test_fila_antiga_com_descartadas_sem_motivo_carrega(self):
        caminho = os.path.join(self.d, "fila.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump({"versao": 1, "ultima_busca": None,
                       "vagas": {"um:1": {"status": "Descartado", "observacao": "antiga"}}}, f)
        v = fila.carregar(caminho)["vagas"]["um:1"]
        self.assertEqual((v["status"], v.get("motivo_descarte")), (fila.DESCARTADO, None))

    def test_arquivo_com_motivo_invalido_e_recusado(self):
        caminho = os.path.join(self.d, "fila.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump({"versao": 1, "vagas": {"um:1": {"status": "Descartado",
                                                       "motivo_descarte": "inventado"}}}, f)
        with self.assertRaises(fila.FilaInvalida):
            fila.carregar(caminho)


class TestArquivo(BaseFila):

    def test_salvar_e_carregar_ida_e_volta(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        self.fila = fila.marcar(self.fila, "um:1", fila.APLICADO, "ação «x»; ok", T1)
        caminho = os.path.join(self.d, "fila.json")
        fila.salvar(caminho, self.fila)
        self.assertEqual(fila.carregar(caminho), self.fila)

    def test_arquivo_ausente_e_none_e_ilegivel_e_erro(self):
        caminho = os.path.join(self.d, "fila.json")
        self.assertIsNone(fila.carregar(caminho))
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("{ quebrado")
        with self.assertRaises(fila.FilaInvalida):
            fila.carregar(caminho)
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump({"versao": 1, "vagas": {"um:1": {"status": "Enviado"}}}, f)
        with self.assertRaises(fila.FilaInvalida):
            fila.carregar(caminho)

    def test_fila_antiga_com_candidatado_e_lida_como_aplicado(self):
        caminho = os.path.join(self.d, "fila.json")
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump({"versao": 1, "ultima_busca": None,
                       "vagas": {"um:1": {"status": "Candidatado", "observacao": "x"}}}, f)
        self.assertEqual(fila.carregar(caminho)["vagas"]["um:1"]["status"], fila.APLICADO)

    def test_falha_ao_gravar_mantem_o_arquivo_anterior_e_nao_deixa_tmp(self):
        caminho = os.path.join(self.d, "fila.json")
        fila.salvar(caminho, fila.vazia())
        with open(caminho, "rb") as f:
            antes = f.read()
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        with mock.patch("fila.os.replace", side_effect=OSError("disco cheio")):
            with self.assertRaises(OSError):
                fila.salvar(caminho, self.fila)
        with open(caminho, "rb") as f:
            self.assertEqual(f.read(), antes)
        self.assertFalse(os.path.exists(caminho + ".tmp"))

    def test_falha_ao_gravar_a_fila_no_motor_preserva_a_referencia(self):
        self.buscar({"um": UM, "bloq": BLOQ}, T1)
        with open(self.estado, "rb") as f:
            antes = f.read()

        def falhar(_):
            raise OSError("arquivo travado")

        um2 = {"jobs": UM["jobs"] + [job(11, FORTE)]}
        with self.assertRaises(agente_vagas.ExtrasNaoGravados):
            agente_vagas.executar(self.estado, self.csv, CRITERIOS,
                                  buscar_falso({"um": um2, "bloq": BLOQ}), FONTES, T2,
                                  gravar_extras=falhar)
        with open(self.estado, "rb") as f:
            self.assertEqual(f.read(), antes)
        self.buscar({"um": um2, "bloq": BLOQ}, T3)  # nova tentativa: a vaga 11 segue nova
        self.assertTrue(self.vaga("um:11")["nova"])


class TestImportarCSV(BaseFila):

    def gerar_csv(self, com_criterios=True):
        """Gera o vagas_produto.csv pela linha de comando, como o usuário já faz hoje."""
        extra = []
        if com_criterios:
            crit = os.path.join(self.d, "crit.json")
            with open(crit, "w", encoding="utf-8") as f:
                json.dump(CRITERIOS, f, ensure_ascii=False)
            extra = ["--criterios", crit]
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            agente_vagas.main(["--saida", self.csv, "--estado", self.estado, *extra],
                              buscar=buscar_falso({"um": UM, "bloq": BLOQ}), agora=T1, fontes=FONTES)
        os.remove(self.estado)  # a fila começa do CSV; a referência é da próxima busca

    def test_primeira_carga_do_csv_ja_coletado_poe_elegiveis_como_a_revisar(self):
        self.gerar_csv()
        por_empresa = {f.empresa: f.chave for f in FONTES}
        f = fila.importar_csv(self.csv, por_empresa, T2)
        self.assertEqual(sorted(f["vagas"]), sorted(f"um:{i}" for i in range(1, 8)))
        self.assertTrue(all(v["status"] == fila.A_REVISAR for v in f["vagas"].values()))
        self.assertEqual(f["ultima_busca"]["origem"], "csv")
        # O CSV leva aos mesmos dados que a busca ao vivo (motivos, pendências, ordem).
        ao_vivo = self.buscar({"um": UM, "bloq": BLOQ}, T2)
        for k in f["vagas"]:
            for campo in ("cargo", "link", "forca", "ordem", "motivos", "pendencias"):
                self.assertEqual(f["vagas"][k][campo], ao_vivo["vagas"][k][campo], (k, campo))

    def test_csv_sem_aderencia_ou_ausente_nao_importa(self):
        self.gerar_csv(com_criterios=False)
        self.assertIsNone(fila.importar_csv(self.csv, {"Empresa Um": "um"}, T1))
        self.assertIsNone(fila.importar_csv(os.path.join(self.d, "nada.csv"), {}, T1))

    def test_dividir_respeita_o_trecho_citado(self):
        texto = "salário a confirmar; lacuna exigida: S1 (nota 1): «Excel; SQL e Python»; nada"
        self.assertEqual(fila._dividir(texto, "; "),
                         ["salário a confirmar", "lacuna exigida: S1 (nota 1): «Excel; SQL e Python»", "nada"])


if __name__ == "__main__":
    unittest.main()
