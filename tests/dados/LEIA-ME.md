# Dados fixos de teste

Respostas fictícias, no formato real de cada API, para os testes rodarem sem rede.

- `greenhouse_ifood.json`, `greenhouse_wellhub.json`: respostas do Greenhouse.
- `lever_ciandt.json`: resposta do Lever (CI&T), cobrindo `workplaceType` remote, hybrid,
  onsite, unspecified, ausente, várias localidades e uma vaga sem link.
- `estado_anterior.json`: referência de iFood e Wellhub "de ontem" (2026-12-04 09:00).

## `antes/`: gabarito do Greenhouse antes do conector Lever

Gerado em 2026-12-04 com o código do `main` no commit **`ee5df8b`**, sem nenhuma
alteração, usando os arquivos acima e o horário fixo `2026-12-05T09:00:00-03:00`.

- `sucesso_*`: iFood e Wellhub respondem.
- `falha_wellhub_*`: o Wellhub responde HTTP 503.

Cada cenário tem `_saida.txt` (código de saída, relatório e lista de novas), `_vagas.csv`
e `_estado.json`. O teste `tests/test_lever.py::TestGreenhouseAntesDepois` roda o código
atual com os **mesmos dados** e exige saída idêntica. A única diferença permitida é a
coluna `modalidade` no fim do CSV, vazia no Greenhouse.

Não edite estes arquivos à mão. Se uma mudança futura alterar de propósito a saída do
Greenhouse, gere o gabarito de novo e explique o porquê no PROJETO.md.
