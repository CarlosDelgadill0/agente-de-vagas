"""Etapa 8: regra de localização da tela (localizacao.grupo), com casos fictícios.

Só é recolhido ("fora do Brasil") o que é claramente incompatível. Falta de informação
nunca esconde vaga. Remoto fora do Brasil nunca é recolhido nesta versão: os campos atuais
não dizem com segurança se a contratação se restringe a um país.
"""

import unittest

from localizacao import A_CONFIRMAR, FORA, LOCAL_BRASIL, REMOTO_BRASIL, grupo


class TestGrupoLocal(unittest.TestCase):
    def verificar(self, casos):
        for (loc, mod), esperado in casos.items():
            with self.subTest(localidade=loc, modalidade=mod):
                self.assertEqual(grupo(loc, mod), esperado)

    def test_casos_pedidos(self):
        self.verificar({
            ("Remote - US only", "remoto"): A_CONFIRMAR,       # remoto apenas nos EUA
            ("Remoto apenas nos EUA", None): A_CONFIRMAR,
            ("Buenos Aires | Remote", None): A_CONFIRMAR,
            ("Mexico City; São Paulo", "híbrido"): LOCAL_BRASIL,  # misto com Brasil
            ("Itajubá", "presencial"): A_CONFIRMAR,            # cidade desconhecida
        })

    def test_brasil_presencial_hibrido_ou_sem_modalidade(self):
        self.verificar({
            ("Curitiba or São Paulo | Hybrid", None): LOCAL_BRASIL,
            ("Curitiba | On-site", ""): LOCAL_BRASIL,
            ("Brasil", ""): LOCAL_BRASIL,
            ("BZ - Sao Paulo", "híbrido"): LOCAL_BRASIL,
            ("Osasco", ""): LOCAL_BRASIL,
        })

    def test_remoto_com_brasil_confirmado(self):
        self.verificar({
            ("São Paulo", "remoto"): REMOTO_BRASIL,
            ("Colombia [Remote]; Chile; Brazil", "remoto"): REMOTO_BRASIL,
            ("Brazil (Remote)", None): REMOTO_BRASIL,
        })

    def test_remoto_fora_do_brasil_fica_a_confirmar(self):
        self.verificar({
            ("Remoto", None): A_CONFIRMAR,                   # sem país
            ("United States", "remoto"): A_CONFIRMAR,        # um país só
            ("Germany; Portugal; Spain", "remoto"): A_CONFIRMAR,  # lista, sozinha, não prova restrição
        })

    def test_so_recolhe_presencial_ou_hibrido_claramente_no_exterior(self):
        self.verificar({
            ("Johannesburg | Hybrid", None): FORA,
            ("US - San Francisco", "híbrido"): FORA,
            ("SG - Singapore", "presencial"): FORA,
            ("Ciudad de México", "presencial"): FORA,
            ("Mexico City; Bogota", "híbrido"): FORA,
        })

    def test_falta_de_informacao_nunca_recolhe(self):
        self.verificar({
            ("Singapore", None): A_CONFIRMAR,                # modalidade não declarada
            ("UK - London; NL - Amsterdam", ""): A_CONFIRMAR,
            ("Bogota; Cidade Inventada", "híbrido"): A_CONFIRMAR,  # um local desconhecido
            ("", None): A_CONFIRMAR,
            (None, None): A_CONFIRMAR,
        })


if __name__ == "__main__":
    unittest.main()
