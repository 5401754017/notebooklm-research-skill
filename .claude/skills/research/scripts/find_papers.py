#!/usr/bin/env python3
"""
find_papers.py — Find foundational academic papers via citation network analysis.

Uses OpenAlex API to search and find reference networks, then arXiv API to find
free full-text links for upload to NotebookLM.

Strategy:
- OpenAlex: search papers + get full reference lists (generous rate limits)
- arXiv API: find free full-text links (1 req/3s limit — strictly enforced)
- Fallback: Google Scholar link for manual download

Output: JSON to stdout. Capture with: python find_papers.py --topic "..." | ...

Usage:
    python find_papers.py --topic "machine learning"
    python find_papers.py --topic "quantum computing" --top 10
"""

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


OPENALEX_BASE = "https://api.openalex.org"
ARXIV_API = "https://export.arxiv.org/api/query"
OPENALEX_EMAIL = "research-skill@example.com"
OPENALEX_DELAY = 0.15   # seconds between OpenAlex requests (limit: 10/sec)
ARXIV_DELAY = 3.0        # seconds between arXiv requests (official limit: 1/3s)


# ─── HTTP helper ──────────────────────────────────────────────────────────────

def api_get(url: str, retries: int = 2, accept: str = "application/json") -> bytes | None:
    """Make a GET request and return raw bytes. Returns None on failure."""
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "research-skill/1.0 (mailto:research-skill@example.com)", "Accept": accept}
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if e.code == 429:
                wait = 10 * (attempt + 1)
                print(f"  Rate limited (429), waiting {wait}s...", file=sys.stderr)
                time.sleep(wait)
                continue
            print(f"  HTTP {e.code} for {url}", file=sys.stderr)
            return None
        except Exception as e:
            print(f"  Request error: {e}", file=sys.stderr)
            if attempt < retries:
                time.sleep(2)
                continue
            return None
    return None


def api_get_json(url: str, retries: int = 2) -> dict | None:
    """Make a GET request and return parsed JSON."""
    raw = api_get(url, retries=retries)
    if raw is None:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception as e:
        print(f"  JSON parse error: {e}", file=sys.stderr)
        return None


# ─── OpenAlex ─────────────────────────────────────────────────────────────────

def resolve_concept_id(query: str) -> str | None:
    """Find an OpenAlex concept ID for better field filtering."""
    encoded = urllib.parse.quote(query)
    url = f"{OPENALEX_BASE}/concepts?search={encoded}&per_page=3&select=id,display_name,level"
    data = api_get_json(url)
    if not data or "results" not in data or not data["results"]:
        return None
    for result in data["results"]:
        if result.get("level", 99) <= 2:
            concept_id = result["id"].replace("https://openalex.org/", "")
            print(f"  Concept filter: {result['display_name']} ({concept_id})", file=sys.stderr)
            time.sleep(OPENALEX_DELAY)
            return concept_id
    time.sleep(OPENALEX_DELAY)
    return None


def search_openalex(query: str, per_page: int = 5) -> list[dict]:
    """Search OpenAlex for papers matching query, filtered by concept."""
    encoded = urllib.parse.quote(query)
    concept_id = resolve_concept_id(query)
    concept_filter = f"&filter=concepts.id:{concept_id}" if concept_id else ""

    url = (
        f"{OPENALEX_BASE}/works?search={encoded}"
        f"{concept_filter}"
        f"&sort=cited_by_count:desc&per_page={per_page}"
        f"&select=id,doi,title,authorships,publication_year,cited_by_count,open_access,referenced_works"
        f"&mailto={OPENALEX_EMAIL}"
    )
    data = api_get_json(url)
    if not data or "results" not in data:
        return []
    time.sleep(OPENALEX_DELAY)
    return data["results"]


def fetch_references_batch(openalex_ids: list[str], per_page: int = 50) -> list[dict]:
    """Fetch details for multiple OpenAlex works by ID in batches of 50."""
    all_works = []
    for i in range(0, len(openalex_ids), per_page):
        batch = openalex_ids[i:i + per_page]
        short_ids = [oid.replace("https://openalex.org/", "") for oid in batch]
        filter_str = "|".join(short_ids)
        url = (
            f"{OPENALEX_BASE}/works?filter=openalex:{filter_str}"
            f"&select=id,doi,title,authorships,publication_year,cited_by_count,open_access"
            f"&sort=cited_by_count:desc&per_page={per_page}"
            f"&mailto={OPENALEX_EMAIL}"
        )
        data = api_get_json(url)
        if data and "results" in data:
            all_works.extend(data["results"])
        time.sleep(OPENALEX_DELAY)
    return all_works


def extract_author_names(authorships: list) -> str:
    """Extract up to 5 author names from OpenAlex authorships."""
    names = [a.get("author", {}).get("display_name", "Unknown") for a in authorships[:5]]
    if len(authorships) > 5:
        names.append("et al.")
    return ", ".join(names)


def extract_arxiv_id_from_openalex(work: dict) -> str | None:
    """Try to extract arXiv ID directly from OpenAlex DOI or OA URL fields."""
    doi = work.get("doi") or ""
    if "arxiv" in doi.lower():
        parts = doi.lower().split("arxiv.")
        if len(parts) > 1:
            return parts[-1].strip()

    oa_url = (work.get("open_access") or {}).get("oa_url") or ""
    if "arxiv.org" in oa_url:
        for prefix in ["/abs/", "/pdf/"]:
            if prefix in oa_url:
                return oa_url.split(prefix)[-1].replace(".pdf", "").strip()
    return None


# ─── arXiv ────────────────────────────────────────────────────────────────────

def search_arxiv(title: str) -> str | None:
    """Search arXiv by title and return the best matching abstract URL.

    Rate limit: 1 request per 3 seconds (strictly enforced by arXiv).
    This function always sleeps ARXIV_DELAY seconds after the request.
    """
    encoded = urllib.parse.quote(f'ti:"{title}"')
    url = f"{ARXIV_API}?search_query={encoded}&max_results=3&sortBy=relevance"

    raw = api_get(url, retries=1, accept="application/atom+xml")
    time.sleep(ARXIV_DELAY)  # Always wait, even on failure

    if raw is None:
        return None

    try:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        root = ET.fromstring(raw.decode("utf-8"))
        entries = root.findall("atom:entry", ns)
        if not entries:
            return None

        # Return the first result's abstract URL
        entry = entries[0]
        # Prefer the PDF link for full paper content in NotebookLM
        for link in entry.findall("atom:link", ns):
            href = link.get("href", "")
            if "/abs/" in href:
                return href.replace("/abs/", "/pdf/")
        # Fallback: construct from ID
        arxiv_id_el = entry.find("atom:id", ns)
        if arxiv_id_el is not None and arxiv_id_el.text:
            raw_id = arxiv_id_el.text.strip()
            # IDs look like http://arxiv.org/abs/2301.xxxxx
            if "/abs/" in raw_id:
                return raw_id.replace("http://", "https://").replace("/abs/", "/pdf/")
    except Exception as e:
        print(f"  arXiv XML parse error: {e}", file=sys.stderr)

    return None


# ─── Link resolution ──────────────────────────────────────────────────────────

def get_best_link(work: dict) -> dict:
    """Get the best available link for a paper.

    Priority:
    1. arXiv ID from OpenAlex fields (no extra API call needed)
    2. arXiv search by title (costs 1 arXiv API call + 3s delay)
    3. Google Scholar search link (manual fallback)

    Returns dict with keys: type ("arXiv" or "Scholar"), url
    """
    title = work.get("title", "")

    # 1. Try to extract arXiv ID directly from OpenAlex metadata (free, instant)
    arxiv_id = extract_arxiv_id_from_openalex(work)
    if arxiv_id:
        return {"type": "arXiv", "url": f"https://arxiv.org/pdf/{arxiv_id}"}

    # 2. Search arXiv by title (costs 3s delay)
    if title:
        print(f"  Searching arXiv for: {title[:60]}...", file=sys.stderr)
        arxiv_url = search_arxiv(title)
        if arxiv_url:
            return {"type": "arXiv", "url": arxiv_url}

    # 3. Fallback: Google Scholar
    scholar_url = f"https://scholar.google.com/scholar?q={urllib.parse.quote(title)}"
    return {"type": "Scholar", "url": scholar_url}


# ─── Main logic ───────────────────────────────────────────────────────────────

def find_papers(topic: str, top_n: int = 10) -> dict:
    """Find seminal + foundational papers for a topic via citation networks."""
    print(f"\nSearching for: {topic}", file=sys.stderr)
    print("Step 1: Finding seminal papers via OpenAlex...", file=sys.stderr)

    seminal_results = search_openalex(topic, per_page=5)
    if not seminal_results:
        return {"error": "No papers found on OpenAlex", "seminal": [], "foundational": []}

    seminal_papers = []
    all_referenced_ids = []

    for work in seminal_results[:3]:
        refs = work.get("referenced_works", [])
        link = get_best_link(work)
        paper = {
            "title": work.get("title", "Unknown"),
            "authors": extract_author_names(work.get("authorships", [])),
            "year": work.get("publication_year"),
            "citations": work.get("cited_by_count", 0),
            "doi": work.get("doi"),
            "link": link,
            "reference_count": len(refs),
        }
        seminal_papers.append(paper)
        all_referenced_ids.extend(refs)
        status = f"[{link['type']}]" if link["type"] == "arXiv" else "[no arXiv]"
        print(f"  {status} {paper['title']} ({paper['year']}) — {paper['citations']:,} citations", file=sys.stderr)

    print(f"\nStep 2: Cross-referencing {len(all_referenced_ids)} references...", file=sys.stderr)
    ref_counter = Counter(all_referenced_ids)
    top_ref_ids = [ref_id for ref_id, _ in ref_counter.most_common(top_n * 3)]

    if not top_ref_ids:
        return {"topic": topic, "seminal": seminal_papers, "foundational": []}

    print(f"Step 3: Fetching details for top {len(top_ref_ids)} referenced papers...", file=sys.stderr)
    ref_works = fetch_references_batch(top_ref_ids)

    print(f"Step 4: Finding arXiv links (3s delay per paper)...", file=sys.stderr)
    total_seminal = len(seminal_papers)
    foundational_papers = []

    for work in ref_works:
        openalex_id = work.get("id", "")
        frequency = ref_counter.get(openalex_id, 0)
        link = get_best_link(work)
        paper = {
            "title": work.get("title", "Unknown"),
            "authors": extract_author_names(work.get("authorships", [])),
            "year": work.get("publication_year"),
            "citations": work.get("cited_by_count", 0),
            "doi": work.get("doi"),
            "link": link,
            "frequency": f"{frequency}/{total_seminal}",
            "frequency_num": frequency,
        }
        foundational_papers.append(paper)

    foundational_papers.sort(key=lambda p: (p["frequency_num"], p["citations"]), reverse=True)
    foundational_papers = foundational_papers[:top_n]

    arxiv_count = sum(1 for p in foundational_papers if p["link"]["type"] == "arXiv")
    arxiv_count += sum(1 for p in seminal_papers if p["link"]["type"] == "arXiv")
    print(f"\nDone! {arxiv_count} arXiv links found out of {len(seminal_papers) + len(foundational_papers)} papers.", file=sys.stderr)

    return {
        "topic": topic,
        "seminal": seminal_papers,
        "foundational": foundational_papers,
    }


def main():
    parser = argparse.ArgumentParser(description="Find foundational papers via citation networks (arXiv links only)")
    parser.add_argument("--topic", required=True, help="Research topic to search for")
    parser.add_argument("--top", type=int, default=10, help="Number of top foundational papers (default: 10)")
    args = parser.parse_args()

    results = find_papers(args.topic, top_n=args.top)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
