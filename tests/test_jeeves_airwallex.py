"""Etapa 8: Jeeves (Lever) e Airwallex (Ashby) e a seção recolhida "Fora do Brasil".

Dados FICTÍCIOS (sem rede), arquivos temporários, servidor em 127.0.0.1 numa porta livre.
A seção só organiza a tela: status, motivo, histórico, vetos, ordem e CSV não mudam.
"""

import hashlib
import os
import threading
import unittest
import urllib.error

import aderencia
import agente_vagas
import fila
import servidor
from tests.test_aderencia import CRITERIOS
from tests.test_agente import buscar_falso
from tests.test_ashby import vaga_ashby
from tests.test_resumo import BLOQ, FONTES, UM
from tests.test_servidor import BaseServidor

POR_CHAVE = {f.chave: f for f in agente_vagas.FONTES}
JEEVES = POR_CHAVE["lever:tryjeeves"]
AIRWALLEX = POR_CHAVE["ashby:airwallex"]
DESC = "Evoluir o marketplace e as assinaturas."


def lever(n, titulo, local, tipo):
    return {"id": f"cccccccc-0000-4000-8000-00000000000{n}", "text": titulo,
            "categories": {"location": local, "allLocations": [local]}, "workplaceType": tipo,
            "hostedUrl": f"https://exemplo.invalid/jeeves/{n}", "descriptionPlain": DESC}


RESP_JEEVES = [
    lever(1, "Senior Product Manager - Credit", "São Paulo", "remote"),   # remoto confirmado
    lever(2, "Head of Product", "Mexico City", "hybrid"),                 # fora do Brasil
    lever(3, "Senior Product Manager - Credit", "Argentina", "remote"),   # a confirmar
]
RESP_AIRWALLEX = {"jobs": [
    vaga_ashby(1, "Senior Product Manager, LATAM", "BZ - Sao Paulo", "Hybrid"),       # local no Brasil
    vaga_ashby(2, "Staff Product Manager, Payments", "US - San Francisco", "Hybrid"),  # fora
    vaga_ashby(3, "Product Lead, Agentic Payments", "UK - London", None,              # a confirmar
               secondaryLocations=[{"location": "NL - Amsterdam"}]),
]}
NOVAS = FONTES + [JEEVES, AIRWALLEX]


def k_jeeves(n):
    return f"lever:tryjeeves:cccccccc-0000-4000-8000-00000000000{n}"


def k_air(n):
    return f"ashby:airwallex:bbbbbbbb-0000-4000-8000-00000000000{n}"


class TestCadastro(unittest.TestCase):
    def test_duas_linhas_com_conectores_existentes(self):
        self.assertEqual((JEEVES.plataforma, JEEVES.slug), ("lever", "tryjeeves"))
        self.assertEqual(JEEVES.url, "https://api.lever.co/v0/postings/tryjeeves?mode=json")
        self.assertEqual((AIRWALLEX.plataforma, AIRWALLEX.slug), ("ashby", "airwallex"))
        self.assertEqual(AIRWALLEX.url, "https://api.ashbyhq.com/posting-api/job-board/airwallex")
        self.assertEqual([f.chave for f in agente_vagas.FONTES[:8]],
                         ["ifoodcarreiras", "gympass", "lever:ciandt", "ashby:nubank", "greenhouse:vtex",
                          "greenhouse:quintoandar", "greenhouse:ebanx", "greenhouse:jusbrasil"])


class TestForaDoBrasilNaTela(BaseServidor):
    def setUp(self):
        super().setUp()
        self.respostas = {"um": UM, "bloq": BLOQ, JEEVES.chave: RESP_JEEVES,
                          AIRWALLEX.chave: RESP_AIRWALLEX}

    def ligar(self):  # igual ao da BaseServidor, mas com Jeeves e Airwallex nas fontes
        self.app = servidor.App(self.d, CRITERIOS, buscar=lambda f: buscar_falso(self.respostas)(f),
                                fontes=NOVAS, relogio=lambda: self.agora)
        self.srv = servidor.criar_servidor(self.app, porta=0)
        self.porta = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def test_primeira_consulta_agrupa_sem_virar_nova_nem_descartar(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        por = {v["chave"]: v for v in tela["vagas"]}
        self.assertEqual(por[k_jeeves(1)]["grupo_local"], "remoto_brasil")
        self.assertEqual(por[k_jeeves(2)]["grupo_local"], "fora_do_brasil")
        self.assertEqual(por[k_jeeves(3)]["grupo_local"], "a_confirmar")
        self.assertEqual(por[k_air(1)]["grupo_local"], "local_brasil")
        self.assertEqual(por[k_air(2)]["grupo_local"], "fora_do_brasil")
        self.assertEqual(por[k_air(3)]["grupo_local"], "a_confirmar")
        for k in (k_jeeves(1), k_jeeves(2), k_jeeves(3), k_air(1), k_air(2), k_air(3)):
            self.assertEqual((por[k]["status"], por[k]["nova"]), (fila.A_REVISAR, False))
        # As contagens por status contam tudo, inclusive o que está recolhido.
        self.assertEqual(tela["contagens"]["A revisar"], len(tela["vagas"]))

    def test_grupo_nao_e_gravado_e_a_tela_nao_altera_o_arquivo(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        antes = hashlib.sha256(self.ler("fila_status.json")).hexdigest()
        for _ in range(2):
            self.pedir("GET", "/api/fila")
        self.assertEqual(hashlib.sha256(self.ler("fila_status.json")).hexdigest(), antes)
        gravada = fila.carregar(os.path.join(self.d, "fila_status.json"))
        self.assertFalse(any("grupo_local" in v for v in gravada["vagas"].values()))

    def test_vaga_recolhida_mantem_status_motivo_e_pode_ser_marcada(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": k_air(2), "status": "Descartado", "observacao": "SF",
                                           "motivo": fila.MOTIVOS_DESCARTE[1]})
        self.agora = "2026-12-08T08:00:00-03:00"
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, k_air(2))
        self.assertEqual((v["status"], v["observacao"], v["motivo_descarte"], v["grupo_local"]),
                         ("Descartado", "SF", fila.MOTIVOS_DESCARTE[1], "fora_do_brasil"))
        codigo, tela, _ = self.pedir("POST", "/api/marcar", {"chave": k_jeeves(2), "status": "Aplicado",
                                                             "observacao": ""})
        self.assertEqual((codigo, self.status_de(tela, k_jeeves(2))["status"]), (200, "Aplicado"))

    def test_ordem_e_vetos_nao_mudam_com_o_grupo(self):
        self.ligar()
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        ordens = [v["ordem"] for v in tela["vagas"] if v["situacao_busca"] == "presente"]
        self.assertEqual(ordens, sorted(ordens))  # mesma ordem de preparo, recolhidas incluídas
        self.assertNotIn("bloq:50", {v["chave"] for v in tela["vagas"]})  # vetada continua fora

    def test_falha_da_airwallex_preserva_a_dela_e_a_jeeves_roda(self):
        self.ligar()
        self.pedir("POST", "/api/atualizar", {})
        self.pedir("POST", "/api/marcar", {"chave": k_air(1), "status": "Aplicado", "observacao": ""})
        self.respostas[AIRWALLEX.chave] = urllib.error.HTTPError("u", 500, "Erro", None, None)
        self.respostas[JEEVES.chave] = RESP_JEEVES + [lever(4, "Lead Product Manager", "São Paulo", "hybrid")]
        self.agora = "2026-12-08T08:00:00-03:00"
        _, tela, _ = self.pedir("POST", "/api/atualizar", {})
        v = self.status_de(tela, k_air(1))
        self.assertEqual((v["status"], v["situacao_busca"]), ("Aplicado", "fonte_falhou"))
        self.assertEqual([p["empresa"] for p in tela["ultima_busca"]["problemas"]], ["Airwallex"])
        self.assertEqual([x["chave"] for x in tela["vagas"] if x["nova"]], [k_jeeves(4)])

    def test_pagina_tem_a_secao_recolhida_com_contagem(self):
        self.ligar()
        _, html, _ = self.pedir("GET", "/")
        self.assertIn('<details id="fora">', html)       # recolhida (sem "open")
        self.assertIn("Fora do Brasil (", html)
        self.assertIn("fora_do_brasil", html)


class TestCsvNaoMuda(BaseServidor):
    def test_csv_sem_coluna_nova_e_com_todas_as_vagas(self):
        # O grupo de localização vive só na tela: o CSV tem as mesmas colunas de antes e
        # continua trazendo as vagas que a tela recolhe.
        respostas = {"um": UM, "bloq": BLOQ, JEEVES.chave: RESP_JEEVES, AIRWALLEX.chave: RESP_AIRWALLEX}
        csv_ = os.path.join(self.d, "v.csv")
        agente_vagas.executar(os.path.join(self.d, "estado.json"), csv_, CRITERIOS,
                              buscar_falso(respostas), NOVAS, self.agora)
        with open(csv_, encoding="utf-8-sig") as f:
            linhas = f.read().splitlines()
        self.assertEqual(linhas[0].split(","), agente_vagas.COLUNAS + aderencia.COLUNAS_ADERENCIA)
        self.assertTrue(any("US - San Francisco" in l for l in linhas))
        self.assertTrue(any("Mexico City" in l for l in linhas))


if __name__ == "__main__":
    unittest.main()
