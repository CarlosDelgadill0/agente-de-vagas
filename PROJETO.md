# PROJETO: andamento do Agente de Vagas

Registro de etapas, do que falta e do próximo passo. As decisões técnicas ficam no
[SPEC.md](SPEC.md); os comandos, no [README.md](README.md).

## Etapas (3 de 7 concluídas)

| # | Etapa | Status | Onde |
|---|-------|--------|------|
| 1 | Protótipo: Greenhouse → CSV de vagas de Produto (iFood, Wellhub) | concluída | `main` · `56839b4` |
| 2 | Git local e primeiro commit | concluída | `main` · `56839b4` |
| 3 | Vagas novas desde a última consulta bem-sucedida | **concluída** (2026-12-04) | `main` · `cc065b6`, `02287b3` |
| 4 | Ampliar para uma fonte nova | **próximo** | (a definir) |
| 5–7 | (a definir) | | |

## Etapa 3: situação

**Feito**
- Referência por fonte em `estado_vagas.json`. A primeira execução não marca nada como
  novo. A comparação é por empresa + ID. Uma fonte que falha preserva a referência dela.
- **Proteção contra retorno vazio** (ajuste de 2026-12-04): se uma fonte que tinha vagas
  responde com zero, o app mostra `[AVISO]`, preserva a última lista válida e sai com
  código 1. Na volta ao normal, nenhuma vaga antiga é anunciada como nova.

- A leitura da referência passou a aceitar o BOM que o PowerShell 5.1 grava. Sem isso, o
  passo 4 do roteiro de validação parava com "referência inválida".
- O roteiro "Validar a etapa 3" do README foi executado de ponta a ponta numa pasta
  temporária: a vaga simulada (iFood 8305897002, Group Product Manager) apareceu como
  nova.

**Resultado da suíte (2026-12-04, Python 3.12.10, branch `feat/vagas-novas`)**
- `python -m unittest -v`: **25 testes, todos OK** (0.06 s).
- Novos nesta rodada:
  - `test_retorno_vazio_preserva_referencia_e_volta_sem_novas` (vagas → zero → mesmas
    vagas).
  - `test_fonte_sem_vagas_desde_o_inicio_nao_gera_aviso`.
- Antes do ajuste, duas consultas reais seguidas (com referência temporária): 83 vagas no
  iFood e 75 no Wellhub; 1ª consulta = referência; 2ª = 0 novas.

**Falta**
- [x] Proteger o retorno vazio.
- [x] Carlos rodar a validação manual (ver README, "Validar a etapa 3"). Feita em
      2026-12-04 no terminal do app: 25 testes OK; 1ª consulta = referência (83 iFood,
      75 Wellhub); 2ª = 0 novas; vaga simulada (iFood 8305897002) apareceu como nova no
      relatório e no CSV; arquivos de teste removidos.
- [x] Commit do ajuste no `feat/vagas-novas`.
- [x] Juntar `feat/vagas-novas` ao `main` (fast-forward até `02287b3`; 25 testes OK no
      `main`) e marcar a etapa 3 como concluída.

**Fora de escopo por decisão (uso manual)**
- Execuções simultâneas gravando a referência ao mesmo tempo.
- A mesma vaga republicada com outro ID (aparece como nova).

## Próximo

Etapa 4: ampliar para uma fonte nova. A etapa 3 já está fechada no `main`.
