# claude-web-research

- this page: page-reading benchmark (does the tool return the whole page?)
- [`search/`](search/README.md): search benchmark (WebSearch vs Keenable)
- [`claude-code-hooks/`](claude-code-hooks/README.md): Claude Code hooks using the results (Keenable search; browser → Exa → Keenable → WebFetch)

# Page-reading benchmark

2026-12-19, one run, Windows 11, Python 3.14. 10 pages, 12 configurations. Score = canary phrases found.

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

## Configurations

| name | what ran |
|---|---|
| exa | Exa `/contents`, `text: true` |
| exa_live | + `livecrawl: "always"` |
| exa_nokey | hosted MCP (`mcp.exa.ai`) `web_fetch_exa`, all ~40k-char chunks via `offset` (`exa_mcp_page` in `claude-code-hooks/web_read_guard.py`) |
| firefox_headless | firefox-devtools MCP 0.10.7 `--headless`: navigate, scroll until height stops changing (max 40 × 0.8 s), `get_page_text` |
| chrome | chrome-devtools-mcp 1.17.0 `--headless --isolated`: same scroll, `evaluate_script` returning `document.body.innerText` |
| firecrawl | `scrape`, `formats: ["markdown"]` |
| keenable | MCP `fetch_page_content`, defaults (20,000-char cap) |
| keenable_full | + `max_chars: 2000000` |
| keenable_nokey | keenable_full without a key |
| crawl4ai | 0.9.6, installed Chrome, headless, `scan_full_page=True` |
| jina | `GET https://r.jina.ai/<url>`, no key |
| claude_webfetch | `claude -p` (2.1.353), WebFetch only, prompted to return the page verbatim |

## Versions (latest on 2026-12-19)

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

Exa, Jina, Keenable and Firecrawl are hosted services: results reflect that date. Python packages pinned in
`requirements.txt`, MCP servers in `run.py`.

## Method

- 3–8 phrases per page from top, middle and end (`canaries.json`).
- Match after lowercasing and replacing punctuation/markdown with spaces.
- Phrases picked by Claude, mostly from a visible-window Firefox run, so they may favour Firefox. Not reviewed by anyone else.
- avg s includes failed runs.

## Observations

- No key: Exa and Keenable scored the same as with a key, slower (1.8 vs 0.7 s; 2.9 vs 2.0 s).
- keenable default cuts at 20,000 chars: middle and end of long pages missing.
- Infinite scroll (100 quotes): browsers 100, crawl4ai 50, claude_webfetch 0, rest 10.
- Medium: chrome got Cloudflare's block page; Firefox got the article. Otherwise the browsers scored the same.
- G2: both browsers returned an empty page with no error; crawl4ai hit DataDome. No tool returned review text,
  so G2 phrases are review titles.
- claude_webfetch returned summaries ("I can't reproduce the full page verbatim"). 2.1.337 scored 1/53
  (`results/claude_webfetch_2.1.337.json`).
- WebFetch uses the `haiku`-alias model (`ANTHROPIC_DEFAULT_HAIKU_MODEL`), reads ~48,000 chars in full, at most
  100,000 ([docs](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). The 2.1.353 run
  reported `claude-haiku-5-5`.

## Limits

- One run per tool per page; live pages change.
- `outputs/<tool>/<page>.md` = raw output behind each score; `run.py` overwrites it.

## Run

```
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 pip install -r requirements.txt
```

`.env`: `FIRECRAWL_API_KEY`, `EXA_API_KEY`, `KEENABLE_API_KEY`.
Needs Chrome (crawl4ai, chrome), Firefox + Node.js (MCP servers via npx), Claude Code (claude_webfetch).

```
python run.py [--tools a,b] [--pages x,y]   # outputs/<tool>/<page>.md, results/<tool>.json
python score.py                             # results/scores.json
```
