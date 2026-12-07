"""Etapa 8: adicionar vaga por link (fila.adicionar_manual e /api/adicionar).

Dados FICTÍCIOS. O link nunca é aberto: os testes não têm rede e o servidor não busca nada.
"""

import json
import os
import unittest
from unittest import mock

import fila
from tests.test_aderencia import CRITERIOS
from tests.test_resumo import BLOQ, UM, job
from tests.test_servidor import BaseServidor

AGORA = "2026-12-07T10:00:00-03:00"


def adicionar(f, link, empresa="Empresa Fictícia", cargo="Group Product Manager", **extra):
    return fila.adicionar_manual(f, link, empresa, cargo, AGORA, CRITERIOS, **extra)


class TestNormalizarLink(unittest.TestCase):
    def test_tira_so_fragmento_e_rastreio(self):
        casos = {
            "https://exemplo.invalid/vaga/1#aplicar": "https://exemplo.invalid/vaga/1",
            "https://exemplo.invalid/vaga/1?utm_source=x&utm_medium=y": "https://exemplo.invalid/vaga/1",
            "https://exemplo.invalid/c?gh_jid=123&utm_campaign=z": "https://exemplo.invalid/c?gh_jid=123",
            "https://exemplo.invalid/c?jobId=9&fbclid=abc&gclid=d": "https://exemplo.invalid/c?jobId=9",
            "https://exemplo.invalid/c?ref=linkedin": "https://exemplo.invalid/c?ref=linkedin",  # não é rastreio certo
            "https://exemplo.invalid/vaga/1/": "https://exemplo.invalid/vaga/1/",  # barra final fica
        }
        for url, esperado in casos.items():
            with self.subTest(url=url):
                self.assertEqual(fila.normalizar_link(url), esperado)

    def test_ids_diferentes_nao_viram_duplicata(self):
        pares = [("https://exemplo.invalid/c?gh_jid=1", "https://exemplo.invalid/c?gh_jid=2"),
                 ("https://exemplo.invalid/c?jobId=10&utm_source=a", "https://exemplo.invalid/c?jobId=11&utm_source=a"),
                 ("https://exemplo.invalid/vaga/1", "https://exemplo.invalid/vaga/12")]
        for a, b in pares:
            with self.subTest(a=a, b=b):
                self.assertNotEqual(fila.normalizar_link(a), fila.normalizar_link(b))
                f, k1, _ = adicionar(fila.vazia(), a)
                f, k2, existia = adicionar(f, b)
                self.assertFalse(existia)
                self.assertNotEqual(k1, k2)
                self.assertEqual(len(f["vagas"]), 2)


class TestAdicionarManual(unittest.TestCase):
    def test_entra_como_a_revisar_sem_abrir_o_link(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("abriu o link")):
            f, k, existia = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/7?utm_source=x",
                                      localidade="São Paulo", modalidade="híbrido", observacao="vi no portal")
        self.assertFalse(existia)
        e = f["vagas"][k]
        self.assertTrue(k.startswith("manual:"))
        self.assertEqual((e["status"], e["fonte"], e["situacao_busca"], e["nova"], e["vetada"]),
                         ("A revisar", "manual", "manual", False, False))
        self.assertEqual((e["empresa"], e["cargo"], e["localidade"], e["modalidade"], e["observacao"]),
                         ("Empresa Fictícia", "Group Product Manager", "São Paulo", "híbrido", "vi no portal"))
        self.assertEqual(e["link"], "https://exemplo.invalid/vaga/7?utm_source=x")  # guardado como veio
        self.assertEqual(e["forca"], "a confirmar")
        self.assertEqual([v["chave"] for v in fila.listar(f)], [k])
        fila.validar(f)

    def test_original_nao_muda(self):
        f0 = fila.vazia()
        adicionar(f0, "https://exemplo.invalid/vaga/1")
        self.assertEqual(f0["vagas"], {})

    def test_campos_invalidos_sao_recusados(self):
        ruins = [
            dict(link="", empresa="E", cargo="C"),
            dict(link="http://exemplo.invalid/vaga/1", empresa="E", cargo="C"),   # só https
            dict(link="exemplo.invalid/vaga/1", empresa="E", cargo="C"),
            dict(link="https://exemplo.invalid/vaga 1", empresa="E", cargo="C"),
            dict(link="javascript:alert(1)", empresa="E", cargo="C"),
            dict(link="https://exemplo.invalid/vaga/1", empresa=" ", cargo="C"),
            dict(link="https://exemplo.invalid/vaga/1", empresa="E", cargo=""),
            dict(link="https://exemplo.invalid/vaga/1", empresa="E", cargo=None),
            dict(link="https://exemplo.invalid/vaga/1", empresa="E", cargo="C", modalidade="talvez"),
            dict(link="https://exemplo.invalid/vaga/1", empresa="E" * 301, cargo="C"),
        ]
        for c in ruins:
            with self.subTest(**{k: str(v)[:40] for k, v in c.items()}):
                with self.assertRaises(ValueError):
                    fila.adicionar_manual(fila.vazia(), c.pop("link"), c.pop("empresa"), c.pop("cargo"),
                                          AGORA, CRITERIOS, **c)

    def test_empresa_bloqueada_nao_entra(self):
        with self.assertRaisesRegex(ValueError, "bloqueada"):
            adicionar(fila.vazia(), "https://exemplo.invalid/vaga/1", empresa="Empresa Bloqueada S.A.")

    def test_link_ja_na_fila_avisa_e_nao_muda_nada(self):
        f, k, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/1")
        f = fila.marcar(f, k, "Aplicado", "enviei", AGORA)
        antes = json.dumps(f, sort_keys=True)
        f2, k2, existia = adicionar(f, "https://exemplo.invalid/vaga/1#topo", cargo="Outro cargo")
        self.assertTrue(existia)
        self.assertEqual(k2, k)
        self.assertEqual(json.dumps(f2, sort_keys=True), antes)


def coleta(links_ids, vetada=()):
    """Resultado falso do motor para fila.juntar: uma fonte "um" com essas vagas."""
    finais, avaliacoes = [], []
    for i, link in links_ids:
        finais.append({"fonte": "um", "empresa": "Empresa Um", "id": i, "cargo": f"Senior PM {i}",
                       "link": link, "localidade": "Brasil", "modalidade": None})
        avaliacoes.append({"vale": "não" if i in vetada else "sim", "forca": "alta", "ordem": 1,
                           "sinais": [], "pendencias": []})
    relatorio = [{"token": "um", "empresa": "Empresa Um", "ok": True, "erro": None}]
    situacao = {"um": {"tipo": "normal", "vagas_na_referencia": len(finais)}}
    return finais, avaliacoes, relatorio, situacao


class TestColetaDepoisDoLink(unittest.TestCase):
    def juntar(self, f, links_ids, vetada=(), novas=()):
        finais, av, rel, sit = coleta(links_ids, vetada)
        return fila.juntar(f, finais, av, set(novas), rel, sit, "2026-12-08T09:00:00-03:00")

    def test_mesmo_link_vira_um_cartao_e_mantem_marcacao(self):
        f, k, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/5?utm_source=email#x")
        f = fila.marcar(f, k, "Descartado", "não quero agora", AGORA, motivo="Escopo pouco aderente")
        f = self.juntar(f, [(5, "https://exemplo.invalid/vaga/5"), (6, "https://exemplo.invalid/vaga/6")])
        self.assertNotIn(k, f["vagas"])
        self.assertEqual(sorted(f["vagas"]), ["um:5", "um:6"])
        e = f["vagas"]["um:5"]
        self.assertEqual((e["status"], e["motivo_descarte"], e["observacao"], e["marcado_em"]),
                         ("Descartado", "Escopo pouco aderente", "não quero agora", AGORA))
        self.assertEqual((e["fonte"], e["situacao_busca"], e["primeira_vez"]), ("um", "presente", AGORA))
        self.assertEqual(f["ultima_busca"]["entraram_na_fila"], 1)  # só a um:6 é cartão novo
        fila.validar(f)

    def test_deteccao_de_novas_continua_sendo_do_motor(self):
        f, _, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/5")
        f = self.juntar(f, [(5, "https://exemplo.invalid/vaga/5")])  # motor não marcou como nova
        self.assertFalse(f["vagas"]["um:5"]["nova"])
        f2, _, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/5")
        f2 = self.juntar(f2, [(5, "https://exemplo.invalid/vaga/5")], novas=[("Empresa Um", "5")])
        self.assertTrue(f2["vagas"]["um:5"]["nova"])

    def test_link_diferente_nao_e_juntado(self):
        f, k, _ = adicionar(fila.vazia(), "https://exemplo.invalid/c?gh_jid=5")
        f = self.juntar(f, [(5, "https://exemplo.invalid/c?gh_jid=55"),
                            (6, "https://outro.invalid/vaga/5")])
        self.assertEqual(sorted(f["vagas"]), sorted([k, "um:5", "um:6"]))
        self.assertEqual(f["vagas"][k]["situacao_busca"], "manual")

    def test_manual_nao_vira_ausente_nem_fonte_falhou(self):
        f, k, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/9")
        f = fila.marcar(f, k, "Aplicado", "ok", AGORA)
        f = self.juntar(f, [(1, "https://exemplo.invalid/vaga/1")])
        e = f["vagas"][k]
        self.assertEqual((e["situacao_busca"], e["status"], e["observacao"]), ("manual", "Aplicado", "ok"))

    def test_coleta_vetada_com_mesmo_link_esconde_e_guarda_marcacao(self):
        f, k, _ = adicionar(fila.vazia(), "https://exemplo.invalid/vaga/5")
        f = fila.marcar(f, k, "Aplicado", "enviei", AGORA)
        f = self.juntar(f, [(5, "https://exemplo.invalid/vaga/5")], vetada=[5])
        e = f["vagas"]["um:5"]
        self.assertTrue(e["vetada"])
        self.assertEqual((e["status"], e["observacao"]), ("Aplicado", "enviei"))
        self.assertEqual(fila.listar(f), [])
        # E o aviso de "já na fila" vale também para a vaga vetada (não cria duplicata).
        _, k2, existia = adicionar(f, "https://exemplo.invalid/vaga/5")
        self.assertEqual((k2, existia), ("um:5", True))


class TestRotaAdicionar(BaseServidor):
    def corpo(self, **extra):
        return dict({"link": "https://exemplo.invalid/vaga/1", "empresa": "Empresa Um",
                     "cargo": "Group Product Manager"}, **extra)

    def test_adicionar_avisar_duplicata_e_atualizar_sem_perder(self):
        self.ligar()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("abriu o link")):
            codigo, tela, _ = self.pedir("POST", "/api/adicionar",
                                         self.corpo(link="https://exemplo.invalid/vaga/99"))
        self.assertEqual(codigo, 200)
        k = tela["adicionada"]
        self.assertEqual(self.status_de(tela, k)["status"], "A revisar")
        gravada = json.loads(self.ler("fila_status.json"))
        self.assertIn(k, gravada["vagas"])
        # Mesmo link de novo: aviso, nada gravado.
        antes = self.ler("fila_status.json")
        codigo, tela, _ = self.pedir("POST", "/api/adicionar",
                                     self.corpo(link="https://exemplo.invalid/vaga/99?utm_source=x"))
        self.assertEqual(codigo, 200)
        self.assertEqual(tela["ja_na_fila"]["chave"], k)
        self.assertNotIn("adicionada", tela)
        self.assertEqual(self.ler("fila_status.json"), antes)
        # Marcar e atualizar: a manual continua, com a marcação.
        self.pedir("POST", "/api/marcar", {"chave": k, "status": "Aplicado", "observacao": "enviei"})
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, k)
        self.assertEqual((v["status"], v["observacao"], v["situacao_busca"]), ("Aplicado", "enviei", "manual"))
        self.assertTrue(tela["ultima_busca"]["completa"])
        # A vaga manual não vai para o CSV.
        with open(os.path.join(self.d, "vagas_produto.csv"), encoding="utf-8-sig") as f:
            self.assertNotIn("exemplo.invalid/vaga/99", f.read())

    def test_coleta_do_mesmo_link_vira_um_cartao_pela_tela(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/adicionar", self.corpo(link="https://exemplo.invalid/vaga/11"))
        k = tela["adicionada"]
        self.pedir("POST", "/api/marcar", {"chave": k, "status": "Aplicado", "observacao": "antes da coleta"})
        self.respostas = {"um": {"jobs": UM["jobs"] + [job(11, "&lt;p&gt;Marketplace e assinaturas.&lt;/p&gt;")]},
                          "bloq": BLOQ}
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        chaves = [v["chave"] for v in tela["vagas"]]
        self.assertNotIn(k, chaves)
        self.assertEqual(chaves.count("um:11"), 1)
        v = self.status_de(tela, "um:11")
        self.assertEqual((v["status"], v["observacao"]), ("Aplicado", "antes da coleta"))
        self.assertFalse(v["nova"])  # primeira consulta: o motor não marca nada como novo

    def test_erros_sao_recusados_sem_gravar(self):
        self.ligar()
        for corpo in [self.corpo(link="http://exemplo.invalid/x"), self.corpo(cargo=""),
                      self.corpo(empresa="Empresa Bloqueada")]:
            with self.subTest(corpo=corpo):
                codigo, resp, _ = self.pedir("POST", "/api/adicionar", corpo)
                self.assertEqual(codigo, 400)
                self.assertIn("erro", resp)
        self.assertFalse(os.path.exists(os.path.join(self.d, "fila_status.json")))
        codigo, _, _ = self.pedir("POST", "/api/adicionar", self.corpo(), tela=False)
        self.assertEqual(codigo, 403)


if __name__ == "__main__":
    unittest.main()
