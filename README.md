# Agente de Vagas (protótipo)

> **English:** [README.en.md](README.en.md)

Lê as vagas públicas de 574 empresas e de 3 agregadores e gera um CSV com as vagas de Produto. A lista
completa, com links, está em [FONTES.md](FONTES.md) ("No app"). As plataformas:

- [API de leitura do Greenhouse Job Board](https://docs.greenhouse.io/job-board): iFood,
  Wellhub, VTEX, QuintoAndar, EBANX, Jusbrasil, Clara, BTG Pactual, C6 Bank, XP, Getnet, OpenFX,
  Exame, Alpaca, OKX, Wikimedia, Canonical, Binance, GitLab, Intercom, Axon e outras;
- [API pública de postings do Lever](https://github.com/lever/postings-api#get-a-list-of-job-postings):
  CI&T, Jeeves, Flash, Swile, Neon, Decolar, Banco BV, Oowlish, Remedy Product Studio,
  Metabase, Loadsmart, Superside, DEUNA, Stark Bank, Zippi, Toptal e outras, e Jobgether (agregador, só vagas no
  Brasil);
- [API pública de publicação de vagas do Ashby](https://developers.ashbyhq.com/docs/public-job-posting-api):
  Nubank, Airwallex, Belvo, Enter, PPRO, Oscilar, Avra, Kraken, Supabase, Hopper, PostHog, Mural Pay,
  Sensor Tower, ClickHouse e outras;
- [Posting API do SmartRecruiters](https://developers.smartrecruiters.com/docs/posting-api):
  Serasa Experian, Itaú Unibanco, Bosch, Wise e FEMSA (só vagas no Brasil; sem descrição, então
  a força fica "a confirmar");
- [Rota pública da página de divulgação da InHire](https://docs.inhire.com.br/guides/guias/pagina-de-divulgacao/listar/)
  (sem autenticação; o tenant vai no cabeçalho `X-Tenant`): Alelo, Nuvemshop, Loggi, Olist,
  Webmotors, Neoway, Sympla, Conta Azul, Daki, Dock, Livelo, Cielo, Mottu, BRQ, Jeitto,
  Sicredi, B3, Alice, Frete.com, Solfácil, Reclame AQUI, Mercado Bitcoin, Shopee, Bradesco e outras
  369. Sem descrição na lista, então a força fica "a confirmar". "BR" no fim do local vira "Brasil"; remoto só quando a vaga declara.
- [Feed RSS da página de vagas do Teamtailor](https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide)
  (público, sem autenticação): Loft, Swile, Leroy Merlin, Keyrus, Sinch e outras 7. Traz
  descrição, local e modalidade. A Swile
  publica no Lever e no Teamtailor; a mesma vaga nos dois aparece com o aviso de equivalente.
- [API pública da Himalayas](https://himalayas.app/docs/remote-jobs-api) (agregador de vagas
  remotas, sem chave): só as abertas a quem mora no Brasil. O link leva à Himalayas, como
  pedem os termos deles.
- [API pública do 4dayweek](https://4dayweek.io/developers) (agregador de vagas com jornada
  flexível ou remotas, sem chave): só as de Produto que aceitam o Brasil. Crédito a
  [4dayweek.io](https://4dayweek.io), com o link da vaga lá.

- Feed XML público do [portal de vagas do Google](https://www.google.com/about/careers/applications/jobs/feed.xml):
  só as vagas com local no Brasil, com descrição;
- [Mapa do site](https://www.sitemaps.org/protocol.html) e [dados estruturados da
  vaga](https://schema.org/JobPosting) (`mapas.py`): Uber, Mercado Livre e Coca-Cola, só vagas no
  Brasil. São os padrões que essas empresas publicam para programas de busca. O app lê devagar,
  no máximo 30 páginas por busca, e guarda o que já leu em `cache_mapas/` (fora do Git). Na primeira
  vez, a Uber leva várias buscas para ficar completa.

As fontes são consultadas em paralelo (12 de cada vez); o relatório segue a ordem da lista.

Para incluir outra empresa que use uma dessas plataformas, basta uma linha em `FONTES`
(`agente_vagas.py`), por exemplo `Fonte("Empresa", "ashby", "slug-no-ashby", chave="ashby:slug")`.

Não usa credenciais nem dependências externas, só a biblioteca padrão do Python.

## Requisitos

- Python 3.9 ou superior. Para conferir:

```powershell
python --version
```

Se aparecer "Python was not found", instale com:

```powershell
winget install --id Python.Python.3.12 -e --scope user
```

Depois **feche e reabra o PowerShell**.

## Rodar (PowerShell, dentro desta pasta)

```powershell
python agente_vagas.py
```

Gera `vagas_produto.csv` (todas as vagas de Produto), imprime um relatório por fonte e
lista separadamente as **vagas novas** desde a última consulta bem-sucedida.

### Vagas novas

- **Primeira execução:** salva a referência em `estado_vagas.json` e não marca nada
  como novo.
- **Execuções seguintes:** cada fonte é comparada, por empresa + ID, com a última
  consulta **bem-sucedida dela**. O que não existia lá aparece como novo.
- **Se uma fonte falhar:** a referência dela fica intocada, e a vaga nova aparece quando
  a fonte voltar a responder.
- **Se uma fonte que tinha vagas responder com zero:** aparece um `[AVISO]`, a última
  lista válida é preservada e, quando a fonte volta, nada antigo é anunciado como novo.
- Para recomeçar do zero, apague ou renomeie `estado_vagas.json`. A próxima execução
  cria uma nova referência.

Para guardar só a lista das novas num arquivo de texto (o relatório continua aparecendo
no terminal):

```powershell
python agente_vagas.py > novas.txt
```

Outras opções:

```powershell
python agente_vagas.py --saida minhas_vagas.csv
```

```powershell
python agente_vagas.py --somente-remoto
```

```powershell
python agente_vagas.py --estado outra_referencia.json
```

```powershell
python agente_vagas.py --help
```

Para abrir o CSV no Excel:

```powershell
Invoke-Item .\vagas_produto.csv
```

### Colunas do CSV

| coluna             | Greenhouse (iFood, Wellhub) | Lever (CI&T) |
|--------------------|-----------------------------|--------------|
| `nova`             | `sim` se a vaga não estava na última consulta bem-sucedida da fonte; senão `não` | igual |
| `empresa`          | iFood / Wellhub             | CI&T |
| `id_vaga`          | `jobs[].id` (número)        | `id` (UUID) |
| `cargo`            | `jobs[].title`              | `text` (título oficial, com o `[Job - N]`) |
| `localidade`       | `jobs[].location.name`      | `categories.allLocations` unidas por `; ` |
| `remoto_explicito` | `sim` só se a localidade disser remoto/remote; senão `não declarado` | pela `modalidade` declarada (`remoto` → `sim`; `híbrido`/`presencial` → `não`); sem modalidade, igual ao Greenhouse |
| `link`             | `jobs[].absolute_url`       | `hostedUrl` |
| `modalidade`       | sempre vazio (o Greenhouse não informa) | `workplaceType`: `remoto`, `híbrido`, `presencial` ou vazio |

No **Ashby (Nubank)**: `id_vaga` = `id` (UUID), `cargo` = `title`, `localidade` = `location`
mais os `secondaryLocations` unidos por `; `, `link` = `jobUrl` e `modalidade` vem do
`workplaceType` (`Remote`, `Hybrid`, `OnSite`), como no Lever. O campo `isRemote` é
ignorado, porque vem `true` até em vagas híbridas.

### Aderência (opcional): `--criterios`

```powershell
python agente_vagas.py --criterios perfil/criterios.json
```

Copie `criterios.exemplo.json` (fictício) para `perfil/criterios.json` e troque pelos seus
dados. A pasta `perfil/` fica fora do Git. Sem `--criterios`, nada muda. Com a opção, o CSV
ganha 6 colunas no fim, e o stdout ganha a lista "Preparar primeiro" (top 10).

| coluna | o que é |
|---|---|
| `vale_candidatar` | `sim`, ou `não: <motivo>` (hoje: contratante bloqueada, ou salário declarado, comparável e abaixo do seu mínimo) |
| `pendencias` | o que falta confirmar (contratante, salário, modalidade, local, núcleo, lacunas, teto de força aplicado); **não** impede o `sim` |
| `forca` | `alta` (2+ sinais), `média` (1), `baixa` (0) ou `a confirmar` (sem descrição); um teto (ex.: foco em dados) ou uma lacuna exigida limita a `média` |
| `evidencias` | `domínio ou habilidade: «frase da vaga»`, uma por domínio do CV ou habilidade forte exigida, para você conferir |
| `bonus` | ex.: Growth, empresa favorita, remoto (o que conta é definido nos critérios); só desempatam |
| `ordem_preparo` | 1, 2, 3… entre as que valem candidatura (força > sinais > bônus > sua ordem de empresas); vazio no `não` |

### Uso diário: tela local da fila de vagas

```powershell
python servidor.py
```

Abre `http://127.0.0.1:8765` no navegador. Nada para instalar: só a biblioteca padrão do
Python. O servidor só escuta no seu computador e só aceita pedidos da própria tela. Para
desligar: Ctrl+C no terminal. Fechar a aba não perde nada.

- **Atualizar vagas** roda o mesmo motor da linha de comando (coleta, ranking, vetos, vagas
  novas) e mostra se a busca foi completa ou qual fonte falhou.
- A lista mostra **todas** as vagas elegíveis e abre nas `A revisar`, na ordem de preparo,
  com cargo, empresa, link oficial e força. O motivo do encaixe ("Por que") e os pontos a
  confirmar ficam em "Ver detalhes".
- Cada vaga tem um status (`A revisar`, `Em espera`, `Aplicado`, `Reprovado`, `Descartado`),
  salvo assim que você troca a opção. `Aplicado` é uma marcação sua, depois de enviar a
  candidatura; a tela não envia nada.
- `Reprovado` é para quando a empresa responde com a negativa. Só uma vaga `Aplicado` pode ir
  para `Reprovado` (a opção fica desabilitada nos outros status); dá para voltar se foi
  engano.
- Ao marcar `Descartado`, aparecem um **motivo** e uma **observação**, ambos opcionais, com
  o botão "Salvar motivo". Motivos: Remuneração abaixo do mínimo; Local ou frequência
  presencial inviável; Escopo pouco aderente; Requisito obrigatório que não atendo; Vaga
  encerrada ou link indisponível; Vaga duplicada; Outro. Voltar para `A revisar` apaga o
  motivo e mantém a observação. Salário desconhecido não é descarte (fica "a confirmar"),
  e o veto à contratante continua automático.
- `Em espera` guarda uma vaga para depois, sem descartá-la. Ao marcar, aparece
  **Aguardando** (opcional): escolha outra vaga da fila ou uma empresa, e "Salvar espera".
  O cartão mostra o que ela aguarda e o status atual dessa vaga. Nada é reativado
  sozinho; voltar para outro status apaga o vínculo.
- As marcações ficam em `fila_status.json` (fora do Git), pela chave fonte + ID. Nenhuma
  busca apaga uma marcação. Vaga que some fica com o aviso "não apareceu na última busca";
  fonte que falha deixa o aviso "fonte falhou na última busca". Nada é dado como fechado.
- Vagas vetadas ficam fora da fila.
- **Vagas do exterior:** com `"exterior_so_remoto": true` nos critérios, só entram as 100%
  remotas que aceitam quem mora no Brasil (Brasil, América Latina, Américas ou qualquer
  lugar). As outras não entram, e as que já estavam sem nenhuma marcação sua saem na busca
  seguinte. A tela mostra quantas ficaram de fora. O próximo item vale sem esse critério.
- Cada cartão mostra a localidade e a modalidade. Vagas **claramente** fora do Brasil
  (presencial ou híbrido com todos os locais no exterior) ficam numa seção recolhida no
  fim, **"Fora do Brasil (N)"**, que abre com um clique. Nada é descartado: status, motivo
  e observação funcionam igual lá dentro. Remoto sem país, remoto ligado a outro país,
  cidade desconhecida e modalidade não informada ficam na lista principal.
- Na primeira abertura, a fila é montada com as vagas elegíveis do `vagas_produto.csv` já
  coletado (com `--criterios`), todas como `A revisar`.
- O `vagas_produto.csv` continua sendo gravado a cada busca, só como exportação.
- **Lote do dia:** `python lote.py` faz a mesma busca e separa as próximas 20 vagas para
  candidatura em `perfil/lotes/` (fora do Git). Não envia nada nem muda status.
- **Adicionar vaga por link** (no topo da tela): cole o link oficial (`https://`) e digite
  empresa e cargo. A tela não abre nem lê a página. A vaga entra como `A revisar`, com a
  etiqueta "adicionada por link", e não vai para o CSV. Se o link já estiver na fila
  (ignorando só `#...` e parâmetros de rastreio como `utm_*`), a tela avisa e nada muda.
  Empresa bloqueada é recusada. Se uma busca depois trouxer o mesmo link, fica um cartão
  só, com o seu status, motivo e observação.
- **Confirmar no portal oficial** (opção no mesmo formulário). A tela consulta a rota pública
  da plataforma antes de adicionar: Greenhouse, Lever, Ashby, SmartRecruiters, InHire e
  Teamtailor. Se a vaga estiver encerrada, não entra. Se estiver aberta, entra como confirmada
  e ganha os avisos de requisitos da descrição oficial. Amazon, Meta e Mercado Livre não têm rota pública: entram
  como "não confirmada".
- **Situação** de cada vaga, numa etiqueta: `Nova pra mim`, `Já recomendada`, `Aplicado` ou
  `Equivalente a uma já aplicada`. A mesma vaga com outro ID é achada comparando descrição,
  equipe, escopo e local; uma candidatura registrada por e-mail com o mesmo ID também conta.
  Na dúvida, a etiqueta é **Possível equivalente**: nada é unido nem escondido.
- **Disponibilidade**, em outra etiqueta: `Aberta`, `Encerrada` ou `A confirmar`.
- **Requisitos explícitos antes de abrir a vaga**, com o trecho do anúncio, separados em
  **obrigatório** e **desejável**. Os tipos são:
  - vaga afirmativa ou exclusiva (ex.: PcD, em vermelho);
  - experiência num domínio específico;
  - idioma;
  - viagens;
  - formação.

  Uma **recusa anterior na mesma equipe** aparece só como contexto discreto. Nada disso muda
  status nem ordem.
- Depois de cada "Atualizar vagas", a tela confere no portal oficial as vagas que sumiram da
  busca ou foram adicionadas por link. Só a API oficial da plataforma (Greenhouse, Lever,
  SmartRecruiters) encerra. Link quebrado, erro ou bloqueio ficam `A confirmar`. Uma vaga
  encerrada `A revisar`/`Em espera` vai para `Descartado`, com o motivo "Vaga encerrada ou
  link indisponível". Se você já aplicou, o status fica e a vaga só mostra `Encerrada`.

Opções: `--dados PASTA` (onde ficam referência, CSV e fila; padrão: esta pasta),
`--criterios ARQUIVO` (padrão: `perfil/criterios.json`), `--porta 8766` (se a 8765 estiver
ocupada) e `--sem-navegador`. Se a fila estiver ilegível, a tela não abre e nada é
sobrescrito (código 6).

**Atalho na Área de Trabalho.** O `Fila de Vagas.cmd`, nesta pasta, faz o mesmo que
`python servidor.py` sem precisar abrir terminal: dê dois cliques nele (ou num atalho para
ele na Área de Trabalho). A janela preta é o servidor: deixe-a aberta (pode minimizar) e
feche-a para desligar a tela. Se a tela já estiver aberta, um novo clique só abre o
navegador nela. Se der erro (Python não encontrado, porta ocupada por outro programa,
fila ilegível), a janela fica parada mostrando a mensagem. O `.cmd` procura o Python em
`%LOCALAPPDATA%\Programs\Python\Python312`; se instalar outra versão, ajuste essa linha.

### Negativas por e-mail → `Reprovado` (`negativas.py`)

Uma tarefa agendada do app do Claude roda às 9h, 12h, 15h, 18h e 21h (modelo Sonnet), com o
app aberto. Em todas as vezes, ela põe a etiqueta Vagas do Gmail nos e-mails de processo
seletivo. As confirmações de candidatura também ficam lidas e saem da caixa de entrada;
recusas, testes, entrevistas e mensagens de recrutadores continuam nela, só com a etiqueta.
Uma vez por dia, na primeira rodada a partir do meio-dia, ela também lê o Gmail pelo conector,
grava os e-mails de processo seletivo dos últimos 7 dias em `negativas_entrada.json` (fora do
Git) e roda o comando abaixo. As outras rodadas não rodam o comando, para não apagar o
relatório do dia. A tarefa nunca envia nem apaga e-mails.
Um filtro criado no próprio Gmail põe a etiqueta na chegada, pelos endereços dos sistemas de
vagas, mesmo com o app fechado. A tarefa completa o trabalho: etiqueta o que vem de outros
endereços e tira da caixa de entrada as confirmações, inclusive as que o filtro já etiquetou.

```powershell
python negativas.py --emails negativas_entrada.json            # aplica
python negativas.py --emails negativas_entrada.json --simular  # só mostra
```

- É negativa só com uma frase clara de recusa (português, inglês ou espanhol), inclusive pelo
  salário ("sua pretensão salarial está desalinhada"). E-mail de confirmação ("se você não for
  selecionado…") não conta.
- A vaga precisa estar como `Aplicado`, a empresa precisa aparecer no remetente, no nome do
  remetente ou no assunto, e o cargo é comparado com o texto. Casamento claro → `Reprovado`,
  com a negativa anotada na observação (a observação antiga fica). Na InHire, o nome curto no
  remetente já liga o e-mail à vaga, mesmo que a fila mostre outro nome para a empresa, e o
  endereço `inhire.app` não conta como a empresa InHire.
- A tarefa lê todo e-mail vindo de um sistema de vagas (InHire, Greenhouse, Gupy e outros),
  qualquer que seja o assunto: há recusa com assunto que parece propaganda.
- Qualquer dúvida (ex.: duas vagas da mesma empresa sem cargo no e-mail, ou a empresa só
  no corpo e o cargo da fila escrito de outro jeito) → nada muda; o e-mail aparece em
  "A decidir" no `negativas_relatorio.md` até você marcar na tela.
- Se a negativa é de uma vaga que você já marcou como `Reprovado`, nada muda; o relatório só
  avisa. Se há outra vaga `Aplicado` com cargo parecido, o e-mail vai para "A decidir".
- Cada e-mail é processado uma vez (`negativas_estado.json`). Exceção: um e-mail que antes
  não parecia negativa é relido se reaparecer e uma frase nova o reconhecer (a tarefa busca
  os últimos 7 dias). Com a tela aberta, ela relê a fila quando o arquivo muda, inclusive
  antes de gravar o resultado da busca. Se mesmo assim uma negativa sumir da fila (a vaga
  voltou a `Aplicado` com data anterior à negativa), a próxima execução a refaz e avisa em
  "Reprovado refeito". `Aplicado` marcado por você depois da negativa é respeitado.
- **Confirmações de candidatura** ("Recebemos sua candidatura… (ID: 123)", "Thanks for
  applying") **só viram sugestões**; nada é gravado sem você confirmar. O relatório separa:
  "Sugestão: marcar Aplicado" (o ID ou o link da vaga está no e-mail) e "Possível candidatura"
  (só o cargo bate). Sem vaga na fila, a sugestão é de **candidatura externa**. Para gravar:

  ```powershell
  python negativas.py --confirmar ID_DO_EMAIL                 # a vaga sugerida
  python negativas.py --confirmar ID_DO_EMAIL=CHAVE_DA_VAGA   # quando há mais de uma
  ```

  A vaga da fila vai para `Aplicado`, com nota; a externa entra no `negativas_estado.json`.
  Uma negativa posterior marca a externa como `reprovada`. A tela usa esse registro para as
  etiquetas de situação e de equivalente.

### Disponibilidade no portal oficial (`verificar_links.py`)

```powershell
python verificar_links.py --simular   # só mostra
python verificar_links.py             # grava a disponibilidade
```

Confere as mesmas vagas que a tela confere depois de "Atualizar", até 40 por rodada, incluindo
as que você já aplicou. Só a API oficial da plataforma encerra. Link quebrado, falha de rede,
bloqueio ou portal sem rota pública ficam `A confirmar`, sem mudar o status. `Aplicado` e
`Reprovado` nunca viram `Descartado`.

### Entrada por portal oficial (`entrada_portal.py`)

```powershell
python entrada_portal.py --links links.json --simular
python entrada_portal.py --links links.json
```

`links.json` é uma lista de `{"link": "https://…", "empresa": "Nome"}`, por exemplo vinda de
uma busca na web. Só entra na fila a vaga que o portal devolve como aberta, com cargo e local
do próprio portal. As demais vão para o relatório com o motivo. Amazon, Meta e Mercado Livre
nunca entram por aqui, porque não têm rota pública para confirmar.

### Exportar candidaturas (`exportar.py`)

Na tela, abra **Exportar candidaturas**. A planilha (.xlsx) traz as vagas `Aplicado`,
`Reprovado` e `Descartado`, mais as candidaturas registradas por e-mail fora da fila, com:
empresa, cargo, status, data da inscrição, data da reprovação ou do descarte, motivo do
descarte, local, modalidade, link, origem e um identificador fixo. A observação livre não sai.

- **Data da inscrição:** o dia em que a vaga foi marcada `Aplicado` (campo `aplicado_em`).
  Ela fica quando a vaga vira `Reprovado`, não muda ao editar a observação e é apagada se a
  vaga volta para `A revisar` ou `Em espera`. Confirmação por e-mail usa a data do e-mail.
- **Só o que é novo:** `exportacoes_estado.json` guarda o status com que cada item saiu. A
  exportação seguinte traz só o que é novo (coluna Novidade = "Nova") ou mudou de status
  ("Mudou: Aplicado → Reprovado"). Nada novo → nenhum arquivo. "Exportar tudo de novo" inclui
  o que já foi enviado, como "Já enviada".
- Os arquivos ficam em `exportacoes/` (fora do Git) e baixam no navegador.

```powershell
python exportar.py            # novidades
python exportar.py --tudo     # tudo
python exportar.py --simular  # só as contagens
```

### Cópia de segurança (`copia_seguranca.py`)

A fila, os currículos e as respostas ficam fora do Git, então só existem neste computador. Diga onde
guardar as cópias em `perfil/copia_seguranca.json`, fora da pasta do projeto:

```json
{"destinos": ["C:/caminho/das/copias"], "manter": 14}
```

O lote do dia faz uma cópia por dia antes de mexer na fila. Para fazer, conferir ou restaurar à mão:

```powershell
python copia_seguranca.py
python copia_seguranca.py --conferir ARQUIVO.zip
python copia_seguranca.py --restaurar ARQUIVO.zip --para PASTA_VAZIA
```

- Cada cópia é relida e comparada depois de gravada. Restaurar nunca escreve por cima.
- Ficam as 14 mais recentes; só saem arquivos com o nome que o programa dá.
- O `.zip` não tem senha. Cópia no mesmo computador protege de erro e arquivo estragado, não de defeito
  no disco: para isso, inclua um segundo destino.

### Verificação antes de publicar (`verificar_publicacao.py`)

Barra o commit que levaria segredo ou dado pessoal: chave, senha, CPF, telefone, e-mail, caminho com
nome de usuário e arquivos como `perfil/`. Seus próprios termos ficam em `perfil/termos_privados.txt`,
um por linha. O aviso mostra o arquivo, a linha e o tipo, nunca o conteúdo. Para ligar no seu clone:

```powershell
git config core.hooksPath .githooks
```

Antes de cada envio, o gancho também roda todos os testes. O GitHub repete a verificação a cada
publicação (`.github/workflows/verificar.yml`), só com permissão de leitura; lá, os seus termos
privados não existem, então a conferência deles acontece só no seu computador.

### Agente avaliador de vagas (`.claude/agents/`, `avaliacao_agente.py`)

Experimento: três agentes do Claude Code avaliam uma vaga em etapas, e o resultado é medido contra as
decisões que você já tomou. Eles não se inscrevem, não mudam a fila e só leem e gravam arquivos.

1. `leitor-de-requisitos`: separa o obrigatório do desejável, com o trecho do anúncio. Não conhece você.
2. `avaliador-de-aderencia`: compara com o seu perfil e recomenda aplicar ou descartar.
3. `critico-da-avaliacao`: tenta derrubar a conclusão e grava a decisão final.

```powershell
python avaliacao_agente.py preparar --rodada piloto --casos 12
python avaliacao_agente.py medir --rodada piloto
python avaliacao_agente.py revisar --rodada amostra --respostas "1 aplicar, 2 descartar, 3 duvida"
```

- `preparar` usa anúncios já guardados e tira a sua decisão dos casos, para o agente não ver a resposta.
- `medir` mostra em quantas vagas o agente e a força do app concordam com você, e onde divergem.
- `revisar` guarda o que você responde ao rever uma vaga sem ver a decisão antiga. A resposta nova vale
  sobre a da fila, e "duvida" tira a vaga da medida. A fila não muda. Rode os agentes **antes** de responder: o Claude
  Code copia as suas últimas mensagens para cada agente, e as respostas chegariam a eles.
- O grupo `treino` serve para ajustar as instruções; o grupo `prova`, só para a medida final.
- Entre uma etapa e outra, peça no Claude Code: "use o agente leitor-de-requisitos na rodada piloto". Os
  agentes usam o seu plano do Claude. Agente criado ou alterado com a sessão aberta só vale com certeza na
  próxima: até lá, a sessão pode usar a versão antiga das instruções.

### Pretensão por vaga (`salario.py`, agente `pesquisador-de-salario`)

Em vez de pedir o mesmo valor em toda vaga, o agente pesquisa quanto o mercado paga pelo cargo e pelo
nível, e o código transforma isso numa sugestão. Nada é enviado e a fila não muda. A rotina da manhã faz
isso para as vagas que valem a pena, e o valor só é usado depois que você aprova.

```powershell
python salario.py preparar --rodada AAAA-MM-DD --vagas perfil/lotes/AAAA-MM-DD.json --so CHAVE1 CHAVE2
python salario.py calcular --rodada AAAA-MM-DD
```

Entre os dois comandos, peça no Claude Code: "use o agente pesquisador-de-salario na rodada
AAAA-MM-DD". Sem `--so`, entram todas as vagas do arquivo.

1. O anúncio tem faixa: sugere o meio dela, na moeda e no período do anúncio. Na Himalayas, a faixa vem
   também dos campos de salário da API.
2. Não tem: sugere o meio da faixa de mercado daquele cargo e nível, na média das pesquisas com método
   que o agente achou. Em vaga PJ, usa a mesma proporção entre a sua pretensão PJ e a CLT.
3. Pesquisa fraca: fica com o seu valor padrão.
4. O anúncio não diz o contrato: mostra o valor CLT e o equivalente PJ.
5. Nunca sugere abaixo do seu mínimo; se a faixa do anúncio inteira fica abaixo, avisa e não sugere.

O agente tem internet, então recebe só cargo, empresa, local, contrato e os trechos do anúncio sobre
dinheiro, contrato e experiência. O seu mínimo e a sua pretensão ficam em `perfil/`, e só o código lê.

### Etiqueta "Usar currículo N" (`curriculos.py`)

Cada vaga na tela mostra qual versão do currículo usar. As categorias e as palavras que as
identificam ficam em `perfil/curriculos.json`, fora do Git. Copie `curriculos.exemplo.json`
(fictício) para começar. A regra:

1. a primeira categoria (na ordem do arquivo) com uma palavra no cargo;
2. senão, a categoria que lista a empresa;
3. senão, a categoria `padrao`.

Passe o mouse na etiqueta para ver o motivo. Outro arquivo: `--curriculos CAMINHO`. Nada é
gravado na fila.

### Resumo com até 5 vagas (`--resumo`)

```powershell
python agente_vagas.py --criterios perfil/criterios.json --resumo resumo_vagas.md
```

Grava `resumo_vagas.md` (fora do Git), um texto curto com até 5 vagas para preparar, na
ordem de preparo atual. Para cada vaga, o resumo traz empresa, cargo, força, link oficial,
até 2 motivos ("Por que") e as pendências ("A confirmar"). O CSV completo continua igual,
com ou sem `--resumo`.

- As 5 vagas são as 5 primeiras da **ordem de preparo**. As seções **novas** (desde a última
  consulta bem-sucedida) e **já vistas** só separam a exibição: uma nova mais fraca não tira
  uma já vista mais forte. Se houver novas abaixo do top 5, o resumo diz quantas.
- **Falha ao gravar o resumo:** o app sai com código `5`, o resumo anterior fica como estava
  e a referência de vagas novas não é atualizada. Na próxima execução, as novas continuam
  aparecendo como novas.
- **Primeira execução:** o resumo avisa que a referência está sendo criada e não marca nada
  como novo.
- **Fonte que falhou ou veio vazia:** o resumo abre com `⚠ RESULTADO PARCIAL`. Nesse caso,
  "nenhuma vaga nova" vale só para as fontes que responderam.
- **Vetadas** (contratante bloqueada ou salário abaixo do mínimo) ficam fora da lista e
  aparecem só na contagem do rodapé.
- `--resumo` exige `--criterios`. Sem ele, o app sai com código `4` e não altera nada.

### Relatório e código de saída

O relatório sai no **stderr** e a lista de vagas novas no **stdout**. Exemplo
ilustrativo (os números variam):

```
=== Relatório por fonte ===
[OK]    iFood (ifoodcarreiras): 84 vagas lidas, 6 de Produto no CSV
        comparado com a consulta de 2026-12-04 13:03: 1 vagas novas no board, 1 de Produto
[FALHA] Wellhub (gympass): HTTP 404 Not Found
        referência anterior preservada (consulta de 2026-12-04 13:03)
Duplicatas removidas (empresa+ID): 0
ATENÇÃO: 1 de 2 fonte(s) falharam; o CSV está INCOMPLETO.

=== Vagas novas de Produto (1) ===
- iFood | Senior Product Manager | Brasil
  https://job-boards.greenhouse.io/ifoodcarreiras/jobs/...
```

Para ver o código de saída depois de rodar:

```powershell
$LASTEXITCODE
```

`0` = todas as fontes OK · `1` = alguma fonte falhou (CSV parcial) · `2` = todas falharam ·
`3` = `estado_vagas.json` ilegível (nada foi alterado) · `4` = arquivo de `--criterios`
ausente ou inválido, ou `--resumo` sem `--criterios` (nada foi alterado) · `5` = o resumo
não pôde ser gravado (a referência não foi atualizada; rode de novo).

## Testes (offline, com exemplos locais)

```powershell
python -m unittest -v
```

## Validar a etapa 3 (vagas novas)

Rode na pasta do projeto, num PowerShell novo. Os passos 2 a 5 usam arquivos `teste_*`
e não tocam na sua referência real (`estado_vagas.json`).

1. Testes automáticos (esperado: `OK` no fim; eram 25 testes na etapa 3, hoje são 44):

```powershell
python -m unittest -v
```

2. Primeira consulta real (esperado: "referência inicial salva" nas duas fontes e
   "nada a comparar"):

```powershell
python agente_vagas.py --estado teste_estado.json --saida teste_vagas.csv
```

3. Segunda consulta (esperado: "comparado com a consulta de ...", em geral 0 novas):

```powershell
python agente_vagas.py --estado teste_estado.json --saida teste_vagas.csv
```

4. Simular uma vaga nova. Este comando apaga **só do arquivo de teste** o ID da primeira
   vaga de Produto do iFood. A próxima consulta deve listá-la em "Vagas novas de Produto
   (1)", com `nova = sim` no CSV:

```powershell
$id = (Import-Csv teste_vagas.csv | Where-Object empresa -eq 'iFood' | Select-Object -First 1).id_vaga; $e = Get-Content teste_estado.json -Raw | ConvertFrom-Json; $e.fontes.ifoodcarreiras.ids = @($e.fontes.ifoodcarreiras.ids | Where-Object { $_ -ne $id }); $e | ConvertTo-Json -Depth 5 | Set-Content teste_estado.json -Encoding utf8
```

```powershell
python agente_vagas.py --estado teste_estado.json --saida teste_vagas.csv
```

5. Limpar os arquivos de teste:

```powershell
Remove-Item teste_estado.json, teste_vagas.csv
```

O retorno vazio não dá para provocar contra a API real. Ele é coberto pelo teste
`test_retorno_vazio_preserva_referencia_e_volta_sem_novas` (passo 1).

## Validar a etapa 4 (conector Lever / CI&T)

São dois testes: "não quebrou o antigo" e "o novo funciona de verdade".

**1. Não quebrou o antigo** (offline, com os mesmos dados fixos de antes):

```powershell
python -m unittest tests.test_lever -v
```

Esperado: `OK`, incluindo `test_sucesso_igual_ao_gabarito` e
`test_falha_do_wellhub_igual_ao_gabarito`. Eles comparam a saída atual do Greenhouse com
o gabarito gerado pelo código do commit `ee5df8b` (ver `tests/dados/LEIA-ME.md`).

**2. O novo funciona** (ao vivo, com arquivos de teste):

```powershell
python agente_vagas.py --estado teste_estado.json --saida teste_vagas.csv
```

Esperado: `[OK]` nas três fontes e, na CI&T, `referência inicial salva`. Depois liste as
vagas da CI&T:

```powershell
Import-Csv teste_vagas.csv | Where-Object empresa -eq 'CI&T' | Format-List cargo, localidade, modalidade, remoto_explicito, link
```

Abra cada `link` no navegador e confira o título e a modalidade (na página da vaga, logo
abaixo do título: Remote, Hybrid ou On-site). Para comparar com a lista do portal, use
https://jobs.lever.co/ciandt?location=Brazil.

Limpar:

```powershell
Remove-Item teste_estado.json, teste_vagas.csv
```

## Arquivos

- `agente_vagas.py`: linha de comando, fontes, CSV e relatório.
- `conectores.py`: um conector por plataforma (Greenhouse, Lever e Ashby) que traduz a resposta
  da API para o formato de vaga do app.
- `regras.py`: regras puras (filtro de Produto, remoto e deduplicação).
- `aderencia.py`: regra de aderência v2 (vale candidatar, pendências, força, bônus, ordem).
- `servidor.py`: tela local (servidor só em 127.0.0.1) que usa o mesmo motor.
- `Fila de Vagas.cmd`: abre a tela com dois cliques (sem terminal).
- `web/index.html`: a tela (HTML, CSS e JavaScript num arquivo, sem nada externo).
- `fila.py`: regras da fila (juntar a busca com suas marcações, marcar, gravar).
- `localizacao.py`: grupo de localização de cada vaga na tela e a regra que diz se uma vaga
  do exterior aceita quem mora no Brasil.
- `requisitos.py`: requisitos explícitos do anúncio (obrigatório ou desejável).
- `equivalencia.py`: mesma vaga com outro ID, situação, disponibilidade e recusa na equipe.
- `mapas.py`: vagas pelo mapa do site (Uber, Mercado Livre, Coca-Cola), com o que já foi lido em
  `cache_mapas/` (fora do Git).
- `portais.py`: confirma no portal oficial (rotas públicas) se uma vaga está aberta.
- `verificar_links.py`: disponibilidade das vagas que sumiram da busca (só a API oficial encerra).
- `entrada_portal.py`: insere na fila só vagas confirmadas no portal oficial.
- `negativas.py`: negativas e confirmações de candidatura vindas do e-mail.
- `exportar.py`: planilha das candidaturas, só com o que é novo desde a última exportação.
- `fila_status.json`: suas marcações (fora do Git).
- `lote.py`: atualiza a fila e separa o lote do dia (`perfil/lotes/`), sem enviar nada.
- `avaliacao_agente.py` e `.claude/agents/`: agentes que avaliam vagas e a medida de acerto deles.
- `salario.py`: pretensão sugerida por vaga, a partir da pesquisa do agente `pesquisador-de-salario`.
- `copia_seguranca.py`: cópia diária dos dados que ficam fora do Git, conferida depois de gravada.
- `verificar_publicacao.py`, `.githooks/`, `.github/workflows/verificar.yml`: barram segredo, dado
  pessoal e teste com falha antes e depois de publicar.
- `resumo.py`: monta o resumo diário (`--resumo`) a partir do que o app já calculou.
- `resumo_vagas.md`: o resumo gerado (fora do Git).
- `criterios.exemplo.json`: formato dos critérios, com dados fictícios.
- `perfil/` (fora do Git): critérios pessoais e cópias fixas de calibração.
- `novidades.py`: referência por fonte e comparação para detectar vagas novas.
- `tests/`: testes das regras, do fluxo completo, das vagas novas, do Lever, do Ashby, de VTEX, QuintoAndar, EBANX, Jusbrasil, Jeeves e Airwallex, da descoberta ampla, do SmartRecruiters, da InHire e do Teamtailor
  (lote de dezembro), da localização, da aderência, do resumo, da fila e da tela (dados fictícios), com uma busca falsa. `tests/dados/` tem as respostas fixas e o gabarito "antes".
- `estado_vagas.json`: referência local, gerada na primeira execução e fora do Git.
- `SPEC.md`: escopo e decisões.
- `PROJETO.md`: etapas, o que falta e o próximo passo.
- `FONTES.md`: mapa de empresas (portal oficial, sistema, acesso e recomendação).
