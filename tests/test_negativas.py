"""Negativas por e-mail -> "Reprovado" (negativas.py) e a tela relendo a fila gravada por fora.

Dados e e-mails FICTÍCIOS (empresas inventadas), arquivos temporários. Nenhum e-mail é lido
aqui: o módulo recebe a lista pronta.
"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import fila
import negativas
from tests.test_servidor import BaseServidor
from tests.test_vaga_por_link import AGORA, adicionar

DEPOIS = "2026-12-10T12:00:00-03:00"


def email(mid, texto, assunto="Atualização da sua candidatura", de="no-reply@ats.invalid",
          nome="", data="2026-12-09T10:00:00Z"):
    return {"id": mid, "data": data, "de": de, "nome_remetente": nome, "assunto": assunto,
            "texto": texto}


RECUSA_EN = ("Many thanks for your application for the position {cargo}. After careful review "
             "we decided to not further progress with your application at this time.")
RECUSA_PT = ("Agradecemos por sua candidatura para o cargo de {cargo}. Após cuidadosa análise, "
             "decidimos avançar com outros candidatos para este cargo.")
CONFIRMACAO = ("We correctly received your application for {cargo}. We'll review your application. "
               "If you're not selected for this position, keep an eye on our jobs. Unfortunately "
               "replies will not be read.")


def fila_base():
    f = fila.vazia()
    vagas = [("https://a.invalid/1", "Pagamentos Alfa", "Senior Product Manager, LATAM"),
             ("https://a.invalid/2", "Pagamentos Alfa", "Product Lead, Agentic Payments"),
             ("https://b.invalid/1", "Banco Beta", "Product Manager | South Cone"),
             ("https://c.invalid/1", "Gama", "Group Product Manager"),
             ("https://d.invalid/1", "Delta Serviços", "Product Manager")]
    chaves = []
    for link, empresa, cargo in vagas:
        f, k, _ = adicionar(f, link, empresa=empresa, cargo=cargo)
        chaves.append(k)
    for k in chaves[:4]:
        f = fila.marcar(f, k, "Aplicado", "", AGORA)
    return f, chaves  # Delta fica "A revisar"


class TestDeteccao(unittest.TestCase):
    def test_frases_de_recusa_em_tres_linguas(self):
        for texto in [RECUSA_EN.format(cargo="X"), RECUSA_PT.format(cargo="X"),
                      "We've decided to move forward with other candidates for the role.",
                      "Lamentablemente hemos decidido avanzar con otros candidatos.",
                      "Infelizmente NÃO SEGUIREMOS com a sua candidatura."]:
            with self.subTest(texto=texto[:40]):
                self.assertIsNotNone(negativas.frase_de_negativa(email("1", texto)))

    def test_frases_de_recusa_que_escapavam(self):
        # Formas reais de recusa (texto fictício) que a lista antiga não reconhecia.
        for texto in ["Após uma análise cuidadosa, seguimos com outros candidatos cujas "
                      "experiências estão mais alinhadas ao que buscamos neste momento.",
                      "Optamos por não dar seguimento à sua candidatura neste momento.",
                      "Decidimos não seguir com a sua participação no processo. Neste momento, "
                      "optamos por perfis cujo conjunto de experiências estão mais aderentes."]:
            with self.subTest(texto=texto[:40]):
                self.assertIsNotNone(negativas.frase_de_negativa(email("1", texto)))

    def test_confirmacao_de_candidatura_nao_e_negativa(self):
        self.assertIsNone(negativas.frase_de_negativa(email("1", CONFIRMACAO.format(cargo="PM"))))


class TestCasar(unittest.TestCase):
    def setUp(self):
        self.f, self.k = fila_base()

    def test_empresa_no_nome_do_remetente_e_cargo_no_texto(self):
        e = email("1", RECUSA_EN.format(cargo="Senior Product Manager, LATAM"),
                  nome="Pagamentos Alfa Hiring Team", assunto="Feedback Application")
        self.assertEqual(negativas.casar(self.f, e)[:2], (negativas.MOVIDA, self.k[0]))

    def test_duas_vagas_da_mesma_empresa_sem_cargo_fica_em_duvida(self):
        e = email("1", "After careful review we decided to not further progress with your application.",
                  nome="Pagamentos Alfa Hiring Team")
        resultado, k, candidatas = negativas.casar(self.f, e)
        self.assertEqual((resultado, k), (negativas.DUVIDA, None))
        self.assertEqual({c for c, _ in candidatas}, {self.k[0], self.k[1]})

    def test_empresa_pelo_dominio_e_cargo_colado(self):
        e = email("1", "We've decided to move forward with other candidates for the Product Manager | "
                       "South Coneposition.", de="no-reply@bancobeta.invalid")
        self.assertEqual(negativas.casar(self.f, e)[:2], (negativas.MOVIDA, self.k[2]))

    def test_empresa_so_no_corpo_exige_o_cargo_inteiro(self):
        # Sem o cargo, a vaga da empresa citada no corpo fica "a decidir": nada muda.
        sem_cargo = email("1", "De forma gama, decidimos avançar com outros candidatos.")
        self.assertEqual(negativas.casar(self.f, sem_cargo)[:3],
                         (negativas.DUVIDA, None, [(self.k[3], 0.0)]))
        com_cargo = email("2", RECUSA_PT.format(cargo="Group Product Manager na Gama"))
        self.assertEqual(negativas.casar(self.f, com_cargo)[:2], (negativas.MOVIDA, self.k[3]))

    def test_vaga_que_nao_esta_aplicado_nao_e_movida(self):
        e = email("1", RECUSA_PT.format(cargo="Product Manager"), nome="Delta Serviços")
        self.assertEqual(negativas.casar(self.f, e)[0], negativas.SEM_VAGA)

    def test_confirmacao_nao_move(self):
        e = email("1", CONFIRMACAO.format(cargo="Group Product Manager"), nome="Gama")
        self.assertEqual(negativas.casar(self.f, e)[0], negativas.NAO_NEGATIVA)


class TestProcessar(unittest.TestCase):
    def test_move_anota_e_nao_repete(self):
        f, k = fila_base()
        lote = [email("m1", RECUSA_EN.format(cargo="Product Lead, Agentic Payments"),
                      nome="Pagamentos Alfa Hiring Team", assunto="Feedback Application"),
                email("m2", CONFIRMACAO.format(cargo="Group Product Manager"), nome="Gama")]
        nova, estado, res = negativas.processar(f, lote, None, DEPOIS)
        v = nova["vagas"][k[1]]
        self.assertEqual(v["status"], "Reprovado")
        self.assertIn("Negativa por e-mail em 2026-12-09", v["observacao"])
        self.assertEqual(f["vagas"][k[1]]["status"], "Aplicado")  # original não muda
        # m2 é confirmação de uma vaga que já está "Aplicado": nada muda.
        self.assertEqual([r["resultado"] for r in res], [negativas.MOVIDA, negativas.JA_APLICADA])
        de_novo, _, res2 = negativas.processar(nova, lote, estado, DEPOIS)
        self.assertEqual(res2, [])
        self.assertEqual(de_novo, nova)
        fila.validar(nova)

    def test_observacao_existente_e_mantida(self):
        f, k = fila_base()
        f = fila.marcar(f, k[3], "Aplicado", "indicação do fulano", AGORA)
        e = email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")
        nova, _, _ = negativas.processar(f, [e], None, DEPOIS)
        self.assertTrue(nova["vagas"][k[3]]["observacao"].startswith("indicação do fulano\nNegativa"))

    def test_duvida_aparece_como_pendente_ate_alguem_decidir(self):
        f, k = fila_base()
        e = email("m1", "We decided to not further progress with your application.",
                  nome="Pagamentos Alfa")
        nova, estado, _ = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(len(negativas.pendentes(nova, estado)), 1)
        nova = fila.marcar(nova, k[0], "Reprovado", "", DEPOIS)
        nova = fila.marcar(nova, k[1], "Reprovado", "", DEPOIS)
        self.assertEqual(negativas.pendentes(nova, estado), [])


class TestLinhaDeComando(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.f, self.k = fila_base()
        fila.salvar(os.path.join(self.d, "fila_status.json"), self.f)
        self.entrada = os.path.join(self.d, "entrada.json")
        with open(self.entrada, "w", encoding="utf-8") as arq:
            json.dump([email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")], arq)

    def tearDown(self):
        self.tmp.cleanup()

    def ler_fila(self):
        with open(os.path.join(self.d, "fila_status.json"), "rb") as arq:
            return arq.read()

    def rodar(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            codigo = negativas.main(["--emails", self.entrada, "--dados", self.d, *extra],
                                    relogio=lambda: DEPOIS)
        return codigo, out.getvalue()

    def test_simular_nao_grava(self):
        antes = self.ler_fila()
        codigo, saida = self.rodar("--simular")
        self.assertEqual(codigo, 0)
        self.assertIn("Movidas para Reprovado: 1", saida)
        self.assertEqual(self.ler_fila(), antes)
        self.assertFalse(os.path.exists(os.path.join(self.d, negativas.ARQUIVO_ESTADO)))

    def test_grava_fila_estado_e_relatorio(self):
        codigo, _ = self.rodar()
        self.assertEqual(codigo, 0)
        f = fila.carregar(os.path.join(self.d, "fila_status.json"))
        self.assertEqual(f["vagas"][self.k[3]]["status"], "Reprovado")
        for nome in (negativas.ARQUIVO_ESTADO, negativas.ARQUIVO_RELATORIO):
            self.assertTrue(os.path.exists(os.path.join(self.d, nome)))

    def test_entrada_invalida_nao_muda_nada(self):
        with open(self.entrada, "w", encoding="utf-8") as arq:
            arq.write("{não é json")
        antes = self.ler_fila()
        codigo, _ = self.rodar()
        self.assertEqual(codigo, 2)
        self.assertEqual(self.ler_fila(), antes)


class TestReprocessarERestaurar(unittest.TestCase):
    def test_email_antes_nao_reconhecido_volta_a_ser_lido(self):
        f, k = fila_base()
        e = email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")
        estado = {"processados": {"m1": {"data": e["data"], "resultado": negativas.OUTRO,
                                         "chave": None, "candidatas": [], "assunto": e["assunto"],
                                         "em": AGORA}}}
        nova, estado2, res = negativas.processar(f, [e], estado, DEPOIS)
        self.assertEqual([r["resultado"] for r in res], [negativas.MOVIDA])
        self.assertEqual(nova["vagas"][k[3]]["status"], "Reprovado")
        self.assertEqual(estado2["processados"]["m1"]["resultado"], negativas.MOVIDA)

    def test_email_ja_resolvido_ou_sem_negativa_nao_volta(self):
        f, k = fila_base()
        recusa = email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")
        confirmacao = email("m2", CONFIRMACAO.format(cargo="Group Product Manager"), nome="Gama")
        estado = {"processados": {
            "m1": {"resultado": negativas.SEM_VAGA, "chave": None, "candidatas": []},
            "m2": {"resultado": negativas.OUTRO, "chave": None, "candidatas": []}}}
        nova, _, res = negativas.processar(f, [recusa, confirmacao], estado, DEPOIS)
        self.assertEqual(res, [])
        self.assertEqual(nova, f)

    def test_negativa_perdida_na_fila_e_refeita(self):
        f, k = fila_base()  # vagas marcadas "Aplicado" em AGORA (04/12)
        e = email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")
        movida, estado, _ = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(movida["vagas"][k[3]]["status"], "Reprovado")
        # Uma tela com a cópia antiga grava por cima: a vaga volta a "Aplicado" de 04/12.
        nova, feitas = negativas.restaurar(f, estado, "2026-12-15T09:00:00-03:00")
        self.assertEqual(feitas, [k[3]])
        self.assertEqual(nova["vagas"][k[3]]["status"], "Reprovado")
        self.assertIn("tinha se perdido", nova["vagas"][k[3]]["observacao"])
        self.assertEqual(f["vagas"][k[3]]["status"], "Aplicado")  # original não muda
        fila.validar(nova)
        # Já refeita: nada a fazer na próxima execução.
        self.assertEqual(negativas.restaurar(nova, estado, "2026-12-16T09:00:00-03:00")[1], [])

    def test_aplicado_marcado_depois_da_negativa_e_respeitado(self):
        f, k = fila_base()
        e = email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")
        movida, estado, _ = negativas.processar(f, [e], None, DEPOIS)
        # A pessoa desfaz na tela (casamento errado): "Aplicado" marcado depois da negativa.
        desfeita = fila.marcar(movida, k[3], "Aplicado", "", "2026-12-11T09:00:00-03:00")
        nova, feitas = negativas.restaurar(desfeita, estado, "2026-12-15T09:00:00-03:00")
        self.assertEqual((feitas, nova), ([], desfeita))

    def test_linha_de_comando_refaz_e_relata(self):
        f, k = fila_base()
        e = email("m1", RECUSA_PT.format(cargo="Group Product Manager"), nome="Gama")
        _, estado, _ = negativas.processar(f, [e], None, DEPOIS)
        with tempfile.TemporaryDirectory() as d:
            fila.salvar(os.path.join(d, "fila_status.json"), f)  # a negativa "sumiu"
            fila.salvar(os.path.join(d, negativas.ARQUIVO_ESTADO), estado)
            entrada = os.path.join(d, "entrada.json")
            with open(entrada, "w", encoding="utf-8") as arq:
                json.dump([], arq)
            saida = io.StringIO()
            with redirect_stdout(saida):
                codigo = negativas.main(["--emails", entrada, "--dados", d],
                                        relogio=lambda: "2026-12-15T09:00:00-03:00")
            self.assertEqual(codigo, 0)
            self.assertIn("Reprovado refeito", saida.getvalue())
            gravada = fila.carregar(os.path.join(d, "fila_status.json"))
            self.assertEqual(gravada["vagas"][k[3]]["status"], "Reprovado")


class TestTelaRelendoArquivo(BaseServidor):
    def test_busca_demorada_nao_apaga_o_que_outro_programa_gravou(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Aplicado", "observacao": ""})
        caminho = os.path.join(self.d, "fila_status.json")
        busca_original = self.app.buscar

        def busca_com_negativa_no_meio(fonte):
            # Enquanto a busca roda, negativas.py grava a fila (uma vez: as fontes são
            # buscadas em paralelo e só este falso grava arquivo).
            f = fila.carregar(caminho)
            if fonte.chave == "um" and f["vagas"]["um:1"]["status"] == "Aplicado":
                fila.salvar(caminho, fila.marcar(f, "um:1", "Reprovado", "negativa", self.agora))
            return busca_original(fonte)

        self.app.buscar = busca_com_negativa_no_meio
        self.pedir("POST", "/api/atualizar", {})
        self.assertEqual(fila.carregar(caminho)["vagas"]["um:1"]["status"], "Reprovado")


    def test_tela_aberta_ve_a_mudanca_e_nao_a_desfaz(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": "um:1", "status": "Aplicado", "observacao": ""})
        self.pedir("POST", "/api/marcar", {"chave": "um:2", "status": "Aplicado", "observacao": ""})
        # Outro programa grava a fila (como negativas.py faz) com a tela aberta.
        caminho = os.path.join(self.d, "fila_status.json")
        f = fila.carregar(caminho)
        fila.salvar(caminho, fila.marcar(f, "um:1", "Reprovado", "negativa", self.agora))
        _, tela, _ = self.pedir("GET", "/api/fila")
        self.assertEqual(self.status_de(tela, "um:1")["status"], "Reprovado")
        # Uma marcação feita depois na tela não apaga a mudança de fora.
        self.pedir("POST", "/api/marcar", {"chave": "um:2", "status": "Descartado", "observacao": ""})
        f = fila.carregar(caminho)
        self.assertEqual((f["vagas"]["um:1"]["status"], f["vagas"]["um:2"]["status"]),
                         ("Reprovado", "Descartado"))


if __name__ == "__main__":
    unittest.main()
