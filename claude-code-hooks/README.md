# Claude Code hooks: Keenable search, full-page reads

- Search: Keenable. `WebSearch` is blocked unless Keenable fails.
- Read: browser → Exa → Keenable → `WebFetch`, each step allowed only after the previous one tried the URL.
  Browser = headless Firefox if connected, else headless Chrome, else the step is skipped.
- End check: after 2+ searches, Claude must read one different page per search (max 3) or is sent back once.

No API keys required. Tested on Windows 11, Claude Code 2.1.353, Python 3.14, Firefox 162,
chrome-devtools-mcp 1.17.0.

## Evidence

Page reading ([benchmark](../README.md), 10 pages, 53 phrases):

| tool | score | s/page | missed |
|---|---|---|---|
| Firefox (headless) | 48 | 4.0 | G2 (empty page) |
| Exa | 48 | 0.7 (no key: 1.8) | infinite scroll |
| Keenable, full | 47 | 2.0 (no key: 2.9) | infinite scroll, 1 Wikipedia phrase |
| Chrome (headless) | 44 | 4.3 | G2, Medium (Cloudflare) |
| `WebFetch` | 0 | 14.2 | everything (returns a summary) |

Browser times include a full load and a scroll loop on every page. In use, without scrolling: ~1 s per page,
plus ~4 s to start the browser on the first read of a session.

Search ([benchmark](../search/README.md), 21 queries):

| tool | right page found | at #1 | median s |
|---|---|---|---|
| Keenable | 18 | 12 | 1.4 |
| WebSearch extended | 16 | 8 | 4.5 |
| WebSearch standard | 13 | 8 | 4.5 |

Benchmarks are one run each, on pages and queries chosen by Claude.

## Install

Needs Python 3 with `requests`. A browser (Firefox or Chrome) and Node.js are optional.

1. Add Keenable and, optionally, a browser (Firefox preferred). Exa needs no MCP server: `web_read_guard.py`
   calls it.
   ```
   claude mcp add --scope user --transport http keenable https://api.keenable.ai/mcp
   claude mcp add --scope user firefox-devtools -- npx @mozilla/firefox-devtools-mcp-moz@0.10.7 --headless
   claude mcp add --scope user chrome-devtools -- npx -y chrome-devtools-mcp@1.17.0 --headless --isolated
   ```
   The server names `firefox-devtools` and `chrome-devtools` must be kept: the hooks match on them.
2. Copy `web_read_guard.py` to `~/.claude/hooks/`.
3. Merge `hooks` and `permissions.allow` from `settings.snippet.json` into `~/.claude/settings.json`; replace
   `C:/Users/<you>`. On macOS/Linux `python` may need to be `python3` (untested).
4. Start a new session. `/hooks` lists them.

Optional keys:

| key | without | with |
|---|---|---|
| Keenable: add `--header "X-API-Key: <key>"` to step 1 | 10 req/s per IP; over it, WebSearch is allowed for 10 min | own limit; free key = 100,000 req/month |
| Exa: `EXA_API_KEY=...` in `~/.claude/hooks/.env` | Exa's hosted MCP server, ~40,000 chars per call, all chunks fetched | `/contents`, one call |

Without a browser, reads start at Exa. Cost: infinite-scroll pages come back incomplete (Exa and Keenable scored
1/5 on one; both browsers 5/5).

### Why Keenable is an MCP server and Exa a script

| MCP server | without a key | whole page in one call |
|---|---|---|
| Keenable (`api.keenable.ai/mcp`) | works (search and fetch) | yes: the hook raises `max_chars` (benchmark without a key: 47/53) |
| Exa, hosted (`mcp.exa.ai`) | works (search and fetch) | no: ~40,000 chars per call even with `maxCharacters: 1000000`; `offset` paging |
| Exa, npm `exa-mcp-server` 3.7.0 | fails: "API key must be provided" | with a key: yes (185,176 chars, one call, `maxCharacters` raised; default 3,000) |

Exa as an MCP server gives either no key or whole pages, not both. The script gives both: without a key it fetches
every chunk from the hosted server and joins them; with a key it calls `/contents` once. Keenable's MCP server gives
both on its own. Tested 2026-12-19.

Keenable search through a Bash script instead of MCP was also tried (3 questions, `claude -p`): same answers, time
and cost within noise, and one search was held for approval because Claude Code parsed the query text as a second
command.

## Hooks

| event | rule |
|---|---|
| SessionStart | inject the policy |
| `WebSearch` | blocked unless a Keenable search failed in the last 10 min or Keenable isn't connected |
| Firefox `get_page_text` | `maxLength` raised from 20,000 to 5,000,000 |
| Keenable `fetch_page_content` | blocked until the browser (if connected) and Exa tried the URL; then the 20,000-char cap and `prompt` are removed |
| `WebFetch`, web-fetch agent | blocked until the browser (if connected), Exa and Keenable tried the URL |
| Stop | 2+ searches and fewer than min(searches, 3) different pages read → sent back once |

- Browser "tried the URL" = `new_page` or `navigate_page` on it, in either browser, succeeded or failed.
- Chrome has no `get_page_text`; the policy tells Claude to use `evaluate_script` returning `document.body.innerText`
  (returned a 185k-char page whole in testing).
- Exa runs via Bash: `python web_read_guard.py exa <url>`. Pages over 20,000 chars are saved to a temp file.
- Reads under `MIN_PAGE_CHARS` (blank, blocked, login wall, a script returning only a value) and failed reads don't
  count as pages.
- Connected servers come from the transcript's `deferred_tools_delta`. Unreadable transcript → WebSearch allowed
  and the browser step skipped.
- State: `~/.claude/hooks/state/<session>.json`, deleted after 7 days. The Stop hook takes the larger count from
  state and transcript (the transcript can lag).
- Cost: ~150 ms per hook call, ~120 ms of it Python startup. Hooks run `python` without a shell; Bash/PowerShell
  calls trigger the hook only for the Exa command.

## Settings

Top of `web_read_guard.py`:

| name | default | meaning |
|---|---|---|
| `MIN_SEARCHES` | 2 | searches before the end check applies |
| `MAX_PAGES` | 3 | cap on pages required |
| `MIN_PAGE_CHARS` | 500 | shorter reads don't count |
| `SEARCH_FALLBACK_SECS` | 600 | WebSearch window after a Keenable failure |
| `FULL` | 5,000,000 | char limit set on Firefox `get_page_text` and Keenable reads |

## Limits

- The end check counts pages, not coverage. One-search answers aren't checked.
- A blank or blocked browser page isn't blocked; Claude has to move to Exa itself. It doesn't count as a read.
- A real page under 500 chars doesn't count; cost is one unneeded send-back.
- With both browsers connected, the policy says Firefox, but the hook accepts either.
- Page reads counted: Firefox `get_page_text`/`evaluate_script`, Chrome `evaluate_script`/`take_snapshot`, Exa
  command, Keenable fetch, WebFetch, web-fetch agent, curl/wget/Invoke-WebRequest.

## Files

| file | purpose |
|---|---|
| `web_read_guard.py` | all hooks (no args) and the Exa reader (`exa <url>...`) |
| `settings.snippet.json` | hooks + permissions for `~/.claude/settings.json` |
| `mcp.snippet.json` | Firefox MCP server for `~/.claude.json` (alternative to `claude mcp add`) |
