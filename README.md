# paperfetch

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/VK-VfX/CLI-Script/blob/claude/paperfetch-script-review-obbzjb/paperfetch_colab.ipynb)

A general-purpose CLI for pulling academic papers on any topic from free,
keyless research APIs — Semantic Scholar, CrossRef, and OSF Preprints — and
exporting them as Markdown or CSV.

No API keys required for any of these sources.

## Run with no install (Google Colab)

Nothing to set up on your device — this works from any browser, including on
a phone/Android where there's no Python and installing something like
Termux isn't an option.

1. Tap the **Open in Colab** badge above (or open [`paperfetch_colab.ipynb`](paperfetch_colab.ipynb) and choose "Open in Colab").
2. Run the **Setup** cell once — it clones this repo and installs dependencies.
3. Fill in the **Search parameters** form (query, source, limit, etc.) and run that cell.
4. Run the **Search & download** cell — it fetches the papers and downloads the result file straight to your device.

Re-run steps 3–4 for as many searches as you like in one session.

## Install (local / Termux / Pydroid)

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
