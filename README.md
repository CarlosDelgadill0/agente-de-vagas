# Agente de Vagas (protótipo)

Lê as vagas públicas do **iFood** (`ifoodcarreiras`) e do **Wellhub** (`gympass`) pela
[API de leitura do Greenhouse Job Board](https://docs.greenhouse.io/job-board), filtra
as vagas de Produto e gera um CSV. Não usa credenciais nem dependências externas, só a
biblioteca padrão do Python.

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

| coluna             | origem no Greenhouse      |
|--------------------|---------------------------|
| `nova`             | `sim` se a vaga não estava na última consulta bem-sucedida da fonte; senão `não` |
| `empresa`          | iFood / Wellhub           |
| `id_vaga`          | `jobs[].id`               |
| `cargo`            | `jobs[].title`            |
| `localidade`       | `jobs[].location.name`    |
| `remoto_explicito` | `sim` só se a localidade disser remoto/remote; caso contrário `não declarado` |
| `link`             | `jobs[].absolute_url` (link oficial da vaga) |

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
`3` = `estado_vagas.json` ilegível (nada foi alterado).

## Testes (offline, com exemplos locais)

```powershell
python -m unittest -v
```

## Validar a etapa 3 (vagas novas)

Rode na pasta do projeto, num PowerShell novo. Os passos 2 a 5 usam arquivos `teste_*`
e não tocam na sua referência real (`estado_vagas.json`).

1. Testes automáticos (esperado: `Ran 25 tests ... OK`):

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

## Arquivos

- `agente_vagas.py`: linha de comando, chamada à API, CSV e relatório.
- `regras.py`: regras puras (filtro de Produto, remoto e deduplicação).
- `novidades.py`: referência por fonte e comparação para detectar vagas novas.
- `tests/`: testes das regras, do fluxo completo e das vagas novas, com uma busca falsa.
- `estado_vagas.json`: referência local, gerada na primeira execução e fora do Git.
- `SPEC.md`: escopo e decisões.
- `PROJETO.md`: etapas, o que falta e o próximo passo.
