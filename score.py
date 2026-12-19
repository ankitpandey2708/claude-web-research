"""Score outputs against hand-picked canary phrases in canaries.json.

Each page has canaries tagged top / mid / bottom. A canary counts as found if its
normalised text appears in the tool's normalised output (markdown syntax, link
targets, punctuation and whitespace differences are ignored).
Writes results/scores.json and prints a summary table.
"""
import json, re, unicodedata
from pathlib import Path

ROOT = Path(__file__).parent
PAGES = json.loads((ROOT / "pages.json").read_text(encoding="utf-8"))
CANARIES = json.loads((ROOT / "canaries.json").read_text(encoding="utf-8"))
TOOLS = ["jina", "firecrawl", "crawl4ai", "keenable", "keenable_full", "firefox_headless", "exa", "exa_live", "exa_nokey", "keenable_nokey", "claude_webfetch", "chrome"]


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"\]\([^)]*\)", "]", s)          # drop markdown link targets
    s = re.sub(r"[^a-z0-9]+", " ", s)            # punctuation / markdown -> space
    return " ".join(s.split())


def main():
    out = {}
    for t in TOOLS:
        rf = ROOT / "results" / f"{t}.json"
        if not rf.exists():
            continue
        meta = {r["page"]: r for r in json.loads(rf.read_text(encoding="utf-8"))}
        out[t] = {}
        for p in PAGES:
            pid = p["id"]
            f = ROOT / "outputs" / t / f"{pid}.md"
            text = norm(f.read_text(encoding="utf-8")) if f.exists() else ""
            hits = {pos: [norm(c) in text for c in cs] for pos, cs in CANARIES.get(pid, {}).items()}
            found = sum(sum(v) for v in hits.values())
            total = sum(len(v) for v in hits.values())
            m = meta.get(pid, {})
            out[t][pid] = {"found": found, "total": total,
                           "by_pos": {k: f"{sum(v)}/{len(v)}" for k, v in hits.items()},
                           "chars": m.get("chars", 0), "seconds": m.get("seconds"),
                           "error": m.get("error")}
    (ROOT / "results" / "scores.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    pids = [p["id"] for p in PAGES]
    print(f"{'tool':14}" + "".join(f"{p[:10]:>11}" for p in pids) + f"{'TOTAL':>9}{'avg s':>8}")
    for t, rows in out.items():
        cells, F, T, secs = "", 0, 0, []
        for p in pids:
            r = rows[p]
            F += r["found"]; T += r["total"]
            if r["seconds"] is not None: secs.append(r["seconds"])
            cell = "ERR" if r["error"] else "{found}/{total}".format(**r)
            cells += f"{cell:>11}"
        print(f"{t:14}{cells}{f'{F}/{T}':>9}{sum(secs)/max(len(secs),1):8.1f}")


if __name__ == "__main__":
    main()
