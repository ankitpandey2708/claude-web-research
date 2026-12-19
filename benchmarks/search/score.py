"""Score outputs/<tool>/<query>.json against queries.json.

url hit  = an expected URL substring appears in a result URL (case-insensitive); rank = position of the first such result
fact hit = an expected string appears in the returned text (titles + snippets/highlights for Keenable, Exa and Firecrawl;
           summary + titles for WebSearch)
"""
import json, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
QUERIES = json.loads((ROOT / "queries.json").read_text(encoding="utf-8"))
TOOLS = ["websearch", "websearch_extended", "keenable", "exa", "exa_nokey", "firecrawl_nokey"]


def score(tool, item):
    f = ROOT / "outputs" / tool / f"{item['id']}.json"
    if not f.exists():
        return None
    r = json.loads(f.read_text(encoding="utf-8"))
    urls = [(x.get("url") or "").lower() for x in r["results"]]
    rank = next((i + 1 for i, u in enumerate(urls) if any(e in u for e in item["url"])), None) if item["url"] else None
    blob = (r.get("text") or "") + "\n" + "\n".join((x.get("title") or "") for x in r["results"])
    fact = any(t.lower() in blob.lower() for t in item["text"]) if item.get("text") else None
    return {"rank": rank, "fact": fact, "n": len(urls), "seconds": r.get("seconds"), "error": r.get("error")}


def main():
    all_scores, rows = {}, []
    for tool in TOOLS:
        s = {i["id"]: score(tool, i) for i in QUERIES}
        s = {k: v for k, v in s.items() if v}
        if not s:
            continue
        all_scores[tool] = s
        url_q = [i for i in QUERIES if i["url"] and i["id"] in s]
        fact_q = [i for i in QUERIES if i.get("text") and i["id"] in s]
        hits = [s[i["id"]]["rank"] for i in url_q]
        secs = [v["seconds"] for v in s.values() if v["seconds"] is not None]
        rows.append((tool,
                     f"{sum(1 for h in hits if h)}/{len(url_q)}",
                     f"{sum(1 for h in hits if h and h <= 3)}/{len(url_q)}",
                     f"{sum(1 for h in hits if h == 1)}/{len(url_q)}",
                     f"{sum(1 for i in fact_q if s[i['id']]['fact'])}/{len(fact_q)}",
                     f"{statistics.mean(v['n'] for v in s.values()):.1f}",
                     f"{statistics.median(secs):.1f}" if secs else "-",
                     str(sum(1 for v in s.values() if v["error"]))))
    (ROOT / "results" / "scores.json").write_text(json.dumps(all_scores, indent=1), encoding="utf-8")
    hdr = ("tool", "url hit", "top3", "top1", "fact", "avg n", "median s", "errors")
    print(" | ".join(f"{h:>10}" for h in hdr))
    for r in rows:
        print(" | ".join(f"{c:>10}" for c in r))
    print()
    ids = [i["id"] for i in QUERIES]
    print(f"{'query':18} " + " ".join(f"{t[:18]:>18}" for t in all_scores))
    for q in ids:
        cells = []
        for t in all_scores:
            v = all_scores[t].get(q)
            if not v:
                cells.append("-"); continue
            c = ("err" if v["error"] else (f"#{v['rank']}" if v["rank"] else ("miss" if
                 next(i for i in QUERIES if i["id"] == q)["url"] else "")))
            if v["fact"] is not None:
                c += " F" if v["fact"] else " f-"
            cells.append(c)
        print(f"{q:18} " + " ".join(f"{c:>18}" for c in cells))


if __name__ == "__main__":
    main()
