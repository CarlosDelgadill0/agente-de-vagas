# Job Search Agent (prototype)

A local tool that finds Product Management openings at 574 companies, scores how well
each one fits a candidate profile, and keeps them in a simple review queue in the browser.
It's a personal project, built with Claude Code as a pair programmer.

> Documentation in Portuguese: [README.md](README.md) (full user guide), [SPEC.md](SPEC.md)
> (scope and design decisions), [PROJETO.md](PROJETO.md) (project log) and
> [FONTES.md](FONTES.md) (company and source map).

## What it does

1. **Collects** openings from the public, documented job-board APIs that companies use:
   - [Greenhouse Job Board API](https://docs.greenhouse.io/job-board): iFood, Wellhub,
     VTEX, QuintoAndar, EBANX, Jusbrasil, Clara, BTG Pactual, C6 Bank, XP, OpenFX, Alpaca
     and others
   - [Lever Postings API](https://github.com/lever/postings-api): CI&T, Jeeves, Flash,
     Swile, Neon, Despegar, Banco BV, Oowlish, Remedy Product Studio
   - [Ashby Public Job Posting API](https://developers.ashbyhq.com/docs/public-job-posting-api):
     Nubank, Airwallex, Belvo, Enter, PPRO, Oscilar, Avra, Kraken, Supabase, Hopper and others
   - [SmartRecruiters Posting API](https://developers.smartrecruiters.com/docs/posting-api)
     (paginated, Brazil only): Serasa Experian, Itaú Unibanco, Bosch, Wise, FEMSA
   - [InHire public career page route](https://docs.inhire.com.br/guides/guias/pagina-de-divulgacao/listar/)
     (no authentication; tenant in the `X-Tenant` header): Alelo, Nuvemshop, Loggi, Olist,
     Webmotors, Conta Azul, Sympla, Mottu, BRQ, Jeitto and 201 other Brazilian companies
   - [Teamtailor careers-page RSS feed](https://support.teamtailor.com/en/articles/11171756-rss-feed-how-to-guide)
     (public, no authentication): Loft, Swile, Leroy Merlin, Keyrus, Sinch and 7 others
   - [Himalayas public API](https://himalayas.app/docs/remote-jobs-api) (remote-job
     aggregator, no key): only jobs open to people living in Brazil, linked back to Himalayas
   - [4dayweek public API](https://4dayweek.io/developers) (aggregator of flexible-schedule and
     remote jobs, no key): Product jobs open to Brazil, credited and linked back to 4dayweek.io

   - Google Careers public XML feed: only jobs located in Brazil
   - [Sitemaps](https://www.sitemaps.org/protocol.html) plus
     [schema.org JobPosting](https://schema.org/JobPosting) data (`mapas.py`): Uber, Mercado Livre
     and Coca-Cola, Brazil only. Pages are read slowly, up to 30 per run, and cached locally

   Sources are fetched in parallel (12 at a time); the report keeps the list order.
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

373 offline tests with fictitious data and a fake fetcher: filtering, new-job detection,
each connector, fit scoring, the queue rules and the local server.

## Code map

| File | Role |
|---|---|
| `agente_vagas.py` | CLI, source list, CSV and report |
| `conectores.py` | one connector per platform, translating each API into a common job format |
| `regras.py` | Product filter, remote detection, deduplication |
| `novidades.py` | per-source baseline and new-job detection |
| `aderencia.py` | fit scoring (worth applying, points to confirm, strength, order) |
| `localizacao.py` | location grouping for the screen; keeps foreign jobs only if remote and open to Brazil |
| `fila.py` | queue rules (merge searches with decisions, statuses, validation) |
| `negativas.py` | rejection e-mails; application confirmations become suggestions, saved only with `--confirmar` |
| `requisitos.py` | explicit requirements with the posting excerpt, split into required and nice-to-have |
| `equivalencia.py` | same job under another ID (or "possible equivalent" when in doubt), status and availability labels, past rejection in the same team as discreet context |
| `portais.py`, `entrada_portal.py`, `verificar_links.py` | confirm a job on the official portal's public API; insert only confirmed jobs; availability (Open, Closed, To confirm): only the platform's official API closes a job, and applied jobs keep their status |
| `servidor.py`, `web/index.html` | local server and single-file web page |
| `lote.py` | daily batch: refreshes the queue and sets aside the next jobs to apply to; sends nothing |
| `resumo.py` | short daily summary (`--resumo`) |
| `tests/` | test suite and fixed API samples |

## How it was built

Each feature went through a short plan, implementation on its own branch, tests,
validation against temporary copies of the real data, and a fast-forward merge to `main`.
Claude Code wrote most of the code under review: every change was checked through its
diff and the test suite before merging.
