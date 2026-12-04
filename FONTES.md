# FONTES: mapa de empresas (etapa 8B)

Pesquisa concluída em 2026-12-04. **Mapa, não integração:** só as empresas marcadas como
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
| Amazon | https://www.amazon.jobs/ | portal próprio | não encontrado | consulta manual por enquanto |
| Rappi | https://rappi.wd12.myworkdayjobs.com/es/Rappi_jobs (link do rodapé de rappi.com.br) | Workday | não encontrado | consulta manual por enquanto |
| Shopee | https://careers.shopee.com.br/ | portal próprio | não encontrado | consulta manual por enquanto |

Observação: a Nuvemshop também usa InHire. Se o conector InHire da Loggi for feito com
acesso documentado, a Nuvemshop pode ser reavaliada; até lá continua manual.

## Ainda sem pesquisa nesta etapa

Grupo Boticário (Gupy: a API exige token da conta da empresa, então fica manual), PagaLeve,
Coca-Cola, PicPay, Stone, ClickBus, Adobe, Revolut e Airwallex (candidata a reaproveitar o
Ashby, se houver vagas com localização compatível).
