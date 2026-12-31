# SPEC: Agente de Vagas (protótipo v0.8)

## Objetivo

Gerar, pelo terminal no Windows, um CSV com as vagas abertas de **gestão de Produto** do
iFood, do Wellhub, da CI&T, do Nubank, da VTEX, do QuintoAndar, da EBANX, do Jusbrasil, da Jeeves e da Airwallex, a partir da fonte oficial de cada empresa (Greenhouse,
Lever e Ashby).

## Escopo

**Dentro**
- Fontes Greenhouse: boards `ifoodcarreiras` (iFood) e `gympass` (Wellhub).
  Endpoint: `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true`
  (público, só leitura; desde a v0.4 traz a descrição na mesma consulta).
- Fontes Lever: `ciandt` (CI&T, v0.3) e `tryjeeves` (Jeeves, etapa 8).
  Endpoint: `GET https://api.lever.co/v0/postings/ciandt?mode=json` (público, só leitura).
- Fontes Greenhouse da etapa 8: `vtex` (VTEX), `quintoandar` (QuintoAndar), `ebanx` (EBANX) e
  `jusbrasil` (Jusbrasil), no mesmo
  endpoint do Greenhouse acima.
- Fontes Ashby: `nubank` (Nubank, v0.8) e `airwallex` (Airwallex, etapa 8).
  Endpoint: `GET https://api.ashbyhq.com/posting-api/job-board/nubank` (público, só leitura).
- Saída: CSV completo com
  `nova, empresa, id_vaga, cargo, localidade, remoto_explicito, link, modalidade`.
- Filtro de títulos de Produto em PT e EN.
- Deduplicação por (empresa, ID).
- Relatório de sucesso ou falha **por fonte** e código de saída que reflete falhas.
- **Vagas novas** desde a última consulta bem-sucedida de cada fonte (v0.2).
- **Aderência v2** (v0.4, opcional com `--criterios`): "vale candidatar?" + pendências e
  ordem de preparo.
- **Resumo diário** (v0.6, opcional com `--resumo`, exige `--criterios`): texto local com
  até 5 vagas para preparar.
- **Tela local da fila** (v0.7, `python servidor.py`): todas as vagas elegíveis, com status
  e observação que você marca e que sobrevivem às buscas.

**Fora (de propósito)**
- Credenciais ou endpoints autenticados do Greenhouse (Harvest, POST de candidatura).
- Scraping do LinkedIn ou de qualquer HTML.
- Hospedagem, login, acesso de outros computadores, agendamento, banco de dados,
  notificações. A única interface é a tela local da v0.7.
- Fontes fora de `agente_vagas.FONTES` (lista e motivos em FONTES.md). Gupy, Workday e
  afins ficam de fora: sem acesso público documentado. (InHire e Teamtailor entraram
  depois: decisões 69 e 72.)
- Filtro por país ou localidade para vagas no Brasil. (Vaga do exterior passou a ter filtro:
  decisão 74.)
- Envio de candidaturas.
- IA ou qualquer API externa para ler a vaga ou o perfil: a aderência usa palavras-chave.
- O filtro de Produto continua usando só o título (a descrição serve só à aderência).

## Decisões

1. **Só biblioteca padrão** (`urllib`, `json`, `csv`, `unittest`): nada para instalar além
   do Python, e o código fica fácil de ler para quem está aprendendo.
2. **Regras separadas da rede.** `regras.py` não faz I/O. `agente_vagas.main()` recebe a
   função de busca como parâmetro, e os testes injetam respostas falsas.
3. **Filtro de Produto = gestão de produto.** Normaliza o título (minúsculas, sem acento,
   pontuação vira espaço) e procura:
   - EN: `product manager|management|owner|lead|director`; `head|director|vp of product`
     (exceto quando seguido de *design* ou *marketing*).
   - PT: `gerente|coordenador(a)|diretor(a)|head|líder` + até uma palavra + `de produto(s)`.
   - Tolera erros de digitação em "manager" (`product man\w{0,3}ger`), porque o iFood
     publicou uma vaga real como "PRODUCT MANANGER SPECIALIST".
   - A senioridade fica livre em qualquer posição: Associate, Senior, Sr., Staff,
     Principal, Group, Lead, Technical, II/III, Sênior.
   - **Ficam de fora:** Product Designer, Product Marketing Manager, Product Analyst /
     Analista de Produto, engenharia, Project Manager. Esses cargos têm "produto" no
     nome, mas não são gestão de produto. Para incluí-los, basta editar
     `PADROES_PRODUTO`.
4. **"Brasil" não é remoto.** `remoto_explicito = sim` só quando a localidade contém
   remote/remoto/remota/home office/anywhere/wfh. "Brasil", "Brazil" ou uma cidade geram
   `não declarado` (e não "não", porque a vaga pode ser híbrida e o Greenhouse não informa).
   `--somente-remoto` mantém só as vagas com `sim`.
5. **Deduplicação por (empresa, ID)**, mantendo a primeira ocorrência. O mesmo ID numérico
   em empresas diferentes **não** é duplicata. `101` e `"101"` contam como o mesmo ID.
6. **Falhas visíveis, nunca engolidas.**
   - Cada fonte é buscada isoladamente: se uma falhar, a outra continua.
   - Erros de HTTP, de rede, JSON inválido ou formato inesperado viram `[FALHA]` com o motivo.
   - Vagas sem id, título ou link são contadas como "ignoradas por dados incompletos".
   - Com falha, o relatório avisa que o CSV está INCOMPLETO e o código de saída é 1
     (parcial) ou 2 (tudo falhou).
7. **CSV em UTF-8 com BOM** (`utf-8-sig`) para o Excel no Windows mostrar os acentos.
8. **Link oficial** = `absolute_url` devolvido pela API, sem montar a URL na mão.

## Vagas novas (v0.2)

9. **Referência por fonte** em `estado_vagas.json` (local, fora do Git), com o horário da
   última consulta bem-sucedida e os IDs lidos.
10. **Guardamos os IDs de todas as vagas lidas, não só as de Produto.** "Nova" quer dizer
    "não estava no board", e não "não passou no filtro antes". Assim, ajustar o filtro não
    faz vagas antigas parecerem novas.
11. **Primeira consulta bem-sucedida de uma fonte = referência.** Nada é marcado como novo,
    nem quando a fonte só funciona pela primeira vez numa execução posterior.
12. **Comparação por (empresa, ID)**, sempre contra a última consulta *bem-sucedida* da
    própria fonte. Uma fonte que falha mantém a referência intocada. Quando volta, as vagas
    abertas no período aparecem como novas.
13. **Saídas separadas:** o CSV continua completo, com a coluna `nova` (sim/não), e a
    lista de novas de Produto sai no stdout, separada do relatório (stderr).
14. **Segurança da referência:**
    - A referência é lida antes de qualquer acesso à rede. Se estiver ilegível, o programa
      para com código 3 e não altera nada.
    - A gravação é atômica (arquivo temporário e depois `os.replace`).
    - O CSV é escrito antes da referência: se o CSV falhar (por exemplo, aberto no Excel),
      a referência não avança e as novas continuam aparecendo na próxima vez.
15. **Retorno vazio suspeito:** se uma fonte responde sem erro, mas com 0 vagas válidas,
    e a referência dela tinha vagas, o app mostra `[AVISO]`, **preserva a última lista
    válida** e trata a fonte como problema (CSV INCOMPLETO, código de saída 1 ou 2). Sem
    isso, a lista vazia viraria referência e, na volta ao normal, todas as vagas antigas
    seriam anunciadas como novas. Uma fonte cuja referência já era vazia segue normal.
    Limite conhecido: se a empresa de fato fechar todas as vagas, o aviso se repete a cada
    execução até alguma vaga abrir (ou até você apagar a referência da fonte).
16. **Vaga que sai e volta** com o mesmo ID **não** aparece como nova se estava na última
    consulta bem-sucedida. Se ficou fora dela, aparece como nova.

## Conectores e Lever (v0.3)

17. **Um conector por plataforma** (`conectores.py`). Cada conector sabe montar a URL e
    traduzir a resposta para o formato de vaga do app:
    `{empresa, id, cargo, localidade, link}`, mais `modalidade` opcional. Filtro,
    deduplicação, CSV e vagas novas não sabem de que plataforma a vaga veio.
18. **Chave da fonte na referência:** iFood e Wellhub mantêm as chaves antigas
    (`ifoodcarreiras`, `gympass`), para que a referência existente não seja reiniciada.
    A CI&T usa `lever:ciandt`; o prefixo evita colisão entre slugs de plataformas
    diferentes. Cada referência avança normalmente quando a própria fonte responde.
19. **Mapeamento do Lever:**

    | Nosso campo | Lever | Regra |
    |---|---|---|
    | `id` | `id` | UUID como texto |
    | `cargo` | `text` | título oficial intacto, inclusive o `[Job - N]` |
    | `localidade` | `categories.allLocations` | unidas por `; `; se faltar, `categories.location` |
    | `link` | `hostedUrl` | página oficial da vaga (não o `/apply`) |
    | `modalidade` | `workplaceType` | `remote`→`remoto`, `hybrid`→`híbrido`, `onsite`/`on-site`→`presencial`; `unspecified`, ausente ou desconhecido → vazio |

    Sem `id`, `text` ou `hostedUrl`, a vaga conta como "incompleta". Uma resposta que não
    seja lista vira `[FALHA]` com "formato inesperado".
20. **Modalidade declarada manda em `remoto_explicito`:** `remoto` → `sim`;
    `híbrido`/`presencial` → `não`. Sem modalidade declarada, vale a decisão 4 (só o texto
    da localidade; "Brazil" continua `não declarado`). O Greenhouse nunca declara
    modalidade, então o iFood e o Wellhub não mudam.
21. **"Não quebrou o antigo" com dados fixos:** a saída do Greenhouse é comparada com um
    gabarito gerado pelo código do `ee5df8b` com os mesmos dados (`tests/dados/antes/`), e
    não com duas consultas ao vivo. Assim, uma vaga que fecha entre consultas não parece
    defeito.

## Aderência v2 (v0.4)

22. **Duas perguntas separadas** (`aderencia.py`):
    - **"Vale candidatar?"** → `sim` ou `não`. Pendências ("a confirmar") **não** impedem
      o `sim`.
    - **"Qual preparar primeiro?"** → força + bônus → `ordem_preparo`.
23. **Só liga com `--criterios ARQUIVO`.** Sem a opção, CSV e relatório são idênticos aos
    da v0.3 (as colunas novas nem aparecem). Os critérios pessoais ficam em
    `perfil/criterios.json`, fora do Git. O formato está em `criterios.exemplo.json`
    (fictício). Um arquivo inválido para tudo antes da rede, com código de saída `4`.
24. **`não` por salário só com valor claramente comparável:**
    - O piso precisa estar nos critérios.
    - A mesma frase do anúncio precisa ter a moeda (`R$`/`BRL`), o período (mês) e um
      único regime (`CLT` ou `PJ`) que tenha piso.
    - Numa faixa, vale o teto.
    - Um `R$` solto, um valor anual, outra moeda, regime ambíguo ou um valor comparável
      ao lado de outro ambíguo viram a pendência "salário a confirmar".
    - Abaixo da referência do nível (ex.: gestão) é só aviso.
25. **Local nunca descarta.** Modalidade não declarada vira "modalidade a confirmar".
    Presencial ou híbrido sem sinal de Brasil na localidade (nome do país ou sigla de
    estado depois de vírgula) vira "local a confirmar". Limite: "ES" também é a sigla da
    Espanha.
26. **Força = domínios de evidência acionados**, no título ou na descrição.
    - Um sinal por domínio, não por ocorrência.
    - 2 ou mais domínios: `alta`; 1: `média`; 0: `baixa`, com a pendência
      "núcleo: revisar" (o código nunca descarta por núcleo).
    - Descrição ausente: `a confirmar`, não `baixa`.
    - Cada sinal traz a frase que o acionou: é uma pista para conferir, não prova de
      requisito atendido.
    - As evidências são qualitativas, sem percentuais.
    - Termos casam a palavra inteira, ou o prefixo com `*`, sobre texto sem acento.
27. **Bônus só desempatam.** Ordem: força (`alta` > `média` > `a confirmar` > `baixa`) >
    sinais (ver decisão 36) > nº de bônus > posição em `preferencia_empresas` (fora da lista
    = depois; decisão 33) > ordem de chegada. Um `não` não recebe ordem.
28. **Descrição na mesma consulta:**
    - Greenhouse: `content=true` (HTML escapado → texto, com `html.parser`).
    - Lever: `descriptionPlain`, as `lists` e `additionalPlain`.
    - Nenhuma chamada extra.
29. **Teste de código ≠ teste de utilidade.** As vagas que desenharam a regra são
    guardadas como cópias fixas em `perfil/calibracao/`, fora do Git. Um teste confere
    que o código reproduz a ordem de preparo esperada **sem empate decidido pela
    entrada**, e é pulado quando `perfil/` não existe. A utilidade se mede depois, com
    vagas que não participaram da calibração. A consulta ao vivo não precisa reproduzir
    uma ordem fixa.

30. **Empresa bloqueada** (`empresas_bloqueadas`): vale só para a **contratante**.
    - Quando ela é a contratante, a vaga vira `não: empresa bloqueada por você`, mesmo com
      força alta, e esse motivo vem antes do salário. A contratante é o campo `empresa` da
      fonte. O nome bloqueado precisa aparecer inteiro: "Fulana S.A." casa "Fulana".
    - Citada só como cliente, parceira ou projeto de **outra** contratante (ex.: uma
      consultoria): não bloqueia.
    - Contratante incerta (empresa vazia ou "confidencial", ou texto de recrutadora como
      "contratando para nosso cliente" ou "hiring for our client"): vira a pendência
      `contratante a confirmar`, sem excluir. Se o texto citar uma bloqueada, a pendência
      diz qual.
    - A vaga bloqueada continua no CSV, para dar para auditar, mas fica fora de "Preparar
      primeiro".
31. **Teto de força** (`tetos_de_forca`, ex.: "foco em dados" → no máximo `média`). Limita a
    força, nunca descarta nem sobe. Para não concluir só pelo título, o teto vale quando:
    - o título casa **e** a descrição confirma com pelo menos 1 termo; ou
    - a descrição sozinha tem `minimo_descricao` termos distintos (padrão 2).

    Um título que casa sem confirmação na descrição vira só a pendência "conferir". Os
    sinais continuam visíveis, e a pendência mostra quais termos acionaram o teto.
32. **O que é bônus é decisão dos critérios, não do código.** Ex.: a pessoa pode tirar "IA"
    dos bônus quando o considera requisito comum, e não diferencial.

33. **Ordem de preferência entre empresas** (`preferencia_empresas`): é só o último
    desempate. Ela nunca vence força, sinais ou bônus e nunca veta. Entrou porque, sem ela,
    duas vagas da calibração empatavam em tudo e a ordem dependia do arquivo de entrada.

## Matriz de habilidades (v0.5)

34. **Seções do anúncio.** A regra reconhece os títulos de seção:
    - **ignorada:** benefícios, "informações adicionais", institucional, diversidade;
    - **requisito:** "Ingredientes que buscamos", "Who you are", "Requirements"…;
    - **diferencial:** "Para realçar o sabor", "Nice to have"… Uma frase com
      "diferencial", "nice to have" ou "is a plus" também vira diferencial.
    - **comum:** um título curto em MAIÚSCULAS ou terminado em ":" abre uma seção comum,
      o que encerra uma seção ignorada.

    Sinais, bônus, tetos e lacunas **não leem** as seções ignoradas. Salário e contratante
    continuam lendo o anúncio inteiro. Sem títulos reconhecíveis, tudo vira seção comum.
35. **Habilidades com nota da pessoa** (`habilidades`: id, nome, nota 1–5, termos). A matriz
    complementa as evidências do CV, não as substitui.
    - **Forte exigida** (nota 4–5 numa seção de requisitos): soma um sinal. Não soma se for
      `generica` (aparece em quase toda vaga) ou `mesmo_que` um domínio do CV já contado.
    - **Lacuna exigida** (nota 1–2 nos requisitos): limita a força a `média`, com a frase
      na pendência.
    - **Lacuna fora dos requisitos:** só a pendência "lacuna possível".
    - Nada aqui descarta, e uma força `baixa` nunca sobe.
36. **Ordem de preparo:** força > nº de sinais **do CV** > nº total de sinais > nº de bônus >
    preferência de empresa > ordem de chegada. O CV vem antes porque é experiência
    comprovada, enquanto a nota é autoavaliação.

## Resumo diário (v0.6)

37. **Só liga com `--resumo ARQUIVO`, e exige `--criterios`.** Sem `--criterios`, o app sai
    com código 4 antes de qualquer consulta e não altera nada. O CSV e a referência ficam
    idênticos com ou sem `--resumo`. O arquivo do resumo fica fora do Git.
38. **Não muda a regra.** O resumo usa a ordem de preparo atual (decisão 36) e só formata o
    que o app já calculou.
39. **Até 5 vagas, escolhidas pela ordem de preparo.** As seções "novas" (desde a última
    consulta bem-sucedida da fonte, como na v0.2) e "já vistas" só separam a exibição desse
    top 5. Uma nova mais fraca não tira uma já vista mais forte. As novas que ficam abaixo do
    top 5 aparecem só como contagem, e nesse caso o resumo não diz "nenhuma vaga nova".
40. **Cada vaga:** empresa, cargo, força, link oficial, até 2 motivos (os primeiros sinais,
    com trecho curto) e as pendências sem o trecho citado. O detalhe completo fica no CSV.
41. **Resultado parcial nunca vira "nenhuma novidade".** Se uma fonte falhou ou respondeu
    vazia sem motivo, o resumo abre com `⚠ RESULTADO PARCIAL`, e "nenhuma vaga nova" passa a
    valer só para as fontes que responderam.
42. **Primeira consulta de uma fonte:** o resumo avisa que a referência está sendo criada e
    não marca nada como novo.
43. **Vetadas** (`vale = não`) ficam fora da lista e aparecem só na contagem do rodapé, com
    o motivo resumido.
44. **O resumo é gravado antes da referência.** A gravação usa um arquivo temporário trocado
    de uma vez. Se falhar, o app sai com código 5, o resumo anterior fica como estava e a
    referência não é atualizada, então as vagas novas continuam novas na próxima tentativa.
    O CSV já foi regravado nesse ponto, e isso não muda a detecção de novas.

## Tela local da fila (v0.7)

45. **Um motor só.** `agente_vagas.executar()` é o miolo que a linha de comando e a tela
    usam. Coleta, filtro, ranking, vetos e vagas novas não mudaram, e o CSV continua igual,
    só como exportação. Cada vaga passa a carregar a chave da sua fonte (não vai ao CSV).
46. **Só biblioteca padrão e só no próprio computador.** `http.server` escutando em
    `127.0.0.1`; a página não carrega nada externo (política de conteúdo `default-src
    'none'`). Pedidos com outro `Host` são recusados, e os que mudam dados exigem o
    cabeçalho `X-Fila-Vagas` com JSON, que outro site não consegue enviar. Sem login,
    porque nada sai do computador. Desde 2026-12-17, o corpo do pedido (até 1 MB) é lido
    antes de qualquer resposta, também na recusa: no Windows, fechar a conexão com dados por
    ler fazia o cliente perder a resposta (WinError 10053), e um teste falhava de vez em
    quando. Como o servidor atende um pedido por vez, a conexão que fica 10 s sem mandar
    nada é largada.
47. **Chave da vaga = fonte + ID** (ex.: `ifoodcarreiras:8882122002`).
48. **Status:** `A revisar`, `Aplicado`, `Descartado`. `Aplicado` é sempre uma marcação
    manual. Status fora da lista é recusado. Uma fila antiga com `Candidatado` é lida como
    `Aplicado`. O arquivo e o servidor aceitam uma observação de até 2000 caracteres, mas a
    tela não a mostra (decisão da pessoa, para deixá-la mais limpa); uma observação já
    gravada é mantida quando o status muda.
49. **Nenhuma busca apaga uma marcação.** Vaga elegível nova entra como `A revisar`. Vaga que
    some fica na fila com "não apareceu na última busca" se a fonte respondeu, ou "fonte
    falhou na última busca" se ela falhou ou veio vazia sem motivo. Nunca é dada como
    fechada. Uma busca parcial aparece como tal no topo da tela.
50. **Vetadas fora da fila.** Uma vaga que já estava na fila e passou a ser vetada fica
    guardada com a marcação, mas escondida.
51. **Primeira carga:** sem `fila_status.json`, a fila é montada com as vagas elegíveis do
    `vagas_produto.csv` já coletado (com `--criterios`), todas como `A revisar`.
52. **Gravação segura.** A fila é gravada num temporário e trocada de uma vez, e na busca
    isso acontece antes de salvar a referência (decisão 44). Se falhar, as marcações e a
    referência ficam como estavam. Uma fila ilegível impede a tela de abrir (código 6) e
    nunca é sobrescrita.
53. **Visual da tela** (ajustes da pessoa): sempre em modo escuro; cada vaga num cartão
    separado; força com uma palavra (`Alta`, `Média`, `Baixa`); "Por que" e "A confirmar"
    recolhidos em "Ver detalhes", cada um com título e um item por linha; o status é salvo
    ao trocar a opção, sem botão.
54. **Motivo ao descartar** (opcional): uma lista fixa de 7 motivos, cada um ligado a uma
    decisão real (remuneração abaixo do mínimo, local ou presencial inviável, escopo pouco
    aderente, requisito obrigatório não atendido, vaga encerrada ou link indisponível,
    duplicada, outro), mais uma observação opcional. Só vale com `Descartado`: motivo em
    outro status ou fora da lista é recusado. Voltar de `Descartado` apaga o motivo e mantém
    a observação. Descartadas antigas ficam sem motivo. Não são motivos: salário
    desconhecido (pendência "a confirmar") e contratante bloqueada (veto automático). O
    ranking, a coleta e os vetos não mudam.

## Ashby e Nubank (v0.8)

55. **Conector Ashby** pela API pública documentada
    (https://developers.ashbyhq.com/docs/public-job-posting-api), sem credencial e com a
    identificação normal do app. Sem `includeCompensation`: salário não é usado.

    | Nosso campo | Ashby | Regra |
    |---|---|---|
    | `id` | `id` | UUID como texto |
    | `cargo` | `title` | título oficial |
    | `localidade` | `location` + `secondaryLocations[].location` | unidas por `; `, sem repetir |
    | `link` | `jobUrl` | página oficial da vaga (não o `applyUrl`) |
    | `modalidade` | `workplaceType` | `Remote`→`remoto`, `Hybrid`→`híbrido`, `OnSite`→`presencial`; ausente ou desconhecido → vazio |
    | `descricao` | `descriptionPlain` | se vier vazio, o `descriptionHtml` convertido em texto |

    `isRemote` não é usado: na API do Nubank ele vinha `true` até em vagas híbridas. Sem
    `id`, `title` ou `jobUrl`, a vaga conta como incompleta; resposta sem a lista `jobs`
    vira `[FALHA]` com "formato inesperado".
56. **Cadastro de empresas:** uma linha em `FONTES` (`agente_vagas.py`) com empresa,
    plataforma, identificador no portal e chave. O Nubank usa a chave `ashby:nubank`. Outra
    empresa no Ashby (ex.: Airwallex) seria só mais uma linha, sem mudar o conector.
57. **Primeira consulta do Nubank** segue as regras de sempre: vira referência inicial
    (nenhuma vaga marcada como nova), as elegíveis entram na fila como `A revisar`, e falha
    do Nubank preserva a referência, a fila e os status. Filtro, ranking, vetos e tela não
    mudam. O app não filtra por local; no piloto de 2026-12-04, as 2 vagas de Produto do
    Nubank eram fora do Brasil (Cidade do México presencial e Bogotá híbrida).
58. **VTEX e QuintoAndar** usam o conector Greenhouse sem mudança: duas linhas em `FONTES`,
    com as chaves `greenhouse:vtex` e `greenhouse:quintoandar` (prefixo como Lever e
    Ashby; iFood e Wellhub mantêm as chaves antigas da decisão 18). Valem as regras da
    decisão 57: primeira consulta vira referência inicial, elegíveis entram como
    `A revisar`, e falha de uma fonte preserva a referência e os status só dela.
59. **EBANX e Jusbrasil** (descoberta por cargo, 2026-12-07) entram do mesmo jeito: chaves
    `greenhouse:ebanx` e `greenhouse:jusbrasil`, mesmas regras da decisão 57. O texto do
    local chega intacto (ex.: `Curitiba or São Paulo | Hybrid`, `Remoto`). Nos relatórios,
    "local no Brasil" não quer dizer viável: deslocamento e frequência presencial ficam a
    confirmar; remoto sem país, ou ligado a outro país (ex.: Buenos Aires), é "a confirmar",
    nunca "fora". O app continua sem filtro por local.
60. **Monitoramento pelo portal oficial** (Amazon, Google, Meta, Apple, Netflix): sem API
    pública documentada confirmada, a pessoa consulta o portal; o app não lê essas páginas
    (sem scraping nem endpoints internos). Lista em FONTES.md.
61. **Jeeves e Airwallex** entram como as outras (chaves `lever:tryjeeves` e
    `ashby:airwallex`, regras da decisão 57). Como a maior parte das vagas de Produto
    delas é fora do Brasil, entram junto com a seção recolhida da decisão 62.
62. **Seção recolhida "Fora do Brasil"** na tela (`localizacao.py`). Com o critério
    `exterior_so_remoto` ligado (decisão 74), essas vagas nem entram na fila, e a seção só
    aparece se sobrar alguma que você marcou. Sem o critério, vale o texto abaixo. Cada vaga ganha um
    grupo, calculado na hora de mostrar e nunca gravado: local no Brasil, remoto
    confirmado para o Brasil, a confirmar ou fora do Brasil.
    - Só vai para a seção recolhida o que é claramente incompatível: presencial ou
      híbrido declarado, com todos os locais reconhecidos como exterior.
    - Remoto fora do Brasil nunca é recolhido nesta versão: localidade e modalidade não
      dizem com segurança se a contratação se restringe a um país, e uma lista de
      cidades ou países, sozinha, não prova restrição. Fica "a confirmar".
    - Cidade desconhecida, modalidade não declarada, local vazio ou local misto com o
      Brasil ficam na lista principal. Um falso "Brasil" só deixa a vaga visível; um
      falso "exterior" a esconderia, por isso a lista do exterior só tem nomes inequívocos.
    - A seção fica sempre visível com a contagem e começa fechada. Dentro dela, status,
      motivo e observação funcionam igual. Nada é descartado; status, motivos, histórico,
      vetos, ordem de preparo, contagens por status e CSV não mudam.
    - O cartão passa a mostrar a localidade ao lado da modalidade.
63. **Adicionar vaga por link** (tela, `POST /api/adicionar`, `fila.adicionar_manual`).
    - A pessoa informa o link oficial (só `https://`), a empresa e o cargo; localidade,
      modalidade e observação são opcionais. O link **nunca** é aberto nem lido.
    - A vaga entra como "A revisar", fonte `manual`, chave `manual:<12 hex do link>`,
      força "a confirmar", sem ordem de preparo e sem a marca "nova". Fica só na fila:
      não vai para o CSV nem para a referência de vagas novas.
    - Veto de contratante: o mesmo da busca (`aderencia.avaliar_contratante`); empresa
      bloqueada é recusada com mensagem.
    - Comparação de links (`fila.normalizar_link`): tira só o fragmento (`#...`) e
      parâmetros reconhecidamente de rastreio (`utm_*`, `gclid`, `fbclid`, `msclkid` e
      afins). Os demais, como `gh_jid` e `jobId`, ficam: links com IDs diferentes nunca
      viram duplicata. Nada mais é ajustado (maiúsculas, barra final, ordem).
    - Link já na fila (de qualquer fonte, inclusive vaga vetada e escondida): a tela
      avisa com cargo, empresa e status, e nada é gravado.
    - A busca não marca a vaga manual como "não apareceu" nem "fonte falhou".
    - Se uma coleta trouxer o mesmo link normalizado, fica um cartão só: a entrada passa
      a ser da fonte e mantém status, motivo, observação e datas. A marca "nova" continua
      vindo só do motor (detecção de vagas novas não muda). Se a coleta vier vetada, a
      vaga fica guardada com a marcação e escondida, como as outras vetadas. URLs
      diferentes nunca são tratadas como a mesma vaga.

64. **Descoberta ampla e conector SmartRecruiters** (2026-12-07). Detalhes em FONTES.md.
    - 23 quadros novos em Greenhouse, Lever e Ashby (uma linha cada) e 4 no
      SmartRecruiters (Serasa Experian, Itaú Unibanco, Bosch, Wise). Chave
      `plataforma:slug`; primeira consulta é referência inicial, como na decisão 57.
    - Só entram quadros oficiais: o nome do quadro e o texto das vagas citam a empresa.
      Agregadores (quem publica para terceiros) e contratantes vetadas ficam fora.
    - SmartRecruiters: `GET https://api.smartrecruiters.com/v1/companies/{id}/postings`
      (Posting API pública, sem chave), com `country=br`: a fonte consulta só vagas no
      Brasil; nada é escondido depois. Paginado (100 por página, até 20 páginas; acima
      disso a fonte falha, avisada). Uma página que falha derruba a fonte inteira, que
      fica "falhou" e preserva o histórico. Link: `jobs.smartrecruiters.com/{id}/{vaga}`.
    - A lista do SmartRecruiters não traz descrição; não há chamada por vaga. A força
      fica "a confirmar" ("descrição não veio"), como em qualquer fonte sem descrição.
      `remote`/`hybrid` verdadeiros viram remoto/híbrido; falsos não provam presencial,
      então a modalidade fica não declarada.
    - `agente_vagas.buscar_fonte` usa a função `buscar` do conector, se houver (só o
      SmartRecruiters tem); as outras plataformas continuam numa consulta só.

65. **Status `Em espera`** (2026-12-07). Os status passam a ser `A revisar`, `Em espera`,
    `Aplicado`, `Descartado`. `Em espera` guarda uma vaga para depois sem descartá-la
    (ex.: vagas de nível abaixo na mesma empresa enquanto a candidatura a uma vaga mais
    sênior está em andamento).
    - Vínculo opcional `aguardando`: `{"vaga": chave}` (outra vaga da fila) ou
      `{"empresa": nome}`. Só vale com `Em espera`; a própria vaga ou uma chave fora da
      fila é recusada. Sair de `Em espera` apaga o vínculo e mantém a observação.
    - A tela mostra o status **atual** da vaga aguardada ("Aguardando: cargo · empresa
      (local) — Aplicado"); se ela não estiver mais na fila, avisa. Nada muda sozinho: não
      há aviso nem reativação automática quando a vaga aguardada muda de status.
    - A busca preserva status e vínculo. Quando a vaga aguardada era manual (decisão 63)
      e vira da fonte, o vínculo passa a apontar a nova chave.
    - Filas antigas (sem o campo) continuam válidas; formato inválido impede abrir.

66. **Status `Reprovado`** (2026-12-10). Os status passam a ser `A revisar`, `Em espera`,
    `Aplicado`, `Reprovado`, `Descartado`. `Reprovado` registra a negativa de uma
    candidatura e é diferente de `Descartado` (decisão sua de não aplicar).
    - Só uma vaga `Aplicado` (ou já `Reprovado`) pode ir para `Reprovado`; de outro
      status, o pedido é recusado e nada muda. Na tela, a opção fica desabilitada fora de
      `Aplicado`.
    - Sair de `Reprovado` é livre (ex.: engano volta para `Aplicado`). Motivo de descarte
      e vínculo de espera não valem com `Reprovado`.
    - A busca preserva o status, como os demais.

67. **Negativas por e-mail** (2026-12-10, `negativas.py`). O app não lê e-mail nem guarda
    credencial: a tarefa agendada do Claude (Sonnet) lê o Gmail pelo conector, só
    leitura, e entrega os e-mails em `negativas_entrada.json`. O módulo decide localmente:
    - negativa = frase de recusa explícita (lista em PT/EN/ES); frases genéricas como
      "unfortunately" e "not selected" ficam de fora porque aparecem em confirmações;
    - só vagas `Aplicado`; empresa no remetente/nome/assunto (no corpo, só junto com o cargo
      inteiro); casamento claro = única vaga da empresa com metade do cargo no texto, ou a
      melhor com 75%+ do cargo e 25 pontos à frente da segunda;
    - casamento claro → `Reprovado` + nota na observação; dúvida ou sem vaga → nada muda e
      vai para o relatório; IDs processados em `negativas_estado.json`;
    - a tela relê `fila_status.json` quando o arquivo muda (mtime e tamanho) antes de
      mostrar ou gravar, para não desfazer o que o script gravou.
    - Correção de 2026-12-15: negativas podiam sumir da fila (uma tela iniciada antes da
      versão com `Reprovado` gravava a cópia antiga por cima) e algumas frases de recusa não
      eram reconhecidas ("seguimos com outros candidatos", "optamos por não dar seguimento",
      "decidimos não seguir com a sua participação"). Agora: mais frases; e-mail antes
      `outro`/`nao_e_negativa` é relido se uma frase nova o reconhecer; empresa só no corpo
      sem o cargo vai para "a decidir" (antes virava candidatura externa); `restaurar` refaz
      a negativa `movida` cuja vaga voltou a `Aplicado` com `marcado_em` anterior à negativa;
      a busca da tela relê a fila antes de gravar e antes de conferir links; a tarefa
      agendada busca 7 dias.
    - Correção de 2026-12-28: três motivos deixavam recusas passar. (a) Recusa pelo salário não era
      reconhecida: agora vale "faixa/pretensão/expectativa salarial" com "está desalinhada" ou "não
      está alinhada" na mesma frase, e a forma condicional ("caso esteja") não conta. (b) Na
      InHire, o nome da empresa na fila pode ser diferente do nome no remetente: o nome curto de
      `<empresa>@ses-mail.inhire.app` é comparado com a chave e o link da vaga. (c) A tarefa
      agendada pulava e-mail com assunto que parecia propaganda: agora uma busca por remetente traz
      os sistemas de vagas, e todo resultado dela vai para o script.
    - Mudança de 2026-12-29: a tarefa agendada roda às 9h, 12h, 15h, 18h e 21h. Com uma rodada
      só, a confirmação de candidatura que chegava à tarde ficava não lida até o dia seguinte.
      Todas as rodadas guardam as confirmações na etiqueta Vagas (única escrita no Gmail). A
      leitura de negativas continua uma vez por dia, na primeira rodada a partir do meio-dia em
      que `negativas_relatorio.md` ainda não é de hoje, porque cada execução do módulo
      sobrescreve o relatório.
    - Mudança de 2026-12-30: a etiqueta Vagas vai também para recusas, testes, entrevistas e
      mensagens de recrutadores, que continuam na caixa de entrada e com o estado de leitura que
      tinham. Antes só as confirmações a recebiam, e como elas saem da caixa, a etiqueta nunca
      aparecia lá. Por isso a busca por remetente deixou de pular tudo o que tem a etiqueta e
      pula só o que tem a etiqueta e já saiu da caixa; senão a recusa etiquetada de manhã não
      chegaria ao script ao meio-dia.
    - Também em 2026-12-30: um filtro do Gmail, criado pela tela dele, põe a etiqueta na chegada
      pelos endereços dos sistemas de vagas, sem depender do app aberto. O filtro só etiqueta;
      não arquiva nem marca como lido, porque não separa confirmação de recusa ou teste. Com
      ele, ter a etiqueta deixou de significar "já tratado", e a rotina ganhou uma busca das
      etiquetadas que ainda estão na caixa de entrada, para tirar de lá as confirmações.
    - Correção de 2026-12-31: duas recusas não eram reconhecidas ("não iremos seguir com a sua
      candidatura"; "a expectativa salarial apresenta uma divergência significativa"). Além disso, o
      domínio `inhire.app` contava como nome de empresa: se a fila tivesse uma vaga da própria
      InHire, ela disputaria a recusa de qualquer empresa que usa o sistema, e o e-mail ficaria "a
      decidir". Agora, quando o remetente traz o nome curto da empresa, o domínio é ignorado no
      endereço e nos links.
68. **Recomendação de currículo por vaga** (2026-12-10, `curriculos.py`). A tela mostra em cada
    vaga a etiqueta "Usar currículo N · nome". As categorias ficam num arquivo pessoal
    (`perfil/curriculos.json`, fora do Git; modelo fictício em `curriculos.exemplo.json`).
    A regra é determinística e usa só cargo e empresa: primeiro a palavra do cargo, na ordem das
    categorias; depois a empresa; por fim a categoria `padrao`. É calculada na hora de mostrar e
    nunca gravada na fila. Sem o arquivo, a tela fica sem a etiqueta. Com o arquivo inválido, a
    tela abre com um aviso. Os currículos em si ficam fora do Git.
69. **Conector InHire e Getnet** (2026-12-11). A InHire documenta uma rota pública, sem
    autenticação, que lista as vagas publicadas da página de carreira padrão de cada empresa:
    `GET https://api.inhire.app/job-posts/public/pages`, com o cabeçalho `X-Tenant`. Isso
    muda a avaliação de 2026-12-07, quando não havia acesso público documentado.
    - 22 empresas, uma linha cada em `FONTES`, com chave `inhire:{tenant}`. Entram também as
      que hoje não têm vaga de Produto. Semantix ficou de fora: a página dela é `internal`.
    - Link oficial: `https://{tenant}.inhire.app/vagas/{jobId}/{trecho-do-título}`, a rota da própria página de
      carreiras. Sem o trecho do título, o quadro abre "link não é válido". O trecho é
      montado como o quadro faz (sem acentos, minúsculo, com hífens). Só entram vagas com
      status `published`.
    - Local: "BR" no fim do campo vira "Brasil", só no texto do local. Modalidade só pelo
      `workplaceType` declarado; "BR" nunca vira remoto.
    - Sem descrição na lista, então a força fica "a confirmar". Não há chamada por vaga.
    - Getnet: uma linha no conector Greenhouse (`greenhouse:getnet`).
    - Filtros, vetos, ranking, status e deduplicação (fonte + ID) sem mudança.
70. **Melhorias da fila** (2026-12-11). Sete itens. Filtros, vetos, ranking e status ficam como
    estavam. Nenhuma regra nova descarta vaga sozinha, exceto o item 6, e só com evidência da
    API oficial da plataforma. Nada é gravado a partir de e-mail sem a confirmação da pessoa.
    1. **Candidaturas confirmadas por e-mail** (`negativas.py`). Frases de confirmação em PT/EN/ES
       ("Recebemos sua candidatura", "Thanks for applying"). A negativa tem prioridade. A
       confirmação **só sugere**; nada é gravado até `--confirmar <id do e-mail>[=<chave>]`.
       Sugestão forte ("marcar Aplicado"): o ID citado ("(ID: 90000111)") bate com o ID ou o
       link de uma vaga da fila, ou o link da vaga aparece no e-mail. Sugestão fraca
       ("possível candidatura"): só o cargo casa com clareza. Já `Aplicado`/`Reprovado` →
       nada. Sem vaga na fila → sugestão de **candidatura externa** (empresa, cargo, ID,
       datas), que só vai para `negativas_estado.json` quando confirmada. Uma negativa sem
       vaga na fila é registrada como externa `reprovada`; com o mesmo ID, ela atualiza a
       candidatura registrada.
    2. **Mesma vaga com outro ID** (`equivalencia.py`). ID diferente não prova vaga diferente. A
       fila guarda a assinatura da descrição: hashes de 10 caracteres das frases com 6+
       palavras, sem benefícios nem institucional. O texto não é guardado. Compara descrição,
       equipe, escopo (o cargo sem a equipe) e local. **Equivalente a uma já aplicada**: mesma
       empresa, 60%+ das frases da descrição menor iguais (mínimo 4), mesma equipe, mesmo
       escopo e mesmo local (ou não declarados). **Possível equivalente**: descrição parecida,
       mas equipe, escopo ou local diferentes; ou, sem descrição, mesmo cargo com equipe no
       título. Descrições diferentes = vagas diferentes. Frases presentes em vagas de 3+
       cargos diferentes da empresa não contam (texto padrão); a mesma vaga publicada em
       vários locais não é texto padrão. Nada é unido nem escondido.
    3. **Situação e disponibilidade**, calculadas na tela. Situação: `Nova pra mim`, `Já
       recomendada`, `Aplicado` (inclui o mesmo ID de uma candidatura por e-mail) e
       `Equivalente a uma já aplicada`; a dúvida não muda a situação, aparece como etiqueta
       "Possível equivalente". Disponibilidade, separada: `Aberta` (apareceu na última busca
       ou o portal confirmou), `Encerrada` (só pela API oficial) ou `A confirmar`.
    4. **Requisitos explícitos** (`requisitos.py`), mostrados no cartão antes de abrir a vaga,
       com o trecho do anúncio e o nível: **obrigatório** (seção de requisitos ou fora de
       seção) ou **desejável** (seção de diferenciais, ou "preferred", "nice to have",
       "ideally", "diferencial", "desejável" na frase). Categorias: vaga afirmativa/exclusiva
       (ex.: PcD, sempre obrigatória), anos em domínio específico (anos de "gestão de produto"
       em geral não contam), idioma (português sozinho não), viagens e formação. Benefícios e
       frases negadas ("não é necessário") ficam de fora. Calculados na busca; vaga por link
       só ganha avisos se confirmada no portal com descrição.
    5. **Recusa anterior na mesma equipe**: a equipe vem do título, depois da primeira vírgula,
       `|` ou travessão. Se outra vaga da mesma empresa e equipe tem negativa (na fila ou por
       e-mail), o cartão mostra só um contexto discreto. Nunca bloqueia, penaliza nem muda
       ordem, situação ou status. Sufixos de local ("Brasil", "Remote") não contam como equipe.
    6. **Disponibilidade pelo portal oficial** (`verificar_links.py`, e a tela depois de cada
       "Atualizar"). São verificadas as vagas `A revisar`, `Em espera`, `Aplicado` e
       `Reprovado` que sumiram da busca ou foram adicionadas por link, até 40 por rodada. Só
       a API oficial da plataforma encerra (Greenhouse, Lever e SmartRecruiters por vaga:
       404/410 ou "vaga inativa"). Link quebrado de outro site, rede, bloqueio (403), 5xx,
       portal sem rota pública ou vaga fora da lista do quadro → `A confirmar`, status
       intacto. Encerrada `A revisar`/`Em espera` → `Descartado`, motivo "Vaga encerrada ou
       link indisponível", com nota. Encerrada `Aplicado`/`Reprovado` guarda o status (nunca
       vira `Descartado`) e só mostra `Encerrada`.
    7. **Portal oficial confirmado** (`portais.py`, `entrada_portal.py`, opção "Confirmar no
       portal oficial" na tela). Usa só rotas públicas documentadas: a vaga individual no
       Greenhouse, Lever e SmartRecruiters e a lista do quadro no Ashby e na InHire.
       `entrada_portal.py` só insere vagas que a plataforma devolve como abertas, com cargo e
       local do portal. Amazon, Meta e Mercado Livre montam a vaga no navegador e não têm rota
       pública documentada: o resultado é "não verificável" e elas **nunca** entram
       automaticamente. Na tela, adicionar por link continua sem abrir nada; com a opção
       marcada, uma vaga encerrada é recusada.
71. **Exportar candidaturas e alertas compactos** (2026-12-16, `exportar.py`). A planilha .xlsx (escrita só com a
    biblioteca padrão: zip + XML) traz `Aplicado`, `Reprovado`, `Descartado` e as candidaturas
    externas registradas por e-mail. Sai o motivo do descarte e "Negativa recebida por e-mail";
    a observação livre não sai. Data da inscrição: novo campo `aplicado_em`, gravado por
    `fila.marcar` ao entrar em `Aplicado` vindo de outro status, mantido em
    Aplicado ↔ Reprovado e em `Descartado`, apagado ao voltar a `A revisar`/`Em espera`; filas
    antigas usam o `marcado_em` das vagas ainda `Aplicado`. Exportações seguintes:
    `exportacoes_estado.json` guarda o status enviado de cada item; sai o que é novo ou mudou
    de status, nada novo → nenhum arquivo; a planilha é gravada antes do estado. Na tela, os
    avisos da busca viraram uma linha de etiquetas curtas com o detalhe ao abrir; erro de
    gravação continua em caixa.
72. **Lote de dezembro e conector Teamtailor** (2026-12-16). Detalhes em FONTES.md.
    - Sondagem só de leitura de ~600 nomes em 8 sistemas (os 5 do app, Workable, Teamtailor
      e Personio) e descoberta por cargo em agregadores públicos (só para achar nomes; o app
      não lê agregador). Cada quadro foi conferido pelo nome e pelos locais das vagas.
    - Entraram 60 fontes (60 → 120 empresas): 8 Greenhouse, 4 Ashby, 3 Lever, 2 Teamtailor e
      44 InHire. Critério: vaga ou time no Brasil, ou Produto remoto LatAm/Américas; entram
      também quadros brasileiros sem vaga de Produto hoje.
    - Ficaram de fora: quadros com quase todo o Produto no exterior (o grupo de localização
      só recolhe presencial/híbrido declarado, então esse Produto encheria a lista principal
      em "a confirmar"), quadros que não são da empresa, varejo de loja e apostas.
    - Teamtailor: feed RSS público documentado (`{empresa}.teamtailor.com/jobs.rss`), uma
      consulta só, com descrição, `tt:location` (cidade, país) e `remoteStatus`
      (fully/hybrid/onsite; o resto = não declarada). ID = número do link `/jobs/{id}`. Feed
      com DOCTYPE/ENTITY é recusado. `buscar_fonte` lê o feed como texto (`"texto": True` no
      conector). `portais.confirmar` acha a vaga no feed (fora do feed = `NAO_LISTADA`).
    - Workable: rota pública documentada, mas respondeu HTTP 429 (Cloudflare) já na
      sondagem; sem conector. Personio: feed XML documentado, nenhum quadro com vaga no
      Brasil. Greenhouse UE (`job-boards.eu`): o endereço da API não está na documentação;
      a Hotmart segue no portal e no "Adicionar vaga por link".
    - `coletar` busca as fontes em paralelo (8 por vez) e lê e relata na ordem da lista;
      com ~120 fontes, a coleta caiu de ~70 s para ~11 s. A falha de uma fonte continua
      isolada.
73. **Seções "Preferred" e "Essentials" do anúncio** (2026-12-17). Títulos soltos na linha,
    sem dois-pontos ("Essentials", "Preferred", "Preferred Experience"), não eram
    reconhecidos, e o que vinha depois de "Preferred" ficava como obrigatório (ex.: "2–3 anos
    de PM em fintech"). Agora entram também "Must-haves", "Basic
    qualifications", "Esperamos de você", "Nice-to-haves", "Good to have", "Bonus",
    "Requisitos desejáveis" e "Desejável". O título mais longo vence ("requisitos desejáveis"
    é diferencial). Palavras soltas ("Preferred", "Bonus", "Essentials", "Desejável") só são
    título se forem a linha inteira. "Master" só conta como formação com cara de diploma
    ("master's", "masters in/of/degree"). Vale para os avisos de requisitos e para a força:
    nos 106 anúncios salvos, a força mudou em 8, todas na direção do que o anúncio diz.
74. **Do exterior, só vaga remota que aceite quem mora no Brasil** (2026-12-23). Critério
    `exterior_so_remoto` (`true` liga; ausente = desligado). `localizacao.alcance` responde
    por vaga: alcança, a confirmar ou não alcança.
    - Local no Brasil: sempre alcança, em qualquer modalidade.
    - Exterior presencial, híbrido ou sem remoto declarado: não alcança.
    - Exterior remoto: alcança se o local ou o texto citar Brasil, América Latina, Américas
      ou "de qualquer lugar"; não alcança se só citar outro país ou região. O texto do
      anúncio pesa porque é nele que aparece "é preciso morar em X".
    - "Trabalhe de onde quiser" como benefício não vence um local estrangeiro declarado.
    - Remota sem país e sem pista no texto: entra com a pendência "confirmar se aceita quem
      mora no Brasil".
    - Na fila, a vaga que não alcança não entra; se já estava e você nunca mexeu nela, sai.
      Com status, observação, link seu ou vínculo de espera, fica. A tela mostra quantas do
      exterior ficaram de fora na última busca.
75. **Agregador Himalayas e fontes do remoto internacional** (2026-12-23). Detalhes em FONTES.md.
    - Conector `himalayas`: API pública sem chave, com `country=BR`. Cada vaga traz a própria
      empresa. Condições de uso: candidatura pelo link deles, crédito visível ("Ver vaga na
      Himalayas") e só uso pessoal. Vaga expirada e nível só júnior ficam de fora.
    - Empresa com quadro próprio em `FONTES` vem do quadro, não do agregador.
    - Vagas novas e contagens do relatório passam a ser por fonte, não por nome de empresa.
    - `Fonte.filtro`: parâmetro documentado da plataforma, no fim da URL. A Jobgether usa
      `&location=Brazil` e recebe a pendência "contratante a confirmar".
    - `normalizar` guarda os resultados em memória: a avaliação de 431 vagas caiu de 51 s para
      8 s, com resultado idêntico. São 12 consultas em paralelo.
76. **Lote do dia** (2026-12-23, `lote.py`). Roda a mesma busca da tela e grava em
    `perfil/lotes/AAAA-MM-DD.json` (fora do Git) as próximas 20 vagas `A revisar`, por força e
    ordem de preparo, com descrição, requisitos, currículo indicado e as perguntas do formulário
    (só o Greenhouse publica). Uma rotina diária do Claude lê o arquivo e escreve a recomendação.
    - O script não envia candidatura, não manda dado pessoal e não muda status.
    - Vaga afirmativa, equivalente a uma já aplicada ou que sumiu da busca fica numa lista à
      parte, para a pessoa decidir.
    - `--marcar CHAVE STATUS` grava um status já decidido, com as mesmas regras da tela.
77. **Agregador 4dayweek e expansão de fontes** (2026-12-26). Detalhes em FONTES.md.
    - Conector `4dayweek`: API pública sem chave, com `country=Brazil&category=product`. Condições
      de uso: crédito visível ("Ver vaga no 4dayweek") e link da vaga lá; o app só usa a API.
    - A modalidade é a do local no Brasil, quando a vaga tem um. Vaga remota sem local só é
      "Remoto, global" se a empresa declara contratar no mundo todo; senão, fica a confirmar.
    - Na conferência por link, 404 vira "não está mais na lista deles", não "encerrada": a
      documentação não diz que 404 significa vaga fechada na empresa.
    - Entre agregadores, a mesma vaga (empresa e cargo) entra uma vez, pelo primeiro da lista.
      `OUTROS_NOMES` cobre a empresa que o agregador chama por outro nome (Experian).
    - Quando a empresa entra na lista com quadro próprio, a vaga que chegava por agregador muda de
      ID. O cartão passa para a fonte oficial e mantém status, observação e datas, só se for a
      única com a mesma empresa, o mesmo cargo e a mesma modalidade. Na dúvida, ficam dois.
    - Página da InHire marcada como interna não é cadastrada.
    - Teamtailor: sem `per_page` o feed traz só as 100 primeiras vagas. O conector e a conferência
      por link pedem 200 por página e seguem com `offset` (documentados) até o fim do quadro.
    - Fonte que falha por erro do servidor (5xx) ou demora tem uma segunda tentativa. Bloqueio
      (403, 429) e quadro inexistente (404) não são repetidos.
    - A Hotmart saiu do Greenhouse da Europa (portal e API respondem 404) e publica na InHire: a
      fonte dela foi trocada.
78. **Mais empresas brasileiras, sem fonte paga** (2026-12-28). Detalhes em FONTES.md.
    - 186 empresas novas, achadas por nome e testadas na API pública de cada sistema.
    - Só entram fontes gratuitas. A Adzuna chegou a ser preparada e saiu antes de qualquer commit: o
      acesso completo exige assinatura.
    - Agregador x quadro próprio: a comparação ignora o fim do nome que não distingue empresas
      ("Brasil", "S.A.", "Ltda"). Vale para todos os agregadores.
79. **Segurança: cópia dos dados e verificação antes de publicar** (2026-12-28).
    - `copia_seguranca.py`: .zip diário dos dados fora do Git, com índice SHA-256 relido depois de
      gravado; destino escolhido pela pessoa, sempre fora do projeto; 14 cópias; restaurar só em
      pasta vazia. Sem senha no .zip: senha guardada em arquivo não protegeria, e pedir a senha
      impediria a cópia automática.
    - `verificar_publicacao.py`: confere o conteúdo que vai para o commit (não o do disco) e nunca
      mostra o que achou. Ganchos `pre-commit`, `commit-msg` e `pre-push` (com testes); sem Python, o
      commit para. No GitHub, o mesmo comando roda com permissão só de leitura e ações fixadas pelo
      código exato da versão.
    - Os nomes das contratantes vetadas saíram dos testes: ficam só em `perfil/criterios.json`.
80. **Agente avaliador, medido antes de ser usado** (2026-12-28). Experimento; não muda a fila.
    - Três papéis separados (leitor, avaliador, crítico), cada um com arquivo próprio de entrada e saída:
      dá para ver em que etapa o erro nasceu. O leitor não recebe o perfil, para não ler o anúncio
      já torcendo por um resultado.
    - Menor permissão: só ler e gravar arquivo. O texto do anúncio vem de fora e pode tentar dar
      ordens; sem terminal nem internet, uma ordem dessas não tem o que fazer.
    - Gabarito: vagas aplicadas x descartadas por motivo da própria vaga. Encerrada, duplicada e
      "Outro" ficam de fora. Um terço é treino e o resto é prova, com divisão fixa pela chave.
    - Limite conhecido: parte das decisões foi tomada em lote, então o gabarito também erra. As
      divergências voltam para a pessoa rever antes de ajustar as instruções.
    - Piloto (12 vagas de treino, metade de cada decisão): agente 11, app 6. Antes do crítico, 10. Nas
      6 descartadas, agente 6 e app 1. É pouco caso para concluir, e parte dos descartes seguiu
      sugestão do próprio Claude, o que favorece o agente. Só a prova, com gabarito revisto, decide.
    - Revisão às cegas de 10 vagas (2026-12-28): a pessoa repetiu a decisão antiga em 6 e mudou 3 dos 5
      descartes para "aplicaria". Os descartes em lote foram rígidos demais, e o número do piloto vale
      menos do que parece.
    - Vazamento: na avaliação dessas 10, o agente recebeu as respostas, porque o Claude Code copia as
      últimas mensagens da pessoa para cada agente. O próprio agente avisou, e a medida foi descartada.
      O piloto foi conferido e não teve isso. Agora `revisar` só aceita resposta depois dos agentes.
    - Medida refeita em sessão limpa: agente 8 de 10, app 6 de 10; o crítico não mudou nada. No piloto,
      com uma decisão revista depois, o agente ficou com 10 de 12 e o app com 7.
    - Os 4 erros do agente nas 22 vagas são do mesmo tipo: descartou vaga em que a pessoa se
      inscreveria, por faltar experiência no assunto do produto. É o mesmo rigor dos descartes em lote:
      de 47 vagas abertas mostradas de novo, a pessoa quis 18. Antes da prova, ajustar essa regra.
81. **Portais próprios pelo mapa do site** (2026-12-28). Detalhes em FONTES.md.
    - Regra ampliada: além de API ou feed documentado, vale mapa do site com `JobPosting`, dois padrões
      públicos feitos para programas de busca, quando o robots.txt libera e as regras de uso
      encontradas não proíbem. Por isso Apple, Meta e Gupy ficam de fora, mesmo com mapa publicado. Na
      Gupy, o risco seria a suspensão da conta que a pessoa usa para se candidatar.
    - `mapas.py` serve a Uber, Eightfold (Mercado Livre) e Workday (Coca-Cola). O Google tem feed próprio.
    - Leitura lenta: uma página por vez, 1,5 s de intervalo e teto de 30 por busca, das mais recentes
      para as mais antigas. A primeira versão era rápida demais: depois de ~400 páginas em poucos
      minutos, a Uber passou a responder com checagem de robô (429), que não é contornada.
    - O que foi lido fica em `cache_mapas/` (fora do Git). Vaga de fora do Brasil não é reaberta; a do
      Brasil, só quando a data do mapa muda.
    - Bloqueio interrompe a leitura. Se nenhuma página nova puder ser lida, a fonte aparece como falha,
      nunca como "em dia". Páginas que faltam contam como incompletas no relatório.
    - Endereço do mapa que aponte para outro site é ignorado.
    - Confirmação de vaga aberta: a página oficial com `JobPosting` = aberta; 404/410 = encerrada; sem os
      dados = não listada. No Google, pelo feed.
82. **Pretensão por vaga: o agente pesquisa, o código calcula** (2026-12-29). Não muda a fila.
    - A pessoa aprovou o uso no lote do dia: a rotina pesquisa só as vagas de Enviar e Dúvida, mostra o
      valor, a faixa, a fonte e a confiança, e usa o que ela aprovar em cada vaga. Se a pesquisa falhar,
      o lote sai com o valor padrão e avisa.
    - `lote.py` passou a guardar a `faixa` que a Himalayas informa em campos próprios (`minSalary`,
      `maxSalary`), que antes era ignorada.
    - Motivo: um valor único para toda vaga pede demais em umas e de menos em outras. A pesquisa é por
      cargo, nível e cidade, não pela média da empresa, que mistura níveis e tem poucas respostas.
    - Este agente tem internet, o que os outros não têm. Em troca, não recebe nada da pessoa: nem o
      mínimo, nem a pretensão, nem o anúncio inteiro, só os trechos sobre dinheiro, contrato e nível.
      Os valores da pessoa ficam no código, que não acessa a internet.
    - O código não confia na resposta: faixa de anúncio precisa estar no anúncio; valor fora do
      plausível é recusado; o agente pode baixar a confiança, nunca subir. "Alta" pede duas pesquisas
      próximas de sites diferentes, ou a faixa escrita no próprio anúncio.
    - Teste em 10 vagas já enviadas, sem alterar nenhuma. A primeira rodada se apoiou numa pesquisa só, a
      que paga menos. Agora cada fonte com método entra com a sua faixa e o código tira a média.
    - Média ou mediana de fonte com método também entra, mesmo sem faixa. Sem isso, as vagas de fora
      ficavam só com a tabela de uma empresa que vende contratação barata na América Latina.
    - A segunda rodada usou as instruções antigas, porque a sessão já tinha carregado o agente, e o
      código caiu no valor padrão sem avisar. Agora ele recusa fonte sem `metodo` ou `faixa`.
    - Limites: as duas consultorias usadas divergem muito e não escrevem se o valor é mensal ou CLT
      (lido assim, por ser o que combina com as outras fontes); nenhuma traz Group Product Manager, que
      fica no valor padrão. O teste mostra que a sugestão é coerente, não que ela evita recusa.
    - Mudança de 2026-12-31: sem faixa no anúncio, a sugestão passou do topo para o meio da faixa de
      mercado, a mesma regra que já valia para a faixa do anúncio. Pedir o topo em toda vaga aumenta o
      risco de recusa por salário antes da primeira conversa. Continua valendo o mínimo da pessoa; se o
      meio fica abaixo dele, a sugestão é o mínimo, com aviso.

## Próximos passos possíveis

- Mais empresas (mapa da etapa 8B), em `FONTES` ou num arquivo de configuração.
- Usar `offices` além de `location.name` para a localidade no Greenhouse.
