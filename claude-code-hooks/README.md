# Claude Code hooks: search with Keenable, read pages in full

Hooks that make Claude Code search with Keenable and read web pages with headless Firefox first,
falling back to Exa, then Keenable, then WebFetch. The order comes from the two benchmarks in this repo.

## What it enforces

| when | rule |
|---|---|
| session start | Claude is told the policy below |
| `WebSearch` | blocked unless a Keenable search failed in the last 10 min, or Keenable is not connected in this session |
| Firefox `get_page_text` | its 20,000-char default cap is raised to 5,000,000 (Claude Code saves results over 25k tokens to a file by itself) |
| Keenable `fetch_page_content` | blocked until Firefox and Exa tried every URL; then the 20,000-char cap is lifted and `prompt` (extract-only) is removed |
| `WebFetch`, `web-fetch` agent | blocked until Firefox, Exa and Keenable tried every URL |
| end of Claude's reply (Stop) | if the turn made 2+ searches but read fewer than one different page per search (up to 3), Claude is sent back once to read more (or say why snippets are enough) |

Page reading order: Firefox → Exa (`python web_read_guard.py exa <url>`, via Bash) → Keenable → WebFetch.

"Keenable not connected" is read from the session transcript's `deferred_tools_delta` entries (tools added or
removed, failed MCP servers). If the transcript can't be read, WebSearch is allowed.

State (which tool tried which URL, and this turn's searches and pages keyed by `prompt_id`) is kept per session in
`~/.claude/hooks/state/`, deleted after 7 days. The end check takes the larger count from that state and from the
transcript, because the docs say the transcript "may lag the in-memory conversation" when a hook fires.

## Settings

Constants at the top of `web_read_guard.py`:

| name | default | meaning |
|---|---|---|
| `MIN_SEARCHES` | 2 | the end check applies to turns with at least this many searches |
| `MAX_PAGES` | 3 | ...and requires one different page read per search, up to this many |
| `MIN_PAGE_CHARS` | 500 | a read that returned less text than this (blank or blocked page) doesn't count; failed reads never count |
| `SEARCH_FALLBACK_SECS` | 600 | WebSearch is allowed this long after a Keenable search fails |
| `FULL` | 5,000,000 | character limit set on Firefox `get_page_text` and Keenable `fetch_page_content` |

## Speed

- Hooks run `python` directly (`args` exec form), not through a shell; on Windows that skips Git Bash startup.
- Bash/PowerShell commands fire the hook only when they are the Exa command (`if` filter), so ordinary shell
  commands pay nothing.
- The transcript check for WebSearch caches its result and offset, and reads only what was appended since.
- Measured on Windows 11: Python startup is about 120 ms of each hook call; the script adds about 25 ms.

## Not enforced

- The end check counts pages, not whether they cover the answer: one page per search (up to 3) can still miss a
  source. Reading the same page twice counts once. A `type: "prompt"` Stop hook could judge coverage with a
  model, at the cost of a model call on every reply; not used here. One-search answers are not checked. A clear prompt still helps, e.g. "read each source page in full,
  don't answer from search snippets, cite the link for every number".
- Page reads counted by the end check: Firefox `get_page_text`/`evaluate_script`, the Exa command, Keenable fetch,
  WebFetch, the web-fetch agent, and Bash/PowerShell commands that run curl/wget/Invoke-WebRequest.
- A blank or blocked page in Firefox is not blocked: Claude has to notice it and move to Exa (it did, live, on G2).
  It doesn't count as a page read for the end check (under `MIN_PAGE_CHARS`), so ignoring it doesn't help Claude pass.
- A failed Keenable search is detected by an error result or "too many requests" / "rate limit" in the text.

## Files

| file | goes to |
|---|---|
| `web_read_guard.py` | `~/.claude/hooks/`. With no arguments it is the hook (every event). `exa <url>...` fetches pages via Exa `/contents`; pages over 20,000 chars are saved to a temp file |
| `settings.snippet.json` | merge `hooks` and `permissions.allow` into `~/.claude/settings.json` |
| `mcp.snippet.json` | merge into `mcpServers` in `~/.claude.json` (headless Firefox, pinned 0.10.7) |

## Install

1. Copy `web_read_guard.py` to `~/.claude/hooks/`.
2. Create `~/.claude/hooks/.env` with `EXA_API_KEY=...`.
3. Merge `settings.snippet.json` into `~/.claude/settings.json`; replace `C:/Users/<you>` with your home folder.
4. Merge `mcp.snippet.json` into `~/.claude.json`.
5. Requires Python with `requests`, Node.js (for npx), Firefox, and the Keenable MCP server.
6. Start a new Claude Code session. `/hooks` shows or disables them.

Tested on Windows 11 with Claude Code 2.1.353, Python 3.14, Firefox 162.
