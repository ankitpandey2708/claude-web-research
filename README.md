# Crawl benchmark — full-page content extraction (run 2026-12-19)

Tools: Exa `/contents` (cached, and `livecrawl=always`), Jina Reader (r.jina.ai), Firecrawl (cloud API, defaults), Crawl4AI 0.9.6 (installed Google Chrome,
`scan_full_page=True`), Keenable MCP (default and `max_chars=2,000,000`), firefox-devtools MCP 0.10.7
(navigate, scroll until the page stops growing, then `get_page_text`).

Score = hand-picked canary phrases (top / mid / bottom / tail) found in each output.

| tool           | wiki | py docs | gh readme | js quotes | react docs | inf scroll | HN | G2 | Medium | TOTAL | avg s |
|----------------|------|---------|-----------|-----------|------------|------------|----|----|--------|-------|-------|
| exa            | 7/7  | 7/7     | 5/5       | 3/3       | 5/5        | 1/5        | 4/4| 4/5 | 4/4   | 40/45 | **0.5** |
| exa_live       | 7/7  | 7/7     | 5/5       | 3/3       | 5/5        | 1/5        | 4/4| 4/5 | 4/4   | 40/45 | 1.6 |
| firefox        | 7/7  | 7/7     | 5/5       | 3/3       | 5/5        | **5/5**    | 4/4| 0/5 blocked | 4/4 | 40/45 | 3.6 |
| firecrawl      | 7/7  | 6/7     | 5/5       | 3/3       | 5/5        | 1/5        | 4/4| **5/5** | 4/4 | 40/45 | 3.9 |
| keenable_full  | 6/7  | 7/7     | 5/5       | 3/3       | 5/5        | 1/5        | 4/4| 4/5 | 4/4   | 39/45 | 2.0 |
| crawl4ai       | 7/7  | 7/7     | 5/5       | 3/3       | 5/5        | 3/5        | 4/4| blocked (DataDome) | 4/4 | 38/45 | 7.2 |
| jina           | 7/7  | 7/7     | 5/5       | 3/3       | 5/5        | 1/5        | 4/4| 0/5 captcha | 0/4 403 | 32/45 | 3.2 |
| keenable (default 20k cap) | 2/7 | 1/7 | 1/5 | 3/3 | 2/5   | 1/5        | 2/4| 4/5 | 4/4   | 20/45 | 2.4 |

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
- One run per tool/page; timings are single samples from one network.
- Canaries were picked from the Firefox text (plus Firecrawl/Keenable for G2, where Firefox was blocked).
- G2 hides review bodies from all anonymous clients; G2 canaries are review titles.
- Firecrawl ran with defaults (`onlyMainContent=True`, no scroll actions); Crawl4AI and Firecrawl both
  have scroll/actions options that could improve the infinite-scroll result.
