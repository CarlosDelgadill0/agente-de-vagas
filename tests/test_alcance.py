"""Vaga do exterior só entra se der para trabalhar nela morando no Brasil
(localizacao.alcance e o critério "exterior_so_remoto"). Empresas e textos FICTÍCIOS, no
formato dos anúncios reais que motivaram cada caso.
"""

import json
import os
import unittest

import aderencia
import agente_vagas
import fila
from localizacao import ALCANCA, CONFIRMAR, NAO_ALCANCA, FORA, LOCAL_BRASIL, alcance, grupo
from tests.test_aderencia import CRITERIOS, vaga
from tests.test_agente import buscar_falso
from tests.test_fila import BaseFila, FORTE, T1, T2
from tests.test_resumo import FONTES, job

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SO_REMOTO = dict(CRITERIOS, exterior_so_remoto=True)


class TestAlcance(unittest.TestCase):
    def verificar(self, esperado, casos):
        for loc, mod, texto in casos:
            with self.subTest(local=loc, modalidade=mod, texto=texto):
                self.assertEqual(alcance(loc, mod, texto)[0], esperado, alcance(loc, mod, texto))

    def test_brasil_entra_em_qualquer_modalidade(self):
        self.verificar(ALCANCA, [
            ("São Paulo", "presencial", ""), ("Campinas, SP, Brasil", "híbrido", ""), ("Brasil", None, ""),
            ("Mexico City; São Paulo", "híbrido", ""),
            ("United Kingdom; Brazil; Ireland", "remoto", ""),
            ("Nova Lima", "presencial", ""),
            # O campo de local manda quando já tem o Brasil.
            ("São Paulo", "híbrido", "This role is remote based out of the United States."),
        ])

    def test_exterior_presencial_hibrido_ou_sem_modalidade_sai(self):
        self.verificar(NAO_ALCANCA, [
            ("US - San Francisco", "híbrido", ""), ("SG - Singapore", "presencial", ""),
            ("Buenos Aires", "híbrido", "Trabajamos con equipos de Brasil."),
            ("London UK", None, "Europe is one of our corridors."),
            ("San Francisco, CA", None, ""), ("Mexico City / CMX / Mexico", None, ""),
            ("Singapore | Hybrid", None, ""), ("New York, NY; Pittsburgh, PA", None, ""),
            ("Hybrid; In-Office", None, "Available Locations: Austin, TX"),
        ])

    def test_remota_que_exige_morar_em_outro_pais_sai(self):
        self.verificar(NAO_ALCANCA, [
            ("Argentina", "remoto", "This role is remote based out of Argentina."),
            ("United States", "remoto", ""), ("Remote - US", None, ""), ("Remote, Canada", None, ""),
            ("Buenos Aires | Remote", None, "Deep knowledge of payments in LATAM."),
            ("Europe", "remoto", "You can work from anywhere within those regions."),
            ("India", "remoto", "Perks: work from anywhere"),            # slogan não vence o local
            ("Remote - California; Remote - New York", None, ""),
            ("Remote", None, "However, candidates must be located in the United States."),
            ("Remote", None, "You must be authorized to work in the US."),
            ("Remote", "remoto", "This position is US-based candidates only."),
            ("Remote", None, "Work from anywhere in the United States."),
            ("Remote - Americas", None, "Applicants must reside in Canada."),
            ("LATAM (excluding Brazil)", "remoto", ""),
        ])

    def test_remota_que_aceita_o_brasil_entra(self):
        self.verificar(ALCANCA, [
            ("Remote - Americas", None, ""), ("LATAM", None, ""), ("Latin America", None, ""),
            ("Remote, Global", "remoto", ""), ("Remote - Global Anywhere", None, ""),
            ("Remote", "remoto", "Remote-first culture — work from anywhere"),
            ("Remote", None, "Countries: Argentina, Brazil, Canada, Colombia"),
            ("Remoto", None, "Você vai cuidar da nossa plataforma. Não exigimos experiência no setor. "
                             "Nosso time está em todo o país."),
            ("Remote - Americas", None, "You must be located in US time zones."),  # fuso não é endereço
        ])

    def test_texto_corrige_o_local_errado(self):
        r, motivo = alcance("UK - London", None,
                            "This role is based in Sao Paolo, and you'll work from the office three days a week.")
        self.assertEqual(r, ALCANCA)
        self.assertIn("Sao Paolo", motivo)

    def test_citar_o_brasil_nao_poe_a_vaga_no_brasil(self):
        self.verificar(NAO_ALCANCA, [
            ("Singapore", "presencial", "You will be based in Singapore and work with our team in Brazil."),
            ("United States", "remoto", "We serve merchants in Brazil and Latin America."),
        ])

    def test_o_que_o_anuncio_nao_diz_fica_a_confirmar_com_motivo(self):
        for loc, mod, texto in [("Remote", "remoto", ""), ("London; Remote", None, ""),
                                ("Argentina", "remoto", "Location: Remote, Latin America"),
                                ("Remote - Americas", None, "You must be authorized to work in the US.")]:
            with self.subTest(local=loc, texto=texto):
                r, motivo = alcance(loc, mod, texto)
                self.assertEqual(r, CONFIRMAR)
                self.assertIn("confirmar se aceita quem mora no Brasil", motivo)
        # Cidade desconhecida ou local vazio nunca tira a vaga da fila.
        self.verificar(CONFIRMAR, [("Itajubá", "presencial", ""), ("", None, ""), (None, None, None),
                                   ("Cidade Inventada", "híbrido", "")])

    def test_beneficio_de_algumas_semanas_nao_e_trabalho_de_qualquer_lugar(self):
        self.verificar(CONFIRMAR, [("Remote", None, "Work from anywhere for up to 4 weeks a year.")])

    def test_grupo_da_tela_el_salvador_e_nova_lima(self):
        self.assertNotEqual(grupo("El Salvador", "presencial"), LOCAL_BRASIL)
        self.assertEqual(grupo("Salvador", "presencial"), LOCAL_BRASIL)
        self.assertEqual(grupo("Nova Lima", "presencial"), LOCAL_BRASIL)
        self.assertEqual(grupo("Lima", "presencial"), FORA)


class TestCriterio(unittest.TestCase):
    FORA = vaga("Evoluir o marketplace.", localidade="Buenos Aires", modalidade="híbrido")

    def test_so_vale_quando_a_pessoa_liga(self):
        self.assertEqual(aderencia.avaliar(self.FORA, "não", CRITERIOS)["vale"], "sim")
        a = aderencia.avaliar(self.FORA, "não", SO_REMOTO)
        self.assertEqual((a["vale"], a["fora_do_alcance"]), ("não", True))
        self.assertEqual(a["motivo_nao"], "fora do Brasil: híbrido em Buenos Aires")

    def test_a_confirmar_nao_impede_e_vira_pendencia(self):
        a = aderencia.avaliar(vaga("x", localidade="Remote"), "sim", SO_REMOTO)
        self.assertEqual(a["vale"], "sim")
        self.assertIn("confirmar se aceita quem mora no Brasil (remota sem dizer o país)", a["pendencias"])

    def test_hibrida_com_sao_paulo_na_lista_nao_avisa_que_pode_ser_fora(self):
        a = aderencia.avaliar(vaga("x", localidade="New York; São Paulo", modalidade="híbrido"), "não", SO_REMOTO)
        self.assertEqual(a["vale"], "sim")
        self.assertFalse(any("local" in p for p in a["pendencias"]), a["pendencias"])

    def test_empresa_bloqueada_vem_antes(self):
        v = dict(self.FORA, empresa="Empresa Bloqueada")
        a = aderencia.avaliar(v, "não", SO_REMOTO)
        self.assertIn("bloqueada", a["motivo_nao"])
        self.assertFalse(a["fora_do_alcance"])

    def test_valor_invalido_e_exemplo_publico(self):
        with self.assertRaises(aderencia.CriteriosInvalidos):
            aderencia.validar_criterios({"exterior_so_remoto": "sim"})
        with open(os.path.join(RAIZ, "criterios.exemplo.json"), encoding="utf-8") as f:
            self.assertIs(aderencia.validar_criterios(json.load(f))["exterior_so_remoto"], True)

    def test_intermediaria_que_esconde_a_contratante_avisa(self):
        a = aderencia.avaliar(vaga("This position is listed on behalf of a partner company."), "sim", SO_REMOTO)
        self.assertTrue(any("contratante" in p for p in a["pendencias"]), a["pendencias"])


class TestFila(BaseFila):
    QUADRO = {"jobs": [job(i, FORTE) for i in range(1, 5)]}  # a 1 fica no Brasil

    def quadro(self, local):
        dados = json.loads(json.dumps(self.QUADRO))
        for j in dados["jobs"][1:]:
            j["location"] = {"name": local}
        return dados

    def buscar_com(self, criterios, respostas, agora):
        r = agente_vagas.executar(self.estado, self.csv, criterios, buscar_falso(respostas),
                                  FONTES[:1], agora)
        self.fila = fila.juntar(self.fila, r["finais"], r["avaliacoes"], r["chaves_novas"],
                                r["relatorio"], r["situacao"], r["agora"])
        return self.fila

    def test_do_exterior_nao_entra_e_a_contagem_aparece(self):
        f = self.buscar_com(SO_REMOTO, {"um": self.quadro("Singapore")}, T1)
        self.assertEqual(sorted(f["vagas"]), ["um:1"])
        b = f["ultima_busca"]
        self.assertEqual((b["fora_do_brasil"], b["vetadas"], b["sairam_da_fila"]), (3, 0, 0))

    def test_ja_na_fila_sai_se_nao_tem_marcacao_e_fica_se_tem(self):
        self.buscar_com(CRITERIOS, {"um": self.quadro("Singapore")}, T1)
        self.assertEqual(len(self.fila["vagas"]), 4)
        self.fila = fila.marcar(self.fila, "um:2", fila.APLICADO, "", T1)
        self.fila = fila.marcar(self.fila, "um:3", fila.A_REVISAR, "falar com a recrutadora", T1)
        f = self.buscar_com(SO_REMOTO, {"um": self.quadro("Singapore")}, T2)
        self.assertEqual(sorted(f["vagas"]), ["um:1", "um:2", "um:3"])
        self.assertEqual(f["ultima_busca"]["sairam_da_fila"], 1)
        # A candidatura continua visível, com a situação em dia.
        self.assertIn("um:2", [v["chave"] for v in fila.listar(f)])
        self.assertEqual((f["vagas"]["um:2"]["situacao_busca"], f["vagas"]["um:2"]["ultima_vez"]), (fila.PRESENTE, T2))
        # Outra busca não traz de volta a que saiu.
        self.assertNotIn("um:4", self.buscar_com(SO_REMOTO, {"um": self.quadro("Singapore")}, T2)["vagas"])

    def test_vaga_aguardada_por_outra_nao_sai(self):
        self.buscar_com(CRITERIOS, {"um": self.quadro("Singapore")}, T1)
        self.fila = fila.marcar(self.fila, "um:1", fila.EM_ESPERA, "", T1, aguardando={"vaga": "um:4"})
        self.assertIn("um:4", self.buscar_com(SO_REMOTO, {"um": self.quadro("Singapore")}, T2)["vagas"])


if __name__ == "__main__":
    unittest.main()
