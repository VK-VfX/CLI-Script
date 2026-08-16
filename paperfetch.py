#!/usr/bin/env python3
"""
paperfetch — a general-purpose CLI for pulling academic papers on any topic
from free, keyless research APIs (Semantic Scholar, OSF, CrossRef) and
exporting them as Markdown or CSV.

Usage:
    python paperfetch.py "social media adolescent emotional intelligence"
    python paperfetch.py "quantum computing" --source crossref --limit 20
    python paperfetch.py "psychedelic therapy" --source all --output csv
    python paperfetch.py "consciousness studies" --year-from 2018 --output-file consciousness.md

Sources:
    semanticscholar (default) — huge coverage, great abstracts, no API key
    crossref                  — metadata/DOI focused, very broad coverage
    osf                       — open science preprints & datasets
    all                       — queries every source and merges results

No API keys required for any of these.
"""

import argparse
import csv
import re
import sys
import time
from datetime import datetime

import requests

USER_AGENT = "paperfetch/1.0 (personal research tool)"

# Formula-triggering leading characters for CSV/spreadsheet injection guarding.
_CSV_FORMULA_CHARS = ("=", "+", "-", "@", "\t", "\r")

# HTTP statuses worth retrying with backoff (rate limiting + transient server errors).
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


# ---------------------------------------------------------------------------
# HTTP helper — shared retry/backoff so every source survives rate limiting
# and transient failures instead of crashing the whole run.
# ---------------------------------------------------------------------------

def request_get(url, params=None, headers=None, timeout=20, max_retries=3):
    """GET with retry/backoff on 429 and 5xx responses and on network errors."""
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)

    backoff = 1.0
    last_exc = None
    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(url, params=params, headers=req_headers, timeout=timeout)
        except requests.RequestException as e:
            last_exc = e
            if attempt == max_retries:
                raise
            time.sleep(backoff)
            backoff *= 2
            continue

        if resp.status_code in _RETRYABLE_STATUSES:
            if attempt == max_retries:
                resp.raise_for_status()
            retry_after = resp.headers.get("Retry-After")
            wait = float(retry_after) if retry_after and retry_after.replace(".", "", 1).isdigit() else backoff
            time.sleep(wait)
            backoff *= 2
            continue

        resp.raise_for_status()
        return resp

    if last_exc:
        raise last_exc
    raise RuntimeError(f"Failed to fetch {url} after {max_retries} retries")


def strip_jats_tags(text):
    """Strip JATS/XML markup (CrossRef abstracts are often full of it)."""
    return re.sub(r"<[^>]+>", "", text or "").strip()


# ---------------------------------------------------------------------------
# Source fetchers — each returns a list of normalized paper dicts:
# {title, authors, year, abstract, url, source}
# ---------------------------------------------------------------------------

def fetch_semantic_scholar(query, limit=10, year_from=None):
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    params = {
        "query": query,
        "limit": limit,
        "fields": "title,authors,year,abstract,url,venue",
    }
    if year_from:
        params["year"] = f"{year_from}-"

    resp = request_get(url, params=params)
    data = resp.json().get("data", [])

    results = []
    for p in data:
        authors = ", ".join(a.get("name", "") for a in (p.get("authors") or []))
        results.append({
            "title": p.get("title") or "(untitled)",
            "authors": authors,
            "year": p.get("year"),
            "abstract": p.get("abstract") or "",
            "url": p.get("url") or "",
            "source": "Semantic Scholar",
        })
    return results


def _crossref_year(item):
    """CrossRef records frequently lack `published-print` (online-first
    journals in particular). Fall back through the other date fields
    CrossRef exposes before giving up on a year."""
    for key in ("published-print", "published-online", "issued"):
        date_parts = (item.get(key) or {}).get("date-parts")
        if date_parts and date_parts[0] and date_parts[0][0]:
            return date_parts[0][0]
    return None


def fetch_crossref(query, limit=10, year_from=None):
    url = "https://api.crossref.org/works"
    params = {
        "query": query,
        "rows": limit,
        "select": "title,author,published-print,published-online,issued,abstract,URL",
    }
    if year_from:
        params["filter"] = f"from-pub-date:{year_from}-01-01"

    resp = request_get(url, params=params)
    items = resp.json().get("message", {}).get("items", [])

    results = []
    for p in items:
        title_list = p.get("title") or []
        title = title_list[0] if title_list else "(untitled)"
        authors = ", ".join(
            f"{a.get('given', '')} {a.get('family', '')}".strip()
            for a in (p.get("author") or [])
        )
        results.append({
            "title": title,
            "authors": authors,
            "year": _crossref_year(p),
            "abstract": strip_jats_tags(p.get("abstract")),
            "url": p.get("URL") or "",
            "source": "CrossRef",
        })
    return results


def fetch_osf(query, limit=10, year_from=None):
    # `filter[title]` on the OSF preprints endpoint matches against the
    # title field only and isn't a real text search, so multi-word topic
    # queries mostly return nothing. `filter[q]` is OSF's documented
    # free-text search across title + description, which is what a topic
    # search actually needs.
    url = "https://api.osf.io/v2/preprints/"
    params = {
        "filter[q]": query,
        "page[size]": min(limit, 100),
    }

    results = []
    next_url, next_params = url, params
    while next_url and len(results) < limit:
        resp = request_get(next_url, params=next_params)
        payload = resp.json()
        items = payload.get("data", [])

        for p in items:
            if len(results) >= limit:
                break
            attrs = p.get("attributes", {})
            # date_created is a creation-date proxy, not a true publication
            # date — OSF preprints don't expose one in a simple field.
            date_created = attrs.get("date_created", "")
            year = date_created[:4] if date_created else None
            if year_from and year:
                try:
                    if int(year) < int(year_from):
                        continue
                except ValueError:
                    pass
            results.append({
                "title": attrs.get("title") or "(untitled)",
                "authors": "",  # OSF preprint author list requires a follow-up call; omitted for simplicity
                "year": year,
                "abstract": attrs.get("description") or "",
                "url": f"https://osf.io/{p.get('id', '')}",
                "source": "OSF Preprints",
            })

        # `links.next` already carries the full query string for the next page.
        next_url = (payload.get("links") or {}).get("next")
        next_params = None

    return results


SOURCE_FUNCS = {
    "semanticscholar": fetch_semantic_scholar,
    "crossref": fetch_crossref,
    "osf": fetch_osf,
}


def fetch_all_sources(query, limit, year_from):
    results = []
    for name, func in SOURCE_FUNCS.items():
        try:
            results.extend(func(query, limit=limit, year_from=year_from))
        except Exception as e:
            print(f"  [!] {name} failed: {e}", file=sys.stderr)
        time.sleep(0.5)  # be polite to free APIs
    return results


# ---------------------------------------------------------------------------
# Output writers
# ---------------------------------------------------------------------------

def write_markdown(papers, query, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# Papers: {query}\n\n")
        f.write(f"_Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} — {len(papers)} results_\n\n")
        for p in papers:
            f.write(f"## {p['title']}\n")
            meta = []
            if p.get("authors"):
                meta.append(p["authors"])
            if p.get("year"):
                meta.append(str(p["year"]))
            meta.append(p["source"])
            f.write(f"*{' — '.join(meta)}*\n\n")
            if p.get("abstract"):
                abstract = p["abstract"].strip()
                if len(abstract) > 500:
                    abstract = abstract[:500].rsplit(" ", 1)[0] + "..."
                f.write(f"{abstract}\n\n")
            if p.get("url"):
                f.write(f"[Link]({p['url']})\n\n")
            f.write("---\n\n")


def _csv_safe(value):
    """Neutralize CSV/spreadsheet formula injection: paper titles/abstracts
    come from external, untrusted APIs and a leading =, +, -, @, tab, or CR
    can be interpreted as a formula by Excel/Sheets when the file is opened."""
    s = "" if value is None else str(value)
    if s.startswith(_CSV_FORMULA_CHARS):
        return "'" + s
    return s


def write_csv(papers, path):
    fieldnames = ["title", "authors", "year", "source", "url", "abstract"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for p in papers:
            writer.writerow({k: _csv_safe(p.get(k, "")) for k in fieldnames})


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Fetch academic papers on any topic from free research APIs."
    )
    parser.add_argument("query", help="Search topic/keywords, e.g. 'social media emotional intelligence'")
    parser.add_argument(
        "--source", choices=["semanticscholar", "crossref", "osf", "all"],
        default="semanticscholar", help="Which source to query (default: semanticscholar)"
    )
    parser.add_argument("--limit", type=int, default=10, help="Max results per source (default: 10)")
    parser.add_argument("--year-from", type=int, default=None, help="Only include papers from this year onward")
    parser.add_argument("--output", choices=["md", "csv"], default="md", help="Output format (default: md)")
    parser.add_argument("--output-file", default=None, help="Output filename (default: auto-generated)")

    args = parser.parse_args()

    print(f"Searching for: \"{args.query}\" (source: {args.source})")

    try:
        if args.source == "all":
            papers = fetch_all_sources(args.query, args.limit, args.year_from)
        else:
            papers = SOURCE_FUNCS[args.source](args.query, limit=args.limit, year_from=args.year_from)
    except requests.RequestException as e:
        print(f"Error: request to {args.source} failed: {e}", file=sys.stderr)
        sys.exit(1)

    if not papers:
        print("No results found. Try a broader query or a different source.")
        return

    # dedupe by title (case-insensitive)
    seen = set()
    unique_papers = []
    for p in papers:
        key = p["title"].strip().lower()
        if key not in seen:
            seen.add(key)
            unique_papers.append(p)

    print(f"Found {len(unique_papers)} unique papers.")

    safe_query = "".join(c if c.isalnum() or c in " -_" else "" for c in args.query).strip().replace(" ", "_")[:50]
    default_name = f"papers_{safe_query or 'results'}.{args.output}"
    output_path = args.output_file or default_name

    if args.output == "md":
        write_markdown(unique_papers, args.query, output_path)
    else:
        write_csv(unique_papers, output_path)

    print(f"Saved to {output_path}")


if __name__ == "__main__":
    main()
