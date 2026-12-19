# claude-web-research

Benchmarks of web search and page-reading tools, and Claude Code hooks that apply the results.

- this page: page-reading benchmark (which tool returns a web page's full content)
- [`search/`](search/README.md): search benchmark (Claude Code WebSearch vs Keenable search)
- [`claude-code-hooks/`](claude-code-hooks/README.md): hooks that make Claude Code use the winners (Keenable search; browser (Firefox or Chrome) → Exa → Keenable → WebFetch for reading)

# Page-reading benchmark: does the tool return the whole page?

One run, 2026-12-19, Windows 11, Python 3.14. 10 pages, 12 tool configurations.

## Results

Score = canary phrases found in the output (see Method).

| tool | wiki | py docs | gh readme | js quotes | react docs | inf scroll | HN | G2 | Medium | sahaj blog | total | avg s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| exa | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 0.7 |
| exa_live | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 1.5 |
| exa_nokey | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 1.8 |
| firefox_headless | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 5/5 | 4/4 | 0/5 (empty) | 4/4 | 8/8 | 48/53 | 4.0 |
| chrome | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 5/5 | 4/4 | 0/5 (empty) | 0/4 (Cloudflare block) | 8/8 | 44/53 | 4.3 |
| firecrawl | 7/7 | 6/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 5/5 | 4/4 | 8/8 | 48/53 | 4.0 |
| keenable_full | 6/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 47/53 | 2.0 |
| keenable_nokey | 6/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 47/53 | 2.9 |
| crawl4ai | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 3/5 | 4/4 | error (DataDome) | 4/4 | 8/8 | 46/53 | 7.7 |
| jina | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 0/5 (captcha) | 0/4 (403) | 8/8 | 40/53 | 3.4 |
| keenable | 2/7 | 1/7 | 1/5 | 3/3 | 2/5 | 1/5 | 2/4 | 4/5 | 4/4 | 8/8 | 28/53 | 2.4 |
| claude_webfetch | 0/7 | 0/7 | 0/5 | 0/3 | 0/5 | 0/5 | 0/4 | 0/5 (403) | 0/4 (403) | 0/8 | 0/53 | 14.2 |

## Tool configurations

| name | what ran |
|---|---|
| exa | Exa `/contents`, `text: true` |
| exa_live | same, plus `livecrawl: "always"` |
| firefox_headless | firefox-devtools MCP 0.10.7 with `--headless`: navigate, scroll until page height stops changing (max 40 × 0.8 s), `get_page_text` |
| chrome | chrome-devtools-mcp 1.17.0: installed Chrome, `--headless --isolated`; same scroll as firefox_headless, then `evaluate_script` returning `document.body.innerText` (it has no `get_page_text`) |
| firecrawl | Firecrawl `scrape`, `formats: ["markdown"]`, other options default |
| keenable | Keenable MCP `fetch_page_content`, default options (20,000-char cap) |
| keenable_full | same, `max_chars: 2000000` |
| keenable_nokey | same as keenable_full, with no API key |
| exa_nokey | no API key: Exa's hosted MCP server (`mcp.exa.ai`), `web_fetch_exa` called with `offset` until the page ends (about 40,000 chars per call), using `exa_mcp_page` from `claude-code-hooks/web_read_guard.py` |
| crawl4ai | Crawl4AI 0.9.6, installed Google Chrome, headless, `scan_full_page=True` |
| jina | `GET https://r.jina.ai/<url>`, no API key |
| claude_webfetch | `claude -p` (Claude Code 2.1.353), WebFetch as the only tool, prompted to return the page verbatim |

## Versions

All were the latest release on 2026-12-19. Exa, Jina, Keenable and Firecrawl's backend are hosted APIs
with no client-side version; their results reflect the service as of that date.

| component | version |
|---|---|
| crawl4ai | 0.9.6 |
| firecrawl-py | 4.63.0 |
| mcp (Python SDK) | 2.4.0 |
| python-dotenv | 1.2.4 |
| requests | 2.34.2 |
| @mozilla/firefox-devtools-mcp-moz | 0.10.7 |
| chrome-devtools-mcp | 1.17.0 |
| Claude Code | 2.1.353 |
| Python | 3.14.0 |
| Node.js / npm | 26.13.0 / 12.2.2 |
| Google Chrome | 159.0.8154.108 |
| Firefox | 162.0.1 |

Python packages are pinned in `requirements.txt`; the two MCP servers are pinned in `run.py`.

## Method

- For each page, 3–8 phrases from the top, middle and end of the content (plus the reference list on two pages).
- A phrase counts if it appears in the output after lowercasing and replacing punctuation and markdown with spaces.
- Phrases are in `canaries.json`. Claude (the AI assistant that built this) picked them, mostly from a Firefox run
  with a visible window (not included here), so they may favour Firefox. Nobody else has reviewed them.
- avg s includes failed runs.

## Observations

- Without an API key, Exa (via its hosted MCP server) and Keenable scored the same as with one on every page;
  they were slower (exa_nokey 1.8 s vs 0.7 s, because long pages take several calls; keenable_nokey 2.9 s vs 2.0 s).
- keenable at default settings cuts output at 20,000 characters, so the middle and end of long pages are missing.
- Infinite-scroll page (100 quotes): firefox_headless and chrome 100, crawl4ai 50, claude_webfetch 0, all others 10.
- Medium: chrome got Cloudflare's "Sorry, you have been blocked" page; firefox_headless got the article.
  Otherwise the two browsers scored the same.
- Both browsers returned an empty page on G2 with no error. crawl4ai reported a DataDome captcha. No tool returned
  G2 review text, so the G2 phrases are review titles.
- claude_webfetch returned summaries, not page text ("I can't reproduce the full page verbatim"), on every page
  that loaded. On 2.1.337 it scored 1/53 (`results/claude_webfetch_2.1.337.json`).
- WebFetch model: the Claude Code docs say WebFetch reads pages with the model behind the `haiku` alias
  (settable via `ANTHROPIC_DEFAULT_HAIKU_MODEL`), reads pages up to about 48,000 characters in full,
  and reads at most the first 100,000. With no override, the 2.1.353 run reported `claude-haiku-5-5`.
  Source: https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior

## Limits

- One run per tool per page. Live pages change, so a rerun can score differently.
- `outputs/<tool>/<page>.md` holds the raw output each score was computed from. Rerunning `run.py` overwrites it.

## Run

```
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 pip install -r requirements.txt
```

`.env`:
```
FIRECRAWL_API_KEY=...
EXA_API_KEY=...
KEENABLE_API_KEY=...
```

Requires Google Chrome (crawl4ai, chrome), Firefox and Node.js (firefox-devtools and chrome-devtools-mcp via npx), and Claude Code (claude_webfetch).

```
python run.py [--tools a,b] [--pages x,y]   # writes outputs/<tool>/<page>.md, results/<tool>.json
python score.py                             # writes results/scores.json
```
