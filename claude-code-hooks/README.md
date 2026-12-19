# Claude Code hooks: Keenable search, full-page reads

- Search: Keenable. `WebSearch` is blocked unless Keenable fails.
- Read: headless Firefox → Exa → Keenable → `WebFetch`, each step allowed only after the previous one tried the URL.
- End check: after 2+ searches, Claude must read one different page per search (max 3) or is sent back once.

No API keys required. Tested on Windows 11, Claude Code 2.1.353, Python 3.14, Firefox 162.

## Evidence

Page reading ([benchmark](../README.md), 10 pages, 53 phrases):

| tool | score | s/page | missed |
|---|---|---|---|
| Firefox (headless) | 48 | 4.0 | G2 (empty page) |
| Exa | 48 | 0.7 (no key: 1.8) | infinite scroll |
| Keenable, full | 47 | 2.0 (no key: 2.9) | infinite scroll, 1 Wikipedia phrase |
| Chrome (headless) | 44 | 4.3 | G2, Medium (Cloudflare) |
| `WebFetch` | 0 | 14.2 | everything (returns a summary) |

Search ([benchmark](../search/README.md), 21 queries):

| tool | right page found | at #1 | median s |
|---|---|---|---|
| Keenable | 18 | 12 | 1.4 |
| WebSearch extended | 16 | 8 | 4.5 |
| WebSearch standard | 13 | 8 | 4.5 |

Benchmarks are one run each, on pages and queries chosen by Claude.

## Install

Needs Python 3 with `requests`. Firefox + Node.js are optional (see below).

1. ```
   claude mcp add --scope user --transport http keenable https://api.keenable.ai/mcp
   claude mcp add --scope user firefox-devtools -- npx @mozilla/firefox-devtools-mcp-moz@0.10.7 --headless
   ```
   Skip the second line if you don't use Firefox.
2. Copy `web_read_guard.py` to `~/.claude/hooks/`.
3. Merge `hooks` and `permissions.allow` from `settings.snippet.json` into `~/.claude/settings.json`; replace
   `C:/Users/<you>`. On macOS/Linux `python` may need to be `python3` (untested).
4. Start a new session. `/hooks` lists them.

Optional keys:

| key | without | with |
|---|---|---|
| Keenable: add `--header "X-API-Key: <key>"` to step 1 | 10 req/s per IP; over it, WebSearch is allowed for 10 min | own limit; free key = 100,000 req/month |
| Exa: `EXA_API_KEY=...` in `~/.claude/hooks/.env` | Exa's hosted MCP server, ~40,000 chars per call, all chunks fetched | `/contents`, one call |

Without the Firefox MCP server, the hooks skip the Firefox step (detected from the session transcript) and reads
start at Exa. Cost: infinite-scroll pages come back incomplete (Exa and Keenable scored 1/5 on one).

## Hooks

| event | rule |
|---|---|
| SessionStart | inject the policy |
| `WebSearch` | blocked unless a Keenable search failed in the last 10 min or Keenable isn't connected |
| Firefox `get_page_text` | `maxLength` raised from 20,000 to 5,000,000 |
| Keenable `fetch_page_content` | blocked until Firefox (if connected) and Exa tried the URL; then the 20,000-char cap and `prompt` are removed |
| `WebFetch`, web-fetch agent | blocked until Firefox (if connected), Exa and Keenable tried the URL |
| Stop | 2+ searches and fewer than min(searches, 3) different pages read → sent back once |

Exa runs via Bash: `python web_read_guard.py exa <url>`. Pages over 20,000 chars are saved to a temp file.

- Reads under `MIN_PAGE_CHARS` (blank, blocked, login wall) and failed reads don't count as pages.
- "Keenable/Firefox not connected" comes from the transcript's `deferred_tools_delta`; unreadable transcript →
  WebSearch allowed and the Firefox step skipped.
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
| `FULL` | 5,000,000 | char limit set on Firefox and Keenable reads |

## Limits

- The end check counts pages, not coverage. One-search answers aren't checked.
- A blank Firefox page isn't blocked; Claude has to move to Exa itself. It doesn't count as a read.
- A real page under 500 chars doesn't count; cost is one unneeded send-back.
- Page reads counted: Firefox `get_page_text`/`evaluate_script`, Exa command, Keenable fetch, WebFetch, web-fetch
  agent, curl/wget/Invoke-WebRequest.

## Files

| file | purpose |
|---|---|
| `web_read_guard.py` | all hooks (no args) and the Exa reader (`exa <url>...`) |
| `settings.snippet.json` | hooks + permissions for `~/.claude/settings.json` |
| `mcp.snippet.json` | Firefox MCP server for `~/.claude.json` (alternative to `claude mcp add`) |
