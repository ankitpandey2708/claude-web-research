# claude-web-research

Where Claude Code's built-in web tools fall short, measured, and a hook setup that fills those gaps.

| benchmark | question | finding |
|---|---|---|
| [answers](benchmarks/pages/README.md#answers-does-claude-answer-correctly-about-a-page) | Does Claude answer correctly about a page, and at what cost? | Built-in `WebFetch`: 48/48 on 6 ordinary pages, **0/32 on 4 hard ones** (blocked, JavaScript-loaded, infinite scroll). With the [hooks](claude-code-hooks/README.md): 80/80, at $0.21 per run browser first or $0.12 `WebFetch` first, against $0.03 built-in. |
| [reading](benchmarks/pages/README.md#reading-does-the-tool-return-the-pages-own-text) | Does the tool return the page's own text? | Exa, Firefox, Firecrawl 48/53 phrases; Keenable 47. `WebFetch` 0: it returns a small model's answer, never the page. |
| [search](benchmarks/search/README.md) | Does the search find the right page? | Exa 20/21 (keyless too), Keenable 18/21, `WebSearch` 13/21 (extended 16/21), keyless Firecrawl 7/21. |

## What this means

- **Ordinary pages: `WebFetch` is fine.** It answered every question, including short exact quotes and
  facts at the end of 370k-character pages (it reads long pages in parts via `offset`), at a fraction of the cost.
- **`WebFetch` fails on some pages, every time.** Medium and G2 refuse it (403); JavaScript-loaded and
  infinite-scroll pages come back empty. A browser, Exa, Firecrawl or Keenable reads them.
- **`WebFetch` never hands Claude the page.** Claude gets a small model's answer, and long passages are not
  returned verbatim (outside pre-approved sites, quotes are capped at 125 characters).
- **`WebSearch` finds the right page less often than Keenable or Exa.** Exa found the most in our run.

So the [hooks](claude-code-hooks/README.md) route search to Exa (Keenable, then `WebSearch`, as fallbacks) and read pages in one of two orders: browser
first (default: Claude reads the page itself, faster, costs more), or `WebFetch` first with a browser → Exa → Firecrawl →
Keenable fallback and per-site memory (about half the cost, slower).

## Limits

- One machine (Windows 11), one or two runs per page, December 2026. Hosted services and live pages change.
- 10 pages, 22 search queries, mostly developer topics. Pages, questions and check phrases were chosen by Claude,
  the AI that built this, and not reviewed by anyone else.
- Claude Code 2.1.353. `WebFetch` has changed between versions, so rerun before relying on these numbers.

## Layout

| path | what |
|---|---|
| [`claude-code-hooks/`](claude-code-hooks/README.md) | the setup: `web_read_guard.py` (hooks), `install.py` |
| [`benchmarks/pages/`](benchmarks/pages/README.md) | answers (`answers.py`, `claude -p` sessions) and reading (`reading.py`, 13 tools), same 10 pages |
| [`benchmarks/search/`](benchmarks/search/README.md) | search benchmark |
