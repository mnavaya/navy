#!/usr/bin/env python3
"""Market intelligence digest — PUBLIC/MARKET data only (never internal synthetic data).

Sources:
  1. Live public APIs (Federal Register for CMS/FDA documents; openFDA drug shortages).
  2. Curated items in curated/YYYY-MM-DD.json gathered from web search/fetch; each MUST
     have a source_url. Items without a URL are rejected.
Outputs: digest-YYYY-MM-DD.md, market_intel.csv (cumulative, Power BI), market_intel-YYYY-MM-DD.json
Usage: python3 market_intel/market_intel.py [--date YYYY-MM-DD] [--no-live]
"""
from __future__ import annotations
import argparse, csv, json, sys, urllib.parse, urllib.request
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
AREAS = {
    "competitor": "Competitor hospitals & service lines",
    "payer": "Payer & reimbursement changes",
    "demand": "Local demand & population trends",
    "supply": "Supply & drug pricing / shortages",
    "regulatory": "Regulatory & policy news",
}
FIELDS = ["date", "area", "headline", "source_url", "source_name", "published", "summary",
          "relevance", "data_class", "collected_via"]
UA = {"User-Agent": "Mozilla/5.0 (Morut-market-intel; public data)"}


def get_json(url: str, params: dict | None = None):
    if params:
        url += "?" + urllib.parse.urlencode(params, doseq=True)
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def live_federal_register(cfg, run_date):
    out = []
    since = (run_date - timedelta(days=cfg["lookback_days"])).isoformat()
    for agency in cfg["live_sources"]["federal_register_agencies"]:
        try:
            d = get_json(cfg["live_sources"]["federal_register_api"], {
                "conditions[agencies][]": agency, "conditions[type][]": ["RULE", "PRORULE"],
                "conditions[publication_date][gte]": since, "order": "newest",
                "per_page": cfg["max_live_items_per_source"]})
        except Exception as e:
            print(f"[warn] Federal Register {agency}: {e}", file=sys.stderr); continue
        for r in d.get("results", []):
            t = (r.get("title") or "").lower()
            area = "payer" if any(k in t for k in ["payment", "prospective payment", "fee schedule", " rates"]) else "regulatory"
            out.append({"area": area, "headline": r["title"], "source_url": r["html_url"],
                        "source_name": "Federal Register", "published": r.get("publication_date", ""),
                        "summary": (r.get("abstract") or "")[:400],
                        "relevance": "medium", "collected_via": "live_api"})
    return out


def live_openfda(cfg, run_date):
    since = (run_date - timedelta(days=cfg["lookback_days"])).strftime("%Y%m%d")
    try:
        d = get_json(cfg["live_sources"]["openfda_shortages_api"], {
            "search": 'status:"Current"', "sort": "update_date:desc", "limit": 1000})
    except Exception as e:
        print(f"[warn] openFDA: {e}", file=sys.stderr); return []
    seen, out = set(), []
    for r in d.get("results", []):
        g = r.get("generic_name", "")
        try:
            mm, dd, yy = r.get("update_date", "").split("/"); ud = f"{yy}{mm}{dd}"
        except ValueError:
            continue
        if ud < since or r.get("update_type") == "Reverified" or g in seen: continue
        seen.add(g)
        out.append({"area": "supply", "headline": f"FDA current shortage — record updated: {g}",
                    "source_url": cfg["live_sources"]["fda_shortage_page"], "source_name": "openFDA drug shortages",
                    "published": r.get("update_date", ""),
                    "summary": f"{r.get('company_name','')}; availability: {r.get('availability','n/a')}. {r.get('related_info','')}"[:400],
                    "relevance": "medium", "collected_via": "live_api"})
        if len(out) >= cfg["max_live_items_per_source"]: break
    return out


def load_curated(run_date):
    p = HERE / "curated" / f"{run_date}.json"
    if not p.exists(): return []
    items = json.loads(p.read_text())
    ok = []
    for it in items:
        if not str(it.get("source_url", "")).startswith("http") or it.get("area") not in AREAS:
            print(f"[reject] missing url/area: {it.get('headline')}", file=sys.stderr); continue
        it.setdefault("collected_via", "web_search_curated"); ok.append(it)
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--no-live", action="store_true")
    a = ap.parse_args()
    run_date = date.fromisoformat(a.date)
    cfg = json.loads((HERE / "config.json").read_text())
    items = load_curated(run_date)
    if not a.no_live:
        items += live_federal_register(cfg, run_date) + live_openfda(cfg, run_date)
    urls = set(); uniq = []
    for it in items:
        key = (it["source_url"], it["headline"])
        if key in urls: continue
        urls.add(key); it["date"] = run_date.isoformat(); it["data_class"] = "PUBLIC_MARKET"
        uniq.append({k: it.get(k, "") for k in FIELDS})
    rank = {"high": 0, "medium": 1, "low": 2}
    uniq.sort(key=lambda x: (list(AREAS).index(x["area"]), rank.get(x["relevance"], 3)))

    (HERE / f"market_intel-{run_date}.json").write_text(json.dumps(uniq, indent=2))
    cum = HERE / "market_intel.csv"
    old = []
    if cum.exists():
        with cum.open() as f: old = [r for r in csv.DictReader(f) if r["date"] != run_date.isoformat()]
    with cum.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(old + uniq)

    m = cfg["market"]
    L = [f"# Market Intelligence Digest — {run_date}", "",
         "> **PUBLIC / MARKET DATA.** External, publicly sourced items only — kept separate from Morut "
         "General's internal synthetic data. Every item links to its source; nothing here is invented.",
         f"> Market scope: **{m['region']}** (Morut is synthetic; set region/competitors in `market_intel/config.json`).", ""]
    for k, title in AREAS.items():
        rows = [r for r in uniq if r["area"] == k]
        L += [f"## {title}", ""]
        if not rows: L += ["_No sourced items today._", ""]; continue
        for r in rows:
            pub = f" ({r['published']})" if r["published"] else ""
            L.append(f"- **[{r['relevance'].upper()}]** [{r['headline']}]({r['source_url']}) — {r['source_name']}{pub}. {r['summary']}")
        L.append("")
    L += ["---", f"Items: {len(uniq)} · Live API items are auto-collected; curated items come from `curated/{run_date}.json`."]
    (HERE / f"digest-{run_date}.md").write_text("\n".join(L) + "\n")
    print(f"wrote digest-{run_date}.md ({len(uniq)} items)")


if __name__ == "__main__":
    main()
