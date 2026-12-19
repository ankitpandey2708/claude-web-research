# Claude Code hooks: better search, and pages WebFetch can't read

- Search: Exa (script, your key), then Keenable if Exa fails, then `WebSearch` if Keenable fails too.
- Read, two orders (setting `WEB_READ_FIRST`):
  - `browser` (default): browser → Exa → Firecrawl → Keenable → `WebFetch`. Claude reads the page itself.
  - `webfetch`: `WebFetch` first; if it fails (403, empty, content missing) or long passages are needed
    verbatim, browser → Exa → Firecrawl → Keenable. Sites where `WebFetch` failed are remembered (30 days) and read with the
    tool that worked there.
  - Browser = Firefox if connected, else Chrome, else skipped.
- End check: 2+ searches → read one different page per search (max 3), or sent back once.

No API keys required. No site list is built in. Tested: Windows 11, Claude Code 2.1.353, Python 3.14, Firefox 162,
chrome-devtools-mcp 1.17.0.

## Evidence

Answers ([benchmark](../benchmarks/pages/README.md#answers-does-claude-answer-correctly-about-a-page), 10 pages × 4 questions, 2 runs):

| setup | ordinary pages | blocked / JavaScript / infinite scroll | $ / run | s / run |
|---|---|---|---|---|
| built-in `WebFetch` | 48/48 | **0/32** | 0.03 | 14 |
| hooks, `browser` (default) | 48/48 | 32/32 | 0.21 | 16 |
| hooks, `webfetch` | 48/48 | 32/32 | 0.12 | 32 |

## Which order

| | `browser` (default) | `webfetch` |
|---|---|---|
| cost | higher: whole pages go into Claude's context (Wikipedia $0.76 per run) | about half ($0.22) |
| context | big pages fill it, so long sessions compact sooner | pages stay out; Claude gets answers |
| speed | faster | slower on long pages (the `web-fetch` subagent reads them in small parts) |
| exact text | always available | one wasted `WebFetch` call first, and the site is then learned wrongly |
| moving parts | fixed order | learned sites (`sites.json`), which can be wrong |

Switch: `WEB_READ_FIRST=webfetch` in `~/.claude/hooks/.env` (or the environment). New sessions pick it up.

Reading ([benchmark](../benchmarks/pages/README.md#reading-does-the-tool-return-the-pages-own-text), 10 pages, 53 phrases from the returned text, one run):

| tool | score | s/page | missed |
|---|---|---|---|
| Firefox | 48 | 4.0* | G2 (empty) |
| Exa | 48 | 0.7 (no key 1.8) | infinite scroll |
| Firecrawl | 48 (no key: same) | 4.0 (no key 2.6) | infinite scroll, 1 phrase; the only one that read G2 whole |
| Keenable | 47 | 2.0 (no key 2.9) | infinite scroll, 1 phrase |
| Chrome | 44 | 4.3* | G2, Medium (Cloudflare) |
| `WebFetch` | 0 | 14.2 | returns a model's answer, not the page |

\* full load + scroll loop. In use: ~1 s/page, plus ~4 s browser start on the first read.

Search ([benchmark](../benchmarks/search/README.md), 21 queries; a second run gave the same order):

| tool | right page found | at #1 | median s |
|---|---|---|---|
| Exa (used by these hooks; keyless: 20, 17, 0.9) | 20 | 18 | 1.0 |
| Keenable (fallback) | 18 | 12 | 1.4 |
| WebSearch extended | 16 | 8 | 4.5 |
| WebSearch standard | 13 | 8 | 4.5 |
| Firecrawl (keyless) | 7 | 5 | 3.6 |

## Install

Needs Python 3 + `requests`. Browser and Node.js optional; without a browser, infinite-scroll pages come back
incomplete (Exa/Keenable 1/5 phrases, browsers 5/5).

1. ```
   claude mcp add --scope user --transport http keenable https://api.keenable.ai/mcp
   claude mcp add --scope user firefox-devtools -- npx @mozilla/firefox-devtools-mcp-moz@0.10.7 --headless
   claude mcp add --scope user chrome-devtools -- npx -y chrome-devtools-mcp@1.17.0 --headless --isolated
   ```
   Lines 2–3 optional (Firefox preferred). Keep the server names: the hooks match on them.
2. `python install.py` (macOS/Linux: `python3`). Copies `web_read_guard.py` to `~/.claude/hooks/` and merges hooks
   and permissions into `~/.claude/settings.json` (backup first; other settings kept; re-run updates in place).
   `--dry-run` shows the result, `--uninstall` removes it. Honours `CLAUDE_CONFIG_DIR`. macOS/Linux untested.
3. New session. `/hooks` lists them.

| optional key | without | with |
|---|---|---|
| Exa: `EXA_API_KEY=...` in `~/.claude/hooks/.env` (recommended) | search: hosted MCP server, rate-limited after ~17 quick searches, then Keenable takes over; reading: all ~40k-char chunks joined | search `/search`; reading `/contents`, one call |
| Keenable: `--header "X-API-Key: <key>"` in step 1 | 10 req/s per IP | own limit; free key 100,000 req/month |
| Firecrawl: `FIRECRAWL_API_KEY=...` in `~/.claude/hooks/.env` | free, capped per IP per day (`429` when used up) | your plan's limits |

## Why Keenable is MCP, and Exa and Firecrawl scripts

| server | no key | whole page, one call |
|---|---|---|
| Keenable MCP | works | yes (hook raises `max_chars`) |
| Exa hosted MCP | works | no: ~40k chars/call max |
| Exa npm `exa-mcp-server` 3.7.0 | fails | yes, with a key (`maxCharacters` raised; default 3,000) |

Exa via MCP: no key or whole pages, not both. The script does both. Firecrawl is used only for reading, so a
script avoids one more MCP server (its tool descriptions and instructions in every session). Exa search is a script
for the same reason, and so the key stays in `~/.claude/hooks/.env`. Keenable stays MCP: it is the search fallback
and the last reading step. Search via a Bash script instead of MCP (Keenable, 3 questions): same answers, time and
cost; one query held for approval (parsed as two commands). Live check with Exa search, 2026-12-19: Claude searched
with Exa unprompted, and with an invalid Exa key it fell back to Keenable search.

## Hooks

| event | `browser` order (default) | `webfetch` order |
|---|---|---|
| SessionStart | inject the policy | same, its own policy text |
| Keenable `search_web_pages` | blocked unless an Exa search failed in the last 10 min | same |
| `WebSearch` | blocked unless a Keenable search failed in the last 10 min, or Keenable isn't connected and an Exa search failed | same |
| Exa search command | allowed; a failure (exit 1, `EXA SEARCH FAILED`) opens Keenable search for 10 min | same |
| `WebFetch`, web-fetch agent | blocked until browser (if connected), Exa, Firecrawl and Keenable tried the URL | allowed, except on a learned site: there blocked until the learned tool and the steps after it tried the URL |
| Firefox/Chrome `new_page`, `navigate_page`; Exa and Firecrawl commands | allowed | blocked until `WebFetch` tried the URL, unless the site is learned; local and private addresses never blocked |
| Firefox `get_page_text` | `maxLength` 20,000 → 5,000,000 | same |
| Keenable `fetch_page_content` | blocked until browser (if connected), Exa and Firecrawl tried the URL; then cap and `prompt` removed | same |
| after a read | – | `WebFetch` tried the URL, then Claude used another tool on it → site learned with that tool |
| Stop | 2+ searches, fewer than min(searches, 3) different pages read → sent back once | same |

- Learned sites (`webfetch` order): `~/.claude/hooks/sites.json`, by host (`www.` dropped). A later step on the same
  URL replaces the entry; entries expire after `SITE_DAYS`. Delete the file to forget them all.
- Tried = the tool was called on the URL, success or failure. Browser tried = `new_page`/`navigate_page`.
- Chrome reads via `evaluate_script` returning `document.body.innerText` (185k-char page returned whole).
- Exa / Firecrawl: `python web_read_guard.py exa|firecrawl <url>` via Bash; pages over 20,000 chars saved to a temp file.
- Not counted as pages: failed reads, reads under `MIN_PAGE_CHARS` (blank, blocked, login wall, script returning a value).
- Exa search: `python web_read_guard.py search "<query>" [--num N] [--site D] [--after YYYY-MM-DD]`; prints title, URL, date, highlights.
- Connected servers: from the transcript's `deferred_tools_delta`. Unreadable → treated as not connected (WebSearch after an Exa failure; browser skipped).
- State: `~/.claude/hooks/state/<session>.json`, kept 7 days. Stop uses the larger of state and transcript counts.
- ~150 ms per hook call (~120 ms Python startup). No shell; Bash/PowerShell trigger the hook only for the Exa and Firecrawl commands.

## Settings (top of `web_read_guard.py`)

| name | default | meaning |
|---|---|---|
| `WEB_READ_FIRST` | `browser` | read order, `browser` or `webfetch`; set in `~/.claude/hooks/.env` or the environment, not in the script |
| `MIN_SEARCHES` | 2 | searches before the end check applies |
| `MAX_PAGES` | 3 | cap on pages required |
| `MIN_PAGE_CHARS` | 500 | shorter reads don't count |
| `SEARCH_FALLBACK_SECS` | 600 | how long the next search tool is allowed after one fails |
| `FULL` | 5,000,000 | char limit for Firefox and Keenable reads |
| `SITE_DAYS` | 30 | days a learned site skips `WebFetch` (`webfetch` order) |

## Limits

`webfetch` order:

- A site is learned from what Claude did, not from whether `WebFetch` really failed: moving on to the browser
  after a good `WebFetch` answer (e.g. to count something) teaches a wrong lesson. In the benchmark, 1 of 4 learned
  sites was wrong (`docs.python.org`). Remove it from `sites.json`, or wait for it to expire.
- Using the browser on a public site for something other than reading (a form, a login) costs one `WebFetch`
  call first, and the site is then learned as a browser site.
- The first visit to a failing site pays for one wasted `WebFetch` call.
- Counts pages, not coverage. One-search answers aren't checked.
- An Exa search query with `&&`, `;` or `|` in it may be held for approval (Bash sees two commands).
- Blank/blocked browser pages aren't blocked; Claude must move to Exa. They don't count.
- A real page under 500 chars doesn't count (one unneeded send-back).
- Both browsers connected: policy says Firefox, hook accepts either.
- Counted reads: Firefox `get_page_text`/`evaluate_script`, Chrome `evaluate_script`/`take_snapshot`, Exa, Firecrawl, Keenable
  fetch, WebFetch, web-fetch agent, curl/wget/Invoke-WebRequest.

## Files

| file | purpose |
|---|---|
| `web_read_guard.py` | all hooks (no args); Exa and Firecrawl readers (`exa <url>...`, `firecrawl <url>...`) |
| `install.py` | installs, updates or removes the hooks and permissions |
