# Claude Code hooks: Keenable search, full-page reads

- Search: Keenable. `WebSearch` blocked unless Keenable fails.
- Read: browser → Exa → Keenable → `WebFetch`; each step allowed only after the previous one tried the URL.
  Browser = Firefox if connected, else Chrome, else skipped.
- End check: 2+ searches → read one different page per search (max 3), or sent back once.

No API keys required. Tested: Windows 11, Claude Code 2.1.353, Python 3.14, Firefox 162, chrome-devtools-mcp 1.17.0.

## Evidence

Reading ([benchmark](../README.md), 10 pages, 53 phrases, one run):

| tool | score | s/page | missed |
|---|---|---|---|
| Firefox | 48 | 4.0* | G2 (empty) |
| Exa | 48 | 0.7 (no key 1.8) | infinite scroll |
| Keenable | 47 | 2.0 (no key 2.9) | infinite scroll, 1 phrase |
| Chrome | 44 | 4.3* | G2, Medium (Cloudflare) |
| `WebFetch` | 0 | 14.2 | all (returns a summary) |

\* full load + scroll loop. In use: ~1 s/page, plus ~4 s browser start on the first read.

Search ([benchmark](../search/README.md), 21 queries, one run):

| tool | right page found | at #1 | median s |
|---|---|---|---|
| Keenable | 18 | 12 | 1.4 |
| WebSearch extended | 16 | 8 | 4.5 |
| WebSearch standard | 13 | 8 | 4.5 |

## Install

Needs Python 3 + `requests`. Browser and Node.js optional; without a browser, infinite-scroll pages come back
incomplete (Exa/Keenable 1/5, browsers 5/5).

1. ```
   claude mcp add --scope user --transport http keenable https://api.keenable.ai/mcp
   claude mcp add --scope user firefox-devtools -- npx @mozilla/firefox-devtools-mcp-moz@0.10.7 --headless
   claude mcp add --scope user chrome-devtools -- npx -y chrome-devtools-mcp@1.17.0 --headless --isolated
   ```
   Lines 2–3 optional (Firefox preferred). Keep the server names: the hooks match on them.
2. Copy `web_read_guard.py` to `~/.claude/hooks/`.
3. Merge `hooks` and `permissions.allow` from `settings.snippet.json` into `~/.claude/settings.json`, replacing
   `<python>` with `python` (Windows) or `python3` (macOS/Linux; untested) and `<home>` with your home folder
   (`C:/Users/you`, `/Users/you`, `/home/you`). The script tells Claude to run Exa with the same name.
4. New session. `/hooks` lists them.

| optional key | without | with |
|---|---|---|
| Keenable: `--header "X-API-Key: <key>"` in step 1 | 10 req/s per IP; over it, WebSearch allowed for 10 min | own limit; free key 100,000 req/month |
| Exa: `EXA_API_KEY=...` in `~/.claude/hooks/.env` | hosted MCP server, all ~40k-char chunks joined | `/contents`, one call |

## Why Keenable is MCP and Exa a script

| server | no key | whole page, one call |
|---|---|---|
| Keenable MCP | works | yes (hook raises `max_chars`) |
| Exa hosted MCP | works | no: ~40k chars/call max |
| Exa npm `exa-mcp-server` 3.7.0 | fails | yes, with a key (`maxCharacters` raised; default 3,000) |

Exa via MCP: no key or whole pages, not both. The script does both. Keenable search via a Bash script instead of MCP
(3 questions): same answers, time and cost; one query held for approval (parsed as two commands). Tested 2026-12-19.

## Hooks

| event | rule |
|---|---|
| SessionStart | inject the policy |
| `WebSearch` | blocked unless a Keenable search failed in the last 10 min or Keenable isn't connected |
| Firefox `get_page_text` | `maxLength` 20,000 → 5,000,000 |
| Keenable `fetch_page_content` | blocked until browser (if connected) and Exa tried the URL; then cap and `prompt` removed |
| `WebFetch`, web-fetch agent | blocked until browser (if connected), Exa and Keenable tried the URL |
| Stop | 2+ searches, fewer than min(searches, 3) different pages read → sent back once |

- Browser tried = `new_page`/`navigate_page` on the URL, either browser, success or failure.
- Chrome reads via `evaluate_script` returning `document.body.innerText` (185k-char page returned whole).
- Exa: `python web_read_guard.py exa <url>` via Bash; pages over 20,000 chars saved to a temp file.
- Not counted as pages: failed reads, reads under `MIN_PAGE_CHARS` (blank, blocked, login wall, script returning a value).
- Connected servers: from the transcript's `deferred_tools_delta`. Unreadable → WebSearch allowed, browser skipped.
- State: `~/.claude/hooks/state/<session>.json`, kept 7 days. Stop uses the larger of state and transcript counts.
- ~150 ms per hook call (~120 ms Python startup). No shell; Bash/PowerShell trigger the hook only for the Exa command.

## Settings (top of `web_read_guard.py`)

| name | default | meaning |
|---|---|---|
| `MIN_SEARCHES` | 2 | searches before the end check applies |
| `MAX_PAGES` | 3 | cap on pages required |
| `MIN_PAGE_CHARS` | 500 | shorter reads don't count |
| `SEARCH_FALLBACK_SECS` | 600 | WebSearch window after a Keenable failure |
| `FULL` | 5,000,000 | char limit for Firefox and Keenable reads |

## Limits

- Counts pages, not coverage. One-search answers aren't checked.
- Blank/blocked browser pages aren't blocked; Claude must move to Exa. They don't count.
- A real page under 500 chars doesn't count (one unneeded send-back).
- Both browsers connected: policy says Firefox, hook accepts either.
- Counted reads: Firefox `get_page_text`/`evaluate_script`, Chrome `evaluate_script`/`take_snapshot`, Exa, Keenable
  fetch, WebFetch, web-fetch agent, curl/wget/Invoke-WebRequest.

## Files

| file | purpose |
|---|---|
| `web_read_guard.py` | all hooks (no args); Exa reader (`exa <url>...`) |
| `settings.snippet.json` | hooks + permissions for `~/.claude/settings.json` |
