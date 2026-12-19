# Page benchmarks: reading and answers

Same 10 pages (`pages.json`), two questions. Part of [claude-web-research](../../README.md).

| | [Reading](#reading-does-the-tool-return-the-pages-own-text) (`reading.py`) | [Answers](#answers-does-claude-answer-correctly-about-a-page) (`answers.py`) |
|---|---|---|
| tests | the tool: does it return the page's own text? | Claude using the tools: right answers, and at what cost? |
| how | a script calls each tool directly | real `claude -p` sessions |
| setups | 13 tools | built-in, hooks `browser`, hooks `webfetch` |
| checked with | `canaries.json` (3–8 phrases per page) | `questions.json` (4 questions per page) |
| results | `outputs/`, `results/<tool>.json`, `results/scores.json` | `results/answers.json` (raw sessions in `runs/`, not in git) |

## Answers: does Claude answer correctly about a page?

2026-12-19, Windows 11, Claude Code 2.1.353. 10 pages × 4 questions, 2 runs each, 4 setups.
`answers.py`. Claude, using the tools as it normally would, answers questions about each page.

### Results

| setup | ordinary pages (6) | hard pages (4) | correct | $ / run | s / run |
|---|---|---|---|---|---|
| `builtin`: `WebFetch` only | 48/48 | **0/32** | 48/80 | 0.034 | 14 |
| `browser`: hooks, default order (browser first) | 48/48 | 32/32 | 80/80 | 0.213 | 16 |
| `learn`: `WebFetch` first by instruction only, sites learned (intermediate, not committed) | 48/48 | 32/32 | 80/80 | 0.166 | 17 |
| `webfetch`: hooks with `WEB_READ_FIRST=webfetch` (enforced, sites learned) | 48/48 | 32/32 | **80/80** | **0.124** | 32 |

`browser` ran on commit `81d2a67`, before the setting existed. The current default gives the same hook output as
that commit on a replayed set of 19 hook events (decisions and messages), so the numbers carry over.

Per page: correct / average $ per run.

| page | builtin | browser | learn | webfetch |
|---|---|---|---|---|
| Wikipedia, History of the US (~186k chars) | 8/8 0.08 | 8/8 0.76 | 8/8 0.43 | 8/8 0.22 |
| Python docs, built-in types (~198k) | 8/8 0.07 | 8/8 0.13 | 8/8 0.10 | 8/8 0.17 |
| GitHub awesome list | 8/8 0.03 | 8/8 0.25 | 8/8 0.15 | 8/8 0.08 |
| React docs, useEffect | 8/8 0.03 | 8/8 0.23 | 8/8 0.22 | 8/8 0.07 |
| Hacker News thread | 8/8 0.04 | 8/8 0.18 | 8/8 0.15 | 8/8 0.07 |
| Sahaj blog post | 8/8 0.02 | 8/8 0.08 | 8/8 0.11 | 8/8 0.07 |
| G2 reviews (bot-protected) | 0/8 0.02 | 8/8 0.20 | 8/8 0.22 | 8/8 0.23 |
| Medium article | 0/8 0.03 | 8/8 0.10 | 8/8 0.11 | 8/8 0.12 |
| quotes.toscrape.com/js (JavaScript-loaded) | 0/8 0.01 | 8/8 0.07 | 8/8 0.08 | 8/8 0.08 |
| quotes.toscrape.com/scroll (infinite scroll) | 0/8 0.02 | 8/8 0.12 | 8/8 0.09 | 8/8 0.12 |

### Observations

- **`builtin` failed the same 4 pages in both runs and answered NOT FOUND, not wrongly.** Medium and G2
  returned 403. Both quotes pages came back with header and footer but no quotes (the scroll page with a
  "Loading..." placeholder): their quotes are added by JavaScript, which `WebFetch` doesn't run.
- **On ordinary pages `WebFetch` got everything right**, including counts (47 `str` methods, 8 comments by one
  user) and facts at the end of the long pages. It read them in parts: the first call reports the page length and
  an `offset` for the next part, and Claude followed it (3 to 4 calls on Wikipedia).
- **`learn`: told to try `WebFetch` first, Claude did so in 2 of 20 runs** and went straight to Firefox otherwise.
  The Firefox MCP server's own instructions ("reach for these tools for any web page task") likely compete with
  the policy. With the hook enforcing it (`webfetch`), every run read through `WebFetch` first: Claude used the
  built-in `web-fetch` subagent, and its one early Firefox attempt was blocked.
- **`webfetch` answered 11 of 12 ordinary-page runs with `WebFetch` alone** and learned 4 sites:
  `g2.com` → Exa, `karpathy.medium.com` → browser, `quotes.toscrape.com` → browser, and `docs.python.org` →
  browser. The last is a false lesson: in run 2, Claude went on to Firefox to count methods after `WebFetch` had
  answered, so later visits to that site skip `WebFetch` (until the entry expires after 30 days).
  Second visits to the learned sites skipped `WebFetch` (G2: $0.31 first visit, $0.16 second).
- **`webfetch` is slower**: Claude reads through the built-in `web-fetch` subagent, which pages through long pages in
  small parts (Wikipedia: 9 to 11 `WebFetch` calls, 60 to 80 s, against 4 calls and 15 to 24 s in `builtin`).
- **Cost against `builtin` on ordinary pages: about 2.5×** ($0.114 vs $0.044 per run). Likely causes, not
  measured separately: the policy text and MCP tool list in every session, and the subagent's extra calls.

### Method

- `questions.json`: 4 questions per page, at the top, middle and end of the page plus one about the whole page
  (a count, list or detail), with expected answers. Claude wrote them from the saved page text.
- One `claude -p` session per page and setup. The prompt asks for JSON answers with a short verbatim quote each,
  "ONLY from what your tools returned … not from memory", else NOT FOUND.
- All setups run with `--setting-sources ""` (no user settings, plugins, CLAUDE.md or other hooks) and
  `--strict-mcp-config`. Hook setups: `install.py` into a temporary `CLAUDE_CONFIG_DIR`, loaded with `--settings`;
  MCP servers headless Firefox and Keenable without a key.
- Run 2 follows run 1 with the same hook state, so sites learned in run 1 apply in run 2.
- Correct: every expected term in the answer (case and punctuation ignored), or a number within the tolerance.
  Grounded (in `results/answers.json`): the quote is found in the page text saved by `reading.py`.
- Cost: `total_cost_usd` reported by Claude Code. Time: `duration_ms`.

### Limits

- 10 pages, 40 questions, 2 runs. Questions and pages picked by Claude, not reviewed by anyone else. Hard pages
  were picked because they are hard, so 4 of 10 is not a failure rate for the web.
- Short answers to known questions. Tasks that need long passages verbatim are not tested: `WebFetch` can't do
  those (see [Reading](#reading-does-the-tool-return-the-pages-own-text)).
- `learn` was a working-tree version and can't be rerun from git.

### Run

Needs Claude Code (`claude` on PATH), Node.js and Firefox. About $8 for a full run.

```
python answers.py [--arms builtin,browser,webfetch] [--pages a,b] [--reps 1,2]   # runs/ (not in git), results/answers.json
python answers.py --score-only
```

## Reading: does the tool return the page's own text?

2026-12-19, one run, Windows 11, Python 3.14. 10 pages, 13 configurations. Score = check phrases found in the
returned text. `reading.py` calls each tool directly, without Claude.

This measures the text a tool hands over, not answer quality. `WebFetch` scores 0 because it returns a small
model's answer instead of the page, yet it answered every question about 6 of these pages correctly (and none
about G2, Medium and the two quotes pages): see the [answers benchmark](#answers-does-claude-answer-correctly-about-a-page). Read this table as "which tool gives Claude the actual page".

| tool | wiki | py docs | gh readme | js quotes | react docs | inf scroll | HN | G2 | Medium | sahaj blog | total | avg s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| exa | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 0.7 |
| exa_live | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 1.5 |
| exa_nokey | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 48/53 | 1.8 |
| firefox_headless | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 5/5 | 4/4 | 0/5 (empty) | 4/4 | 8/8 | 48/53 | 4.0 |
| chrome | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 5/5 | 4/4 | 0/5 (empty) | 0/4 (Cloudflare block) | 8/8 | 44/53 | 4.3 |
| firecrawl | 7/7 | 6/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 5/5 | 4/4 | 8/8 | 48/53 | 4.0 |
| firecrawl_nokey | 7/7 | 6/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 5/5 | 4/4 | 8/8 | 48/53 | 2.6 |
| keenable_full | 6/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 47/53 | 2.0 |
| keenable_nokey | 6/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 4/5 | 4/4 | 8/8 | 47/53 | 2.9 |
| crawl4ai | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 3/5 | 4/4 | error (DataDome) | 4/4 | 8/8 | 46/53 | 7.7 |
| jina | 7/7 | 7/7 | 5/5 | 3/3 | 5/5 | 1/5 | 4/4 | 0/5 (captcha) | 0/4 (403) | 8/8 | 40/53 | 3.4 |
| keenable | 2/7 | 1/7 | 1/5 | 3/3 | 2/5 | 1/5 | 2/4 | 4/5 | 4/4 | 8/8 | 28/53 | 2.4 |
| claude_webfetch | 0/7 | 0/7 | 0/5 | 0/3 | 0/5 | 0/5 | 0/4 | 0/5 (403) | 0/4 (403) | 0/8 | 0/53 | 14.2 |

### Configurations

| name | what ran |
|---|---|
| exa | Exa `/contents`, `text: true` |
| exa_live | + `livecrawl: "always"` |
| exa_nokey | hosted MCP (`mcp.exa.ai`) `web_fetch_exa`, all ~40k-char chunks via `offset` (`exa_mcp_page` in `claude-code-hooks/web_read_guard.py`) |
| firefox_headless | firefox-devtools MCP 0.10.7 `--headless`: navigate, scroll until height stops changing (max 40 × 0.8 s), `get_page_text` |
| chrome | chrome-devtools-mcp 1.17.0 `--headless --isolated`: same scroll, `evaluate_script` returning `document.body.innerText` |
| firecrawl | `scrape`, `formats: ["markdown"]` |
| firecrawl_nokey | REST `/v2/scrape` with no `Authorization` header (free, daily per-IP cap), same body |
| keenable | MCP `fetch_page_content`, defaults (20,000-char cap) |
| keenable_full | + `max_chars: 2000000` |
| keenable_nokey | keenable_full without a key |
| crawl4ai | 0.9.6, installed Chrome, headless, `scan_full_page=True` |
| jina | `GET https://r.jina.ai/<url>`, no key |
| claude_webfetch | `claude -p` (2.1.353), WebFetch only, prompted to return the page verbatim |

### Versions (latest on 2026-12-19)

| component | version |
|---|---|
| crawl4ai | 0.9.6 |
| firecrawl-py | 4.63.0 |
| mcp (Python SDK) | 2.4.0 |
| python-dotenv | 1.2.4 |
| requests | 2.34.2 |
| @mozilla/firefox-devtools-mcp-moz | 0.10.7 |
| chrome-devtools-mcp | 1.17.0 |
| Claude Code | 2.1.353 |
| Python | 3.14.0 |
| Node.js / npm | 26.13.0 / 12.2.2 |
| Google Chrome | 159.0.8154.108 |
| Firefox | 162.0.1 |

Exa, Jina, Keenable and Firecrawl are hosted services: results reflect that date. Python packages pinned in
`requirements.txt`, MCP servers in `reading.py`.

### Method

- 3–8 phrases per page from top, middle and end (`canaries.json`).
- Match after lowercasing and replacing punctuation/markdown with spaces.
- Phrases picked by Claude, mostly from a visible-window Firefox run, so they may favour Firefox. Not reviewed by anyone else.
- `exa_nokey` imports its reader from [`claude-code-hooks/web_read_guard.py`](../../claude-code-hooks/web_read_guard.py).
- avg s includes failed runs.

### Observations

- No key: Exa and Keenable scored the same as with a key, slower (1.8 vs 0.7 s; 2.9 vs 2.0 s).
- keenable default cuts at 20,000 chars: middle and end of long pages missing.
- Infinite scroll (100 quotes): browsers 100, crawl4ai 50, claude_webfetch 0, rest 10.
- Medium: chrome got Cloudflare's block page; Firefox got the article. Otherwise the browsers scored the same.
- G2: both browsers returned an empty page with no error; crawl4ai hit DataDome. No tool returned review text,
  so G2 phrases are review titles.
- claude_webfetch was prompted to return each page verbatim, in one call, and returned summaries instead
  ("I can't reproduce the full page verbatim"). Outside pre-approved sites its quotes are capped at 125 characters.
  2.1.337 scored 1/53 (`results/claude_webfetch_2.1.337.json`).
- WebFetch uses the `haiku`-alias model (`ANTHROPIC_DEFAULT_HAIKU_MODEL`) and reads up to 100,000 chars per call
  ([docs](https://code.claude.com/docs/en/tools-reference#webfetch-tool-behavior)). On longer pages 2.1.353 says
  which part it covered and gives an `offset` for the next call; this benchmark made one call per page. The 2.1.353
  run reported `claude-haiku-5-5`.

### Limits

- One run per tool per page; live pages change.
- `outputs/<tool>/<page>.md` = raw output behind each score; `reading.py` overwrites it.

### Run

```
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 pip install -r requirements.txt
```

`.env` (repo root or this folder): `FIRECRAWL_API_KEY`, `EXA_API_KEY`, `KEENABLE_API_KEY`.
Needs Chrome (crawl4ai, chrome), Firefox + Node.js (MCP servers via npx), Claude Code (claude_webfetch).

```
python reading.py [--tools a,b] [--pages x,y]   # outputs/<tool>/<page>.md, results/<tool>.json, results/scores.json
python reading.py --score-only
```
