# Search benchmark: Claude Code WebSearch vs Keenable search

One run, 2026-12-19, Windows 11, Python 3.14. 22 queries, 3 tool configurations.
Part of [claude-web-research](../../README.md). The [page benchmarks](../pages/README.md)
start from a known URL; this one tests finding it.

## Results

| tool | expected URL in results | in top 3 | at #1 | fact in returned text | avg results | median search s |
|---|---|---|---|---|---|---|
| keenable | 18/21 | 16/21 | 12/21 | 8/10 | 10.0 | 1.4 |
| websearch_extended | 16/21 | 15/21 | 8/21 | 6/10 | 9.2 | 4.5 |
| websearch | 13/21 | 8/21 | 8/21 | 4/10 | 17.4 | 4.5 |

Per query (`#n` = rank of the first expected URL, `F` = fact found, `f-` = fact not found):

| query | websearch | websearch_extended | keenable |
|---|---|---|---|
| py_removeprefix | miss F | miss F | #5 F |
| react_useeffect | #1 | #1 | #1 |
| cc_mcp_tokens | #1 F | #1 F | miss F |
| chrome_mcp_repo | miss | #3 | #1 |
| firecrawl_scrape | miss | #1 | #1 |
| exa_contents | #1 | #1 | #1 |
| pw_skip_dl | #6 F | #2 F | #1 F |
| mcp_spec | #1 | #1 | #1 |
| karpathy_sw2 | #4 | miss | #1 |
| awesome | miss | #2 | #1 |
| hn_dropbox | #1 | miss | #1 |
| wiki_ushist | #8 | #2 | #4 |
| sahaj_blog | miss | #1 | miss |
| toscrape | miss | miss | miss |
| g2_slack | #1 | #2 | #1 |
| v_crawl4ai | #6 F | miss F | #3 F |
| v_chrome_mcp | miss f- | #2 f- | #2 F |
| v_firecrawl | #10 f- | #4 f- | #1 F |
| v_claude_code | #1 f- | #1 F | #2 F |
| v_mcp_py | #1 f- | #1 f- | #2 F |
| v_ffx_mcp | miss f- | #2 f- | #1 f- |
| india_2026 | f- | F | f- |

## Tool configurations

| name | what ran |
|---|---|
| keenable | Keenable MCP `search_web_pages` (https://api.keenable.ai/mcp), query only, `output_format: "json"`, other options default |
| websearch | Claude Code 2.1.353 `WebSearch`, `mode: "standard"`, via `claude -p` with WebSearch as the only tool |
| websearch_extended | same, `mode: "extended"` |

## Method

- `queries.json`: 22 queries in three groups: docs lookups (8), known pages (7), fresh facts checked on
  2026-12-19 (7: latest package versions, India 2026 news). Claude (the AI assistant that built this) wrote
  the queries and the expected answers. Nobody else has reviewed them.
- URL hit: an expected URL substring appears in a result URL (case-insensitive). 21 queries have one.
- Fact hit: an expected string appears in the returned text. 10 queries have one. Keenable returns titles and
  snippets; WebSearch returns titles, links and a model-written summary of the results. These are different
  kinds of text.
- Search seconds: Keenable = the `search_web_pages` call; WebSearch = `durationSeconds` that Claude Code reports
  for the tool call.
- Every WebSearch run was checked to have made exactly one call with the exact query.

## Observations

- `toscrape` ("quotes to scrape javascript") was a poor query: all three returned scraping tutorials.
- WebSearch needs a Claude session around it. Each `claude -p` run took a median 9.0 s in total and the 44 runs
  cost $1.46 in total (reported `total_cost_usd`, which includes the session's own model use). Keenable cost
  was not measured.
- The first keenable run hit Keenable's rate limit (10 searches per second per organization) on 2 queries with
  4 parallel workers. Those 2 were rerun one at a time; the results above are from the rerun.

## Limits

- One run per tool per query. Search results change, so a rerun can score differently.
- 22 queries, mostly developer topics. Not a general measure of search quality.
- `outputs/<tool>/<query>.json` holds the raw results each score was computed from.

## Run

```
pip install -r requirements.txt
```

`.env` (repo root or this folder):
```
KEENABLE_API_KEY=...
```

Requires Claude Code (`claude` on PATH) for websearch.

```
python run.py [--tools a,b] [--queries x,y] [--workers N]   # writes outputs/, results/, prints scores
python score.py                                             # rescore only
```
