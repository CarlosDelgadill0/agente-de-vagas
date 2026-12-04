# SPEC: Agente de Vagas (protótipo v0.3)

## Objetivo

Gerar, pelo terminal no Windows, um CSV com as vagas abertas de **gestão de Produto** do
iFood, do Wellhub e da CI&T, a partir da fonte oficial de cada empresa (Greenhouse e Lever).

## Escopo

**Dentro**
- Fontes Greenhouse: boards `ifoodcarreiras` (iFood) e `gympass` (Wellhub).
  Endpoint: `GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs` (público, só leitura).
- Fonte Lever (v0.3): `ciandt` (CI&T).
  Endpoint: `GET https://api.lever.co/v0/postings/ciandt?mode=json` (público, só leitura).
- Saída: CSV completo com
  `nova, empresa, id_vaga, cargo, localidade, remoto_explicito, link, modalidade`.
- Filtro de títulos de Produto em PT e EN.
- Deduplicação por (empresa, ID).
- Relatório de sucesso ou falha **por fonte** e código de saída que reflete falhas.
- **Vagas novas** desde a última consulta bem-sucedida de cada fonte (v0.2).

**Fora (de propósito)**
- Credenciais ou endpoints autenticados do Greenhouse (Harvest, POST de candidatura).
- Scraping do LinkedIn ou de qualquer HTML.
- Interface gráfica, agendamento, banco de dados, notificações.
- Outras fontes além das três acima (Ashby/Nubank e Gupy/Boticário ficam na fila; a Gupy
  exige token da conta da empresa).
- Filtro por país ou localidade.
- Envio de candidaturas.
- Leitura da descrição da vaga (`?content=true`): o filtro usa só o título.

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

## Próximos passos possíveis

- Mais fontes num arquivo de configuração (Ashby/Nubank na fila).
- Agendamento diário (Agendador de Tarefas do Windows).
- Usar `offices` além de `location.name` para a localidade no Greenhouse.
