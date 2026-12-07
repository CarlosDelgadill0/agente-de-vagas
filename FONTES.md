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
| Itaú | exige conector novo autorizado | https://carreiras.itau.com.br/ (vagas em `vemproitau.gupy.io`) | Gupy | a API da Gupy exige token da conta da empresa |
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

## Ainda sem pesquisa nesta etapa

PagaLeve, Coca-Cola, Stone, ClickBus, Adobe e Revolut. (Grupo Boticário e PicPay foram
mapeados na cobertura da matriz, acima; Airwallex entrou no app.)

## Descoberta por cargo (2026-12-07)

Busca pública por cargo (PM Sênior, Staff/Principal, GPM, Lead, Head de Produto), validada
na API oficial. EBANX e Jusbrasil foram cadastrados. Ficaram para a próxima entrega:
Jeeves (Lever, `tryjeeves`) e Airwallex (Ashby, `airwallex`), porque a maior parte das
vagas de Produto deles é fora do Brasil; elas entraram depois, junto com a seção recolhida
"Fora do Brasil" da tela (falta de informação nunca esconde vaga).
LatamCent (Ashby, `latamcent`) tem um PM remoto que inclui o Brasil, mas abaixo do nível
de foco.
