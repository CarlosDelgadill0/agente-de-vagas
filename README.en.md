# Job Search Agent (prototype)

A local tool that finds Product Management openings at 37 companies, scores how well
each one fits a candidate profile, and keeps them in a simple review queue in the browser.
It's a personal project, built with Claude Code as a pair programmer.

> Documentation in Portuguese: [README.md](README.md) (full user guide), [SPEC.md](SPEC.md)
> (scope and design decisions), [PROJETO.md](PROJETO.md) (project log) and
> [FONTES.md](FONTES.md) (company and source map).

## What it does

1. **Collects** openings from the public, documented job-board APIs that companies use:
   - [Greenhouse Job Board API](https://docs.greenhouse.io/job-board): iFood, Wellhub,
     VTEX, QuintoAndar, EBANX, Jusbrasil, Clara, BTG Pactual, C6 Bank, XP and others
   - [Lever Postings API](https://github.com/lever/postings-api): CI&T, Jeeves, Flash,
     Swile, Neon, Despegar
   - [Ashby Public Job Posting API](https://developers.ashbyhq.com/docs/public-job-posting-api):
     Nubank, Airwallex, Belvo
   - [SmartRecruiters Posting API](https://developers.smartrecruiters.com/docs/posting-api)
     (paginated, Brazil only): Serasa Experian, Itaú Unibanco, Bosch, Wise
   - [InHire public career page route](https://docs.inhire.com.br/guides/guias/pagina-de-divulgacao/listar/)
     (no authentication; tenant in the `X-Tenant` header): Alelo, Nuvemshop, Loggi, Olist,
     Webmotors, Conta Azul, Sympla and 15 other Brazilian companies
2. **Filters** Product roles (PM, PO, GPM, Head of Product…) and removes duplicates.
3. **Detects new openings** per source since that source's last successful run. A failed or
   suspiciously empty source never resets the baseline, so nothing old is re-announced.
4. **Scores fit** (optional `--criterios` file): "worth applying?" (yes/no, with a reason),
   points to confirm, strength (high / medium / low / to confirm) with the exact sentences
   from the posting that support it, and a preparation order.
5. **Review queue** in a local web page: statuses *To review*, *On hold* (optionally linked
   to the job or company it is waiting on), *Applied*, *Rejected* (only from *Applied*, when
   the company says no) and *Discarded* (with a reason).
   Openings clearly outside Brazil go to a collapsed section. Jobs can also be added by
   pasting the official link. Each job shows which CV version to use ("Use CV N"), from
   categories kept in a personal, untracked file.

## Design principles

- **Public documented APIs only.** No scraping, no login, no credentials, no LinkedIn.
- **It never applies to jobs.** "Applied" is a manual mark; the page sends nothing.
- **Personal data never goes to Git.** The candidate profile, criteria, queue and CSV live
  in ignored files and folders (`perfil/`, `fila_status.json`…). The repository only has
  a fictitious example (`criterios.exemplo.json`), and tests use fictitious data.
- **Missing information never hides a job.** Unknown salary or location becomes "to
  confirm", never a silent discard.
- **No search ever erases a decision.** Statuses, reasons and notes survive every refresh
  and every source failure; files are written atomically.
- **Standard library only.** Python 3.9+, no dependencies to install.

## Quick start (Windows PowerShell)

```powershell
python agente_vagas.py
```

Writes `vagas_produto.csv` and prints a per-source report plus the list of new openings.

```powershell
python servidor.py
```

Opens the review queue at `http://127.0.0.1:8765` (listens only on this computer).

To score fit, copy `criterios.exemplo.json` to `perfil/criterios.json`, fill in your own
data, then:

```powershell
python agente_vagas.py --criterios perfil/criterios.json
```

## Tests

```powershell
python -m unittest -v
```

230 offline tests with fictitious data and a fake fetcher: filtering, new-job detection,
each connector, fit scoring, the queue rules and the local server.

## Code map

| File | Role |
|---|---|
| `agente_vagas.py` | CLI, source list, CSV and report |
| `conectores.py` | one connector per platform, translating each API into a common job format |
| `regras.py` | Product filter, remote detection, deduplication |
| `novidades.py` | per-source baseline and new-job detection |
| `aderencia.py` | fit scoring (worth applying, points to confirm, strength, order) |
| `localizacao.py` | location grouping for the screen |
| `fila.py` | queue rules (merge searches with decisions, statuses, validation) |
| `servidor.py`, `web/index.html` | local server and single-file web page |
| `resumo.py` | short daily summary (`--resumo`) |
| `tests/` | test suite and fixed API samples |

## How it was built

Each feature went through a short plan, implementation on its own branch, tests,
validation against temporary copies of the real data, and a fast-forward merge to `main`.
Claude Code wrote most of the code under review: every change was checked through its
diff and the test suite before merging.
