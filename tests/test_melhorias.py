"""Melhorias de 2026-12-11: requisitos eliminatórios, mesma vaga com outro ID, situação da vaga,
equipe que recusou, confirmações por e-mail, links fora do ar e entrada por portal oficial.

Dados e e-mails FICTÍCIOS (empresas inventadas, domínios .invalid), arquivos temporários.
Nenhum link é aberto de verdade: a função de abrir é sempre falsa.
"""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import entrada_portal
import equivalencia
import fila
import negativas
import portais
import requisitos
import servidor
import verificar_links
from tests.test_aderencia import CRITERIOS
from tests.test_negativas import email
from tests.test_vaga_por_link import AGORA, adicionar

DEPOIS = "2026-12-11T12:00:00-03:00"

DESC_A = "\n".join([
    "Sobre a vaga:",
    "Você vai liderar a experiência de pós-venda dos clientes no Brasil inteiro.",
    "Vai definir a estratégia de autoatendimento junto com operações e tecnologia.",
    "Vai priorizar o roadmap de contatos evitáveis com base em dados de atendimento.",
    "Vai acompanhar indicadores de satisfação e tempo de resolução toda semana.",
    "Vai trabalhar com times de engenharia distribuídos em três países diferentes.",
])
DESC_B = "\n".join([
    "Sobre a vaga:",
    "Você vai cuidar da plataforma de pagamentos recorrentes para empresas parceiras.",
    "Vai desenhar a conciliação financeira com o time de tesouraria da companhia.",
    "Vai reduzir a inadimplência com régua de cobrança e meios de pagamento novos.",
    "Vai negociar integrações com adquirentes e bancos parceiros no país inteiro.",
    "Vai escrever os requisitos de antifraude para cada novo produto lançado.",
])


def item(chave, empresa, cargo, status="A revisar", descricao="", **extra):
    """Item como fila.listar devolve (só os campos usados por equivalencia.anotar)."""
    return dict({"chave": chave, "empresa": empresa, "cargo": cargo, "status": status, "id": chave,
                 "assinatura": equivalencia.assinatura(descricao), "nova": False,
                 "primeira_vez": "2026-12-01", "ultima_vez": "2026-12-10"}, **extra)


class FakeAbrir:
    """Respostas por URL: {url: (status, texto)}; registra o que foi pedido."""

    def __init__(self, respostas=None, padrao=(200, "<html></html>")):
        self.respostas, self.padrao, self.pedidos = respostas or {}, padrao, []

    def __call__(self, url, cabecalhos=None):
        self.pedidos.append((url, cabecalhos))
        return self.respostas.get(url, self.padrao)


# --- Requisitos eliminatórios -----------------------------------------------------------------
class TestRequisitos(unittest.TestCase):
    def tipos(self, cargo, desc):
        return [a["tipo"] for a in requisitos.eliminatorios(cargo, desc)]

    def test_cada_categoria_com_trecho(self):
        desc = ("Minimum qualifications:\n"
                "8+ years of experience in product management.\n"
                "2+ years of experience in integrity, trust & safety or content moderation.\n"
                "Fluency in English is required.\n"
                "Willingness to travel up to 25% to clients.\n"
                "Bachelor's degree in Computer Science or equivalent.\n")
        achados = requisitos.eliminatorios("Product Manager, Mensagens", desc)
        self.assertEqual([a["tipo"] for a in achados], ["experiencia", "idioma", "viagem", "formacao"])
        self.assertEqual({a["nivel"] for a in achados}, {"obrigatorio"})
        self.assertIn("trust & safety", achados[0]["texto"])  # mostra o trecho do anúncio
        self.assertNotIn("product management", " ".join(a["texto"] for a in achados))

    def test_pcd_pelo_titulo_e_pela_descricao(self):
        self.assertEqual(self.tipos("Especialista de Produto - PcD", ""), ["afirmativa"])
        self.assertEqual(self.tipos("Product Manager", "Esta vaga é exclusiva para pessoas com "
                                                        "deficiência."), ["afirmativa"])

    def test_aviso_generico_de_diversidade_nao_e_exclusiva(self):
        self.assertEqual(self.tipos("Product Manager", "Todas as vagas também são para PcD.\n"
                                                        "Valorizamos a diversidade."), [])
        self.assertEqual(self.tipos("Product Manager", "Diversidade\nTemos vaga afirmativa para "
                                                        "mulheres em outras áreas."), [])  # seção ignorada

    def test_diferencial_e_desejavel_e_obrigatorio_vem_antes(self):
        desc = ("Diferenciais:\nEspanhol fluente.\nMestrado em economia.\n5 anos em meios de pagamento.\n"
                "Requisitos:\nInglês avançado.\n"
                "MBA is preferred.\n")
        achados = requisitos.eliminatorios("Product Manager", desc)
        self.assertEqual([(a["tipo"], a["nivel"]) for a in achados],
                         [("idioma", "obrigatorio"), ("idioma", "desejavel"), ("formacao", "desejavel"),
                          ("experiencia", "desejavel")])
        self.assertEqual(achados[0]["texto"], "Idioma: «Inglês avançado.»")

    def test_a_strong_plus_e_desejavel(self):
        for frase in ("Fluency in Mandarin is a strong plus.", "MBA is a big plus.", "Fluent Spanish is an added plus."):
            with self.subTest(frase=frase):
                achados = requisitos.eliminatorios("PM", "Requirements\n" + frase)
                self.assertEqual([a["nivel"] for a in achados], ["desejavel"])

    def test_palavra_de_preferencia_na_frase_e_desejavel(self):
        achados = requisitos.eliminatorios("PM", "Requisitos:\nMBA is preferred.\nBachelor's degree required.")
        self.assertEqual([(a["nivel"], a["texto"]) for a in achados],
                         [("obrigatorio", "Formação: «Bachelor's degree required.»"),
                          ("desejavel", "Formação: «MBA is preferred.»")])
        # "diferenciado" não é "diferencial"
        self.assertEqual(requisitos.eliminatorios("PM", "Requisitos:\nInglês fluente para um produto diferenciado.")[0]["nivel"],
                         "obrigatorio")

    def test_secao_preferred_sozinha_na_linha_e_desejavel(self):
        # Formato visto em anúncio real: "Essentials" e "Preferred" como títulos soltos, sem
        # dois-pontos; o que vem depois de "Preferred" é desejável, mesmo dentro de
        # "What we're looking for".
        desc = ("WHAT WE'RE LOOKING FOR\nEssentials\n - Fluency in English and Portuguese\n"
                "Preferred\n - 2–3 years of direct experience in a dedicated product management role in a fintech company\n"
                " - A bachelor's degree in Computer Science\n")
        self.assertEqual([(a["tipo"], a["nivel"]) for a in requisitos.eliminatorios("Senior PM", desc)],
                         [("idioma", "obrigatorio"), ("experiencia", "desejavel"), ("formacao", "desejavel")])

    def test_titulos_de_diferencial_reconhecidos(self):
        for titulo in ["Preferred Experience", "Requisitos desejáveis:", "Nice-to-haves", "Bonus",
                       "Good to have", "Desejável:"]:
            with self.subTest(titulo=titulo):
                achados = requisitos.eliminatorios("PM", f"Requisitos:\n{titulo}\n- Mestrado em economia.")
                self.assertEqual([a["nivel"] for a in achados], ["desejavel"])

    def test_palavra_solta_so_e_titulo_se_for_a_linha_inteira(self):
        # "Preferred location: ..." e "Bonus anual" não abrem a seção de diferenciais.
        for linha in ["Preferred location: São Paulo.", "Bonus anual por resultado."]:
            with self.subTest(linha=linha):
                achados = requisitos.eliminatorios("PM", f"Requisitos:\n{linha}\n- Mestrado em economia.")
                self.assertEqual([a["nivel"] for a in achados], ["obrigatorio"])

    def test_master_sem_cara_de_diploma_nao_e_formacao(self):
        desc = "Requisitos:\nOne system serves two masters, our books and our customers.\nMaster data quality."
        self.assertEqual(self.tipos("PM", desc), [])
        self.assertEqual(self.tipos("PM", "Requisitos:\nMaster's degree or equivalent."), ["formacao"])

    def test_anos_de_produto_em_geral_nao_contam(self):
        desc = ("Requisitos:\n5+ anos de experiência em gestão de produtos digitais.\n"
                "3+ years of experience with B2B SaaS products.")
        self.assertEqual(self.tipos("Product Manager", desc), [])

    def test_portugues_sozinho_nao_e_aviso(self):
        self.assertEqual(self.tipos("PM", "Requisitos:\nPortuguês fluente."), [])

    def test_falsos_positivos_vistos_em_vagas_reais(self):
        desc = ("Requisitos:\n"
                "Proven ability to operate with a high degree of autonomy and ownership.\n"
                "Expand our coverage of card schemes like Visa and Mastercard.\n"
                "Previous experience in travel is not required.\n"
                "Somos uma empresa com mais de 25 anos de história no mercado de viagens.\n"
                "8+ years of professional experience, ideally in a high-growth environment.\n"                "8+ years of experience in Product Management, Engineering, or a related technical field.\n"
                "5+ years of product management experience in high-growth technology companies, with meaningful scope.\n"
                "Viagens não são necessárias.")
        self.assertEqual(self.tipos("Senior Product Manager", desc), [])

    def test_sem_descricao_nem_titulo_especial(self):
        self.assertEqual(requisitos.eliminatorios("Senior Product Manager", ""), [])


# --- Equivalência e situação ---------------------------------------------------------------------
class TestEquivalencia(unittest.TestCase):
    def test_equipe_do_titulo(self):
        self.assertEqual(equivalencia.equipe("Sr. Product Manager, Entregas XYZ"), "entregas xyz")
        self.assertEqual(equivalencia.equipe("Product Manager | Pagamentos"), "pagamentos")
        self.assertEqual(equivalencia.equipe("Senior Product Manager"), "")

    def test_mesma_descricao_equipe_e_escopo_com_ids_diferentes(self):
        a = item("x:1", "Loja Fictícia", "Sr. PM, Pós-venda", descricao=DESC_A)
        b = item("x:2", "Loja Fictícia", "Sr. PM - Pós-venda", "Aplicado", descricao=DESC_A)
        r = equivalencia.comparar(a, b)
        self.assertTrue(r["forte"])
        self.assertIn("frases iguais, mesma equipe e escopo", r["por"])

    def test_mesma_descricao_mas_equipe_ou_escopo_diferente_e_so_possivel(self):
        a = item("x:1", "Loja Fictícia", "Sr. PM, Pós-venda", descricao=DESC_A)
        outra_equipe = item("x:2", "Loja Fictícia", "Sr. PM, Marketplace", "Aplicado", descricao=DESC_A)
        outro_escopo = item("x:3", "Loja Fictícia", "Group Product Manager", "Aplicado", descricao=DESC_A)
        r = equivalencia.comparar(a, outra_equipe)
        self.assertFalse(r["forte"])
        self.assertIn("equipes diferentes", r["por"])
        self.assertIn("cargos diferentes", equivalencia.comparar(a, outro_escopo)["por"])
        vagas = [a, outra_equipe]
        equivalencia.anotar(vagas)
        # Dúvida: não une nem esconde; a situação continua a da própria vaga.
        self.assertEqual((vagas[0]["situacao"], vagas[0]["equivalente"]["forte"]), ("ja_recomendada", False))

    def test_mesma_vaga_em_varios_locais_e_possivel_nao_texto_padrao(self):
        vagas = [item(f"x:{i}", "Loja Fictícia", "Head of Product", "Aplicado" if i == 0 else "A revisar",
                      descricao=DESC_A, localidade=local)
                 for i, local in enumerate(["São Paulo", "Mexico City", "Spain", "United States"])]
        equivalencia.anotar(vagas)
        for v in vagas[1:]:
            self.assertEqual((v["situacao"], v["equivalente"]["chave"], v["equivalente"]["forte"]),
                             ("ja_recomendada", "x:0", False))
            self.assertIn("locais diferentes", v["equivalente"]["por"])

    def test_ids_diferentes_com_escopos_distintos_sao_vagas_diferentes(self):
        vagas = [item("x:10", "Loja Fictícia", "Sr. PM, Pós-venda", descricao=DESC_A),
                 item("x:11", "Loja Fictícia", "Group PM, Pagamentos", "Aplicado", descricao=DESC_B)]
        equivalencia.anotar(vagas)
        self.assertEqual((vagas[0]["situacao"], vagas[0]["equivalente"]), ("ja_recomendada", None))

    def test_descricoes_diferentes_nao_sao_equivalentes_mesmo_com_titulo_igual(self):
        a = item("x:1", "Loja Fictícia", "Sr. PM, Pós-venda", descricao=DESC_A)
        b = item("x:2", "Loja Fictícia", "Sr. PM, Pós-venda", "Aplicado", descricao=DESC_B)
        self.assertIsNone(equivalencia.comparar(a, b))

    def test_outra_empresa_nunca(self):
        a = item("x:1", "Loja Fictícia", "PM", descricao=DESC_A)
        b = item("y:1", "Banco Fictício", "PM", "Aplicado", descricao=DESC_A)
        self.assertIsNone(equivalencia.comparar(a, b))

    def test_texto_padrao_da_empresa_nao_conta(self):
        padrao = "\n".join(f"Somos uma empresa fictícia que valoriza pessoas e diversidade número {i}."
                           for i in range(6))
        vagas = [item(f"x:{i}", "Loja Fictícia", f"PM {i}", "Aplicado" if i == 0 else "A revisar",
                      descricao=padrao + "\n" + d)
                 for i, d in enumerate([DESC_A, DESC_B, "Vai cuidar de logística reversa de pedidos grandes."])]
        equivalencia.anotar(vagas)
        self.assertEqual([v["situacao"] for v in vagas[1:]], ["ja_recomendada", "ja_recomendada"])

    def test_sem_descricao_mesmo_cargo_com_equipe_e_possivel(self):
        a = item("x:1", "Loja Fictícia", "Sr. Product Manager, Entregas XYZ")
        b = item("x:2", "Loja Fictícia", "Sr. Product Manager, Entregas XYZ", "Reprovado")
        r = equivalencia.comparar(a, b)
        self.assertFalse(r["forte"])
        self.assertIsNone(equivalencia.comparar(item("x:3", "Loja Fictícia", "Senior PM"),
                                                item("x:4", "Loja Fictícia", "Senior PM", "Aplicado")))
        self.assertIsNone(equivalencia.comparar(item("x:5", "Loja Fictícia", "Senior PM, Brasil"),
                                                item("x:6", "Loja Fictícia", "Senior PM, Brasil", "Aplicado")))

    def test_situacoes(self):
        vagas = [item("a", "Loja Fictícia", "PM, Pós-venda", descricao=DESC_A, nova=True),
                 item("b", "Loja Fictícia", "PM, Pagamentos", descricao=DESC_B),
                 item("c", "Loja Fictícia", "Group PM", "Aplicado"),
                 item("d", "Loja Fictícia", "PM, Pós-venda", "Reprovado", descricao=DESC_A),
                 item("e", "Banco Fictício", "PM", primeira_vez="2026-12-10")]
        equivalencia.anotar(vagas)
        s = {v["chave"]: v["situacao"] for v in vagas}
        self.assertEqual(s, {"a": "equivalente_a_aplicada", "b": "ja_recomendada", "c": "ja_aplicada",
                             "d": "ja_aplicada", "e": "nova"})
        self.assertEqual(vagas[0]["equivalente"]["chave"], "d")
        self.assertEqual(equivalencia.ROTULOS["nova"], "Nova pra mim")
        self.assertEqual(equivalencia.ROTULOS["ja_aplicada"], "Aplicado")

    def test_candidatura_por_email_com_mesmo_id(self):
        vagas = [item("90000111", "Varejo Fictício", "Sr. PM, Entregas XYZ")]
        externas = [{"empresa": "Varejo Fictício", "cargo": "Sr. PM, Entregas XYZ", "id": "90000111",
                     "status": "reprovada", "data": "2026-12-10"}]
        equivalencia.anotar(vagas, externas)
        self.assertEqual(vagas[0]["situacao"], "ja_aplicada")
        self.assertEqual(vagas[0]["equivalente"]["origem"], "email")

    def test_republicada_com_outro_id_casa_com_a_do_email(self):
        vagas = [item("90000222", "Varejo Fictício", "Sr. PM, Entregas XYZ")]
        externas = [{"empresa": "Varejo Fictício", "cargo": "Sr. PM, Entregas XYZ", "id": "90000111",
                     "status": "aplicada", "data": "2026-12-01"}]
        equivalencia.anotar(vagas, externas)
        self.assertEqual(vagas[0]["situacao"], "ja_recomendada")  # só o título: dúvida
        self.assertEqual((vagas[0]["equivalente"]["forte"], vagas[0]["equivalente"]["id"]), (False, "90000111"))

    def test_recusa_da_equipe_e_so_contexto(self):
        vagas = [item("a", "Varejo Fictício", "Product Manager III, Entregas XYZ"),
                 item("b", "Varejo Fictício", "Product Manager, Ads"),
                 item("c", "Outra Fictícia", "PM, Entregas XYZ")]
        externas = [{"empresa": "Varejo Fictício", "cargo": "Sr. PM, Entregas XYZ", "id": "1",
                     "status": "reprovada", "data": "2026-12-10T09:00:00Z"}]
        equivalencia.anotar(vagas, externas)
        self.assertEqual(vagas[0]["contexto_equipe"],
                         "Contexto: recusa anterior na equipe «entregas xyz» («Sr. PM, Entregas XYZ», 2026-12-10)")
        self.assertIsNone(vagas[1]["contexto_equipe"])
        self.assertIsNone(vagas[2]["contexto_equipe"])
        self.assertEqual(vagas[0]["situacao"], "ja_recomendada")  # não muda a situação
        self.assertEqual(vagas[0]["status"], "A revisar")  # nem o status

    def test_contexto_de_equipe_pela_fila(self):
        vagas = [item("a", "Varejo Fictício", "PM, Checkout"),
                 item("b", "Varejo Fictício", "Sr. PM, Checkout", "Reprovado", marcado_em="2026-12-05T10:00")]
        equivalencia.anotar(vagas)
        self.assertIn("Sr. PM, Checkout", vagas[0]["contexto_equipe"])
        self.assertIsNone(vagas[1]["contexto_equipe"])

    def test_disponibilidade(self):
        d = equivalencia.disponibilidade
        self.assertEqual(d({"situacao_busca": "presente", "ultima_vez": "2026-12-10"}), "Aberta")
        self.assertEqual(d({"situacao_busca": "ausente"}), "A confirmar")
        self.assertEqual(d({"situacao_busca": "fonte_falhou"}), "A confirmar")
        self.assertEqual(d({"situacao_busca": "manual"}), "A confirmar")
        self.assertEqual(d({"situacao_busca": "manual", "confirmada_em": AGORA}), "Aberta")
        enc = {"estado": "Encerrada", "motivo": "Greenhouse respondeu HTTP 404", "em": "2026-12-11"}
        self.assertEqual(d({"situacao_busca": "ausente", "disponibilidade": enc}), "Encerrada")
        # voltou a aparecer na busca depois de encerrada: aberta de novo
        self.assertEqual(d({"situacao_busca": "presente", "ultima_vez": "2026-12-12", "disponibilidade": enc}),
                         "Aberta")


# --- Fila: campos novos ---------------------------------------------------------------------------
class TestFila(unittest.TestCase):
    def test_adicionar_sem_confirmacao_igual_a_antes(self):
        f, k, _ = adicionar(fila.vazia(), "https://a.invalid/1")
        e = f["vagas"][k]
        self.assertNotIn("confirmada_em", e)
        self.assertTrue(e["pendencias"][-1].startswith("adicionada por link"))
        self.assertEqual(e["eliminatorios"], [])

    def test_adicionar_confirmada_le_requisitos_da_descricao_oficial(self):
        conf = {"estado": "aberta", "motivo": "Greenhouse (API pública do quadro)",
                "descricao": "Requisitos:\nInglês fluente.\n3 anos de experiência com antifraude."}
        f, k, _ = adicionar(fila.vazia(), "https://a.invalid/1", confirmacao=conf)
        e = f["vagas"][k]
        self.assertEqual(e["confirmada_em"], AGORA)
        self.assertIn("confirmada aberta no portal oficial", e["pendencias"][-1])
        self.assertEqual([x["tipo"] for x in e["eliminatorios"]], ["idioma", "experiencia"])
        fila.validar(f)

    def test_adicionar_nao_confirmada_registra_o_motivo(self):
        conf = {"estado": "nao_verificavel", "motivo": "Varejo: o portal monta a vaga no navegador"}
        f, k, _ = adicionar(fila.vazia(), "https://a.invalid/1", confirmacao=conf)
        self.assertTrue(any("não confirmada no portal" in p for p in f["vagas"][k]["pendencias"]))
        self.assertNotIn("confirmada_em", f["vagas"][k])

    def test_encerrar(self):
        f, k, _ = adicionar(fila.vazia(), "https://a.invalid/1", observacao="minha nota")
        nova = fila.encerrar(f, k, "Greenhouse respondeu HTTP 404", DEPOIS)
        e = nova["vagas"][k]
        self.assertEqual((e["status"], e["motivo_descarte"]), ("Descartado", fila.ENCERRADA))
        self.assertTrue(e["observacao"].startswith("minha nota\nEncerrada automaticamente em 2026-12-11"))
        self.assertEqual(e["disponibilidade"]["estado"], "Encerrada")

    def test_vaga_encerrada_ja_aplicada_guarda_o_status(self):
        f, k, _ = adicionar(fila.vazia(), "https://a.invalid/1")
        for status in ("Aplicado", "Reprovado"):
            marcada = fila.marcar(f, k, "Aplicado", "minha nota", AGORA)
            if status == "Reprovado":
                marcada = fila.marcar(marcada, k, "Reprovado", "minha nota", AGORA)
            nova = fila.encerrar(marcada, k, "Greenhouse respondeu HTTP 404", DEPOIS)
            e = nova["vagas"][k]
            self.assertEqual((e["status"], e["observacao"]), (status, "minha nota"))  # nunca Descartado
            self.assertEqual(e["disponibilidade"], {"estado": "Encerrada", "em": DEPOIS,
                                                    "motivo": "Greenhouse respondeu HTTP 404"})
            fila.validar(nova)


# --- Confirmações por e-mail ----------------------------------------------------------------------
CONF_ID = ("Olá,\nRecebemos sua candidatura para o cargo de {cargo} (ID: {id}). "
           "Vamos analisar seu perfil.")
RECUSA_ID = ("Agradecemos por sua candidatura para o cargo de {cargo} (ID: {id}). Após cuidadosa "
             "análise, decidimos avançar com outros candidatos para este cargo.")


def fila_conf():
    f = fila.vazia()
    chaves = []
    for link, empresa, cargo in [
            ("https://varejo.invalid/jobs/77001", "Varejo Fictício", "Sr. Product Manager, Pós-venda"),
            ("https://varejo.invalid/jobs/77002", "Varejo Fictício", "Product Manager, Ads"),
            ("https://banco.invalid/v/1", "Banco Fictício", "Product Manager | Crédito"),
            ("https://banco.invalid/v/2", "Banco Fictício", "Product Manager | Cartões")]:
        f, k, _ = adicionar(f, link, empresa=empresa, cargo=cargo)
        chaves.append(k)
    return f, chaves


class TestConfirmacoes(unittest.TestCase):
    def test_extracao(self):
        e = email("1", CONF_ID.format(cargo="Sr. Product Manager, Entregas XYZ", id="90000111"),
                  assunto="Agradecemos por você se candidatar a uma vaga na Varejo.",
                  de="noreply@mail.varejo.invalid")
        self.assertEqual(negativas.extrair_id(e), "90000111")
        self.assertEqual(negativas.extrair_cargo(e), "Sr. Product Manager, Entregas XYZ")
        self.assertEqual(negativas.extrair_empresa(e), "Varejo")
        e2 = email("2", "Thank you for applying for the position of Senior Product Manager at Gama.",
                   assunto="Your application", de="no-reply@greenhouse-mail.invalid",
                   nome="Gama Recruiting")
        self.assertEqual(negativas.extrair_cargo(e2), "Senior Product Manager")
        self.assertEqual(negativas.extrair_empresa(e2), "Gama")
        self.assertIsNone(negativas.extrair_id(e2))

    def test_negativa_tem_prioridade_sobre_agradecimento(self):
        f, k = fila_conf()
        f = fila.marcar(f, k[0], "Aplicado", "", AGORA)
        e = email("1", "Thank you for applying. " + RECUSA_ID.format(cargo="Sr. Product Manager, Pós-venda", id="77001"),
                  nome="Varejo Fictício")
        nova, _, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(res[0]["resultado"], negativas.MOVIDA)
        self.assertEqual(nova["vagas"][k[0]]["status"], "Reprovado")

    def test_mesmo_id_so_sugere_e_confirmar_grava(self):
        f, k = fila_conf()
        e = email("1", CONF_ID.format(cargo="Senior PM", id="77002"), de="jobs@varejo.invalid")
        nova, estado, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual((res[0]["resultado"], res[0]["chave"], res[0]["base"]),
                         (negativas.SUGERIR, k[1], negativas.POR_ID))
        self.assertEqual(nova, f)  # nada é gravado sem a confirmação da pessoa
        texto = negativas.relatorio(nova, res, [], DEPOIS, negativas.sugestoes(nova, estado), estado)
        self.assertIn("Sugestão: marcar Aplicado (ID ou link da vaga no e-mail; nada foi gravado): 1", texto)
        gravada, estado2, feitos, erros = negativas.confirmar(nova, estado, ["1"], DEPOIS)
        self.assertEqual(erros, [])
        v = gravada["vagas"][k[1]]
        self.assertEqual(v["status"], "Aplicado")
        self.assertIn("Candidatura confirmada por e-mail em 2026-12-09", v["observacao"])
        self.assertIn("(ID 77002)", v["observacao"])
        self.assertEqual(estado2["processados"]["1"]["resultado"], negativas.CONFIRMADA)
        self.assertEqual(negativas.sugestoes(gravada, estado2), [])
        self.assertEqual(nova["vagas"][k[1]]["status"], "A revisar")  # original não muda
        fila.validar(gravada)

    def test_link_da_vaga_no_email_e_base_forte(self):
        f, k = fila_conf()
        e = email("1", "Recebemos sua candidatura: https://banco.invalid/v/2 . Boa sorte!",
                  nome="Banco Fictício")
        nova, _, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual((res[0]["resultado"], res[0]["chave"], res[0]["base"]),
                         (negativas.SUGERIR, k[3], negativas.POR_LINK))
        self.assertEqual(nova, f)

    def test_cargo_claro_sem_id_e_sugestao_fraca(self):
        f, k = fila_conf()
        e = email("1", "We have received your application for Product Manager | Crédito.",
                  nome="Banco Fictício", assunto="Application received")
        nova, estado, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual((res[0]["resultado"], res[0]["chave"], res[0]["base"]),
                         (negativas.SUGERIR, k[2], negativas.POR_CARGO))
        self.assertEqual(nova, f)
        texto = negativas.relatorio(nova, res, [], DEPOIS, negativas.sugestoes(nova, estado), estado)
        self.assertIn("Possível candidatura (só o cargo bate; confira antes; nada foi gravado): 1", texto)

    def test_ja_aplicada_nao_muda(self):
        f, k = fila_conf()
        f = fila.marcar(f, k[1], "Aplicado", "nota", AGORA)
        e = email("1", CONF_ID.format(cargo="Product Manager, Ads", id="77002"), nome="Varejo Fictício")
        nova, _, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(res[0]["resultado"], negativas.JA_APLICADA)
        self.assertEqual(nova, f)

    def test_duvida_vira_sugestao_e_confirmar_pede_a_vaga(self):
        f, k = fila_conf()
        e = email("1", "Recebemos sua candidatura para a vaga de Product Manager.", nome="Banco Fictício")
        nova, estado, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(res[0]["resultado"], negativas.SUGERIR)
        self.assertEqual(nova, f)
        sug = negativas.sugestoes(nova, estado)
        self.assertEqual(sorted(sug[0]["candidatas"]), sorted([k[2], k[3]]))
        _, _, feitos, erros = negativas.confirmar(nova, estado, ["1"], DEPOIS)
        self.assertEqual(feitos, [])
        self.assertIn("diga qual vaga", erros[0])
        gravada, _, feitos, erros = negativas.confirmar(nova, estado, [f"1={k[3]}"], DEPOIS)
        self.assertEqual((erros, gravada["vagas"][k[3]]["status"]), ([], "Aplicado"))
        self.assertEqual(gravada["vagas"][k[2]]["status"], "A revisar")

    def test_descartada_vira_sugestao(self):
        f, k = fila_conf()
        f = fila.marcar(f, k[1], "Descartado", "", AGORA)
        e = email("1", CONF_ID.format(cargo="Product Manager, Ads", id="77002"), nome="Varejo Fictício")
        nova, _, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(res[0]["resultado"], negativas.SUGERIR)
        self.assertEqual(nova["vagas"][k[1]]["status"], "Descartado")

    def test_confirmar_email_desconhecido_nao_grava(self):
        f, _ = fila_conf()
        nova, estado, feitos, erros = negativas.confirmar(f, None, ["nao-existe"], DEPOIS)
        self.assertEqual((nova, feitos), (f, []))
        self.assertIn("não há sugestão aberta", erros[0])

    def test_fora_da_fila_so_sugere_e_negativa_atualiza(self):
        f, _ = fila_conf()
        conf = email("c1", CONF_ID.format(cargo="Sr. PM, Entregas XYZ", id="90000111"),
                     assunto="Agradecemos por você se candidatar a uma vaga na Mercado Fictício.",
                     de="noreply@mail.mercadoficticio.invalid", data="2026-11-20T10:00:00Z")
        recusa = email("r1", RECUSA_ID.format(cargo="Sr. PM, Entregas XYZ", id="90000111"),
                       assunto="Processo de candidatura na Mercado Fictício: atualização",
                       de="noreply@mail.mercadoficticio.invalid", data="2026-12-10T10:00:00Z")
        nova, estado, res = negativas.processar(f, [recusa, conf], None, DEPOIS)
        self.assertEqual(nova, f)  # a fila não muda
        self.assertEqual([r["resultado"] for r in res], [negativas.EXTERNA, negativas.SEM_VAGA])
        self.assertEqual(res[0]["base"], negativas.POR_ID)
        (e,) = estado["candidaturas_externas"].values()  # só a negativa foi registrada
        self.assertEqual((e["id"], e["status"], e["aplicada_em"]), ("90000111", "reprovada", None))
        sug = negativas.sugestoes(nova, estado)
        self.assertEqual([s["id"] for s in sug], ["c1"])
        texto = negativas.relatorio(nova, res, [], DEPOIS, sug, estado)
        self.assertIn("fora da fila: Sr. PM, Entregas XYZ · Mercado Fictício (ID 90000111)", texto)
        self.assertIn("Negativas registradas como candidatura fora da fila: 1", texto)
        _, estado2, feitos, erros = negativas.confirmar(nova, estado, ["c1"], DEPOIS)
        self.assertEqual(erros, [])
        (e,) = estado2["candidaturas_externas"].values()
        self.assertEqual((e["empresa"], e["cargo"], e["status"], e["aplicada_em"]),
                         ("Mercado Fictício", "Sr. PM, Entregas XYZ", "reprovada", "2026-11-20T10:00:00Z"))
        self.assertEqual(negativas.externas_da_tela(estado2)[0]["status"], "reprovada")
        self.assertEqual(negativas.sugestoes(nova, estado2), [])

    def test_id_no_email_sem_vaga_com_esse_id_nao_casa_por_cargo(self):
        f, k = fila_conf()
        e = email("1", CONF_ID.format(cargo="Product Manager, Ads", id="99999"), nome="Varejo Fictício")
        nova, estado, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual(res[0]["resultado"], negativas.EXTERNA)
        self.assertEqual(nova, f)

    def test_outros_emails_nao_mudam_nada(self):
        f, _ = fila_conf()
        e = email("1", "Novas vagas para você esta semana.", nome="Varejo Fictício")
        nova, estado, res = negativas.processar(f, [e], None, DEPOIS)
        self.assertEqual((res[0]["resultado"], nova), (negativas.OUTRO, f))
        self.assertNotIn("candidaturas_externas", estado)

    def test_nao_repete(self):
        f, k = fila_conf()
        e = email("1", CONF_ID.format(cargo="Senior PM", id="77002"), de="jobs@varejo.invalid")
        nova, estado, _ = negativas.processar(f, [e], None, DEPOIS)
        de_novo, estado2, res2 = negativas.processar(nova, [e], estado, DEPOIS)
        self.assertEqual((res2, de_novo, estado2), ([], nova, estado))


class TestConfirmarPelaLinhaDeComando(unittest.TestCase):
    def test_processar_so_sugere_e_confirmar_grava(self):
        f, k = fila_conf()
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "fila_status.json")
            fila.salvar(caminho, f)
            entrada = os.path.join(d, "entrada.json")
            with open(entrada, "w", encoding="utf-8") as arq:
                json.dump([email("m1", CONF_ID.format(cargo="Senior PM", id="77002"), de="jobs@varejo.invalid")], arq)

            def rodar(*args):
                out = io.StringIO()
                with redirect_stdout(out), redirect_stderr(io.StringIO()):
                    codigo = negativas.main([*args, "--dados", d], relogio=lambda: DEPOIS)
                return codigo, out.getvalue()

            codigo, saida = rodar("--emails", entrada)
            self.assertEqual(codigo, 0)
            self.assertIn("[m1]", saida)
            self.assertEqual(fila.carregar(caminho)["vagas"][k[1]]["status"], "A revisar")  # só sugeriu
            codigo, saida = rodar("--confirmar", "m1", "--simular")
            self.assertEqual(fila.carregar(caminho)["vagas"][k[1]]["status"], "A revisar")
            self.assertIn("[SIMULAÇÃO", saida)
            codigo, saida = rodar("--confirmar", "m1")
            self.assertEqual((codigo, fila.carregar(caminho)["vagas"][k[1]]["status"]), (0, "Aplicado"))
            codigo, saida = rodar("--confirmar", "m1")  # já confirmada: aviso, nada muda
            self.assertEqual(codigo, 3)
            self.assertIn("não há sugestão aberta", saida)


# --- Portais -------------------------------------------------------------------------------------
GH = "https://boards-api.greenhouse.io/v1/boards/ficticia/jobs/123"


class TestPortais(unittest.TestCase):
    def test_identificar(self):
        casos = {
            "https://job-boards.greenhouse.io/ficticia/jobs/123": "greenhouse",
            "https://boards.greenhouse.io/ficticia/jobs/123?gh_jid=123": "greenhouse",
            "https://jobs.lever.co/ficticia/0a1b2c3d-0000-4000-8000-000000000001": "lever",
            "https://jobs.ashbyhq.com/ficticia/0a1b2c3d-0000-4000-8000-000000000001": "ashby",
            "https://jobs.smartrecruiters.com/Ficticia/744000012345678": "smartrecruiters",
            "https://ficticia.inhire.app/vagas/0a1b2c3d-0000-4000-8000-000000000001/pm": "inhire",
            "https://atoz.amazon/en-us/jobs/job/10618809": "navegador",
            "https://www.metacareers.com/profile/job_details/1": "navegador",
            "https://careers-meli.mercadolibre.com/pt/positions?id=1": "navegador",
            "https://carreiras.invalid/vaga/1": "pagina",
        }
        for link, plataforma in casos.items():
            with self.subTest(link=link):
                self.assertEqual(portais.identificar(link)[0], plataforma)

    def test_greenhouse_aberta_encerrada_e_falha(self):
        link = "https://job-boards.greenhouse.io/ficticia/jobs/123"
        aberta = FakeAbrir({GH: (200, json.dumps({"title": "Group PM", "location": {"name": "Remote"},
                                                  "content": "&lt;p&gt;Inglês fluente.&lt;/p&gt;"}))})
        r = portais.confirmar(link, aberta)
        self.assertEqual((r["estado"], r["cargo"], r["localidade"]), ("aberta", "Group PM", "Remote"))
        self.assertIn("Inglês fluente", r["descricao"])
        for status, estado in [(404, "encerrada"), (410, "encerrada"), (403, "falhou"), (503, "falhou"),
                               (None, "falhou")]:
            with self.subTest(status=status):
                r = portais.confirmar(link, FakeAbrir({GH: (status, "")}))
                self.assertEqual(r["estado"], estado)
        self.assertEqual(portais.confirmar(link, FakeAbrir({GH: (200, "não é json")}))["estado"], "falhou")

    def test_lever_e_smartrecruiters_pela_api_de_uma_vaga(self):
        uid = "0a1b2c3d-0000-4000-8000-000000000001"
        lever = FakeAbrir({f"https://api.lever.co/v0/postings/ficticia/{uid}":
                           (200, json.dumps({"text": "Senior PM", "categories": {"location": "São Paulo"}}))})
        r = portais.confirmar(f"https://jobs.lever.co/ficticia/{uid}", lever)
        self.assertEqual((r["estado"], r["cargo"]), ("aberta", "Senior PM"))
        sr_url = "https://api.smartrecruiters.com/v1/companies/Ficticia/postings/744000012345678"
        sr = FakeAbrir({sr_url: (200, json.dumps({"name": "PM", "active": False}))})
        r = portais.confirmar("https://jobs.smartrecruiters.com/Ficticia/744000012345678", sr)
        self.assertEqual(r["estado"], "encerrada")

    def test_ashby_fora_da_lista_nao_e_encerrada(self):
        uid = "0a1b2c3d-0000-4000-8000-000000000001"
        quadro = FakeAbrir({"https://api.ashbyhq.com/posting-api/job-board/ficticia":
                            (200, json.dumps({"jobs": [{"id": "outro", "title": "X"}]}))})
        r = portais.confirmar(f"https://jobs.ashbyhq.com/ficticia/{uid}", quadro)
        self.assertEqual(r["estado"], "nao_listada")

    def test_inhire_usa_o_tenant_no_cabecalho(self):
        uid = "0a1b2c3d-0000-4000-8000-000000000001"
        abrir = FakeAbrir({"https://api.inhire.app/job-posts/public/pages":
                           (200, json.dumps({"jobsPage": [{"jobId": uid, "displayName": "PM Sênior",
                                                           "location": "Barueri, SP, BR", "status": "published"}]}))})
        r = portais.confirmar(f"https://ficticia.inhire.app/vagas/{uid}/pm-senior", abrir)
        self.assertEqual((r["estado"], r["localidade"]), ("aberta", "Barueri, SP, Brasil"))
        self.assertEqual(abrir.pedidos[0][1], {"X-Tenant": "ficticia"})

    def test_portal_no_navegador_nao_abre_nada(self):
        abrir = FakeAbrir()
        r = portais.confirmar("https://atoz.amazon/en-us/jobs/job/10618809", abrir)
        self.assertEqual(r["estado"], "nao_verificavel")
        self.assertEqual(abrir.pedidos, [])

    def test_link_quebrado_fora_das_plataformas_fica_a_confirmar(self):
        link = "https://carreiras.invalid/vaga/1"
        r = portais.confirmar(link, FakeAbrir({link: (404, "")}))
        self.assertEqual(r["estado"], "nao_verificavel")
        self.assertIn("link quebrado", r["motivo"])
        self.assertEqual(portais.confirmar(link, FakeAbrir({link: (200, "<html>")}))["estado"],
                         "nao_verificavel")
        self.assertEqual(portais.confirmar(link, FakeAbrir({link: (None, "timeout")}))["estado"], "falhou")

    def test_disponibilidade_so_a_api_oficial_encerra(self):
        d = portais.disponibilidade
        self.assertEqual([d(e) for e in ("aberta", "encerrada", "nao_listada", "nao_verificavel", "falhou")],
                         ["Aberta", "Encerrada", "A confirmar", "A confirmar", "A confirmar"])


# --- Links fora do ar ----------------------------------------------------------------------------
class TestVerificarLinks(unittest.TestCase):
    """Links do Greenhouse (a API oficial responde por vaga) e um link de página comum."""

    def fila(self):
        f = fila.vazia()
        ks = []
        for i in range(5):
            f, k, _ = adicionar(f, f"https://job-boards.greenhouse.io/ficticia/jobs/{i}", cargo=f"PM {i}")
            ks.append(k)
        f = fila.marcar(f, ks[1], "Aplicado", "já apliquei", AGORA)
        f = fila.marcar(f, ks[2], "Em espera", "", AGORA)
        f["vagas"][ks[3]]["situacao_busca"] = fila.PRESENTE  # apareceu na busca: está aberta
        f["vagas"][ks[4]]["situacao_busca"] = fila.AUSENTE
        return f, ks

    def test_api_oficial_encerra_e_aplicada_guarda_o_status(self):
        f, ks = self.fila()
        nova, res = verificar_links.verificar(f, DEPOIS, FakeAbrir(padrao=(404, "")))
        self.assertEqual({r["chave"] for r in res}, {ks[0], ks[1], ks[2], ks[4]})  # presente na busca não
        for k in (ks[0], ks[2], ks[4]):
            self.assertEqual(nova["vagas"][k]["motivo_descarte"], "Vaga encerrada ou link indisponível")
            self.assertEqual(nova["vagas"][k]["disponibilidade"]["estado"], "Encerrada")
        aplicada = nova["vagas"][ks[1]]  # vaga encerrada já aplicada
        self.assertEqual((aplicada["status"], aplicada["observacao"]), ("Aplicado", "já apliquei"))
        self.assertEqual(aplicada["disponibilidade"]["estado"], "Encerrada")
        self.assertEqual([r["fechada"] for r in res if r["chave"] == ks[1]], [False])
        self.assertIn("(Aplicado) (status mantido)", verificar_links.texto_do_relatorio(res))
        self.assertEqual(f["vagas"][ks[0]]["status"], "A revisar")  # original não muda
        fila.validar(nova)

    def test_link_quebrado_fica_a_confirmar(self):
        f, k, _ = adicionar(fila.vazia(), "https://carreiras.invalid/vaga/1")
        f = fila.marcar(f, k, "Aplicado", "", AGORA)
        f, k2, _ = adicionar(f, "https://carreiras.invalid/vaga/2")
        nova, res = verificar_links.verificar(f, DEPOIS, FakeAbrir(padrao=(404, "")))
        for chave, status in ((k, "Aplicado"), (k2, "A revisar")):
            e = nova["vagas"][chave]
            self.assertEqual(e["status"], status)
            self.assertEqual(e["disponibilidade"]["estado"], "A confirmar")
            self.assertIn("link quebrado", e["disponibilidade"]["motivo"])
        self.assertFalse(any(r["fechada"] for r in res))

    def test_falha_ou_bloqueio_ficam_a_confirmar(self):
        f, ks = self.fila()
        for padrao in [(500, ""), (403, ""), (None, "timeout"), (200, "<html>")]:
            with self.subTest(padrao=padrao):
                nova, res = verificar_links.verificar(f, DEPOIS, FakeAbrir(padrao=padrao))
                self.assertEqual({k: v["status"] for k, v in nova["vagas"].items()},
                                 {k: v["status"] for k, v in f["vagas"].items()})
                self.assertEqual({r["disponibilidade"] for r in res}, {"A confirmar"})
                self.assertFalse(any(r["fechada"] for r in res))

    def test_limite_e_cli_simular(self):
        f, _ = self.fila()
        _, res = verificar_links.verificar(f, DEPOIS, FakeAbrir(padrao=(404, "")), limite=1)
        self.assertEqual(len(res), 1)
        with tempfile.TemporaryDirectory() as d:
            caminho = os.path.join(d, "fila_status.json")
            fila.salvar(caminho, f)
            with open(caminho, "rb") as arq:
                antes = arq.read()
            out = io.StringIO()
            with redirect_stdout(out):
                codigo = verificar_links.main(["--dados", d, "--simular"], relogio=lambda: DEPOIS,
                                              abrir_url=FakeAbrir(padrao=(404, "")))
            self.assertEqual(codigo, 0)
            with open(caminho, "rb") as arq:
                self.assertEqual(arq.read(), antes)
            self.assertIn("encerradas no portal oficial: 4 (movidas para Descartado: 3)", out.getvalue())
            with redirect_stdout(io.StringIO()):
                verificar_links.main(["--dados", d], relogio=lambda: DEPOIS,
                                     abrir_url=FakeAbrir(padrao=(404, "")))
            salvo = fila.carregar(caminho)
            self.assertEqual((fila.contagens(salvo)["Descartado"], fila.contagens(salvo)["Aplicado"]), (3, 1))


# --- Entrada por portal oficial ------------------------------------------------------------------
class TestEntradaPortal(unittest.TestCase):
    def test_so_entram_as_confirmadas(self):
        abrir = FakeAbrir({GH: (200, json.dumps({"title": "Group Product Manager", "location": {"name": "Remote"},
                                                 "content": "Requisitos:\n2+ years in trust & safety."}))},
                          padrao=(404, ""))
        itens = [{"link": "https://job-boards.greenhouse.io/ficticia/jobs/123", "empresa": "Fictícia"},
                 {"link": "https://job-boards.greenhouse.io/ficticia/jobs/999", "empresa": "Fictícia"},
                 {"link": "https://atoz.amazon/en-us/jobs/job/10618809", "empresa": "Varejo Fictício"},
                 {"link": "https://job-boards.greenhouse.io/bloq/jobs/123", "empresa": "Empresa Bloqueada"},
                 {"link": "https://carreiras.invalid/1"}]
        nova, res = entrada_portal.processar(fila.vazia(), itens, CRITERIOS, DEPOIS, abrir)
        self.assertEqual([r["resultado"] for r in res],
                         ["inserida", "nao_inserida", "nao_inserida", "nao_inserida", "ignorada"])
        self.assertEqual(len(nova["vagas"]), 1)
        (e,) = nova["vagas"].values()
        self.assertEqual((e["cargo"], e["localidade"], e["origem"], e["status"]),
                         ("Group Product Manager", "Remote", "portal", "A revisar"))
        self.assertEqual([x["tipo"] for x in e["eliminatorios"]], ["experiencia"])
        self.assertIn("nao_verificavel", res[2]["motivo"])
        self.assertIn("encerrada", res[1]["motivo"])
        fila.validar(nova)

    def test_link_ja_na_fila_nao_abre_nada(self):
        f, k, _ = adicionar(fila.vazia(), "https://job-boards.greenhouse.io/ficticia/jobs/123")
        abrir = FakeAbrir()
        nova, res = entrada_portal.processar(f, [{"link": "https://job-boards.greenhouse.io/ficticia/jobs/123?utm_source=x",
                                                  "empresa": "Fictícia"}], CRITERIOS, DEPOIS, abrir)
        self.assertEqual((res[0]["resultado"], res[0]["chave"], abrir.pedidos), ("ja_na_fila", k, []))
        self.assertIs(nova, f)


# --- Tela -----------------------------------------------------------------------------------------
class TestTela(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def app(self, abrir=None, f=None):
        if f is not None:
            fila.salvar(os.path.join(self.d, "fila_status.json"), f)
        return servidor.App(self.d, CRITERIOS, buscar=lambda fonte: {}, fontes=[],
                            relogio=lambda: DEPOIS, abrir_url=abrir)

    def test_tela_mostra_situacao_equivalente_e_equipe(self):
        f, k, _ = adicionar(fila.vazia(), "https://varejo.invalid/jobs/90000222",
                            empresa="Varejo Fictício", cargo="Sr. PM, Entregas XYZ")
        estado = {"processados": {}, "candidaturas_externas": {"varejo:90000111": {
            "empresa": "Varejo Fictício", "cargo": "Sr. PM, Entregas XYZ", "id": "90000111",
            "status": "reprovada", "data": "2026-12-10T10:00:00Z"}}}
        with open(os.path.join(self.d, "negativas_estado.json"), "w", encoding="utf-8") as arq:
            json.dump(estado, arq)
        (v,) = self.app(f=f).tela()["vagas"]
        # Outro ID e só o título igual: "Possível equivalente", sem unir nem esconder.
        self.assertNotEqual(v["situacao"], "equivalente_a_aplicada")
        self.assertEqual(v["situacao_rotulo"], equivalencia.ROTULOS[v["situacao"]])
        self.assertEqual((v["equivalente"]["forte"], v["equivalente"]["id"]), (False, "90000111"))
        self.assertIn("entregas xyz", v["contexto_equipe"])
        self.assertEqual(v["disponibilidade_tela"], "A confirmar")
        self.assertNotIn("assinatura", v)

    def test_estado_de_negativas_ilegivel_nao_impede_a_tela(self):
        with open(os.path.join(self.d, "negativas_estado.json"), "w", encoding="utf-8") as arq:
            arq.write("{")
        f, _, _ = adicionar(fila.vazia(), "https://a.invalid/1")
        self.assertEqual(len(self.app(f=f).tela()["vagas"]), 1)

    def test_adicionar_com_confirmacao(self):
        link = "https://job-boards.greenhouse.io/ficticia/jobs/123"
        app = self.app(FakeAbrir({GH: (404, "")}))
        with self.assertRaises(ValueError) as ctx:
            app.adicionar({"link": link, "empresa": "Fictícia", "cargo": "PM", "confirmar": True})
        self.assertIn("encerrada", str(ctx.exception))
        self.assertFalse(os.path.exists(os.path.join(self.d, "fila_status.json")) and app.fila["vagas"])
        app = self.app(FakeAbrir({GH: (200, json.dumps({"title": "PM", "location": {"name": "SP"}}))}))
        r = app.adicionar({"link": link, "empresa": "Fictícia", "cargo": "PM", "confirmar": True})
        self.assertEqual(r["confirmacao"]["estado"], "aberta")
        self.assertIn("confirmada_em", app.fila["vagas"][r["adicionada"]])

    def test_sem_confirmar_nada_e_aberto(self):
        abrir = FakeAbrir(padrao=(404, ""))
        app = self.app(abrir)
        app.adicionar({"link": "https://job-boards.greenhouse.io/ficticia/jobs/123", "empresa": "Fictícia",
                       "cargo": "PM"})
        self.assertEqual(abrir.pedidos, [])

    def test_fechar_links_depois_da_busca(self):
        f, k, _ = adicionar(fila.vazia(), "https://job-boards.greenhouse.io/ficticia/jobs/1")
        f, k2, _ = adicionar(f, "https://job-boards.greenhouse.io/ficticia/jobs/2")
        f = fila.marcar(f, k2, "Aplicado", "", AGORA)
        f, k3, _ = adicionar(f, "https://carreiras.invalid/vaga/3")
        app = self.app(FakeAbrir(padrao=(404, "")), f=f)
        app.fila["ultima_busca"] = {"em": DEPOIS}
        app.fechar_links_fora_do_ar()
        salvo = fila.carregar(os.path.join(self.d, "fila_status.json"))
        self.assertEqual([salvo["vagas"][x]["status"] for x in (k, k2, k3)], ["Descartado", "Aplicado", "A revisar"])
        links = salvo["ultima_busca"]["links"]
        self.assertEqual((links["verificados"], len(links["encerradas"]), len(links["encerradas_aplicadas"]),
                          links["a_confirmar"]), (3, 1, 1, 1))
        tela = {v["chave"]: v["disponibilidade_tela"] for v in app.tela()["vagas"]}
        self.assertEqual(tela, {k: "Encerrada", k2: "Encerrada", k3: "A confirmar"})

    def test_sem_abrir_url_a_tela_nao_verifica(self):
        f, k, _ = adicionar(fila.vazia(), "https://carreiras.invalid/vaga/1")
        app = self.app(None, f=f)
        app.fechar_links_fora_do_ar()
        self.assertEqual(app.fila["vagas"][k]["status"], "A revisar")


if __name__ == "__main__":
    unittest.main()
