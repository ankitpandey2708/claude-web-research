# The best web-research setup for Claude Code

Claude Code's built-in web tools return less than the page. `WebFetch` gives Claude a model-written summary,
not the page itself, and `WebSearch` missed more of the expected pages than Keenable search in our test.
Claude then answers from snippets and summaries, and you can't tell what it actually read.

This setup fixes that with a few hooks and two MCP servers. Install it once, and every Claude Code session:

- **searches with Keenable**, which found the expected page more often than WebSearch, and faster
- **reads whole pages** with headless Firefox, falling back to Exa, then Keenable, then WebFetch
- **can't answer from snippets alone**: if Claude searched but didn't read the sources, it is sent back once to
  read them, or to say why snippets are enough

Each choice comes from a benchmark in this repo. Nothing here needs you to change how you prompt.

## Why these tools

**Reading pages** ([benchmark](../README.md), 10 pages, score = known phrases found in the output, out of 53):

| tool | score | what went wrong |
|---|---|---|
| headless Firefox | 48 | G2 returned an empty page |
| Exa | 48 | an infinite-scroll page (1 of 5 phrases) |
| Keenable (full) | 47 | an infinite-scroll page, one Wikipedia phrase |
| Claude Code `WebFetch` | 0 | returns a summary, so none of the exact phrases came through |

Without API keys, Exa and Keenable scored the same (48 and 47), only slower (1.8 s and 2.9 s per page).

Firefox and Exa fail on different pages, so Firefox first and Exa second covers both. Exa is also the fastest
(0.7 s per page against Firefox's 4.0 s), but Firefox is the one that handles scrolling pages.

**Searching** ([benchmark](../search/README.md), 21 queries with a known right page):

| tool | right page in results | at #1 | median time |
|---|---|---|---|
| Keenable | 18/21 | 12/21 | 1.4 s |
| WebSearch (extended) | 16/21 | 8/21 | 4.5 s |
| WebSearch (standard) | 13/21 | 8/21 | 4.5 s |

## What it looks like in use

Seen in real Claude Code sessions with these hooks:

- Claude asked Firefox for 2,500–6,000 characters of a page; the hook raised the limit and Claude got the whole
  page (5,188–20,762 characters).
- Firefox returned an empty G2 page; Claude moved to Exa and got 27,408 characters.
- A Reddit login wall (491 characters) was not counted as a page read.
- Claude ran 3 searches and answered from snippets; the end check sent it back. The user had asked for
  snippets only, so Claude said so and finished. The end check sends Claude back at most once per reply.
- In 5 research questions without that instruction, Claude read one page per search on its own every time.

Each hook call takes about 150 ms on Windows 11, most of it Python startup.

## Install

You need Python 3 with `requests`, Node.js and Firefox. No API keys are required: Exa and Keenable keys are optional.
Without Firefox, its reads fail and Claude moves on to Exa, so the setup still works; it loses the infinite-scroll
pages that only a browser reads in full. Headless Chrome scored 44/53 against Firefox's 48 (Cloudflare blocked it on
Medium), and the hooks are written for Firefox's tools only.

1. Add the two MCP servers:
   ```
   claude mcp add --scope user --transport http keenable https://api.keenable.ai/mcp
   claude mcp add --scope user firefox-devtools -- npx @mozilla/firefox-devtools-mcp-moz@0.10.7 --headless
   ```
   Keenable works without a key (tested 2026-12-19): search and page fetch both answered in under 1 s.
   Keyless calls share a limit of 10 per second per IP address; past it Keenable answers "Too many requests",
   which the hook treats as a failed search, so WebSearch takes over for 10 minutes. A free key from
   [app.keenable.ai](https://app.keenable.ai/signup) includes 100,000 requests a month with your own limit; to use
   one, add `--header "X-API-Key: <your key>"` to the Keenable command.
   For Firefox you can instead merge `mcp.snippet.json` into `mcpServers` in `~/.claude.json`.
2. Copy `web_read_guard.py` to `~/.claude/hooks/`.
3. Optional: create `~/.claude/hooks/.env` containing `EXA_API_KEY=...`. Without a key, the Exa step uses Exa's
   hosted MCP server (`mcp.exa.ai`, tool `web_fetch_exa`), which needs none. It gives at most about 40,000
   characters per call, so the script keeps asking for the next part until the page ends, and Claude still gets the
   whole page. Tested 2026-12-19 without a key: a 185,058-character Wikipedia page came back whole in 5 calls (5.7 s),
   G2 in 1.8 s. With a key, the script uses Exa's `/contents` API in one call.
4. Merge `hooks` and `permissions.allow` from `settings.snippet.json` into `~/.claude/settings.json`, and replace
   `C:/Users/<you>` with your home folder.
5. Start a new Claude Code session. `/hooks` shows the hooks and can turn them off.

Tested on Windows 11 with Claude Code 2.1.353, Python 3.14 and Firefox 162. It hasn't been tried on macOS or
Linux: the paths in step 4 must match your system, and `python` in the snippet may need to be `python3`.

## What each hook does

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
removed, failed MCP servers). If the transcript can't be read, WebSearch is allowed, so a broken setup never
leaves Claude without search.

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

## Limits

- The end check counts pages, not whether they cover the answer: one page per search (up to 3) can still miss a
  source. Reading the same page twice counts once. A `type: "prompt"` Stop hook could judge coverage with a
  model, at the cost of a model call on every reply; not used here. One-search answers are not checked. A clear
  prompt still helps, e.g. "read each source page in full, don't answer from search snippets, cite the link for
  every number".
- Page reads counted by the end check: Firefox `get_page_text`/`evaluate_script`, the Exa command, Keenable fetch,
  WebFetch, the web-fetch agent, and Bash/PowerShell commands that run curl/wget/Invoke-WebRequest.
- A blank or blocked page in Firefox is not blocked: Claude has to notice it and move to Exa (it did, live, on G2).
  It doesn't count as a page read for the end check (under `MIN_PAGE_CHARS`), so ignoring it doesn't help Claude pass.
- A real page shorter than 500 characters doesn't count either; the cost is one unneeded send-back.
- A failed Keenable search is detected by an error result or "too many requests" / "rate limit" in the text.
- The benchmarks are one run each, on pages and queries chosen by Claude; see their Method sections.

## Files

| file | what it is |
|---|---|
| `web_read_guard.py` | every hook in one script. With no arguments it is the hook (all events). `exa <url>...` fetches whole pages via Exa `/contents` (with `EXA_API_KEY`) or Exa's hosted MCP server (without); pages over 20,000 chars are saved to a temp file |
| `settings.snippet.json` | the `hooks` and `permissions.allow` to merge into `~/.claude/settings.json` |
| `mcp.snippet.json` | headless Firefox MCP server (pinned 0.10.7), to merge into `mcpServers` in `~/.claude.json` |
