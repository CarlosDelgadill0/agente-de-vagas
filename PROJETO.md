# PROJETO: andamento do Agente de Vagas

Registro de etapas, do que falta e do próximo passo. As decisões técnicas ficam no
[SPEC.md](SPEC.md); os comandos, no [README.md](README.md).

## Etapas (7 de 8 concluídas)

| # | Etapa | Status | Onde |
|---|-------|--------|------|
| 1 | Protótipo: Greenhouse → CSV de vagas de Produto (iFood, Wellhub) | concluída | `main` · `56839b4` |
| 2 | Git local e primeiro commit | concluída | `main` · `56839b4` |
| 3 | Vagas novas desde a última consulta bem-sucedida | **concluída** (2026-12-04) | `main` · `cc065b6`, `02287b3` |
| 4 | Ampliar a cobertura: conector Lever, piloto CI&T | **concluída** (2026-12-04) | `main` · `d6c4e81` |
| 5 | Priorizar por aderência: separar "é vaga de Produto" de "vale minha candidatura" | **concluída** (2026-12-04; teste de utilidade 3 cancelado) | `main` · `cb07359`, `f25335e` |
| 6 | Preparar para uso diário: resumo local com até 5 vagas para preparar | **concluída** (2026-12-04) | `main` · `16bbda4` |
| 7 | Usar e refinar: fila de vagas numa tela local | **concluída** (2026-12-04) | `main` · `3792633`, `6095bd4` |
| 8 | Aumentar a cobertura de vagas, começando pelo Nubank | **em andamento** (8A concluída; pesquisa 8B concluída; VTEX e QuintoAndar cadastrados; EBANX e Jusbrasil cadastrados; Jeeves, Airwallex e seção "Fora do Brasil" concluídos; cobertura das 24 empresas da matriz mapeada, sem fonte nova; "Adicionar vaga por link" concluído; InHire analisado, sem integração; descoberta ampla e conector SmartRecruiters concluídos; status "Em espera" concluído) | `main` · `59e494e` (8A), `1c7e172` (8B + VTEX/QuintoAndar), `bc76c65` (EBANX/Jusbrasil), `d601704` (Jeeves/Airwallex + "Fora do Brasil"), `23ca8e4` (cobertura da matriz), `9a9dfdb` (vaga por link), `794b2b9` (descoberta ampla + SmartRecruiters), `f279dcc` (Em espera) |

## Etapa 4: situação

**O que a etapa 4 prova (e o que não prova):** o app recebe um segundo portal sem quebrar
o primeiro. Ela **não** significa que já cobrimos todas as empresas-alvo: Nubank (Ashby)
e Boticário (Gupy) continuam de fora.

**Por que Lever + CI&T primeiro:** a API de postings é pública e só de leitura, e traz
título, localidade, link e modalidade (`workplaceType`). Ashby (Nubank) fica na fila. A
Gupy (Boticário) exige um token da conta da empresa, então não começamos por ela.

**Feito (2026-12-04)**
- `conectores.py`: o Greenhouse foi extraído sem mudar o comportamento, e o conector Lever
  foi criado. Filtro, deduplicação, CSV e vagas novas não mudaram.
- CI&T entrou como fonte `lever:ciandt`. iFood e Wellhub mantêm as chaves antigas da
  referência: não são reiniciados e avançam quando a própria fonte responde.
- Nova coluna `modalidade` no fim do CSV (vazia no Greenhouse). `remoto_explicito` usa a
  modalidade quando a fonte a declara. "Brazil" sozinho continua `não declarado`.
- O filtro de Produto **não** mudou.

**Teste 1: "não quebrou o antigo" (dados fixos, sem rede)**
- Gabarito gerado com o código do `ee5df8b`, sem alterações, a partir dos dados de
  `tests/dados/` (cenários: sucesso, e Wellhub com HTTP 503).
- O código novo, com os **mesmos dados**, produz relatório, lista de novas, referência e
  CSV idênticos. A única diferença é a coluna `modalidade` vazia no fim do CSV.
- Suíte: **44 testes, todos OK** (25 antigos sem mudar nenhuma verificação + 19 novos em
  `tests/test_lever.py`).
  - Gabarito antes/depois do Greenhouse (2).
  - Referências antigas com a CI&T junto: não reiniciam, avançam e são preservadas na
    falha (3).
  - Falha isolada da CI&T: HTTP 500, rede, formato inesperado, falha com referência e
    retorno vazio (5).
  - Mapeamento do Lever e regra de remoto (9).

**Teste 2: "o novo funciona" (ao vivo, arquivos temporários, 2026-12-04 13:25)**
- 1ª consulta: iFood 83 / 5 de Produto, Wellhub 75 / 3, CI&T 104 / 1. As três com
  "referência inicial salva". Código 0.
- 2ª consulta: as três "comparado com a consulta de 13:25", 0 novas. Código 0.
- Vaga da CI&T no CSV, conferida no portal oficial:

  | CSV | Portal oficial | Bate? |
  |---|---|---|
  | `[Job -  32762] Data Product Manager, Brazil` | `[Job - 32762] Data Product Manager, Brazil` | sim (ver diferença 1) |
  | `https://jobs.lever.co/ciandt/b79eb96a-f11e-4c59-9d5d-48b582557486` | o mesmo link abre essa vaga | sim |
  | modalidade `remoto`, `remoto_explicito = sim` | página da vaga: "Remote" | sim |
  | localidade `Brazil` | "Brazil" | sim |

**Diferenças observadas entre o CSV e o portal (sem mudar o filtro)**
1. **Espaço duplo no título:** a API devolve `[Job -  32762]` com dois espaços; o portal
   mostra um, porque o HTML junta espaços. É a mesma vaga, e o filtro não é afetado.
2. **O portal com `?location=Brazil` lista 77 vagas de todas as áreas.** O CSV traz só as
   de Produto: 1. Outras duas com "Product/Owner" no título aparecem no portal e ficam
   fora pela regra do filtro (decisão 3 do SPEC): `Senior BA / Product Solution Lead` e
   `AI Governance Owner`.
3. **O filtro de localização do portal olha `allLocations`, e não só a localidade
   principal.** 77 vagas têm "Brazil" em `allLocations`; 75 têm `location = Brazil`. A
   suposição do plano ("só a localidade exatamente igual a Brazil") estava errada.
   Exemplo: `Senior Data Engineer … Campinas` tem `Campinas, SP; Brazil` e aparece no
   portal. Como o CSV usa `allLocations`, a localidade dele mostra as mesmas cidades.
4. **O CSV não filtra por país** (igual ao iFood/Wellhub). Uma vaga de Produto só em
   "London" ou "Colombia" apareceria no CSV, mas não no portal filtrado. Hoje não existe
   nenhuma.
5. `Product Analyst, São Paulo` existe na API, mas fica fora do CSV pelo filtro e fora do
   portal filtrado, porque a localidade dela é só "São Paulo, SP".

**Falta**
- [x] Validação reduzida combinada com a pessoa (2026-12-04):
      `python -m unittest discover -s tests -v` → **Ran 44 tests, OK**. A linha
      `Data Product Manager` do CSV foi conferida com a página oficial: mesmo link/UUID
      `b79eb96a-…`, mesmo título, localidade "Brazil" e "Remote" = modalidade `remoto`.
- [x] `tests/dados/` conferido: só exemplos (5 + LEIA-ME) e gabaritos (`antes/`, 6), sem
      CSV de execução, estado real, IDs reais ou credenciais.
- [x] Commit no `feat/conector-lever`.
- [x] Juntar ao `main` (fast-forward até `d6c4e81`), rodar os testes lá
      (`python -m unittest discover -s tests -v` → Ran 44 tests, OK) e marcar a etapa 4
      (piloto Lever) como concluída. Commit do conector no `main`: `d6c4e81`; registro
      no PROJETO.md: `ad6c0ca`. Reconfirmado depois: `merge --ff-only` → "Already up to
      date" (sem divergência) e 44 testes OK de novo. O branch `feat/conector-lever` foi
      mantido.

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
- [x] A pessoa rodar a validação manual (ver README, "Validar a etapa 3"). Feita em
      2026-12-04 no terminal do app: 25 testes OK; 1ª consulta = referência (83 iFood,
      75 Wellhub); 2ª = 0 novas; vaga simulada (iFood 8305897002) apareceu como nova no
      relatório e no CSV; arquivos de teste removidos.
- [x] Commit do ajuste no `feat/vagas-novas`.
- [x] Juntar `feat/vagas-novas` ao `main` (fast-forward até `02287b3`; 25 testes OK no
      `main`) e marcar a etapa 3 como concluída.

**Fora de escopo por decisão (uso manual)**
- Execuções simultâneas gravando a referência ao mesmo tempo.
- A mesma vaga republicada com outro ID (aparece como nova).

## Etapa 5: situação

**Etapa 5: priorizar por aderência (concluída em 2026-12-04; teste de utilidade 3
cancelado, como na tabela).** A regra v1 foi substituída pela v2
depois do Teste 1, que coincidiu na ordem (3 de 3) mas divergiu nos motivos. A v2 separa
duas perguntas: "vale candidatar?" (descarta só por limite confirmado pela pessoa ou por
núcleo do trabalho muito distante; o que não está claro fica "a confirmar") e "qual
preparar primeiro?" (força da candidatura com evidência, com bônus que não vetam). Os
limites e critérios pessoais ficam em `perfil/`, fora do Git.

- [x] Regra v2 aprovada (2026-12-04).
- [x] Plano de implementação aprovado, com ajustes: pendência ≠ "não"; salário só com valor
      comparável; evidências qualitativas, um sinal por domínio; calibração ≠ utilidade.
- [x] Implementação no `feat/aderencia` (sem commit): `aderencia.py`, `--criterios`,
      descrição na mesma consulta (Greenhouse `content=true`; Lever já mandava).
- [x] Suíte: **73 testes OK**.
  - Os 44 antigos não mudaram nenhuma linha.
  - 29 novos em `tests/test_aderencia.py`, com dados fictícios.
  - Um deles é a calibração pessoal: ele lê `perfil/`, é pulado sem ela e reproduziu a
    ordem de preparo esperada sem empate.
- **Gabarito:** nenhuma coluna nova muda o gabarito de `tests/dados/antes/`, porque as 6
  colunas de aderência (`vale_candidatar`, `pendencias`, `forca`, `evidencias`, `bonus`,
  `ordem_preparo`) só aparecem com `--criterios`.
- [x] Teste de utilidade 1 (2026-12-04): 2 vagas avulsas, fora da calibração, avaliadas com
      a regra v2 sem recalibrar. A saída foi lacrada (SHA-256) antes das escolhas da pessoa.
  - Ordem divergiu: a regra pôs em 1º uma vaga que a pessoa descarta.
  - Motivos: (1) empresa em que a pessoa não pode trabalhar; (2) vaga focada em dados
    marcada como `alta`; (3) um bônus que a pessoa considera requisito comum.
  - Um sinal de "integrações" foi falso positivo ("seamless integration").
- [x] Refinamentos aprovados pela pessoa e implementados: `empresas_bloqueadas` (decisão
      30), `tetos_de_forca` (31, ex.: foco em dados → no máximo `média`), bônus definidos só
      pelos critérios (32).
  - Com eles, as 2 vagas avulsas batem com a escolha da pessoa.
- [x] **Empate na calibração resolvido:** sem aquele bônus, 2 das 3 vagas empatavam. A
      pessoa aprovou a ordem de preferência entre empresas como último desempate
      (decisão 33). A calibração voltou a reproduzir a ordem esperada, sem empate.
- [x] Bloqueio passou a valer só para a **contratante** (decisão 30). Citada como cliente,
      parceira ou projeto de outra empresa: não bloqueia. Contratante incerta: pendência
      "contratante a confirmar", sem excluir. Os casos com os nomes reais ficam em `perfil/`;
      os testes do repositório usam nomes fictícios.
- [x] Suíte: **87 testes OK**. Numa cópia sem `perfil/`: 87, com 2 pulados (calibração e
      casos pessoais de contratante).
- [x] Commit no `feat/aderencia` (`cb07359`). Juntado ao `main` por fast-forward
      (`e6af513` → `cb07359`, sem divergência). No `main`:
      `python -m unittest discover -s tests -v` → **Ran 87 tests, OK**, sem pulados. O branch
      `feat/aderencia` foi mantido.
- [x] Teste de utilidade 2 (2026-12-04): 2 vagas nunca avaliadas. A saída foi lacrada às
      cegas (SHA-256 conferido antes de abrir).
  - Só "vale candidatar" bateu (as duas sim). Força e ordem divergiram: a regra deu alta e
    baixa, e a pessoa viu as duas parelhas, nenhuma alta.
  - Causas:
    - falso positivo em texto de benefícios;
    - domínios do CV incompletos;
    - a regra não enxergava as lacunas da pessoa.
- [x] Nova abordagem, decidida pela pessoa: **matriz de habilidades**.
  - 41 habilidades extraídas de 11 descritivos, com nota de 1 a 5 dada pela pessoa (em
    `perfil/`).
  - Implementada no `feat/matriz-habilidades` (SPEC v0.5, decisões 34–36):
    - seções do anúncio, com benefícios e institucional ignorados;
    - forte exigida soma um sinal;
    - lacuna exigida limita a força a `média`;
    - sinais do CV vêm antes na ordem;
    - empresa continua só como último desempate.
  - A pessoa aceitou as novas ordens esperadas da calibração: B > C > A e, no teste 2,
    Y > X (as duas `média`).
  - Suíte: **101 testes OK**.
  - Juntado ao `main` por fast-forward (`a49e9ec` → `f25335e`); 101 testes OK no `main`.
- [x] **Etapa 5 encerrada por decisão da pessoa** (2026-12-04). O teste de utilidade 3 foi
      **adiado** e depois **cancelado** (2026-12-04, ver etapa 7). Limite conhecido: a regra atual ainda
      não foi conferida com vagas que não participaram de nenhuma calibração.

## Etapa 6: preparar para uso diário (concluída)

Objetivo: numa execução manual, um resumo local e legível com até 5 vagas elegíveis para
preparar, separando as novas das já vistas. Sem agendamento, interface, fontes novas, API de
IA ou envio de candidaturas.

- [x] Plano aprovado (2026-12-04): opção `--resumo ARQUIVO` (exige `--criterios`), módulo
      `resumo.py`, arquivo de resumo fora do Git, CSV preservado.
- [x] Implementação e testes com dados fictícios (`tests/test_resumo.py`, 11 testes: primeira
      execução, zero novas com já vistas, falha parcial, vaga vetada, bloco da vaga,
      `--resumo` sem `--criterios`, CSV idêntico com ou sem resumo, nova fraca não tira já
      vista forte do top 5, seções só organizam a exibição, falha ao gravar preserva a
      referência e a vaga segue nova, falha ao gravar mantém o resumo anterior).
- [x] Revisão antes do commit (2026-12-04): o top 5 passou a sair só da ordem de preparo, e
      o resumo passou a ser gravado antes da referência (código 5 se falhar).
- [x] Validação ao vivo com arquivos temporários (2026-12-04): a 1ª execução avisou a
      referência inicial (3 fontes) e listou 5 de 9 elegíveis; a 2ª mostrou 0 novas e as 5
      já vistas; os CSVs das duas execuções ficaram idênticos. Essa validação foi feita
      antes dos ajustes da revisão; o primeiro uso real na etapa 7 confere o novo top 5.
- [x] Commit `16bbda4` no `feat/resumo-diario` e junção ao main por fast-forward
      (2026-12-04); 112 testes passando no main. O branch foi mantido.

## Etapa 7: usar e refinar (concluída)

**Fila de vagas numa tela local.** Como a pessoa se candidata a todas as elegíveis, o que
importa é a fila estar completa e guardar o que já foi feito, mais do que lapidar o top 5.
O plano da fila em CSV editável no Excel foi trocado, antes de qualquer código, por uma
tela web local (nada dele tinha sido implementado; as regras foram reaproveitadas).

- [x] Plano aprovado (2026-12-04): `servidor.py` + `web/index.html` + `fila.py`, motor
      extraído em `agente_vagas.executar()`, marcações em `fila_status.json` (fora do Git),
      só biblioteca padrão, nada para instalar.
- [x] Implementação no `feat/fila-web` e testes com dados fictícios: `tests/test_fila.py`
      (19) e `tests/test_servidor.py` (11, por HTTP de verdade em 127.0.0.1). Os 112 testes
      anteriores passam sem mudar nenhuma verificação.
- [x] Validação ao vivo numa pasta temporária, com uma cópia do CSV real (2026-12-04):
      abriu com as 9 elegíveis como `A revisar`; uma vaga marcada (então "Candidatado") com
      observação; servidor desligado e religado: marcação mantida; "Atualizar vagas" com as
      3 fontes reais: busca completa, aviso de primeira consulta, marcação mantida.
- [x] Ajustes visuais pedidos pela pessoa (2026-12-04): modo escuro sempre; vagas em
      cartões separados; força como `Alta`/`Média`/`Baixa`; "Por que" e "A confirmar" em
      "Ver detalhes", com título e um item por linha; caixa de observação removida e status
      salvo ao trocar; "Candidatado" renomeado para "Aplicado" (fila antiga é migrada).
- [x] Tela aprovada pela pessoa (2026-12-04).
- [x] Commit `3792633` no `feat/fila-web` e junção ao main por fast-forward (2026-12-04);
      143 testes passando no main. O branch foi mantido.
- [x] **Motivo ao descartar** (2026-12-04, `feat/motivo-descarte`): plano aprovado com os 7
      motivos definidos pela pessoa (SPEC, decisão 54); motivo e observação opcionais, só
      no descarte; voltar para `A revisar` apaga o motivo e mantém a observação. 9 testes
      novos (152 no total). Validado numa pasta de teste: o painel aparece ao descartar, o
      cartão fica visível até salvar, e motivo e observação foram gravados.
- [x] Commit `6095bd4` no `feat/motivo-descarte` e junção ao main por fast-forward
      (2026-12-04); 152 testes passando no main. O branch foi mantido.
- [x] **Validação da pessoa com os dados reais** (2026-12-04): fila real aberta com
      `python servidor.py`; status e motivos de descarte persistiram depois de atualizar a
      busca e de reabrir a tela.
- [x] **Etapa 7 encerrada** (2026-12-04), sem mudança no ranking.
- [x] Teste de utilidade 3 (adiado na etapa 5): **cancelado** por decisão da pessoa
      (2026-12-04). Como ela se candidata a todas as elegíveis, a ordem pesa pouco.

**Anotações que ficam para depois (não bloqueiam nada)**
- **Multimercado por frase de comunicação.** A pessoa definiu o domínio (2026-12-04):
  multimercado é ter atuado com vários produtos em vários mercados, ou seja, países
  diferentes com necessidades diferentes do mesmo produto. No Wellhub Identity, o sinal
  veio de uma frase sobre se comunicar em inglês com times de outros fusos ou países, que
  fala de comunicação, não de mercados. Efeito: só a ordem (força `Alta` em vez de
  `Média`). Refinar os termos do domínio fica para quando a ordem importar.
- **Matriz de habilidades** (decisões da pessoa, 2026-12-04, aplicadas em `perfil/`, fora
  do Git): ajustes de nomes e notas de algumas habilidades e uma habilidade nova. Efeito no
  ranking ao vivo: nenhum na ordem nem na força. Suíte: 152 testes OK, com a calibração
  pessoal. Não há mais dúvidas pendentes na matriz.

### Atalho para abrir a tela (2026-12-04)

A pessoa pediu para abrir a fila sem passar pelo Claude. Agora há o `Fila de Vagas.cmd`
na pasta do projeto e um atalho para ele na Área de Trabalho (o atalho fica no computador,
fora do Git). Um segundo clique com a tela aberta só abre o navegador. Para isso o
servidor passou a usar a porta com exclusividade: no Windows, o padrão do Python deixava
um segundo servidor ocupar a mesma porta sem erro. Uma porta ocupada por outro programa
continua dando erro. Testado com o atalho real; 154 testes OK.

## Etapa 8: aumentar a cobertura (em andamento)

Como a pessoa se candidata a todas as vagas elegíveis, encontrar mais vagas tende a ajudar
mais do que mudar a ordem das que já aparecem. Boticário (Gupy) continua na fila: a API
exige token da conta da empresa.

**8A: piloto Nubank pelo Ashby (concluída em 2026-12-04; `main` · `59e494e`)**
- Conferido antes do código: a API pública (`posting-api/job-board/nubank`) responde sem
  credencial com a identificação normal do app; 98 vagas, o mesmo número do quadro
  público; o `jobUrl` abre a página oficial com título, local e modalidade iguais.
- Feito: conector Ashby em `conectores.py` e uma linha do Nubank em `FONTES`. Filtro,
  ranking, vetos, tela e status da fila não mudaram. Detalhes no SPEC (decisões 55–57).
- Testes fictícios (13 novos; 167 no total) e execução real com cópias temporárias,
  duas vezes, sem tocar nos arquivos reais: Nubank com 98 lidas, 2 de Produto, 2
  elegíveis, 2 adicionais sem duplicata, 0 marcadas como novas na primeira consulta e na
  segunda. As outras fontes seguiram "comparadas", sem novas.
- Localização compatível confirmada (Brasil, ou remoto que aceite o Brasil): **0**. As 2
  vagas são fora do Brasil (Cidade do México presencial; Bogotá híbrida). O app não filtra
  por local, então elas entram na fila; descartar é decisão da pessoa.

**8B: mapa de empresas (pesquisa concluída em 2026-12-04; nada foi integrado nela)**
- Mapa completo, com os links oficiais conferidos: [FONTES.md](FONTES.md).
- VTEX e Grupo QuintoAndar usam Greenhouse: recomendação `integrar` com o conector que já
  existe (próxima entrega).
- Loggi usa InHire: próxima candidata a um conector novo, depois de verificar o acesso
  documentado. (Reavaliado em 2026-12-07: sem acesso público documentado; fica em
  monitoramento pelo portal. Ver "Próximo".)
- Nuvemshop, Mercado Livre, Amazon, Rappi e Shopee: consulta manual por enquanto.

**VTEX e QuintoAndar (concluído em 2026-12-04; `main` · `1c7e172`; 171 testes OK no main
depois do merge)**
- Os dois quadros responderam pela API pública do Greenhouse antes do cadastro (VTEX 30
  vagas, QuintoAndar 97). Cadastro = duas linhas em `FONTES`, com chaves
  `greenhouse:vtex` e `greenhouse:quintoandar`; ranking, filtros, vetos e tela sem mudança.
- Testes fictícios (4 novos; 171 no total): primeira consulta sem "novas", status
  preservados, falha de uma fonte isolada.
- Execução real com cópias temporárias, duas vezes, arquivos reais intactos: VTEX com 1
  vaga de Produto, 1 elegível, 1 adicional sem duplicata e **1 com localização compatível
  confirmada** (Senior Product Manager, Content Management, Brasil); QuintoAndar com 0 de
  Produto. Nenhuma marcada como nova.

**Descoberta por cargo e EBANX/Jusbrasil (concluído em 2026-12-07; `main` · `bc76c65`; 175
testes OK no main depois do merge)**
- Descoberta por cargo, sem lista prévia de empresas, validada na API oficial: 5 quadros
  novos com vaga compatível (EBANX, Jusbrasil, Jeeves, Airwallex, LatamCent). Detalhes em
  [FONTES.md](FONTES.md).
- Cadastrados: EBANX (`greenhouse:ebanx`) e Jusbrasil (`greenhouse:jusbrasil`), duas linhas
  em `FONTES`; filtros, ranking, vetos, tela e status sem mudança. 175 testes OK (4 novos).
- Execução real com cópias temporárias, duas vezes, fila real intacta: 9 vagas
  adicionais, sem duplicata, nenhuma marcada como nova.
  - Local no Brasil: 4 (EBANX: Senior GPM Payments, Curitiba ou São Paulo, híbrido;
    Senior PM Financial Products, Curitiba, presencial; PM Specialist Payout, Curitiba ou
    São Paulo, presencial. Jusbrasil: Staff PM Background Check e APIs, "Brasil", sem
    modalidade). Local no Brasil não quer dizer viável: deslocamento e frequência
    presencial a confirmar.
  - A confirmar: 3 (Jusbrasil: 2 "Remoto" sem país; EBANX: PM South Cone, remoto ligado a
    Buenos Aires, sem assumir que aceita o Brasil).
  - Fora do Brasil: 2 (EBANX: Joanesburgo híbrido; Singapura).
- FONTES.md: Amazon, Google, Meta, Apple e Netflix em "monitoramento pelo portal oficial"
  (sem API pública documentada confirmada; sem scraping). Melhoria futura anotada:
  adicionar à fila uma vaga pelo link oficial.

**Jeeves, Airwallex e seção "Fora do Brasil" (concluído em 2026-12-07; `main` · `d601704`;
189 testes OK no main depois do merge)**
- Cadastro: Jeeves (`lever:tryjeeves`) e Airwallex (`ashby:airwallex`), duas linhas em
  `FONTES`. Filtros, ranking, vetos, status, histórico e CSV sem mudança.
- Tela: seção recolhida "Fora do Brasil (N)", sempre visível com a contagem. Só recolhe
  presencial ou híbrido com todos os locais claramente no exterior. Remoto fora do Brasil
  fica "a confirmar" nesta versão (os campos atuais não provam restrição de país). O
  cartão passa a mostrar a localidade. Regra em `localizacao.py`, calculada na hora de
  mostrar e nunca gravada (SPEC, decisões 61 e 62).
- 189 testes OK (14 novos), inclusive "remoto apenas nos EUA", "Buenos Aires, Remote",
  local misto com Brasil e cidade desconhecida.
- Execução real com cópias temporárias, duas vezes, fila real intacta (hash conferido);
  nenhuma vaga marcada como nova, nenhuma duplicada:
  - Jeeves, 13 adicionais: local no Brasil 2, remoto confirmado para o Brasil 1, a
    confirmar 6, recolhidas 4.
  - Airwallex, 20 adicionais: local no Brasil 1, a confirmar 1, recolhidas 18.
  - Fila inteira (cópia): 29 na lista principal e 25 recolhidas (Airwallex 18, Jeeves 4,
    Nubank 2, EBANX 1).
- Tela conferida na porta 8766 com as cópias: seção fechada com a contagem, e uma vaga
  recolhida marcada como Descartado salvou normalmente.
- **Limitação conhecida:** remoto restrito a outro país (ex.: "remoto apenas nos EUA")
  não é recolhido. Localidade e modalidade não provam com segurança a restrição de país,
  então essas vagas ficam "a confirmar" na lista principal. Recolher esse caso exige ler
  uma declaração explícita da fonte; fica para uma versão futura, se valer a pena.

**Lote InHire + Getnet (concluído em 2026-12-11; `main` · `37c94ad`, por fast-forward; 268
testes OK no main depois do merge; fila, estado e CSV reais intactos, hash conferido)**
- Antes do commit, os 8 links das vagas no Brasil foram abertos no navegador: todos levam
  ao anúncio certo, com candidatura disponível. O link da InHire foi corrigido para
  incluir o trecho do título.
- Próximo passo da pessoa: reabrir a tela e clicar em "Atualizar" na fila real. As 23
  fontes novas entram como referência inicial, sem "nova".
- A InHire documenta uma rota pública, sem autenticação, para listar as vagas publicadas de
  cada empresa. Isso reverte a análise de 2026-12-07. O conector novo fica em
  `conectores.py`, com o tenant no cabeçalho `X-Tenant` e o link oficial
  `{tenant}.inhire.app/vagas/{jobId}/{trecho-do-título}`. Detalhes no SPEC (decisão 69).
- Cadastro: Getnet (Greenhouse) e 22 empresas na InHire, incluindo as que hoje não têm vaga
  de Produto. A Semantix ficou fora porque a página dela é `internal`.
- "BR" no fim do local vira "Brasil", só no campo de local. Remoto só quando a vaga declara.
  Filtros, vetos, ranking, status e deduplicação (fonte + ID) sem mudança.
- 267 testes OK (9 novos em `tests/test_inhire.py`, com dados fictícios).
- Execução real com cópias temporárias, busca completa e arquivos reais intactos (hash
  conferido). O lote traz **10 vagas adicionais**:
  - 8 no Brasil compatíveis com a senioridade-alvo: Getnet, Alelo, Nuvemshop, Webmotors,
    Neoway, Sympla, Conta Azul e Daki;
  - 0 a confirmar;
  - 2 abaixo da senioridade-alvo: Webmotors e Avenue, ambas PM Pleno.
  Ganho por empresa no [FONTES.md](FONTES.md).
- Cobertura ao fim deste lote: 60 empresas (Greenhouse 25, InHire 22, Lever 6,
  SmartRecruiters 4, Ashby 3). Depois: ver "Lote de dezembro", abaixo.
- Fora deste lote, como combinado: a entrada automática de resultados de busca na fila. O
  fluxo vai ser desenhado depois, para só mandar à fila vagas confirmadas no portal oficial.

**Melhorias da fila (2026-12-11):** branch `feat/melhorias-fila` (SPEC decisão 70), com
331 testes OK.
- Confirmações de candidatura por e-mail viram **sugestões**; só `--confirmar` grava
  (`Aplicado` na fila ou candidatura externa). Base forte: ID ou link da vaga no e-mail.
- Mesma vaga com outro ID: descrição, equipe, escopo e local. Dúvida = "Possível
  equivalente", sem unir nem esconder.
- Situação (Nova pra mim, Já recomendada, Aplicado, Equivalente a uma já aplicada) separada da
  disponibilidade (Aberta, Encerrada, A confirmar).
- Requisitos explícitos no cartão, com o trecho e o nível: obrigatório ou desejável.
- Recusa anterior na mesma equipe: só contexto discreto.
- Encerrada só pela API oficial da plataforma. Link quebrado, erro ou bloqueio: A confirmar.
  `Aplicado`/`Reprovado` nunca viram `Descartado`.
- Entrada só de vagas confirmadas no portal oficial.

Validação com uma cópia temporária dos dados reais (busca completa e conferência de links no
portal oficial). Os hashes dos dados reais não mudaram.

Piloto de vagas remotas internacionais (só leitura): resultado no [FONTES.md](FONTES.md).

**Lote de dezembro e conector Teamtailor (2026-12-16, mesmo branch; SPEC decisão 72; 367
testes OK):**
- Cobertura: 60 → 120 empresas (Greenhouse 33, InHire 66, Lever 9, Ashby 7,
  SmartRecruiters 4, Teamtailor 2; a Swile está no Lever e no Teamtailor).
- Conector novo: feed RSS público do Teamtailor (Loft, Swile).
- Coleta em paralelo: a busca das fontes caiu de ~70 s para ~11 s.
- Validação numa cópia da fila real (hashes dos dados reais iguais antes e depois): 27 vagas
  novas, 12 no Brasil (Enter 2, Mottu 3, BRQ 3, Jeitto, Makasí, OpenFX, Remedy), os 12
  links abertos na API oficial com o mesmo título; 15 a confirmar (12 remotas
  LatAm/Américas).
- Workable fica sem conector (HTTP 429 na sondagem). Detalhes no [FONTES.md](FONTES.md).

**Teste intermitente da tela (2026-12-17, mesmo branch; SPEC decisão 46; 369 testes OK):**
o servidor recusava pedidos sem ler o corpo, e no Windows o cliente às vezes perdia a
resposta (`test_erros_sao_recusados_sem_gravar` falhava ~1 rodada em 13). Agora o corpo é
lido antes de responder, e a conexão parada é largada após 10 s.

**Requisito desejável lido como obrigatório (2026-12-17, mesmo branch; SPEC decisão 73;
373 testes OK):** a seção "Preferred" solta na linha não era reconhecida.
A força das vagas muda na próxima atualização.

**Limpeza das vagas do exterior e novas fontes (2026-12-23; SPEC decisões 74 a 76; 410 testes OK):**
- Regra nova: do exterior, só vaga remota que aceite quem mora no Brasil.
- Fila real: 54 vagas saíram (40 `A revisar`, 13 `Descartado`, 1 `Em espera`), nenhuma com
  candidatura. Cópia do estado anterior em `perfil/backups/` (fora do Git).
- 33 fontes novas, entre elas Himalayas e Jobgether: 94 vagas entraram. Total `A revisar`: 117.
- Ensaio em cópia, duas buscas seguidas: na segunda, nada entrou nem saiu.
- `lote.py` separa as próximas vagas para candidatura (SPEC decisão 76), usado pela rotina diária.

**Expansão de empresas e sites de vagas (2026-12-26; SPEC decisão 77; 445 testes OK):**
- 235 fontes novas (144 na InHire, 38 no Ashby, 29 no Greenhouse, 13 no Lever, 10 no
  Teamtailor e o agregador 4dayweek). Total: 383 empresas e 3 agregadores.
- Nomes de quadros vieram de índices públicos de endereços; cada um foi testado na API oficial.
- Ensaio com duas buscas em cópia da fila: 389 fontes responderam, 66 vagas novas para revisar,
  nenhuma repetida na segunda busca, decisões preservadas e arquivos reais intactos.
- O feed do Teamtailor passou a ser lido inteiro (antes parava em 100 vagas). A Hotmart mudou para a
  InHire. Erro passageiro de uma fonte tem uma segunda tentativa.
- Vaga que vinha de agregador e passa a vir do quadro da empresa leva junto a decisão já tomada.
- Workable segue sem conector (bloqueio por excesso de consultas). Avaliados e fora, com o
  motivo, no [FONTES.md](FONTES.md).

**Mais empresas brasileiras (2026-12-28; SPEC decisão 78; 447 testes OK):**
- 186 empresas novas (182 na InHire, 2 no Lever, 1 no Greenhouse e 1 no Ashby). Total: 569
  empresas e 3 agregadores.
- Ensaio com duas buscas em cópia da fila: as 575 fontes responderam, 13 vagas novas para revisar,
  nenhuma repetida na segunda busca, decisões preservadas e arquivos reais intactos.
- A Adzuna foi preparada e retirada sem entrar no projeto: o acesso completo é pago.

**Recusas que a rotina deixava passar (2026-12-28; SPEC decisão 67; 453 testes OK):** recusa pelo
salário, empresa da InHire com outro nome na fila e e-mail com assunto que parece propaganda.

**Segurança (2026-12-28; SPEC decisão 79):** cópia diária dos dados fora do Git e verificação
automática de segredos, dados pessoais e testes antes de publicar e no GitHub.

**Agente avaliador (2026-12-28; SPEC decisão 80; 481 testes OK):** três agentes avaliam a vaga em
etapas, medidos contra as decisões já tomadas. Piloto em 12 vagas: agente 11, app 6. Falta a pessoa
rever uma amostra do gabarito e rodar a prova.

**Portais próprios (2026-12-28; SPEC decisão 81; 511 testes OK):** Google, Uber, Mercado Livre, Coca-Cola
e FEMSA no app, só com vagas no Brasil. Apple e Meta proíbem leitura por programas, e a 99 não tem
fonte pública: seguem pelo portal. Total: 574 empresas e 3 agregadores.

**Pretensão por vaga (2026-12-29; SPEC decisão 82; 532 testes OK):** um agente pesquisa a faixa de
mercado do cargo e o `salario.py` sugere quanto pedir. Testado em 10 vagas já enviadas e incluído na
rotina do lote do dia, com a pessoa aprovando o valor de cada vaga. Desde 2026-12-31, sem faixa no
anúncio, a sugestão é o meio da faixa de mercado, não o topo.

## Próximo

A pessoa reabre a tela pelo atalho e clica em "Atualizar" na fila real (Jeeves e
Airwallex entram como referência inicial).

**Cobertura das 24 empresas da matriz (2026-12-07):** feita no branch
`feat/cobertura-matriz`. iFood e Nubank já estavam no app; para as outras 22 não
encontramos quadro oficial compatível com Greenhouse, Lever ou Ashby, então nenhuma fonte
nova entrou e o código não mudou. Itaú e
Grupo Boticário (Gupy) e Alelo (InHire) dependiam de conector novo autorizado (a Alelo foi
para monitoramento depois da análise do InHire, abaixo); as demais
ficam em monitoramento pelo portal oficial. Uber e Santander recusaram o acesso
automático à página (HTTP 406 e 403), e isso não foi contornado. Detalhes e links no
[FONTES.md](FONTES.md). O filtro de Produto não mudou (Project Manager continua fora).

**Adicionar vaga por link (2026-12-07):** concluído no `main` em `9a9dfdb`, por
fast-forward, com 204 testes OK no main (SPEC decisão 63). Link oficial, empresa e cargo digitados; o link não é aberto. Entra
como "A revisar"; aviso se o link já está na fila; veto de contratante mantido; coleta do
mesmo link vira um cartão só, sem mexer no CSV nem na detecção de vagas novas. Validado
na porta 8766 com cópias temporárias; a fila real não foi atualizada.

O recurso fica como opção, sem melhorias planejadas.

**Análise do InHire (2026-12-07):** Loggi, Alelo e Nuvemshop ficam em monitoramento pelo
portal oficial. Não encontramos acesso público documentado: a API da InHire exige login
de um usuário da empresa (credencial da empresa), e o endereço que as páginas públicas
usam não é documentado como acesso público (não foi consultado). A conferência manual
encontrou no máximo uma vaga candidata naquele momento (Alelo). Nenhum conector InHire
será feito. Detalhes no [FONTES.md](FONTES.md).

**Pausa (encerrada):** novas implementações ficaram pausadas até revisarmos a
estratégia de descoberta. A revisão foi feita em 2026-12-07: um conector serve a muitas
empresas; o trabalho é descobrir quais empresas usam cada sistema, por segmento e por cargo.

**Descoberta ampla e SmartRecruiters (2026-12-07):** concluída no `main` em `794b2b9`, por
fast-forward, com 218 testes OK no main.
- Passo A: ~280 empresas de polos de tecnologia (inclusive indústria, energia, agro e
  bancos) e busca pública por cargo; 4.615 consultas às APIs públicas; quadros
  conferidos pelo nome e pelo texto das vagas. Detalhes e descartes no FONTES.md.
- Passo B: 23 quadros novos em Greenhouse, Lever e Ashby.
- Passo C: conector SmartRecruiters (Posting API pública, só vagas no Brasil): Serasa
  Experian, Itaú Unibanco, Bosch e Wise. Workable sem quadro útil; Recruitee passa a
  exigir token da empresa.
- Validação com cópias temporárias, duas execuções: 37 fontes responderam; as 27 novas
  como referência inicial, nada marcado como novo; nenhuma marcação antiga mudou.
  Acrescentam 52 vagas elegíveis à fila (cópia): 34 com local no Brasil, 7 a confirmar
  e 11 recolhidas em "Fora do Brasil" (Decolar 10, Swile 1); as contagens incluem a
  seção recolhida.
- A fila real recebe as fontes novas no próximo "Atualizar" com a tela reaberta.

**Status "Em espera" (2026-12-07):** concluído no `main` em `f279dcc`, por fast-forward,
com 230 testes OK no main (SPEC decisão 65).
Novo status para guardar uma vaga sem descartá-la, com vínculo opcional à vaga ou à
empresa aguardada (caso Jeeves: vagas de PM em espera enquanto o Head of Product está em
andamento). Sem aviso nem reativação automática. Validado na porta 8766 com cópias
temporárias; a fila real não foi tocada. Na fila real, vale após reabrir a tela pelo atalho.

**Ideia futura (anotação):** um status "Aplicado, porém não selecionado", para registrar
candidaturas recusadas. Fica anotado para quando surgirem os primeiros casos.
