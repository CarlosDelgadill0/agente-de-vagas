# FONTES: mapa de empresas (etapa 8B)

Pesquisa concluída em 2026-12-04; atualizado em 2026-12-07. **Mapa, não integração:** só as empresas marcadas como
"no app" são consultadas pelo agente; as demais ficam aqui como referência. Links abertos e
conferidos em 2026-12-04. Regras: só APIs públicas documentadas ou feeds autorizados; nada
de login, credencial da empresa, contornar bloqueio, LinkedIn ou Glassdoor.

## No app

| Empresa | Portal oficial | Sistema | Acesso |
|---|---|---|---|
| iFood | https://job-boards.greenhouse.io/ifoodcarreiras | Greenhouse | API pública do Job Board |
| Wellhub | https://job-boards.greenhouse.io/gympass | Greenhouse | API pública do Job Board |
| CI&T | https://jobs.lever.co/ciandt | Lever | API pública de postings |
| Nubank | https://jobs.ashbyhq.com/nubank | Ashby | API pública de publicação de vagas (etapa 8A) |
| VTEX | https://job-boards.greenhouse.io/vtex | Greenhouse | API pública do Job Board (etapa 8, depois da 8B) |
| Grupo QuintoAndar | https://job-boards.greenhouse.io/quintoandar | Greenhouse | API pública do Job Board (etapa 8, depois da 8B) |
| EBANX | https://job-boards.greenhouse.io/ebanx | Greenhouse | API pública do Job Board (etapa 8, descoberta por cargo) |
| Jusbrasil | https://job-boards.greenhouse.io/jusbrasil | Greenhouse | API pública do Job Board (etapa 8, descoberta por cargo) |
| Jeeves | https://jobs.lever.co/tryjeeves | Lever | API pública de postings (etapa 8, descoberta por cargo) |
| Airwallex | https://jobs.ashbyhq.com/airwallex | Ashby | API pública de publicação de vagas (etapa 8, descoberta por cargo) |
| Clara | https://job-boards.greenhouse.io/clara | Greenhouse | API pública do Job Board (descoberta ampla) |
| BTG Pactual | https://carreiras.btgpactual.com/ (quadro Greenhouse `btgpactual`) | Greenhouse | API pública do Job Board (descoberta ampla) |
| Agibank | https://job-boards.greenhouse.io/agibank | Greenhouse | API pública do Job Board (descoberta ampla) |
| C6 Bank | https://job-boards.greenhouse.io/c6bank | Greenhouse | API pública do Job Board (descoberta ampla) |
| XP Inc. | https://job-boards.greenhouse.io/xpinc | Greenhouse | API pública do Job Board (descoberta ampla) |
| Inter | https://boards.greenhouse.io/inter | Greenhouse | API pública do Job Board (descoberta ampla) |
| Stone | https://job-boards.greenhouse.io/stone | Greenhouse | API pública do Job Board (descoberta ampla) |
| Banco PAN | https://job-boards.greenhouse.io/bancopan | Greenhouse | API pública do Job Board (descoberta ampla) |
| Hotmart | https://job-boards.eu.greenhouse.io/hotmartcareersbr | Greenhouse | API pública do Job Board (descoberta ampla) |
| Wildlife Studios | https://job-boards.greenhouse.io/wildlifestudios | Greenhouse | API pública do Job Board (descoberta ampla) |
| Blip | https://job-boards.greenhouse.io/blip-global | Greenhouse | API pública do Job Board (descoberta ampla) |
| RD Station | https://job-boards.greenhouse.io/rdstation | Greenhouse | API pública do Job Board (descoberta ampla) |
| Arco Educação | https://job-boards.greenhouse.io/arcoeducacao | Greenhouse | API pública do Job Board (descoberta ampla) |
| Mobiauto | https://job-boards.greenhouse.io/mobiauto | Greenhouse | API pública do Job Board (descoberta ampla) |
| ília | https://job-boards.greenhouse.io/ilia | Greenhouse | API pública do Job Board (descoberta ampla) |
| Platform Science | https://job-boards.greenhouse.io/platformscience | Greenhouse | API pública do Job Board (descoberta ampla) |
| Arena.im | https://job-boards.greenhouse.io/arenaim | Greenhouse | API pública do Job Board (descoberta ampla) |
| Airbnb | https://careers.airbnb.com/ (quadro Greenhouse `airbnb`) | Greenhouse | API pública do Job Board (descoberta ampla) |
| Flash | https://jobs.lever.co/flashapp | Lever | API pública de postings (descoberta ampla) |
| Swile | https://jobs.lever.co/swile | Lever | API pública de postings (descoberta ampla) |
| Neon | https://jobs.lever.co/neon | Lever | API pública de postings (descoberta ampla) |
| Decolar | https://jobs.lever.co/despegar | Lever | API pública de postings (descoberta ampla) |
| Belvo | https://jobs.ashbyhq.com/belvo | Ashby | API pública de publicação de vagas (descoberta ampla) |
| Serasa Experian | https://jobs.smartrecruiters.com/Experian | SmartRecruiters | Posting API pública, só vagas no Brasil (descoberta ampla) |
| Itaú Unibanco | https://jobs.smartrecruiters.com/ItauUnibanco (citado em carreiras.itau.com.br) | SmartRecruiters | Posting API pública, só vagas no Brasil (descoberta ampla) |
| Bosch | https://jobs.smartrecruiters.com/BoschGroup | SmartRecruiters | Posting API pública, só vagas no Brasil (descoberta ampla) |
| Wise | https://jobs.smartrecruiters.com/Wise | SmartRecruiters | Posting API pública, só vagas no Brasil (descoberta ampla) |

## Descoberta ampla (2026-12-07)

Estratégia revista com a pessoa: um conector serve a muitas empresas, e o trabalho está em
descobrir quais empresas usam cada sistema. Sem scraping, sem endpoints internos, sem
credencial. O perfil não sai do computador: a aderência roda localmente.

**Como foi feita**
- **Por segmento:** ~280 empresas de polos de tecnologia (marketplace, e-commerce e
  delivery; fintech e pagamentos; SaaS B2B; big tech, mídia e games; e indústria, energia,
  agro e bancos com área de tecnologia). Nomes prováveis testados nas APIs públicas de
  Greenhouse, Lever, Ashby, SmartRecruiters e Workable: 4.615 consultas, 106 quadros.
- **Por cargo:** busca pública por "Product Manager", "Gerente de Produto", "Product
  Owner", "Senior/Staff/Group PM", "Head/Lead" e temas (marketplace, checkout, pagamentos)
  nos domínios desses sistemas. O link de cada resultado revela o sistema e o quadro.
- **Conferência de cada quadro:** o nome do quadro e o texto das vagas precisam citar a
  empresa (muitos sites de carreira recusam acesso automático; nada foi contornado).
- **Contagem:** com o filtro de Produto do app (sem Project Manager) e a regra de
  localização; "Produto no Brasil" separado de "remoto sem país" e de "fora do Brasil".

**Sistemas**
- SmartRecruiters: Posting API pública documentada
  (https://developers.smartrecruiters.com/docs/posting-api). Ganhou conector (só vagas com
  país Brasil, paginado; a lista não traz descrição, então a força fica "a confirmar").
- Workable: endpoint público documentado, mas nenhum quadro útil encontrado. Sem conector.
- Recruitee: a documentação passa a exigir token da empresa (prazo em 2027). Fora.
- Gupy, InHire, Workday e afins: continuam fora (sem acesso público documentado).

**Cadastradas (27):** ver "No app". Na validação (2026-12-07), com vagas de Produto no
Brasil: Serasa Experian 9, Clara 7, Bosch 4, BTG Pactual 3, Agibank 2, C6 Bank 2, XP 2,
ília 1, Platform Science 1, Arena.im 1, Airbnb 1, Wise 1. As demais entraram sem vaga de
Produto no Brasil hoje (Inter, Stone, Banco PAN, Hotmart, Wildlife, Blip, RD Station,
Arco, Mobiauto, Flash, Swile, Neon, Decolar, Belvo, Itaú), por serem polos de tecnologia
no Brasil; as da Decolar e da Swile hoje ficam na seção "Fora do Brasil".

**Encontradas e não cadastradas**
| Quadro | Motivo |
|---|---|
| Jobgether (Lever `jobgether`) | agregador que publica para empresas parceiras; contratante não fica claro |
| Um quadro de contratante vetada pela pessoa (nome omitido) | contratante vetada |
| Axon, Stripe, Adyen, Coinbase, Binance, Datadog, Spotify, Ebury, Payoneer, Epic Games, MongoDB, Elastic e outras globais | quase todas as vagas de Produto fora do Brasil ou remotas sem país; muito ruído para pouca vaga no Brasil |
| Valtech, Topsort, CharterUP, Launch Potato, Teachable, B Lab | sem vaga de Produto no Brasil ou quadro com poucas vagas fora do foco |
| Accor (SmartRecruiters) | 156 vagas no Brasil, nenhuma de Produto e fora do polo de tecnologia |
| Workable: `amazon`, `shopee`, `mercadolibre`, `luizalabs` | contas sem vagas; não são os portais oficiais dessas empresas |

**Indústria e outros setores:** Vale, Gerdau, Suzano, Embraer, WEG, Raízen, Natura,
Nestlé e outras grandes foram testadas e não têm quadro nesses sistemas abertos (a
maioria usa Workday, SuccessFactors ou Gupy). Bosch e Itaú entraram pelo SmartRecruiters.

## Monitoramento pelo portal oficial

Sem API pública documentada confirmada. A pessoa consulta o portal oficial; o app **não**
lê essas páginas: sem scraping e sem endpoints internos. Links abertos em 2026-12-07.

| Empresa | Portal oficial |
|---|---|
| Amazon | https://www.amazon.jobs/ |
| Google | https://www.google.com/about/careers/applications/jobs/results |
| Meta | https://www.metacareers.com/jobs |
| Apple | https://jobs.apple.com/pt-br/search |
| Netflix | https://explore.jobs.netflix.net/careers |
| Loggi | https://www.loggi.com/carreiras/ (vagas em https://loggi.inhire.app/vagas) |
| Alelo | https://www.alelo.com.br/trabalhe-conosco (vagas em https://alelo.inhire.app/vagas) |
| Nuvemshop | https://www.nuvemshop.com.br/trabalhe-na-nuvemshop (vagas em https://nuvemshop-tiendanube.inhire.app/vagas) |
| PagaLeve | https://pagaleve.gupy.io/ |
| ClickBus | https://clickbus.gupy.io/ (também tem quadro em https://clickbus.inhire.app/vagas) |
| Adobe | https://adobe.wd5.myworkdayjobs.com/external_experienced |
| Coca-Cola | https://careers.coca-colacompany.com/ (leva a https://coke.wd1.myworkdayjobs.com/coca-cola-careers) |
| Revolut | https://www.revolut.com/careers/ |

Loggi, Alelo e Nuvemshop entraram nesta lista depois da análise do InHire (abaixo).

**Adicionar vaga por link (2026-12-07, SPEC decisão 63):** recurso opcional. Uma vaga
vista num desses portais pode ser adicionada à fila pelo link oficial, com empresa e
cargo digitados. O link não é aberto. Ela entra como `A revisar`, sem mudar filtros,
ranking, vetos nem o histórico das fontes automáticas. Não há melhorias planejadas.

## Cobertura das 24 empresas da matriz (2026-12-07)

Cruzamento da matriz com as fontes do app. Para cada empresa ainda fora do app, foram
testados nomes prováveis nas APIs públicas de Greenhouse, Lever e Ashby, e o portal
oficial foi aberto para ver em que sistema as vagas ficam. **Para nenhuma delas
encontramos quadro oficial compatível com Greenhouse, Lever ou Ashby**, então nenhuma
fonte nova entrou neste lote. Isso é o resultado da busca, não uma afirmação de que a
empresa não usa esses sistemas. O filtro de Produto não mudou
(Project Manager continua fora). Status: *já integrada*, *integrável com conector
existente*, *exige conector novo autorizado* ou *monitoramento pelo portal*.

| Empresa | Status | Portal oficial | Sistema visto | O que falta |
|---|---|---|---|---|
| iFood | já integrada | https://job-boards.greenhouse.io/ifoodcarreiras | Greenhouse | nada |
| Nubank | já integrada | https://jobs.ashbyhq.com/nubank | Ashby | nada |
| Google | monitoramento pelo portal | https://www.google.com/about/careers/applications/jobs/results | portal próprio | API pública documentada |
| Amazon | monitoramento pelo portal | https://www.amazon.jobs/ | portal próprio | API pública documentada |
| Apple | monitoramento pelo portal | https://jobs.apple.com/pt-br/search | portal próprio | API pública documentada |
| Meta | monitoramento pelo portal | https://www.metacareers.com/jobs | portal próprio | API pública documentada |
| Netflix | monitoramento pelo portal | https://explore.jobs.netflix.net/careers | portal próprio | API pública documentada |
| Microsoft | monitoramento pelo portal | https://jobs.careers.microsoft.com/ (leva a apply.careers.microsoft.com) | Eightfold | API pública documentada |
| Mercado Livre | monitoramento pelo portal | https://careers-meli.mercadolibre.com/ | Eightfold (`mercadolibre.eightfold.ai`) | API pública documentada |
| Uber | monitoramento pelo portal | https://www.uber.com/careers/ | não identificado | não encontramos quadro oficial compatível; a página recusou o acesso automático (HTTP 406), não contornado |
| 99 | monitoramento pelo portal | https://careers.didiglobal.com/ (indicado pela página "quem somos" da 99) | portal próprio da DiDi | API pública documentada |
| Luizalabs/Magalu | monitoramento pelo portal | https://carreiras.magazineluiza.com.br/ | 99jobs | API pública documentada |
| Itaú | exige conector novo autorizado (Gupy); parte no app desde a descoberta ampla | https://carreiras.itau.com.br/ (vagas em `vemproitau.gupy.io` e no SmartRecruiters `ItauUnibanco`) | Gupy e SmartRecruiters | as vagas do SmartRecruiters entraram no app; as da Gupy exigem token da conta da empresa |
| Grupo Boticário | exige conector novo autorizado | https://www.grupoboticario.com.br/carreiras/ (vagas em `grupoboticario.gupy.io`) | Gupy | a API da Gupy exige token da conta da empresa |
| Alelo | monitoramento pelo portal (era "exige conector novo autorizado"; ver análise do InHire) | https://www.alelo.com.br/trabalhe-conosco (vagas em `alelo.inhire.app`) | InHire | acesso público documentado (não encontrado) |
| PicPay | monitoramento pelo portal | https://picpay.com/carreiras (leva ao Oracle Recruiting Cloud) | Oracle | API pública documentada |
| Pluxee | monitoramento pelo portal | https://www.pluxee.com.br/ (link para `pluxee.wd3.myworkdayjobs.com`) | Workday | API pública documentada |
| Ticket (Edenred) | monitoramento pelo portal | https://www.edenred.com.br/carreiras/ | Workday (EdenPeople, segundo a política de privacidade da Edenred) | confirmar o link de vagas e uma API pública documentada |
| DHL | monitoramento pelo portal | https://careers.dhl.com/amer/pt | Phenom | API pública documentada |
| Heineken | monitoramento pelo portal | https://careers.theheinekencompany.com/ | SAP SuccessFactors | API pública documentada |
| Bradesco | monitoramento pelo portal | https://banco.bradesco/carreiras/ (vagas em `bradesco.csod.com`) | Cornerstone | API pública documentada |
| Santander | monitoramento pelo portal | https://www.santander.com.br/carreiras | não identificado | não encontramos quadro oficial compatível; a página recusou o acesso automático (HTTP 403), não contornado |
| FEMSA | monitoramento pelo portal | https://www.femsa.com/ (seção de carreiras) | não identificado | não encontramos quadro oficial compatível; confirmar portal de vagas e sistema |
| Keeta | monitoramento pelo portal | https://www.keeta-global.com/careers | não identificado | não encontramos quadro oficial compatível; confirmar portal de vagas e sistema |

Observações:
- O slug `didi` do Greenhouse existe, mas é o quadro da DiDi Labs (10 vagas de engenharia
  em San Jose, EUA), não o da 99. Não foi cadastrado.
- Gupy, InHire, Workday, Eightfold, Oracle, Phenom, Cornerstone e SuccessFactors ficam de
  fora até haver acesso documentado e um conector autorizado. Nada de scraping nem de
  endpoints internos.
- Para as empresas em monitoramento, uma vaga pode entrar na fila pela opção opcional
  "Adicionar vaga por link" (ver acima).

## Análise do InHire: Loggi, Alelo e Nuvemshop (2026-12-07)

Análise só de leitura. **Decisão: as três ficam em monitoramento pelo portal oficial**
(tabela "Monitoramento pelo portal oficial", acima). Nenhum conector InHire será feito.

- **Portais oficiais confirmados:** o site de cada empresa leva ao quadro InHire dela
  (`loggi.inhire.app`, `alelo.inhire.app`, `nuvemshop-tiendanube.inhire.app`).
- **Acesso:** não encontramos acesso público documentado para consultar as vagas.
  - A API documentada em https://docs.inhire.com.br é a da empresa cliente: exige login de
    um usuário da empresa (e-mail e senha), o cabeçalho `X-Tenant` e um token JWT
    (https://docs.inhire.com.br/api/autenticacao). Usá-la exigiria credencial da empresa.
  - As páginas públicas carregam as vagas de `api.inhire.app`, que não é documentado como
    acesso público. Seria um endpoint interno; não foi consultado.
  - Não encontramos feed XML ou RSS público documentado.
- **Cobertura:** a conferência manual, feita na busca de cada portal com "Produto" e
  "Product", encontrou no máximo uma vaga candidata naquele momento: Alelo, "Gerente de
  Produtos, Tecnologia e Operações". Loggi e Nuvemshop: nenhuma. Títulos sem esses termos
  podem ter escapado.
- **Reavaliar** só se a InHire publicar um acesso público documentado. Até lá, uma vaga
  boa vista nesses portais pode entrar pela opção "Adicionar vaga por link".

## Resultado da 8B

A tabela abaixo é o retrato da pesquisa. VTEX e QuintoAndar foram cadastrados depois, numa
entrega própria (ver "No app" acima); as demais não foram integradas.

| Empresa | Portal oficial | Sistema | Acesso documentado | Recomendação |
|---|---|---|---|---|
| VTEX | https://job-boards.greenhouse.io/vtex | Greenhouse | API pública do Job Board (`boards-api.greenhouse.io/v1/boards/vtex/jobs`) | integrar (usa o conector Greenhouse que já existe) |
| Grupo QuintoAndar | https://carreiras.quintoandar.com.br/ · https://job-boards.greenhouse.io/quintoandar | Greenhouse | API pública do Job Board (`boards-api.greenhouse.io/v1/boards/quintoandar/jobs`) | integrar (usa o conector Greenhouse que já existe) |
| Loggi | https://www.loggi.com/carreiras/ (leva a https://carreira.inhire.com.br/carreiras/loggi/) · https://loggi.inhire.app/vagas | InHire | a verificar antes do código | próxima candidata a um conector novo |
| Nuvemshop | https://www.nuvemshop.com.br/trabalhe-na-nuvemshop (vagas em `nuvemshop-tiendanube.inhire.app`) | InHire | a verificar | consulta manual por enquanto |
| Mercado Livre | https://careers-meli.mercadolibre.com/ | portal próprio | não encontrado | consulta manual por enquanto |
| Amazon | https://www.amazon.jobs/ | portal próprio | não encontrado | consulta manual por enquanto (ver "Monitoramento pelo portal oficial") |
| Rappi | https://rappi.wd12.myworkdayjobs.com/es/Rappi_jobs (link do rodapé de rappi.com.br) | Workday | não encontrado | consulta manual por enquanto |
| Shopee | https://careers.shopee.com.br/ | portal próprio | não encontrado | consulta manual por enquanto |

Observação: a Nuvemshop também usa InHire. Atualização de 2026-12-07: a análise do InHire
(acima) não encontrou acesso público documentado; Loggi e Nuvemshop ficam em
monitoramento pelo portal oficial.

## Pesquisa de PagaLeve, ClickBus, Adobe, Coca-Cola e Revolut (2026-12-11)

Testamos nomes prováveis nas APIs públicas de Greenhouse, Lever, Ashby e SmartRecruiters.
**Para nenhuma delas encontramos quadro oficial compatível**, então nenhuma fonte nova
entrou. As cinco foram para "Monitoramento pelo portal oficial". Stone já estava no app.

| Empresa | Onde as vagas ficam | Por que não entrou |
|---|---|---|
| PagaLeve | Gupy (`pagaleve.gupy.io`) | a API da Gupy exige token da conta da empresa |
| ClickBus | Gupy (`clickbus.gupy.io`) e InHire (`clickbus.inhire.app`) | Gupy: token da empresa; InHire: sem acesso público documentado |
| Adobe | Workday (`adobe.wd5.myworkdayjobs.com`) | Workday sem API pública documentada |
| Coca-Cola (The Coca-Cola Company) | Workday (`coke.wd1.myworkdayjobs.com`) | Workday sem API pública documentada |
| Revolut | portal próprio (revolut.com/careers) | sem API pública documentada; a página recusou o acesso automático (HTTP 403), não contornado |

## Descoberta por cargo (2026-12-07)

Busca pública por cargo (PM Sênior, Staff/Principal, GPM, Lead, Head de Produto), validada
na API oficial. EBANX e Jusbrasil foram cadastrados. Ficaram para a próxima entrega:
Jeeves (Lever, `tryjeeves`) e Airwallex (Ashby, `airwallex`), porque a maior parte das
vagas de Produto deles é fora do Brasil; elas entraram depois, junto com a seção recolhida
"Fora do Brasil" da tela (falta de informação nunca esconde vaga).
LatamCent (Ashby, `latamcent`) tem um PM remoto que inclui o Brasil, mas abaixo do nível
de foco.
