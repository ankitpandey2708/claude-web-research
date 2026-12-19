"""Search benchmark: Claude Code WebSearch vs Keenable, Exa and Firecrawl search.

Usage:  python run.py [--tools a,b] [--queries x,y] [--workers N]
Tools:  websearch (mode standard), websearch_extended, keenable, exa, exa_nokey, firecrawl_nokey
Writes: outputs/<tool>/<query>.json (raw), results/<tool>.json, then prints the score table (score.py).
Keys:   KEENABLE_API_KEY, EXA_API_KEY from ../../.env (repo root) or ./.env; the *_nokey tools use none
"""
import argparse, asyncio, json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent.parent / ".env")
QUERIES = json.loads((ROOT / "queries.json").read_text(encoding="utf-8"))
TIMEOUT = 180


def websearch(q, mode):
    prompt = (f"Call the WebSearch tool exactly once with query {json.dumps(q)} and mode \"{mode}\". "
              "Do not change the query. Then reply only DONE.")
    t0 = time.time()
    p = subprocess.run(
        [shutil.which("claude"), "-p", prompt, "--tools", "WebSearch", "--allowedTools", "WebSearch", "--strict-mcp-config",
         "--setting-sources", "", "--no-session-persistence", "--output-format", "stream-json", "--verbose"],
        capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT, cwd=str(ROOT))
    wall = time.time() - t0
    calls, results, summary, cost, sent = [], [], "", None, None
    for line in p.stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            for b in d["message"].get("content", []):
                if b.get("type") == "tool_use" and b.get("name") == "WebSearch":
                    sent = b["input"]
        tur = d.get("tool_use_result")
        if isinstance(tur, dict) and "results" in tur:
            calls.append(tur.get("durationSeconds"))
            for r in tur["results"]:
                if isinstance(r, dict):
                    results += [{"title": c.get("title"), "url": c.get("url")} for c in r.get("content", [])]
                elif isinstance(r, str):
                    summary += r
        if d.get("type") == "result":
            cost = d.get("total_cost_usd")
    if not calls:
        raise RuntimeError(f"no WebSearch result (exit {p.returncode}): {p.stderr[:300]} {p.stdout[-300:]}")
    return {"results": results, "text": summary, "seconds": calls[0], "wall_seconds": round(wall, 2),
            "cost_usd": cost, "sent_input": sent, "n_calls": len(calls)}


async def _keenable(q):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client, create_mcp_http_client
    import httpx2
    http = create_mcp_http_client(headers={"X-API-Key": os.environ["KEENABLE_API_KEY"]},
                                  timeout=httpx2.Timeout(TIMEOUT))
    async with http, streamable_http_client("https://api.keenable.ai/mcp", http_client=http) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            t0 = time.time()
            out = await s.call_tool("search_web_pages", {"query": q, "output_format": "json"})
            secs = time.time() - t0
    raw = "\n".join(c.text for c in out.content if getattr(c, "text", None))
    if out.is_error:
        raise RuntimeError(raw[:500])
    data = json.loads(raw[raw.find("{"):])
    items = data.get("results") or data.get("data") or []
    results = [{"title": i.get("title"), "url": i.get("url"),
                "snippet": i.get("snippet") or i.get("description") or i.get("content")} for i in items]
    text = "\n".join(f"{r['title']}\n{r['snippet'] or ''}" for r in results)
    return {"results": results, "text": text, "seconds": round(secs, 2), "raw_keys": list(data.keys())}


def exa(q):
    import requests
    t0 = time.time()
    r = requests.post("https://api.exa.ai/search", timeout=TIMEOUT, headers={"x-api-key": os.environ["EXA_API_KEY"]},
                      json={"query": q, "numResults": 10, "contents": {"highlights": True}})
    secs = time.time() - t0
    r.raise_for_status()
    results = [{"title": i.get("title"), "url": i.get("url"), "snippet": "\n".join(i.get("highlights") or [])}
               for i in r.json().get("results", [])]
    return {"results": results, "text": "\n".join(f"{x['title']}\n{x['snippet']}" for x in results),
            "seconds": round(secs, 2)}


def exa_nokey(q):
    """Exa's hosted MCP server (no key), tool web_search_exa, default options."""
    import re, requests
    t0 = time.time()
    r = requests.post("https://mcp.exa.ai/mcp", timeout=TIMEOUT,
                      headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
                      json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                            "params": {"name": "web_search_exa", "arguments": {"query": q}}})
    secs = time.time() - t0
    r.raise_for_status()
    r.encoding = "utf-8"
    data = [l[6:] for l in r.text.splitlines() if l.startswith("data: ")]
    res = json.loads(data[-1] if data else r.text).get("result") or {}
    text = "".join(c.get("text", "") for c in res.get("content", []))
    if res.get("isError"):
        raise RuntimeError(text[:500])
    results = [{"title": m.group(1).strip(), "url": m.group(2).strip()}
               for m in re.finditer(r"^Title: (.*)\nURL: (\S+)", text, re.M)]
    return {"results": results, "text": text, "seconds": round(secs, 2)}


def firecrawl_nokey(q):
    """Firecrawl /v2/search without a key (free, daily per-IP cap), default options."""
    import requests
    t0 = time.time()
    r = requests.post("https://api.firecrawl.dev/v2/search", timeout=TIMEOUT, json={"query": q, "limit": 10})
    secs = time.time() - t0
    d = r.json()
    if r.status_code != 200 or not d.get("success"):
        raise RuntimeError(f"HTTP {r.status_code}: {str(d.get('error') or d)[:300]}")
    results = [{"title": i.get("title"), "url": i.get("url"), "snippet": i.get("description")}
               for i in (d.get("data") or {}).get("web", [])]
    return {"results": results, "text": "\n".join(f"{x['title']}\n{x['snippet'] or ''}" for x in results),
            "seconds": round(secs, 2)}


TOOLS = {
    "websearch": lambda q: websearch(q, "standard"),
    "websearch_extended": lambda q: websearch(q, "extended"),
    "keenable": lambda q: asyncio.run(_keenable(q)),
    "exa": exa,
    "exa_nokey": exa_nokey,
    "firecrawl_nokey": firecrawl_nokey,
}


def run_one(tool, item):
    try:
        r = TOOLS[tool](item["q"])
        r["error"] = None
    except Exception as e:
        r = {"results": [], "text": "", "seconds": None, "error": f"{type(e).__name__}: {e}"[:500]}
    r["query"] = item["q"]
    out = ROOT / "outputs" / tool / f"{item['id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{tool:20} {item['id']:18} n={len(r['results']):3} s={r['seconds']} {r['error'] or ''}", flush=True)
    return item["id"], {k: r.get(k) for k in ("seconds", "wall_seconds", "cost_usd", "error", "sent_input")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools", default=",".join(TOOLS))
    ap.add_argument("--queries", default="")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    items = [i for i in QUERIES if not a.queries or i["id"] in a.queries.split(",")]
    (ROOT / "results").mkdir(exist_ok=True)
    for tool in a.tools.split(","):
        with ThreadPoolExecutor(a.workers) as ex:
            res = dict(ex.map(lambda i: run_one(tool, i), items))
        f = ROOT / "results" / f"{tool}.json"
        old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        f.write_text(json.dumps({**old, **res}, indent=1), encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "score.py")])


if __name__ == "__main__":
    main()
