# paperfetch

A general-purpose CLI for pulling academic papers on any topic from free,
keyless research APIs — Semantic Scholar, CrossRef, and OSF Preprints — and
exporting them as Markdown or CSV.

No API keys required for any of these sources.

## Install

```bash
pip install -r requirements.txt
```

## Usage

```bash
python paperfetch.py "social media adolescent emotional intelligence"
python paperfetch.py "quantum computing" --source crossref --limit 20
python paperfetch.py "psychedelic therapy" --source all --output csv
python paperfetch.py "consciousness studies" --year-from 2018 --output-file consciousness.md
```

## Options

| Flag | Description |
| --- | --- |
| `--source` | `semanticscholar` (default), `crossref`, `osf`, or `all` |
| `--limit` | Max results per source (default: 10) |
| `--year-from` | Only include papers published from this year onward |
| `--output` | `md` (default) or `csv` |
| `--output-file` | Output filename (default: auto-generated from the query) |

## Sources

- **semanticscholar** — huge coverage, great abstracts
- **crossref** — metadata/DOI focused, very broad coverage
- **osf** — open science preprints & datasets
- **all** — queries every source and merges/dedupes results
