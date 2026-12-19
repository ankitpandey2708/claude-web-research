"""Reading benchmark: does the tool return the page's own text?

Usage:  python reading.py [--tools a,b] [--pages x,y]   run the tools, then score
        python reading.py --score-only                  score the saved outputs
Tools:  jina, firecrawl, firecrawl_nokey, crawl4ai, keenable, keenable_full, firefox_headless, exa, exa_live, exa_nokey, keenable_nokey, claude_webfetch, chrome
Writes: outputs/<tool>/<page>.md, results/<tool>.json, results/scores.json (score: check phrases in canaries.json)
Secrets: FIRECRAWL_API_KEY, EXA_API_KEY, KEENABLE_API_KEY from .env (never printed).
"""
import argparse, asyncio, json, os, re, time, traceback, unicodedata
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).parent
REPO = ROOT.parent.parent
load_dotenv(ROOT / ".env")
load_dotenv(REPO / ".env")
PAGES = json.loads((ROOT / "pages.json").read_text(encoding="utf-8"))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
TIMEOUT = 180

# Scroll until the page stops growing (max ~40 rounds) so lazy content loads.
SCROLL_JS = """async () => {
  let last = -1;
  for (let i = 0; i < 40; i++) {
    window.scrollTo(0, document.body.scrollHeight);
    await new Promise(r => setTimeout(r, 800));
    const h = document.body.scrollHeight;
    if (h === last) break;
    last = h;
  }
  window.scrollTo(0, 0);
  return last;
}"""


# ---------------------------------------------------------------- tools
def jina(url):
    r = requests.get("https://r.jina.ai/" + url, timeout=TIMEOUT,
                     headers={"X-Return-Format": "markdown"})
    r.raise_for_status()
    return r.text


def firecrawl(url):
    from firecrawl import Firecrawl
    fc = Firecrawl(api_key=os.environ["FIRECRAWL_API_KEY"])
    doc = fc.scrape(url, formats=["markdown"])  # defaults: onlyMainContent=True
    return doc.markdown or ""


async def crawl4ai(url):
    from crawl4ai import AsyncWebCrawler, BrowserConfig, CrawlerRunConfig, CacheMode
    # Use the installed Google Chrome, not a Playwright-downloaded Chromium.
    bcfg = BrowserConfig(browser_type="chromium", channel="chrome",
                         chrome_channel="chrome", headless=True, verbose=False)
    rcfg = CrawlerRunConfig(cache_mode=CacheMode.BYPASS, scan_full_page=True,
                            scroll_delay=0.5, page_timeout=TIMEOUT * 1000, verbose=False)
    async with AsyncWebCrawler(config=bcfg) as c:
        res = await c.arun(url, config=rcfg)
    if not res.success:
        raise RuntimeError(res.error_message)
    md = res.markdown
    return getattr(md, "raw_markdown", None) or str(md)


def firecrawl_nokey(url):
    """Firecrawl /v2/scrape without a key (free, daily per-IP cap); same request as firecrawl."""
    r = requests.post("https://api.firecrawl.dev/v2/scrape", json={"url": url, "formats": ["markdown"]}, timeout=TIMEOUT)
    d = r.json()
    if r.status_code != 200 or not d.get("success"):
        raise RuntimeError(f"HTTP {r.status_code}: {str(d.get('error') or d)[:300]}")
    return d["data"].get("markdown") or ""

def _exa(url, live):
    body = {"urls": [url], "text": True}
    if live:
        body["livecrawl"] = "always"
    r = requests.post("https://api.exa.ai/contents", json=body, timeout=TIMEOUT,
                      headers={"x-api-key": os.environ["EXA_API_KEY"]})
    r.raise_for_status()
    d = r.json()
    res = d.get("results") or []
    if not res:
        raise RuntimeError(f"no result: {json.dumps(d.get('statuses', d))[:300]}")
    return res[0].get("text") or ""


def exa(url):      return _exa(url, False)
def exa_live(url): return _exa(url, True)


def exa_nokey(url):
    """No key: Exa's hosted MCP server, every chunk, via the hook script's own code."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("wrg", REPO / "claude-code-hooks" / "web_read_guard.py")
    wrg = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wrg)
    page, err = wrg.exa_mcp_page(url)
    if err:
        raise RuntimeError(err[:500])
    return page[1]


CLAUDE_PROMPT = (
    "Call WebFetch exactly once on {url} with this prompt: "
    "'Return the complete text content of this page verbatim, from the first line to the last. "
    "Do not summarize, shorten, paraphrase or omit anything.' "
    "Then reply with exactly what WebFetch returned, verbatim, and nothing else."
)


def claude_webfetch(url):
    """Claude Code's built-in WebFetch, run headless via `claude -p`."""
    import shutil, subprocess
    cmd = [shutil.which("claude"), "-p", CLAUDE_PROMPT.format(url=url),
           "--tools", "WebFetch", "--allowedTools", "WebFetch",
           "--strict-mcp-config", "--setting-sources", "",
           "--no-session-persistence", "--output-format", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       timeout=TIMEOUT * 2, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[:500])
    d = json.loads(r.stdout)
    if d.get("is_error"):
        raise RuntimeError(str(d.get("result"))[:500])
    return d.get("result") or ""


def _keenable_key():
    return os.environ["KEENABLE_API_KEY"]


async def _keenable(url, full, key=True):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client, create_mcp_http_client
    import httpx2
    args = {"urls": [url]}
    if full:
        args["max_chars"] = 2_000_000
    http = create_mcp_http_client(headers={"X-API-Key": _keenable_key()} if key else {},
                                  timeout=httpx2.Timeout(TIMEOUT))
    async with http, streamable_http_client("https://api.keenable.ai/mcp", http_client=http,
                                            max_sse_event_size=64 * 1024 * 1024) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            out = await s.call_tool("fetch_page_content", args)
    text = "\n".join(c.text for c in out.content if getattr(c, "text", None))
    if out.is_error:
        raise RuntimeError(text[:500])
    return text


async def keenable(url):      return await _keenable(url, False)
async def keenable_full(url): return await _keenable(url, True)
async def keenable_nokey(url): return await _keenable(url, True, key=False)


class Firefox:
    """Drives the real firefox-devtools MCP server over stdio (visible window unless headless)."""
    def __init__(self, headless=False):
        self.headless = headless

    async def __aenter__(self):
        from contextlib import AsyncExitStack
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.stack = AsyncExitStack()
        p = StdioServerParameters(command="npx.cmd", cwd=str(ROOT),
                                  args=["@mozilla/firefox-devtools-mcp-moz@0.10.7"] + (["--headless"] if self.headless else []))
        r, w = await self.stack.enter_async_context(stdio_client(p))
        self.s = await self.stack.enter_async_context(ClientSession(r, w))
        await self.s.initialize()
        return self

    async def __aexit__(self, *a):
        try:
            await self.s.call_tool("close_firefox_session", {})
        except Exception:
            pass
        await self.stack.aclose()

    async def call(self, name, args):
        out = await self.s.call_tool(name, args)
        text = "\n".join(c.text for c in out.content if getattr(c, "text", None))
        if out.is_error:
            raise RuntimeError(f"{name}: {text[:300]}")
        return text

    async def fetch(self, url, dest):
        await self.call("navigate_page", {"url": url, "wait": "complete"})
        await self.call("evaluate_script", {"function": SCROLL_JS, "timeout": 60000})
        await self.call("get_page_text", {"saveTo": dest.relative_to(ROOT).as_posix()})
        return dest.read_text(encoding="utf-8")


class Chrome(Firefox):
    """Drives Google's chrome-devtools-mcp over stdio (installed Chrome, fresh profile)."""
    def __init__(self, headless=True):
        self.headless = headless

    async def __aenter__(self):
        from contextlib import AsyncExitStack
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.stack = AsyncExitStack()
        p = StdioServerParameters(command="npx.cmd", cwd=str(ROOT), args=[
            "-y", "chrome-devtools-mcp@1.17.0", "--isolated",
            "--no-usage-statistics", "--no-performance-crux"] + (["--headless"] if self.headless else []))
        r, w = await self.stack.enter_async_context(stdio_client(p))
        self.s = await self.stack.enter_async_context(ClientSession(r, w))
        await self.s.initialize()
        import re
        pages = await self.call("list_pages", {})          # e.g. "## Pages\n1: about:blank [selected]"
        self.page = int(re.search(r"^(\d+):.*\[selected\]", pages, re.M).group(1))
        return self

    async def __aexit__(self, *a):
        await self.stack.aclose()

    async def fetch(self, url, dest):
        pid = {"pageId": self.page}
        await self.call("navigate_page", {**pid, "type": "url", "url": url})
        await self.call("evaluate_script", {**pid, "function": SCROLL_JS})
        out = await self.call("evaluate_script", {**pid, "function": "() => document.body.innerText"})
        return _unwrap_eval(out)


def _unwrap_eval(out):
    """chrome-devtools-mcp wraps results as text around a ```json block; extract the string."""
    import re
    m = re.search(r"```json\s*(.*?)\s*```", out, re.S)
    raw = m.group(1) if m else out
    try:
        v = json.loads(raw)
        return v if isinstance(v, str) else json.dumps(v)
    except json.JSONDecodeError:
        return raw


# ---------------------------------------------------------------- runner
SYNC = {"jina": jina, "firecrawl": firecrawl, "firecrawl_nokey": firecrawl_nokey, "exa": exa, "exa_live": exa_live, "exa_nokey": exa_nokey, "claude_webfetch": claude_webfetch}
ASYNC = {"crawl4ai": crawl4ai, "keenable": keenable, "keenable_full": keenable_full, "keenable_nokey": keenable_nokey}
ALL = ["jina", "firecrawl", "firecrawl_nokey", "crawl4ai", "keenable", "keenable_full", "firefox_headless", "exa", "exa_live", "exa_nokey", "keenable_nokey", "claude_webfetch", "chrome"]


async def run_tool(tool, pages):
    outdir = ROOT / "outputs" / tool
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    browsers = {"firefox_headless": lambda: Firefox(headless=True), "chrome": lambda: Chrome(headless=True)}
    ff = await browsers[tool]().__aenter__() if tool in browsers else None
    try:
        for p in pages:
            dest = outdir / f"{p['id']}.md"
            t0 = time.perf_counter()
            err, text = None, ""
            try:
                if ff:
                    text = await asyncio.wait_for(ff.fetch(p["url"], dest), TIMEOUT)
                elif tool in SYNC:
                    text = await asyncio.to_thread(SYNC[tool], p["url"])
                else:
                    text = await asyncio.wait_for(ASYNC[tool](p["url"]), TIMEOUT)
            except Exception as e:
                err = f"{type(e).__name__}: {e}"[:500]
                traceback.print_exc()
            dt = round(time.perf_counter() - t0, 2)
            dest.write_text(text, encoding="utf-8")
            rows.append({"page": p["id"], "seconds": dt, "chars": len(text), "error": err})
            print(f"{tool:14} {p['id']:12} {dt:7.2f}s {len(text):9,d} chars {'ERR ' + err[:80] if err else ''}", flush=True)
    finally:
        if ff:
            await ff.__aexit__(None, None, None)
    res = ROOT / "results"
    res.mkdir(exist_ok=True)
    (res / f"{tool}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")


CANARIES = json.loads((ROOT / "canaries.json").read_text(encoding="utf-8"))
TOOLS = ["jina", "firecrawl", "firecrawl_nokey", "crawl4ai", "keenable", "keenable_full", "firefox_headless", "exa", "exa_live", "exa_nokey", "keenable_nokey", "claude_webfetch", "chrome"]


def norm(s):
    s = unicodedata.normalize("NFKC", s).lower()
    s = re.sub(r"\]\([^)]*\)", "]", s)          # drop markdown link targets
    s = re.sub(r"[^a-z0-9]+", " ", s)            # punctuation / markdown -> space
    return " ".join(s.split())


def score():
    """Check phrases (canaries.json, tagged top / mid / bottom) found in each tool's normalised output."""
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



async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tools", default=",".join(ALL))
    ap.add_argument("--pages", default="")
    ap.add_argument("--score-only", action="store_true")
    a = ap.parse_args()
    if not a.score_only:
        pages = [p for p in PAGES if not a.pages or p["id"] in a.pages.split(",")]
        for t in a.tools.split(","):
            await run_tool(t, pages)
    score()


if __name__ == "__main__":
    asyncio.run(main())
