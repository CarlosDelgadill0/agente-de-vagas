import unittest

from regras import deduplicar, eh_remoto_explicito, eh_vaga_de_produto


class TestFiltroProduto(unittest.TestCase):
    DEVEM_PASSAR = [
        # Inglês, várias senioridades
        "Product Manager",
        "Senior Product Manager",
        "Sr. Product Manager - Payments",
        "Staff Product Manager",
        "Group Product Manager",
        "Principal Product Manager, Logistics",
        "Associate Product Manager",
        "Technical Product Manager",
        "Product Manager II",
        "Lead Product Manager",
        "Product Owner",
        "Product Lead - Growth",
        "Head of Product",
        "Director of Product Management",
        "Director, Product Management",
        "VP Product",
        "PRODUCT MANANGER SPECIALIST | ADVOLVE",  # typo real visto no iFood
        "Product Manager Specialist - Adquirência",
        # Português, com e sem acento
        "Gerente de Produto",
        "Gerente de Produto Sênior",
        "Gerente Sênior de Produto",
        "Gerente Sr de Produtos",
        "Coordenadora de Produto",
        "Head de Produto",
        "Líder de Produto",
        "Diretor de Produto",
        "PESSOA GERENTE DE PRODUTO",
    ]

    NAO_DEVEM_PASSAR = [
        "Product Designer",
        "Senior Product Designer",
        "Product Marketing Manager",
        "Product Analyst",
        "Analista de Produto",
        "Software Engineer, Product",
        "Engenheiro de Software",
        "Data Scientist",
        "Project Manager",
        "Gerente de Projetos",
        "Designer de Produto",
        "Production Manager",
        "Head of Product Design",
        "Analista Sênior de Gestão | Soluções e Produtos Digitais",
        "Enterprise Account Executive – Produtos Logísticos (LaaS)",
        "Director of Product Marketing",
        "",
    ]

    def test_titulos_de_produto(self):
        for t in self.DEVEM_PASSAR:
            with self.subTest(titulo=t):
                self.assertTrue(eh_vaga_de_produto(t))

    def test_titulos_fora_de_produto(self):
        for t in self.NAO_DEVEM_PASSAR:
            with self.subTest(titulo=t):
                self.assertFalse(eh_vaga_de_produto(t))


class TestRemoto(unittest.TestCase):
    def test_brasil_nao_e_remoto(self):
        for loc in ["Brasil", "Brazil", "São Paulo, Brasil", "Osasco - SP, Brazil", "", None]:
            with self.subTest(loc=loc):
                self.assertFalse(eh_remoto_explicito(loc))

    def test_remoto_explicito(self):
        for loc in ["Remote", "Remote - Brazil", "Brasil (Remoto)", "Home Office", "LATAM - Remote"]:
            with self.subTest(loc=loc):
                self.assertTrue(eh_remoto_explicito(loc))


def vaga(empresa, id_, cargo="Product Manager"):
    return {"empresa": empresa, "id": id_, "cargo": cargo, "localidade": "Brasil", "link": "x"}


class TestDeduplicacao(unittest.TestCase):
    def test_remove_duplicata_mesma_empresa_e_id(self):
        unicas, removidas = deduplicar([vaga("iFood", 1, "A"), vaga("iFood", 1, "B")])
        self.assertEqual(removidas, 1)
        self.assertEqual([v["cargo"] for v in unicas], ["A"])  # mantém a primeira

    def test_mesmo_id_em_empresas_diferentes_nao_e_duplicata(self):
        unicas, removidas = deduplicar([vaga("iFood", 1), vaga("Wellhub", 1)])
        self.assertEqual(removidas, 0)
        self.assertEqual(len(unicas), 2)

    def test_id_numero_e_texto_sao_a_mesma_vaga(self):
        _, removidas = deduplicar([vaga("iFood", 123), vaga("iFood", "123")])
        self.assertEqual(removidas, 1)

    def test_preserva_ordem(self):
        unicas, _ = deduplicar([vaga("iFood", 3), vaga("iFood", 1), vaga("iFood", 3), vaga("iFood", 2)])
        self.assertEqual([v["id"] for v in unicas], [3, 1, 2])


if __name__ == "__main__":
    unittest.main()
