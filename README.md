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

Gera `vagas_produto.csv` e imprime um relatório por fonte.

Outras opções:

```powershell
python agente_vagas.py --saida minhas_vagas.csv
```

```powershell
python agente_vagas.py --somente-remoto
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
| `empresa`          | iFood / Wellhub           |
| `id_vaga`          | `jobs[].id`               |
| `cargo`            | `jobs[].title`            |
| `localidade`       | `jobs[].location.name`    |
| `remoto_explicito` | `sim` só se a localidade disser remoto/remote; caso contrário `não declarado` |
| `link`             | `jobs[].absolute_url` (link oficial da vaga) |

### Relatório e código de saída

O relatório sai no stderr (aparece no terminal mesmo com o CSV redirecionado). Exemplo
ilustrativo (os números variam):

```
[OK]    iFood (ifoodcarreiras): 180 vagas lidas, 6 de Produto no CSV
[FALHA] Wellhub (gympass): HTTP 404 Not Found
Duplicatas removidas (empresa+ID): 0
ATENÇÃO: 1 de 2 fonte(s) falharam; o CSV está INCOMPLETO.
```

Para ver o código de saída depois de rodar:

```powershell
$LASTEXITCODE
```

`0` = todas as fontes OK · `1` = alguma fonte falhou (CSV parcial) · `2` = todas falharam.

## Testes (offline, com exemplos locais)

```powershell
python -m unittest -v
```

## Arquivos

- `agente_vagas.py`: linha de comando, chamada à API, CSV e relatório.
- `regras.py`: regras puras (filtro de Produto, remoto e deduplicação).
- `tests/`: testes das regras e do fluxo completo com uma busca falsa.
- `SPEC.md`: escopo e decisões.
