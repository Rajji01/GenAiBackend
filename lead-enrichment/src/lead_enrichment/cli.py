"""CLI: enrich a CSV of leads, one lead, or just sanity-check the free providers.

  leads --csv sample_leads.csv              # batch (writes <name>.enriched.csv)
  leads --csv leads.csv --limit 1           # the reference's "test 1 row" tip
  leads --company Linear --website https://linear.app --contact "Sarah Chen" --role "VP Ops"
  leads --check-providers                   # FREE: live DDG search + fetch, zero LLM

GEMINI_API_KEY comes from the environment or a nearby .env (this project's,
or narration-enrichment/.env - already gitignored). Values are never printed.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from .csv_io import already_enriched, apply_error, apply_result, read_leads, write_leads
from .pipeline import enrich_lead
from .providers import (
    DuckDuckGoSearchProvider,
    GoogleNewsRSSProvider,
    LadderSearchProvider,
    UrllibFetchProvider,
)
from .schemas import Lead


def _load_dotenv() -> None:
    """Minimal .env loader; setdefault only, values never logged."""
    here = Path(__file__).resolve()
    candidates = [
        Path.cwd() / ".env",
        here.parents[2] / ".env",                                # lead-enrichment/.env
        here.parents[3] / "narration-enrichment" / ".env",       # the repo's shared key home
    ]
    for candidate in candidates:
        if candidate.exists():
            for raw in candidate.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _make_search() -> LadderSearchProvider:
    return LadderSearchProvider(DuckDuckGoSearchProvider(), GoogleNewsRSSProvider())


def _check_providers() -> int:
    """Zero-LLM live wiring check - every leg here is free and keyless."""
    fetch = UrllibFetchProvider()
    print("search ladder: DDG lite -> Google News RSS ...")
    hits = _make_search().search("Supabase product news", max_results=3)
    for i, h in enumerate(hits, 1):
        print(f"  [{i}] {h.title[:70]}")
        print(f"      {h.url[:90]}")
    if not hits:
        print("  (0 hits - BOTH free legs empty/blocked right now)")
    print("fetch: GET https://example.com ...")
    text = fetch.fetch("https://example.com")
    print(f"  extracted {len(text)} chars, first line: {text.splitlines()[0][:70]!r}")
    ok = bool(hits) and len(text) > 0
    print("PROVIDERS " + ("GREEN" if ok else "DEGRADED (see above)"))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="leads", description="Sales & lead enrichment (free-tier).")
    parser.add_argument("--csv", help="input CSV (reference sheet columns)")
    parser.add_argument("--out", help="output CSV path (default: <input>.enriched.csv)")
    parser.add_argument("--limit", type=int, default=0, help="enrich at most N pending rows")
    parser.add_argument("--company")
    parser.add_argument("--website", default="")
    parser.add_argument("--contact", default="")
    parser.add_argument("--role", default="")
    parser.add_argument("--notes", default="")
    parser.add_argument("--model", help="override LEAD_ENRICHMENT_MODEL")
    parser.add_argument("--check-providers", action="store_true", help="free live search+fetch sanity check")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    _load_dotenv()

    if args.check_providers:
        return _check_providers()

    if not args.csv and not args.company:
        parser.print_help()
        return 2

    from .llm import make_gemini_llm  # lazy: only now does a key matter

    llm = make_gemini_llm(model=args.model)
    search = _make_search()
    fetch = UrllibFetchProvider()

    if args.company:
        lead = Lead(
            company_name=args.company, website=args.website,
            contact_name=args.contact, contact_role=args.role, notes=args.notes,
        )
        result = enrich_lead(lead, search=search, fetch=fetch, llm=llm)
        print(json.dumps(
            {"enrichment": result.enrichment.model_dump(),
             "sources": result.sources, "degraded": result.degraded},
            indent=2))
        return 0

    rows = read_leads(args.csv)
    out_path = args.out or str(Path(args.csv).with_suffix("")) + ".enriched.csv"
    done = 0
    out_rows: list[dict] = []
    for row in rows:
        if already_enriched(row) or (args.limit and done >= args.limit):
            out_rows.append(row.raw)
            continue
        print(f"enriching: {row.lead.company_name} ...")
        try:
            result = enrich_lead(row.lead, search=search, fetch=fetch, llm=llm)
            out_rows.append(apply_result(row, result))
            tier = result.enrichment.qualification_tier
            flags = f"  [{', '.join(result.degraded)}]" if result.degraded else ""
            print(f"  -> {result.enrichment.icp_fit_score}/10 {tier}{flags}")
        except Exception as exc:  # one bad lead never kills the batch
            out_rows.append(apply_error(row, exc))
            print(f"  -> FAILED ({type(exc).__name__}) - row marked, batch continues")
        done += 1
    write_leads(out_path, out_rows)
    print(f"wrote {out_path} ({done} enriched this run, {len(rows) - done} skipped/kept)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
