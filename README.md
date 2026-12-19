# Crawl benchmark — full-page content extraction (run 2026-12-19)

Tools: Claude Code's built-in WebFetch (headless via `claude -p`, WebFetch as the only tool), Exa `/contents` (cached, and `livecrawl=always`), Jina Reader (r.jina.ai), Firecrawl (cloud API, defaults), Crawl4AI 0.9.6 (installed Google Chrome,
`scan_full_page=True`), Keenable MCP (default and `max_chars=2,000,000`), firefox-devtools MCP 0.10.7
(navigate, scroll until the page stops growing, then `get_page_text`).

Score = hand-picked canary phrases (top / mid / bottom / tail) found in each output.

| tool | wiki | py docs | gh readme | js quotes | react docs | inf scroll | HN | G2 | Medium | sahaj blog | TOTAL | avg s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| exa | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 0.7 |
| exa_live | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 1.5 |
| firefox | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 5/5 | 4/4 | 0/5 blocked | 4/4 | 8/8 | 48/53 | 4.0 |
| firecrawl | 7/7 | 6/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 5/5 | 4/4 | 8/8 | 48/53 | 4.0 |
| keenable_full | 6/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 47/53 | 2.0 |
| crawl4ai | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 3/5 | 4/4 | blocked (DataDome) | 4/4 | 8/8 | 46/53 | 7.7 |
| jina | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 0/5 captcha | 0/4 403 | 8/8 | 40/53 | 3.4 |
| keenable (default 20k cap) | 2/7 | 1/7 | 1/5 | 3/3 | 2/5 | 1/5 | 2/4 | 4/5 | 4/4 | 8/8 | 28/53 | 2.4 |
| claude -p + WebFetch (Claude Code 2.1.353) | 0/7 | 0/7 | 0/5 | 0/3 | 0/5 | 0/5 | 0/4 | 0/5 403 | 0/4 403 | 0/8 | 0/53 | 14.2 |

## Reproduce
```
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 pip install crawl4ai firecrawl-py python-dotenv requests mcp
printf 'FIRECRAWL_API_KEY=fc-...
EXA_API_KEY=...
KEENABLE_API_KEY=...
' > .env
python run.py                 # all tools, all pages (or --tools x,y --pages a,b)
python score.py               # score against canaries.json
```
Needs Google Chrome (Crawl4AI) and Firefox + Node (firefox-devtools MCP via npx). Timings: `results/<tool>.json`; scores: `results/scores.json`.
Raw page copies (`outputs/`) are not committed: they are third-party content; `run.py` regenerates them.

## Caveats
- Claude Code WebFetch is built to answer questions about a page, not return it: asked for the page verbatim, it
  replied with summaries ("I can't reproduce the full page verbatim"), did not render JS, and got 403 on G2/Medium.
  WebFetch also truncates long pages before the model sees them ("[Content truncated due to length...]").
  Same result on 2.1.337 (1/53, `results/claude_webfetch_2.1.337.json`) and 2.1.353 (0/53).
  Per the Claude Code docs (code.claude.com/docs/en/tools-reference#webfetch-tool-behavior), WebFetch's page
  reading runs on the model behind the `haiku` alias (or the background-task model), configurable with
  `ANTHROPIC_DEFAULT_HAIKU_MODEL`; with no override, `claude -p --output-format json` on 2.1.353 reported
  claude-haiku-5-5. The main model only sees that model's answer, never the page. The docs also say the
  web-fetch subagent reads pages up to ~48,000 characters in full and WebFetch reads the first 100,000.
- One run per tool/page; timings are single samples from one network.
- Canaries were hand-picked by Claude (the AI assistant that built this benchmark), mostly from the Firefox text
  (plus Firecrawl/Keenable for G2, where Firefox was blocked). This may favour Firefox; they were not independently reviewed.
- G2 hides review bodies from all anonymous clients; G2 canaries are review titles.
- Firecrawl ran with defaults (`onlyMainContent=True`, no scroll actions); Crawl4AI and Firecrawl both
  have scroll/actions options that could improve the infinite-scroll result.
