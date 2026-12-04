"""Etapa 5: regra de aderência v2 (aderencia.py).

Todos os dados aqui são FICTÍCIOS (empresas, vagas e critérios inventados).
Os critérios pessoais reais ficam em perfil/, fora do Git; só o teste de calibração
(no fim) os usa, e ele é pulado quando perfil/ não existe.
"""

import csv
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import aderencia
import agente_vagas
import conectores
from tests.test_agente import buscar_falso

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CRITERIOS = aderencia.validar_criterios({
    "remuneracao": {
        "minimos": [{"regime": "CLT", "moeda": "BRL", "periodo": "mes", "valor": 8000},
                    {"regime": "PJ", "moeda": "BRL", "periodo": "mes", "valor": 11000}],
        "referencias": [{"regime": "CLT", "moeda": "BRL", "periodo": "mes", "valor": 12000,
                         "niveis": ["group product manager"]}],
    },
    "dominios": [
        {"nome": "assinaturas", "evidencia": "Cuidou de cobrança recorrente",
         "termos": ["assinatura*", "subscription*", "cobranca recorrente"]},
        {"nome": "marketplace", "evidencia": "Trabalhou com vendedores parceiros",
         "termos": ["marketplace", "sellers"]},
    ],
    "bonus": [{"nome": "IA", "termos": ["llm", "machine learning"]}],
    "empresas_favoritas": ["Empresa Exemplo"],
    "empresas_bloqueadas": ["Empresa Bloqueada"],
    "preferencia_empresas": ["Empresa Preferida", "Empresa Segunda"],
    "tetos_de_forca": [{"nome": "foco em hardware", "maximo": "média",
                        "termos_titulo": ["hardware"],
                        "termos_descricao": ["firmware", "eletronica embarcada", "placas"],
                        "minimo_descricao": 2}],
    "bonus_remoto": True,
})


def vaga(descricao="", cargo="Senior Product Manager", empresa="Outra Empresa",
         localidade="Brasil", modalidade=None):
    return {"empresa": empresa, "id": "1", "cargo": cargo, "localidade": localidade,
            "link": "https://exemplo.invalid/vaga/1", "modalidade": modalidade, "descricao": descricao}


def avaliar(v, remoto="não declarado"):
    return aderencia.avaliar(v, remoto, CRITERIOS)


# =============================================================================
# 1) "Vale candidatar?" e pendências são coisas diferentes
# =============================================================================
class TestValeCandidatarRemuneracao(unittest.TestCase):
    def test_salario_ausente_e_sim_com_pendencia(self):
        a = avaliar(vaga("Cuidar das assinaturas do app."))
        self.assertEqual(a["vale"], "sim")
        self.assertIn("salário a confirmar (anúncio não informa)", a["pendencias"])

    def test_salario_comparavel_abaixo_do_minimo_e_nao(self):
        a = avaliar(vaga("Salário: R$ 7.000 por mês, regime CLT."))
        self.assertEqual(a["vale"], "não")
        self.assertIn("R$ 7.000/mês CLT", a["motivo_nao"])
        self.assertIn("mínimo CLT (R$ 8.000)", a["motivo_nao"])

    def test_rs_solto_nao_basta_para_descartar(self):
        for texto in ["Faixa: R$ 7.000.",                       # sem período nem regime
                      "R$ 7.000 por mês.",                       # sem regime
                      "R$ 7.000 CLT.",                           # sem período
                      "R$ 7.000 por mês, CLT ou PJ.",            # regime ambíguo
                      "R$ 84.000 por ano, CLT.",                 # outro período
                      "US$ 5,000 per month, contractor."]:       # outra moeda
            with self.subTest(texto=texto):
                a = avaliar(vaga(texto))
                self.assertEqual(a["vale"], "sim")
                self.assertTrue(any(p.startswith("salário a confirmar (valor não comparável")
                                    for p in a["pendencias"]), a["pendencias"])

    def test_faixa_usa_o_teto(self):
        a = avaliar(vaga("Remuneração de R$ 7.000 a R$ 9.000 por mês (CLT)."))
        self.assertEqual(a["vale"], "sim")
        self.assertFalse(any("salário" in p for p in a["pendencias"]))

    def test_pj_comparado_com_minimo_pj(self):
        self.assertEqual(avaliar(vaga("Contrato PJ, R$ 12 mil/mês."))["vale"], "sim")
        self.assertEqual(avaliar(vaga("Contrato PJ, R$ 10 mil/mês."))["vale"], "não")

    def test_abaixo_da_referencia_do_nivel_so_avisa(self):
        a = avaliar(vaga("Salário R$ 9.500 mensais, CLT.", cargo="Group Product Manager"))
        self.assertEqual(a["vale"], "sim")
        self.assertTrue(any("abaixo da sua referência" in p for p in a["pendencias"]))
        # O mesmo valor num cargo que não é de gestão não gera o aviso.
        b = avaliar(vaga("Salário R$ 9.500 mensais, CLT."))
        self.assertFalse(any("referência" in p for p in b["pendencias"]))

    def test_valor_abaixo_mas_com_outro_ambiguo_nao_descarta(self):
        a = avaliar(vaga("R$ 7.000 por mês CLT.\nBônus de até R$ 20.000."))
        self.assertEqual(a["vale"], "sim")
        self.assertTrue(any("ambíguo" in p for p in a["pendencias"]))

    def test_numeros(self):
        casos = {("12.000", None): 12000, ("12.000,00", None): 12000, ("12,000.00", None): 12000,
                 ("12", "mil"): 12000, ("12,5", "k"): 12500, ("9500", None): 9500}
        for (num, mult), esperado in casos.items():
            with self.subTest(num=num, mult=mult):
                self.assertEqual(aderencia._numero(num, mult), esperado)


class TestLocalModalidade(unittest.TestCase):
    def test_modalidade_nao_declarada_vira_pendencia_sem_descartar(self):
        a = avaliar(vaga("x"))
        self.assertEqual(a["vale"], "sim")
        self.assertIn("modalidade a confirmar (não declarada)", a["pendencias"])

    def test_remoto_nao_tem_pendencia_de_local(self):
        a = avaliar(vaga("x", localidade="Brazil (Remote)"), remoto="sim")
        self.assertFalse(any("modalidade" in p or "local" in p for p in a["pendencias"]))

    def test_presencial_no_brasil_e_ok_e_fora_fica_a_confirmar(self):
        no_br = avaliar(vaga("x", localidade="Campinas, SP", modalidade="presencial"), remoto="não")
        self.assertFalse(any("local" in p for p in no_br["pendencias"]))
        fora = avaliar(vaga("x", localidade="London, UK", modalidade="presencial"), remoto="não")
        self.assertEqual(fora["vale"], "sim")
        self.assertIn("presencial: local a confirmar (pode ser fora do Brasil)", fora["pendencias"])


# =============================================================================
# 2) Força: um sinal por domínio, descrição ausente != baixa
# =============================================================================
class TestForca(unittest.TestCase):
    def test_tres_variacoes_do_mesmo_dominio_contam_um_sinal(self):
        a = avaliar(vaga("Assinaturas. Subscription billing. Cobrança recorrente de assinantes."))
        self.assertEqual([s["dominio"] for s in a["sinais"]], ["assinaturas"])
        self.assertEqual(a["forca"], "média")

    def test_dois_dominios_e_alta_e_mostra_o_trecho(self):
        a = avaliar(vaga("Você vai evoluir o marketplace. Também cuidará das assinaturas."))
        self.assertEqual(a["forca"], "alta")
        self.assertEqual(a["sinais"][0]["trecho"], "Também cuidará das assinaturas.")
        self.assertEqual(a["sinais"][1]["trecho"], "Você vai evoluir o marketplace.")

    def test_titulo_tambem_conta(self):
        a = avaliar(vaga("Texto sem termos.", cargo="Product Manager, Marketplace"))
        self.assertEqual([s["dominio"] for s in a["sinais"]], ["marketplace"])

    def test_palavra_inteira_nao_casa_pedaco(self):
        a = avaliar(vaga("Experiência com marketplaces globais."))  # termo sem '*'
        self.assertEqual(a["sinais"], [])

    def test_descricao_ausente_fica_a_confirmar_e_nao_baixa(self):
        a = avaliar(vaga(""))
        self.assertEqual(a["forca"], "a confirmar")
        self.assertEqual(a["vale"], "sim")
        self.assertIn("descrição não veio: força a confirmar", a["pendencias"])

    def test_sem_evidencia_e_baixa_com_revisao_e_sem_descarte(self):
        a = avaliar(vaga("Cuidar de identidade e login."))
        self.assertEqual((a["forca"], a["vale"]), ("baixa", "sim"))
        self.assertTrue(any(p.startswith("núcleo: revisar") for p in a["pendencias"]))


# =============================================================================
# 3) Bônus só desempatam; ordem de preparo
# =============================================================================
class TestBonusEOrdem(unittest.TestCase):
    def test_bonus(self):
        a = avaliar(vaga("Produto com LLM.", empresa="Empresa Exemplo"), remoto="sim")
        self.assertEqual(a["bonus"], ["IA", "empresa favorita", "remoto"])

    def test_bonus_nao_vencem_forca_e_desempatam_dentro_dela(self):
        alta_sem_bonus = vaga("Marketplace e assinaturas.")
        media_com_bonus = vaga("Assinaturas com LLM.", empresa="Empresa Exemplo")
        media_sem_bonus = vaga("Assinaturas.")
        baixa = vaga("Login e identidade.")
        nao = vaga("Assinaturas. R$ 5.000 por mês CLT.")
        pares = [(v, avaliar(v)) for v in (baixa, media_sem_bonus, nao, media_com_bonus, alta_sem_bonus)]
        ordem = aderencia.ordenar(pares)
        self.assertEqual([v for v, _ in ordem], [alta_sem_bonus, media_com_bonus, media_sem_bonus, baixa])
        self.assertEqual([a["ordem"] for _, a in ordem], [1, 2, 3, 4])
        self.assertIsNone(dict((id(v), a) for v, a in pares)[id(nao)]["ordem"])

    def test_preferencia_de_empresa_so_decide_empate_total(self):
        fora = vaga("Assinaturas.", empresa="Fora da Lista")
        segunda = vaga("Assinaturas.", empresa="Empresa Segunda")
        preferida = vaga("Assinaturas.", empresa="Empresa Preferida")
        ordem = aderencia.ordenar([(v, avaliar(v)) for v in (fora, segunda, preferida)])
        self.assertEqual([v for v, _ in ordem], [preferida, segunda, fora])
        # Mas não vence força: a preferida com força média perde para uma alta fora da lista.
        alta = vaga("Assinaturas e marketplace.", empresa="Fora da Lista")
        ordem = aderencia.ordenar([(v, avaliar(v)) for v in (preferida, alta)])
        self.assertEqual([v for v, _ in ordem], [alta, preferida])

    def test_a_confirmar_fica_entre_media_e_baixa(self):
        media, sem_desc, baixa = vaga("Assinaturas."), vaga(""), vaga("Login.")
        ordem = aderencia.ordenar([(v, avaliar(v)) for v in (baixa, sem_desc, media)])
        self.assertEqual([v for v, _ in ordem], [media, sem_desc, baixa])


class TestEmpresaBloqueada(unittest.TestCase):
    def test_empresa_bloqueada_e_nao_mesmo_com_forca_alta(self):
        a = avaliar(vaga("Marketplace e assinaturas.", empresa="Empresa  BLOQUEADA"))
        self.assertEqual((a["vale"], a["motivo_nao"]), ("não", "empresa bloqueada por você"))
        self.assertEqual(aderencia.ordenar([(vaga(), a)]), [])  # fora da ordem de preparo
        self.assertIsNone(a["ordem"])

    def test_bloqueio_vence_o_motivo_de_salario(self):
        a = avaliar(vaga("R$ 5.000 por mês CLT.", empresa="Empresa Bloqueada"))
        self.assertEqual(a["motivo_nao"], "empresa bloqueada por você")

    def test_outra_empresa_nao_e_afetada(self):
        self.assertEqual(avaliar(vaga("Marketplace."))["vale"], "sim")

    def test_nome_da_bloqueada_dentro_da_razao_social_bloqueia(self):
        a = avaliar(vaga("Marketplace.", empresa="Empresa Bloqueada S.A."))
        self.assertEqual(a["vale"], "não")

    def test_bloqueada_como_cliente_de_outra_contratante_nao_bloqueia(self):
        a = avaliar(vaga("Projeto para o cliente Empresa Bloqueada, parceira do nosso marketplace.",
                         empresa="Consultoria Ficticia"))
        self.assertEqual(a["vale"], "sim")
        self.assertFalse(any("contratante" in p for p in a["pendencias"]))

    def test_contratante_incerta_vira_pendencia_sem_excluir(self):
        casos = [("Recrutadora Ficticia", "Estamos contratando para nosso cliente Empresa Bloqueada."),
                 ("Confidencial", "Marketplace."),
                 ("", "Marketplace."),
                 ("Recrutadora Ficticia", "Hiring for our client, a marketplace.")]
        for empresa, desc in casos:
            with self.subTest(empresa=empresa, desc=desc):
                a = avaliar(vaga(desc, empresa=empresa))
                self.assertEqual(a["vale"], "sim")
                self.assertTrue(a["pendencias"][0].startswith("contratante a confirmar"))
        a = avaliar(vaga("Estamos contratando para nosso cliente Empresa Bloqueada.", empresa="Recrutadora"))
        self.assertIn("cita empresa bloqueada: Empresa Bloqueada", a["pendencias"][0])


class TestTetoDeForca(unittest.TestCase):
    def test_titulo_e_descricao_confirmam_limita_alta_a_media(self):
        a = avaliar(vaga("Marketplace e assinaturas. Cuidar do firmware.", cargo="Hardware Product Manager"))
        self.assertEqual(a["forca"], "média")
        self.assertEqual(len(a["sinais"]), 2)  # os sinais continuam visíveis
        self.assertTrue(any(p.startswith("foco em hardware: força limitada a média") for p in a["pendencias"]))

    def test_descricao_sozinha_com_dois_termos_limita(self):
        a = avaliar(vaga("Marketplace e assinaturas. Firmware de placas."))
        self.assertEqual(a["forca"], "média")

    def test_um_termo_na_descricao_sem_titulo_nao_limita(self):
        a = avaliar(vaga("Marketplace e assinaturas. Integração com firmware."))
        self.assertEqual(a["forca"], "alta")
        self.assertFalse(any("hardware" in p for p in a["pendencias"]))

    def test_so_o_titulo_nao_basta_vira_pendencia(self):
        a = avaliar(vaga("Marketplace e assinaturas.", cargo="Hardware Product Manager"))
        self.assertEqual(a["forca"], "alta")
        self.assertIn("possível foco em hardware pelo título, sem confirmação na descrição: conferir",
                      a["pendencias"])

    def test_teto_nunca_sobe_nem_descarta(self):
        a = avaliar(vaga("Login. Firmware de placas."))
        self.assertEqual((a["forca"], a["vale"]), ("baixa", "sim"))

    def test_teto_invalido(self):
        with self.assertRaises(aderencia.CriteriosInvalidos):
            aderencia.validar_criterios({"tetos_de_forca": [{"nome": "x", "maximo": "alta",
                                                             "termos_titulo": ["x"]}]})


class TestSecoes(unittest.TestCase):
    DESC = ("Sobre nós:\nSomos uma empresa de marketplace e assinaturas.\n"
            "Seu dia a dia:\n- Evoluir o produto.\n"
            "REQUISITOS\n- Excel avançado.\n- Experiência com firmware.\n"
            "Nice to have:\n- Marketplace.\n"
            "WHAT WE OFFER\nPlano de saúde. Bônus anual. Salário R$ 9.000 por mês, CLT.\n"
            "Diversity at Exemplo\nTexto de diversidade.")

    def test_tipos(self):
        tipos = dict(aderencia.secoes(self.DESC))
        self.assertEqual(tipos["Somos uma empresa de marketplace e assinaturas."], "ignorada")
        self.assertEqual(tipos["- Evoluir o produto."], "outra")
        self.assertEqual(tipos["- Excel avançado."], "requisito")
        self.assertEqual(tipos["- Marketplace."], "diferencial")
        self.assertEqual(tipos["Plano de saúde."], "ignorada")
        self.assertEqual(tipos["Texto de diversidade."], "ignorada")

    def test_frase_com_diferencial_vira_diferencial(self):
        tipos = dict(aderencia.secoes("Requisitos:\n- SQL.\n- Será um diferencial ter Excel."))
        self.assertEqual(tipos["- SQL."], "requisito")
        self.assertEqual(tipos["- Será um diferencial ter Excel."], "diferencial")

    def test_titulo_generico_encerra_secao_ignorada(self):
        tipos = dict(aderencia.secoes("ABOUT US\nInstitucional.\nTHE ROLE\nCuidar do marketplace."))
        self.assertEqual(tipos["Institucional."], "ignorada")
        self.assertEqual(tipos["Cuidar do marketplace."], "outra")

    def test_secao_ignorada_nao_gera_sinal_mas_salario_e_lido(self):
        a = avaliar(vaga(self.DESC))
        self.assertEqual([s["dominio"] for s in a["sinais"]], ["marketplace"])  # só o "Nice to have"
        self.assertFalse(any(p.startswith("salário a confirmar (anúncio") for p in a["pendencias"]))


HABILIDADES = [
    {"id": "H1", "nome": "Excel avançado", "nota": 1, "termos": ["excel"]},
    {"id": "H2", "nome": "Experimentos", "nota": 5, "termos": ["experimentos"]},
    {"id": "H3", "nome": "Stakeholders", "nota": 5, "termos": ["stakeholders"], "generica": True},
    {"id": "H4", "nome": "Marketplace", "nota": 5, "termos": ["marketplace"], "mesmo_que": "marketplace"},
    {"id": "H5", "nome": "SQL", "nota": 3, "termos": ["sql"]},
]
CRIT_HAB = dict(CRITERIOS, habilidades=HABILIDADES)


def avaliar_hab(descricao, **kw):
    return aderencia.avaliar(vaga(descricao, **kw), "não declarado", CRIT_HAB)


class TestMatrizHabilidades(unittest.TestCase):
    def test_forte_exigida_soma_sinal(self):
        a = avaliar_hab("Requisitos:\n- Assinaturas.\n- Experimentos.")
        self.assertEqual([s["origem"] for s in a["sinais"]], ["cv", "habilidade"])
        self.assertEqual(a["forca"], "alta")

    def test_forte_fora_dos_requisitos_nao_soma(self):
        a = avaliar_hab("Seu dia a dia:\n- Assinaturas.\n- Rodar experimentos.")
        self.assertEqual(len(a["sinais"]), 1)

    def test_generica_e_mesmo_que_nao_somam(self):
        a = avaliar_hab("Requisitos:\n- Marketplace.\n- Stakeholders.")
        self.assertEqual([s["dominio"] for s in a["sinais"]], ["marketplace"])  # H4 não duplica, H3 genérica

    def test_nota_intermediaria_nao_soma_nem_limita(self):
        a = avaliar_hab("Requisitos:\n- Assinaturas e marketplace.\n- SQL.")
        self.assertEqual((a["forca"], len(a["sinais"])), ("alta", 2))
        self.assertFalse(any("H5" in p for p in a["pendencias"]))

    def test_lacuna_exigida_limita_a_media_sem_descartar(self):
        a = avaliar_hab("Requisitos:\n- Assinaturas e marketplace.\n- Excel avançado.")
        self.assertEqual((a["forca"], a["vale"]), ("média", "sim"))
        self.assertTrue(any(p.startswith("lacuna exigida: H1 Excel avançado (nota 1)") for p in a["pendencias"]))

    def test_lacuna_nao_exigida_so_vira_pendencia(self):
        a = avaliar_hab("Requisitos:\n- Assinaturas e marketplace.\nDiferenciais:\n- Excel.")
        self.assertEqual(a["forca"], "alta")
        self.assertTrue(any(p.startswith("lacuna possível (não exigida): H1") for p in a["pendencias"]))

    def test_lacuna_nao_sobe_baixa(self):
        a = avaliar_hab("Requisitos:\n- Excel.")
        self.assertEqual(a["forca"], "baixa")

    def test_sinal_do_cv_pesa_antes_de_habilidade_na_ordem(self):
        cv = vaga("Requisitos:\n- Assinaturas e marketplace.")                 # 2 do CV
        hab = vaga("Requisitos:\n- Assinaturas.\n- Experimentos.", empresa="Empresa Preferida")  # 1 CV + 1 hab
        ordem = aderencia.ordenar([(v, aderencia.avaliar(v, "não declarado", CRIT_HAB)) for v in (hab, cv)])
        self.assertEqual([v for v, _ in ordem], [cv, hab])

    def test_nota_invalida(self):
        with self.assertRaises(aderencia.CriteriosInvalidos):
            aderencia.validar_criterios({"habilidades": [{"id": "H", "nome": "x", "nota": 6, "termos": ["x"]}]})


class TestCriterios(unittest.TestCase):
    def test_exemplo_do_repositorio_e_valido(self):
        c = aderencia.carregar_criterios(os.path.join(RAIZ, "criterios.exemplo.json"))
        self.assertTrue(c["dominios"])

    def test_invalidos(self):
        with self.assertRaises(aderencia.CriteriosInvalidos):
            aderencia.validar_criterios({"dominios": [{"nome": "x"}]})
        with self.assertRaises(aderencia.CriteriosInvalidos):
            aderencia.validar_criterios({"remuneracao": {"minimos": [{"regime": "CLT", "valor": 1}]}})
        with self.assertRaises(aderencia.CriteriosInvalidos):
            aderencia.carregar_criterios(os.path.join(RAIZ, "nao_existe.json"))


# =============================================================================
# 4) Descrição vinda dos conectores (mesma consulta, sem chamadas extras)
# =============================================================================
class TestDescricaoConectores(unittest.TestCase):
    def test_greenhouse_pede_content_e_converte_html_escapado(self):
        gh = next(f for f in agente_vagas.FONTES if f.plataforma == "greenhouse")
        self.assertTrue(gh.url.endswith("/jobs?content=true"))
        dados = {"jobs": [{"id": 1, "title": "Product Manager", "location": {"name": "Brasil"},
                           "absolute_url": "https://exemplo.invalid/1",
                           "content": "&lt;p&gt;Cuidar do &lt;strong&gt;marketplace&lt;/strong&gt;.&lt;/p&gt;"
                                      "&lt;ul&gt;&lt;li&gt;Assinaturas&amp;nbsp;&lt;/li&gt;&lt;/ul&gt;"}]}
        v = conectores.ler_greenhouse(dados, "Empresa Exemplo")[0][0]
        self.assertEqual(v["descricao"], "Cuidar do marketplace.\n- Assinaturas")

    def test_greenhouse_sem_content_fica_vazia(self):
        dados = {"jobs": [{"id": 1, "title": "PM", "absolute_url": "https://exemplo.invalid/1"}]}
        self.assertEqual(conectores.ler_greenhouse(dados, "E")[0][0]["descricao"], "")

    def test_lever_junta_descricao_listas_e_adicional(self):
        p = {"id": "x", "text": "Product Manager", "hostedUrl": "https://exemplo.invalid/x",
             "descriptionPlain": "Sobre a vaga.",
             "lists": [{"text": "Requisitos", "content": "<li>Marketplace</li><li>Assinaturas</li>"}],
             "additionalPlain": "Benefícios."}
        v = conectores.ler_lever([p], "E")[0][0]
        self.assertEqual(v["descricao"], "Sobre a vaga.\nRequisitos\n- Marketplace\n- Assinaturas\nBenefícios.")


# =============================================================================
# 5) Fluxo completo: com e sem --criterios
# =============================================================================
class TestFluxoComCriterios(unittest.TestCase):
    RESPOSTA = {"jobs": [
        {"id": 1, "title": "Senior Product Manager", "location": {"name": "Remoto - Brasil"},
         "absolute_url": "https://exemplo.invalid/1",
         "content": "&lt;p&gt;Evoluir o marketplace e as assinaturas.&lt;/p&gt;"},
        {"id": 2, "title": "Product Manager", "location": {"name": "Brasil"},
         "absolute_url": "https://exemplo.invalid/2",
         "content": "&lt;p&gt;Salário R$ 5.000 por mês, CLT.&lt;/p&gt;"},
        {"id": 3, "title": "Product Owner", "location": {"name": "Brasil"},
         "absolute_url": "https://exemplo.invalid/3"},
    ]}
    FONTE = [conectores.Fonte("Empresa Exemplo", "greenhouse", "exemplo", chave="exemplo")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.crit = os.path.join(self.d, "criterios.json")
        with open(self.crit, "w", encoding="utf-8") as f:
            json.dump(CRITERIOS, f, ensure_ascii=False)

    def tearDown(self):
        self.tmp.cleanup()

    def rodar(self, *extra):
        csv_ = os.path.join(self.d, "v.csv")
        err, out = io.StringIO(), io.StringIO()
        with redirect_stderr(err), redirect_stdout(out):
            code = agente_vagas.main(["--saida", csv_, "--estado", os.path.join(self.d, "e.json"), *extra],
                                     buscar=buscar_falso({"exemplo": self.RESPOSTA}),
                                     agora="2026-12-04T10:00:00-03:00", fontes=self.FONTE)
        linhas = []
        if os.path.exists(csv_):
            with open(csv_, encoding="utf-8-sig", newline="") as f:
                linhas = list(csv.DictReader(f))
        return code, linhas, err.getvalue() + out.getvalue()

    def test_sem_criterios_csv_e_saida_iguais_a_antes(self):
        code, linhas, saida = self.rodar()
        self.assertEqual(code, 0)
        self.assertEqual(list(linhas[0].keys()), agente_vagas.COLUNAS)
        self.assertNotIn("Preparar primeiro", saida)

    def test_com_criterios_colunas_novas_no_fim(self):
        code, linhas, saida = self.rodar("--criterios", self.crit)
        self.assertEqual(code, 0)
        self.assertEqual(list(linhas[0].keys()), agente_vagas.COLUNAS + aderencia.COLUNAS_ADERENCIA)
        por_id = {l["id_vaga"]: l for l in linhas}
        self.assertEqual((por_id["1"]["vale_candidatar"], por_id["1"]["forca"], por_id["1"]["ordem_preparo"]),
                         ("sim", "alta", "1"))
        self.assertEqual(por_id["1"]["bonus"], "empresa favorita, remoto")
        self.assertTrue(por_id["2"]["vale_candidatar"].startswith("não: salário declarado"))
        self.assertEqual(por_id["2"]["ordem_preparo"], "")
        self.assertEqual(por_id["3"]["forca"], "a confirmar")
        self.assertIn("=== Preparar primeiro (2 de 3 valem candidatura; top 2) ===", saida)
        self.assertIn("1 vaga(s) com 'não'", saida)

    def test_criterios_invalidos_param_antes_de_tudo(self):
        ruim = os.path.join(self.d, "ruim.json")
        with open(ruim, "w", encoding="utf-8") as f:
            f.write("{ isto não é json")
        code, linhas, saida = self.rodar("--criterios", ruim)
        self.assertEqual(code, 4)
        self.assertIn("[ERRO] critérios inválidos", saida)
        self.assertEqual(linhas, [])
        self.assertFalse(os.path.exists(os.path.join(self.d, "e.json")))


# =============================================================================
# 6) Calibração com cópias fixas de A, B e C (dados pessoais: só existe em perfil/)
# =============================================================================
CRIT_REAL = os.path.join(RAIZ, "perfil", "criterios.json")
CALIB = os.path.join(RAIZ, "perfil", "calibracao", "vagas_abc.json")


@unittest.skipUnless(os.path.exists(CRIT_REAL) and os.path.exists(CALIB),
                     "calibração pessoal ausente (perfil/ fica fora do Git)")
class TestCalibracaoPessoal(unittest.TestCase):
    """Confere que o CÓDIGO reproduz a ordem de preparo B > A > C nas cópias fixas
    usadas para desenhar a regra. Não mede utilidade: isso se testa com vagas novas."""

    def test_ordem_teste_utilidade_2(self):
        caminho = os.path.join(RAIZ, "perfil", "calibracao", "vagas_xy.json")
        if not os.path.exists(caminho):
            self.skipTest("vagas_xy.json ausente")
        criterios = aderencia.carregar_criterios(CRIT_REAL)
        with open(caminho, encoding="utf-8") as f:
            calib = json.load(f)
        pares = [(v, aderencia.avaliar(v, agente_vagas.remoto_explicito(v), criterios)) for v in calib["vagas"]]
        ordem = aderencia.ordenar(pares)
        self.assertEqual([v["rotulo"] for v, _ in ordem], calib["ordem_esperada"])
        self.assertEqual({v["rotulo"]: a["forca"] for v, a in pares}, calib["forca_esperada"])
        chaves = [aderencia.chave_de_ordem(a) for _, a in ordem]
        self.assertEqual(len(set(chaves)), len(chaves), f"empate decidido pela entrada: {chaves}")

    def test_ordem_de_preparo_calibracao_abc(self):
        criterios = aderencia.carregar_criterios(CRIT_REAL)
        with open(CALIB, encoding="utf-8") as f:
            calib = json.load(f)
        pares = [(v, aderencia.avaliar(v, agente_vagas.remoto_explicito(v), criterios))
                 for v in calib["vagas"]]
        ordem = aderencia.ordenar(pares)
        self.assertEqual([v["rotulo"] for v, _ in ordem], calib["ordem_esperada"])
        # A ordem tem de vir da regra, não da ordem do arquivo: nada de empate.
        chaves = [aderencia.chave_de_ordem(a) for _, a in ordem]
        self.assertEqual(len(set(chaves)), len(chaves), f"empate decidido pela entrada: {chaves}")
        for v, a in pares:
            with self.subTest(vaga=v["rotulo"]):
                self.assertEqual(a["vale"], "sim")
                self.assertIn("salário a confirmar (anúncio não informa)", a["pendencias"])


CASOS_CONTRATANTE = os.path.join(RAIZ, "perfil", "calibracao", "casos_contratante.json")


@unittest.skipUnless(os.path.exists(CRIT_REAL) and os.path.exists(CASOS_CONTRATANTE),
                     "casos pessoais ausentes (perfil/ fica fora do Git)")
class TestContratantePessoal(unittest.TestCase):
    """Os nomes reais bloqueados ficam só em perfil/; aqui o teste é genérico."""

    def test_casos(self):
        criterios = aderencia.carregar_criterios(CRIT_REAL)
        with open(CASOS_CONTRATANTE, encoding="utf-8") as f:
            casos = json.load(f)["casos"]
        for c in casos:
            with self.subTest(caso=c["nome"]):
                a = aderencia.avaliar(vaga(c["descricao"], empresa=c["empresa"]), "não declarado", criterios)
                self.assertEqual(a["vale"], c["vale"])
                tem = any(p.startswith("contratante a confirmar") for p in a["pendencias"])
                self.assertEqual(tem, c["contratante_a_confirmar"])


if __name__ == "__main__":
    unittest.main()
