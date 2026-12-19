"""Claude Code hook: Exa search (Keenable, then WebSearch, as fallbacks), and an enforced order for reading web pages. Two read orders (WEB_READ_FIRST):
  browser  (default) browser (Firefox, else Chrome) -> Exa -> Firecrawl -> Keenable -> WebFetch. Claude gets the
           page itself.
  webfetch WebFetch first; when WebFetch fails on a site, browser -> Exa -> Firecrawl -> Keenable, and the host is
           remembered
           with the tool that worked, so later reads of that site start there. Cheaper: pages stay out of context.
Set it with WEB_READ_FIRST=webfetch in the environment or in .env next to this script.

Two modes:
  python web_read_guard.py              hook mode (JSON event on stdin, from ~/.claude/settings.json)
  python web_read_guard.py exa <url>... fetch full page text via Exa /contents (EXA_API_KEY in ./.env),
                                        or without a key via Exa's hosted MCP server (web_fetch_exa, all chunks);
                                        pages over 20,000 chars are saved to a temp file whose path is printed
  python web_read_guard.py search "<query>" [--num N] [--site example.com] [--after YYYY-MM-DD]
                                        web search via Exa /search (EXA_API_KEY in ./.env; without a key Exa's hosted
                                        MCP web_search_exa, rate limited). Exits 1 with "EXA SEARCH FAILED" on failure
  python web_read_guard.py firecrawl <url>... page markdown via Firecrawl /v2/scrape: keyless (free, daily per-IP
                                        cap), or FIRECRAWL_API_KEY in ./.env; same output as exa

One script for every event (configured in ~/.claude/settings.json):
  SessionStart                              -> tell Claude the policy
  PostToolUse/Failure WebFetch / web-fetch agent -> record "webfetch tried <url>"
  PostToolUse/Failure firefox/chrome navigate/new -> record "browser tried <url>"
  PostToolUse/Failure Bash "... exa|firecrawl <url>" -> record "exa|firecrawl tried <url>"
  PostToolUse/Failure keenable fetch        -> record "keenable tried <url>"
     ...each of the last three, after the URL's first step was tried this session -> learn "<host>: use this tool"
  PreToolUse firefox/chrome navigate/new, Bash exa/firecrawl -> deny until WebFetch tried the URL (not on learned hosts,
                                               local/private addresses or non-http URLs)
  PreToolUse firefox get_page_text          -> lift the 20,000-char default cap
  PreToolUse keenable fetch_page_content    -> deny unless the browser, Exa and Firecrawl tried every URL;
                                               otherwise lift the 20,000-char cap, drop `prompt`
  PreToolUse WebFetch / web-fetch agent     -> on a learned host, deny until the learned tool and the steps
                                               after it were tried; elsewhere allow (WebFetch is the first step)
  PostToolUse/Failure Bash "... search"     -> record a failed Exa search (exit 1 / "EXA SEARCH FAILED")
  PostToolUse/Failure keenable search       -> record a failed Keenable search (error / rate limit)
  PreToolUse keenable search_web_pages      -> deny unless an Exa search failed in the last 10 min
  PreToolUse WebSearch                      -> deny unless a Keenable search failed in the last 10 min, or Keenable
                                               is not connected (or can't tell) and an Exa search failed
  PostToolUse/Failure searches and reads    -> count this turn's searches and distinct pages (state, per prompt_id)
  Stop                                      -> if this turn made MIN_SEARCHES+ searches but read fewer than one
                                               different page per search (up to MAX_PAGES), send Claude back once
State: ~/.claude/hooks/state/<session_id>.json; learned hosts: ~/.claude/hooks/sites.json (entries expire
after SITE_DAYS). Nothing about any site is built in: hosts are learned only from what happened.
"""
import json, os, re, sys, time

SELF = os.path.abspath(__file__).replace("\\", "/")
HOOKS = os.path.dirname(SELF)
STATE = os.path.join(HOOKS, "state")
PY = "python" if sys.platform == "win32" else "python3"  # must match the `if` filters in settings.json
EXA = '%s "%s" exa' % (PY, SELF)
FIRECRAWL = '%s "%s" firecrawl' % (PY, SELF)
SEARCH = '%s "%s" search' % (PY, SELF)
SEARCH_RE = re.compile(r"web_read_guard\.py\"?\s+search\s")  # Claude running the Exa search
SCRIPT_RE = re.compile(r"web_read_guard\.py\"?\s+(exa|firecrawl)\s")  # Claude running a read step of this script
INLINE_MAX = 20000
FULL = 5_000_000
URL_RE = re.compile(r"https?://[^\s\"'<>()\[\]{}`]+")
KEENABLE = "mcp__keenable__fetch_page_content"
KSEARCH = "mcp__keenable__search_web_pages"
SEARCH_FALLBACK_SECS = 600   # the next search tool is allowed this long after one fails (Exa -> Keenable -> WebSearch)
MIN_SEARCHES = 2             # end check applies to turns with at least this many searches
MAX_PAGES = 3                # ...and requires one different page read per search, up to this many
MIN_PAGE_CHARS = 500         # a read that returned less text than this (blank/blocked page) doesn't count


def setting(name, default=None):
    """From the environment, else from .env next to this script (also holds EXA_API_KEY)."""
    if os.environ.get(name):
        return os.environ[name].strip()
    try:
        with open(os.path.join(HOOKS, ".env"), encoding="utf-8") as f:
            for line in f:
                if line.startswith(name + "="):
                    return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return default


FIRST = "webfetch" if (setting("WEB_READ_FIRST", "browser") or "").lower() == "webfetch" else "browser"
ORDER = (["webfetch", "browser", "exa", "firecrawl", "keenable"] if FIRST == "webfetch"
         else ["browser", "exa", "firecrawl", "keenable", "webfetch"])
SITES = os.path.join(HOOKS, "sites.json")
SITE_DAYS = 30               # a learned host goes back to WebFetch first after this many days
FF_PREFIX = "mcp__firefox-devtools__"
CR_PREFIX = "mcp__chrome-devtools__"  # Google's chrome-devtools-mcp
OPEN_TOOLS = {p + t for p in (FF_PREFIX, CR_PREFIX) for t in ("new_page", "navigate_page")}
READ_TOOLS = {FF_PREFIX + "get_page_text", FF_PREFIX + "evaluate_script",
              CR_PREFIX + "evaluate_script", CR_PREFIX + "take_snapshot"}

READ_STEPS = {
    "browser": f"""To read a web page (e.g. URLs found with WebSearch or Keenable search during research), use this order:
1. A browser, if its tools are available (Firefox first, else Chrome; neither: skip to step 2).
   Firefox: mcp__firefox-devtools__new_page or navigate_page with the URL, then mcp__firefox-devtools__get_page_text.
   Chrome: mcp__chrome-devtools__new_page with the URL, then mcp__chrome-devtools__evaluate_script with
   function "() => document.body.innerText" (pass the pageId new_page reported).
   For infinite-scroll / "load more" pages, scroll first with evaluate_script
   (window.scrollTo(0, document.body.scrollHeight) repeatedly until the height stops changing).
2. Only if the browser returned an error, an empty page, a block/captcha page or clearly incomplete text:
   Exa via Bash: {EXA} "<url>"
3. Only if Exa also failed (error, block page, missing content): Firecrawl via Bash: {FIRECRAWL} "<url>"
4. Only if Firecrawl also failed: Keenable {KEENABLE}, one URL per call.
5. Only if Keenable also failed: WebFetch (it returns a summary, not the full page).
A hook enforces this: Keenable page fetches are blocked until the browser, Exa and Firecrawl tried the URL, and WebFetch
and the web-fetch agent are blocked until Keenable tried it. Searching is not affected by these reading rules.
""",
    "webfetch": f"""To read a web page (e.g. URLs found with WebSearch or Keenable search during research):
1. WebFetch, with a specific question as its prompt. It returns a small model's answer about the page, not
   the page. On long pages it says which part it covered and gives an offset: call it again with that offset
   until you have covered what you need.
2. A browser, if WebFetch failed (error, 403, blocked/captcha), found the content missing ("Loading...",
   needs JavaScript, empty page), or the task needs long passages of the page verbatim, which WebFetch won't
   return. Firefox first, else Chrome; neither: step 3.
   Firefox: mcp__firefox-devtools__new_page or navigate_page with the URL, then mcp__firefox-devtools__get_page_text.
   Chrome: mcp__chrome-devtools__new_page with the URL, then mcp__chrome-devtools__evaluate_script with
   function "() => document.body.innerText" (pass the pageId new_page reported).
   For infinite-scroll / "load more" pages, scroll first with evaluate_script
   (window.scrollTo(0, document.body.scrollHeight) repeatedly until the height stops changing).
3. Only if the browser returned an error, an empty page, a block/captcha page or clearly incomplete text:
   Exa via Bash: {EXA} "<url>"
4. Only if Exa also failed (error, block page, missing content): Firecrawl via Bash: {FIRECRAWL} "<url>"
5. Only if Firecrawl also failed: Keenable {KEENABLE}, one URL per call.
A hook enforces this: the browser, Exa and Firecrawl are blocked for a URL until WebFetch tried it, and Keenable
page fetches until the browser, Exa and Firecrawl did. It remembers sites where WebFetch didn't work (it saw you move on to
another tool for the same URL) and there sends you straight to the tool used instead. Local and private
addresses are not affected, nor is searching.
""",
}

POLICY = f"""Web search and page reading policy (set by the user via hooks):
To search the web, use Exa via Bash: {SEARCH} "<query>"
  options: --num N (default 10), --site example.com, --after YYYY-MM-DD (published after). No double quotes
  inside the query. It prints titles, URLs, dates and highlights.
Only if it fails (EXA SEARCH FAILED: error or rate limit): Keenable ({KSEARCH}); only if that fails too: WebSearch.
A hook enforces this: Keenable search is blocked unless an Exa search failed in the last 10 minutes, and WebSearch
unless a Keenable search failed in the last 10 minutes (or Keenable is not connected and Exa failed).
{READ_STEPS[FIRST]}Read pages completely: if a tool result was saved to a file because it was large, Read the whole file
(every chunk, using offset/limit), do not grep or sample it.
If you search {MIN_SEARCHES} or more times in a turn, read at least one different source page per search (up to {MAX_PAGES})
before answering: a hook sends you back once if you answer mostly from search snippets."""

HOW = {
    "webfetch": "WebFetch with this URL",
    "browser": ("Browser first: " if FIRST == "browser" else "Browser: ") +
               "Firefox (mcp__firefox-devtools__navigate_page then get_page_text) or, without "
               "Firefox, Chrome (mcp__chrome-devtools__new_page then evaluate_script returning document.body.innerText)",
    "exa": ('Exa next: ' if FIRST == "browser" else 'Exa: ') + '%s "{u}"' % EXA,
    "firecrawl": ('Firecrawl next: ' if FIRST == "browser" else 'Firecrawl: ') + '%s "{u}"' % FIRECRAWL,
    "keenable": ("Keenable next: " if FIRST == "browser" else "Keenable: ") + f"{KEENABLE} with this URL",
}


def norm(u):
    from urllib.parse import urlsplit, urlunsplit
    u = u.strip().rstrip(".,;:")
    try:
        p = urlsplit(u)
    except ValueError:
        return u
    path = p.path.rstrip("/") or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, p.query, ""))


def spath(sid):
    return os.path.join(STATE, sid + ".json")


def load(sid):
    try:
        with open(spath(sid), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save(sid, s):
    os.makedirs(STATE, exist_ok=True)
    with open(spath(sid), "w", encoding="utf-8") as f:
        json.dump(s, f)


def record(sid, kind, urls):
    s = load(sid)
    lst = s.setdefault(kind, [])
    for u in urls:
        n = norm(u)
        if n not in lst:
            lst.append(n)
    save(sid, s)


def cleanup():
    cutoff = time.time() - 7 * 86400
    try:
        names = os.listdir(STATE)
    except OSError:
        return
    for n in names:
        p = os.path.join(STATE, n)
        try:
            if n.endswith(".json") and os.path.getmtime(p) < cutoff:
                os.remove(p)
        except OSError:
            pass


def out(decision, reason, updated=None):
    h = {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}
    if updated is not None:
        h["updatedInput"] = updated
    print(json.dumps({"hookSpecificOutput": h}))


def host(u):
    from urllib.parse import urlsplit
    try:
        h = urlsplit(u.strip()).netloc.lower().rsplit("@", 1)[-1]
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def sites_load():
    try:
        with open(SITES, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {}
    cutoff = time.time() - SITE_DAYS * 86400
    return {h: v for h, v in d.items() if isinstance(v, dict) and v.get("at", 0) >= cutoff and v.get("tool") in ORDER[1:]}


def chain(u, sites, browser=True):
    """Steps for this URL, in order: WebFetch first, unless its host was learned; then the learned tool, the
    steps after it, and WebFetch last."""
    tool = (sites.get(host(u)) or {}).get("tool") if FIRST == "webfetch" else None
    c = ORDER if not tool else [tool] + ORDER[ORDER.index(tool) + 1:] + ["webfetch"]
    return [k for k in c if browser or k != "browser"]


def required(c, tool):
    """Steps that must have been tried before `tool` ("webfetch" or "keenable") in chain `c`. Keenable needs only
    the browser, Exa and Firecrawl: a read that skipped WebFetch (exact text needed) may go on down the chain."""
    if tool == "keenable":
        return [k for k in ("browser", "exa", "firecrawl") if k in c[:c.index("keenable")]]
    return c[:c.index(tool)]


def tried(s, k, u):
    return norm(u) in s.get(k, []) + (s.get("firefox", []) if k == "browser" else [])


def missing_steps(sid, urls, tool, browser=True):
    """Deny text if any URL hasn't been through the steps required before `tool`, else None."""
    s, sites, lines = load(sid), sites_load(), []
    for u in urls:
        c = chain(u, sites, browser)
        todo = next((k for k in required(c, tool) if not tried(s, k, u)), None)
        if todo:
            why = (f"WebFetch didn't work on {host(u)} before, so reads there start with another tool. "
                   if tool == "webfetch" and FIRST == "webfetch" else "")
            lines.append(f"- {u}: {why}" + HOW[todo].format(u=u))
    if not lines:
        return None
    if FIRST == "browser":
        head = ("Blocked by the user's web-reading hook: read pages with a browser (Firefox or Chrome), then Exa, "
                "then Firecrawl, then Keenable, and WebFetch only after all four failed.")
    else:
        head = ("Blocked by the user's web-reading hook: WebFetch first, then a browser (Firefox or Chrome), Exa, "
                "Firecrawl, Keenable; sites where WebFetch failed start at the tool that worked there.")
    return head + "\n" + "\n".join(lines)


def local(u):
    """Not a public web page (localhost, private network, non-http): never gated."""
    import ipaddress
    from urllib.parse import urlsplit
    try:
        p = urlsplit(u.strip())
        h = (p.hostname or "").lower()
    except ValueError:
        return True
    if p.scheme not in ("http", "https") or not h or h == "localhost" or h.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        return not ipaddress.ip_address(h).is_global
    except ValueError:
        return "." not in h


def webfetch_first(sid, urls, what):
    """Deny text if a public URL whose host isn't learned hasn't been tried with WebFetch this session
    (WebFetch-first order only)."""
    if FIRST != "webfetch":
        return None
    s, sites = load(sid), sites_load()
    todo = [u for u in urls if not local(u) and chain(u, sites)[0] == "webfetch" and not tried(s, "webfetch", u)]
    if not todo:
        return None
    return (f"Blocked by the user's web-reading hook: try WebFetch on this page before {what} (ask it your "
            "question; it answers most questions about a page at a fraction of the cost). Use "
            f"{what} only if WebFetch fails, comes back without the content, or you need long passages "
            "verbatim.\n" + "\n".join(f"- {u}: WebFetch with this URL" for u in todo))


def learn(sid, kind, urls):
    """After recording `kind` for these URLs: if the URL's first step (WebFetch, or the tool learned for its host)
    was already tried this session and Claude moved on to `kind`, that step didn't do; remember `kind` for the host.
    WebFetch-first order only."""
    if FIRST != "webfetch":
        return
    s, sites, changed = load(sid), sites_load(), False
    for u in urls:
        h, c = host(u), chain(u, sites)
        if h and kind in c[1:] and tried(s, c[0], u):
            sites[h] = {"tool": kind, "at": time.time()}
            changed = True
    if changed:
        os.makedirs(HOOKS, exist_ok=True)
        with open(SITES, "w", encoding="utf-8") as f:
            json.dump(sites, f, indent=1)


CONN = {  # state key -> (is this one of its tool names?, substring of its MCP server name)
    "kconn": (lambda n: n == KSEARCH, "keenable"),
    "fconn": (lambda n: n.startswith(FF_PREFIX), "firefox"),
    "cconn": (lambda n: n.startswith(CR_PREFIX), "chrome-devtools"),
}


def mcp_connected(transcript_path, s, key):
    """True/False from the session transcript's deferred_tools_delta entries (tool names added/removed,
    failed MCP servers); None if it can't tell. Scans only what was appended since the last call
    (offset and result cached in the session state `s` under `key`: "kconn" Keenable, "fconn" Firefox, "cconn" Chrome)."""
    if not transcript_path:
        return None
    is_tool, server = CONN[key]
    needle = {"kconn": KSEARCH, "fconn": FF_PREFIX, "cconn": CR_PREFIX}[key]
    cache = s.get(key) or {}
    status, offset = cache.get("status"), cache.get("offset", 0)
    try:
        if os.path.getsize(transcript_path) < offset:
            status, offset = None, 0  # transcript was rewritten
        with open(transcript_path, "rb") as f:
            f.seek(offset)
            data = f.read()
        end = data.rfind(b"\n") + 1  # only complete lines
        s[key] = {"offset": offset + end}
        for line in data[:end].decode("utf-8", "replace").splitlines():
            if needle not in line and "failedMcpServers" not in line:
                continue
            try:
                a = json.loads(line).get("attachment") or {}
            except ValueError:
                continue
            if a.get("type") != "deferred_tools_delta":
                if needle in line:
                    status = True  # e.g. an actual call to the tool
                continue
            if any(is_tool(n) for n in (a.get("addedNames") or []) + (a.get("readdedNames") or [])):
                status = True
            if any(is_tool(n) for n in a.get("removedNames") or []):
                status = False
            if any(server in json.dumps(x).lower() for x in a.get("failedMcpServers") or []):
                status = False
    except (OSError, TypeError):
        return None
    s[key]["status"] = status
    return status


def has_browser(sid, d):
    """False when neither Firefox's nor Chrome's MCP tools are connected in this session (nothing to try)."""
    s = load(sid)
    connected = any([mcp_connected(d.get("transcript_path"), s, k) for k in ("fconn", "cconn")])
    save(sid, s)
    return connected


# a command that actually runs the Exa or Firecrawl fetch or a download: at the start of a line or after ; & | do then
# (not the same words inside quoted text, e.g. a test script)
_CMD_START = r"(?:^|[;&|]|\bdo\b|\bthen\b)\s*"
READ_CMD_RE = re.compile(_CMD_START + r"(?:python\S*\s+\"?[^\"\n]*web_read_guard\.py\"?\s+(?:exa|firecrawl)\s"
                         r"|(?:curl|wget|Invoke-WebRequest|iwr)\s)", re.I | re.M)
STOP_REASON = ("You searched the web {n} times this turn but read {r} different page(s) in full; {m} are required "
               "(one per search, up to {cap}), so the answer rests too much on search snippets. Before answering, "
               "read more of the main sources (browser first, per the reading policy). If snippets really are enough "
               "for this question (e.g. a one-line fact), say so in your answer and finish.")


def turn_tool_uses(transcript_path):
    """tool_use blocks since the last real user message, from the end of the transcript."""
    size = os.path.getsize(transcript_path)
    chunk = 2 * 1024 * 1024
    while True:
        start = max(0, size - chunk)
        with open(transcript_path, "rb") as f:
            f.seek(start)
            lines = f.read().decode("utf-8", "replace").splitlines()
        if start:
            lines = lines[1:]  # first line may be cut
        uses, found, results = [], False, {}
        for line in reversed(lines):
            if '"tool_use"' not in line and '"user"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") or {}
            c = m.get("content")
            if d.get("type") == "user" and isinstance(c, list):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        results[b.get("tool_use_id")] = result_chars(b.get("content"))
            if d.get("type") == "user" and not d.get("isMeta") and not d.get("isCompactSummary"):
                if isinstance(c, str) or any(isinstance(b, dict) and b.get("type") == "text" for b in c or []):
                    found = True
                    break
            elif d.get("type") == "assistant" and isinstance(c, list):
                uses += [b for b in reversed(c) if isinstance(b, dict) and b.get("type") == "tool_use"]
        if found or not start:
            for u in uses:
                if u.get("id") in results:
                    u["_chars"] = results[u["id"]]
            return uses[::-1]  # oldest first
        chunk *= 4


def is_search(u):
    return u.get("name") in (KSEARCH, "WebSearch") or (
        u.get("name") in ("Bash", "PowerShell") and bool(SEARCH_RE.search((u.get("input") or {}).get("command", ""))))


def result_chars(res):
    """Size of the page text a read returned. Uses the tools' own counts where they print one: Firefox
    "[full content, N chars]", the Exa/Firecrawl command's "chars: N" (also when it saved the page to a file)."""
    if isinstance(res, dict):
        res = res.get("content", res.get("result", res.get("stdout", json.dumps(res))))
    if isinstance(res, list):
        res = "\n".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in res)
    res = res if isinstance(res, str) else str(res or "")
    counts = [int(x.replace(",", "")) for x in re.findall(r"\[full content, ([\d,]+) chars\]|^chars: (\d+)\s*$", res, re.M)
              for x in x if x]
    return max(counts) if counts else len(res)


def too_short(u):
    """A page read whose result is known and is smaller than MIN_PAGE_CHARS (curl/wget downloads go to a file,
    so their output size says nothing and they are never too short)."""
    if "_chars" not in u:
        return False
    if u.get("name") in ("Bash", "PowerShell") and not SCRIPT_RE.search((u.get("input") or {}).get("command", "")):
        return False
    return u["_chars"] < MIN_PAGE_CHARS


def pages_read(uses):
    """Distinct pages read in these tool calls (oldest first). Firefox/Chrome: the page open when get_page_text,
    evaluate_script or take_snapshot ran. Exa/Firecrawl/curl/wget: each URL in the command (a command with none counts as one page).
    Reads that returned less than MIN_PAGE_CHARS of text are skipped."""
    pages, ff_page = set(), None
    for k, u in enumerate(uses):
        n, i = u.get("name", ""), u.get("input") or {}
        if n in OPEN_TOOLS and i.get("url"):
            ff_page = norm(i["url"])
        elif too_short(u):
            continue
        elif n in READ_TOOLS:
            pages.add(ff_page or "firefox-page")
        elif n == KEENABLE:
            pages.update(norm(x) for x in keenable_urls(i))
        elif n == "WebFetch" and i.get("url"):
            pages.add(norm(i["url"]))
        elif n in ("Agent", "Task") and i.get("subagent_type") == "web-fetch":
            pages.update(norm(x) for x in URL_RE.findall(i.get("prompt") or "")) or pages.add(f"agent-{k}")
        elif n in ("Bash", "PowerShell"):
            cmd = i.get("command") or ""
            if READ_CMD_RE.search(cmd):
                urls = URL_RE.findall(cmd)
                pages.update(norm(x) for x in urls) if urls else pages.add(f"cmd-{k}")
    return pages


def keenable_urls(ti):
    return list(ti.get("urls") or []) + ([ti["url"]] if ti.get("url") else [])


def turn_state(s, pid):
    """This turn's searches and pages, reset when the prompt_id changes."""
    t = s.get("turn")
    if not t or t.get("id") != pid:
        t = s["turn"] = {"id": pid, "searches": 0, "pages": []}
    return t


def ev_ok(d):
    return d.get("hook_event_name") == "PostToolUse"  # a failed read (PostToolUseFailure) never counts


def note_turn(sid, d, tool, ti):
    """PostToolUse/Failure: count searches and pages read this turn (works even if the transcript lags)."""
    pid = d.get("prompt_id")
    if not pid:
        return
    s = load(sid)
    t = turn_state(s, pid)
    if is_search({"name": tool, "input": ti}):
        t["searches"] += 1
    elif tool in OPEN_TOOLS and ti.get("url"):
        s["ff_page"] = norm(ti["url"])
    elif ev_ok(d):
        new = pages_read([{"name": tool, "input": ti, "_chars": result_chars(d.get("tool_response"))}])
        new = {s.get("ff_page") or "firefox-page" if p == "firefox-page" else p for p in new}
        new = {f"{p}@{d.get('tool_use_id')}" if p.startswith(("cmd-", "agent-")) else p for p in new}
        t["pages"] = sorted(set(t["pages"]) | new)
    save(sid, s)


def main():
    d = json.load(sys.stdin)
    ev = d.get("hook_event_name", "")
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", d.get("session_id") or "nosession")
    tool = d.get("tool_name", "")
    ti = d.get("tool_input") or {}

    if ev == "Stop":
        if d.get("stop_hook_active") or not d.get("transcript_path"):
            return  # already sent back once this turn
        # count from the state the PostToolUse hooks kept for this prompt, and from the transcript (which may
        # lag, but also sees curl/wget downloads the state doesn't track); take the larger of each
        t = turn_state(load(sid), d.get("prompt_id")) if d.get("prompt_id") else {"searches": 0, "pages": []}
        try:
            uses = turn_tool_uses(d["transcript_path"])
        except OSError:
            uses = []
        n = max(t["searches"], sum(1 for u in uses if is_search(u)))
        if n >= MIN_SEARCHES:
            r = max(len(t["pages"]), len(pages_read(uses)))
            m = min(n, MAX_PAGES)
            if r < m:
                print(json.dumps({"decision": "block",
                                  "reason": STOP_REASON.format(n=n, r=r, m=m, cap=MAX_PAGES)}))
        return

    if ev == "SessionStart":
        os.makedirs(STATE, exist_ok=True)
        cleanup()
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": POLICY}}))

    elif ev in ("PostToolUse", "PostToolUseFailure"):
        note_turn(sid, d, tool, ti)
        kind, urls = None, []
        if tool in OPEN_TOOLS and ti.get("url"):
            kind, urls = "browser", [ti["url"]]
        elif tool in ("Bash", "PowerShell") and SCRIPT_RE.search(ti.get("command") or ""):
            kind, urls = SCRIPT_RE.search(ti["command"]).group(1), URL_RE.findall(ti["command"])
        elif tool == KEENABLE:
            kind, urls = "keenable", keenable_urls(ti)
        elif tool == "WebFetch" and ti.get("url"):
            kind, urls = "webfetch", [ti["url"]]
        elif tool in ("Agent", "Task") and ti.get("subagent_type") == "web-fetch":
            kind, urls = "webfetch", URL_RE.findall(ti.get("prompt") or "")
        if kind and urls:
            record(sid, kind, urls)
            learn(sid, kind, urls)
        elif tool in ("Bash", "PowerShell") and SEARCH_RE.search(ti.get("command") or ""):
            resp = json.dumps(d.get("tool_response") or d.get("error") or "")
            if ev == "PostToolUseFailure" or "EXA SEARCH FAILED" in resp:
                s = load(sid)
                s["esearch_failed_at"] = time.time()
                save(sid, s)
        elif tool == KSEARCH:
            resp = json.dumps(d.get("tool_response") or d.get("error") or "")[:3000].lower()
            failed = ev == "PostToolUseFailure" or any(w in resp for w in (
                "too many requests", "rate limit", "rate_limit", "\"iserror\": true", "\"is_error\": true"))
            if failed:
                s = load(sid)
                s["ksearch_failed_at"] = time.time()
                save(sid, s)

    elif ev == "PreToolUse":
        if tool == KSEARCH:
            s = load(sid)
            if time.time() - s.get("esearch_failed_at", 0) > SEARCH_FALLBACK_SECS:
                out("deny", "Blocked by the user's web-search hook: search with Exa first, via Bash: "
                    f'{SEARCH} "<same query>" (options --num, --site, --after). Keenable search is allowed only '
                    f"for {SEARCH_FALLBACK_SECS // 60} minutes after an Exa search fails.")
            return
        if tool == "WebSearch":
            s = load(sid)
            now = time.time()
            connected = mcp_connected(d.get("transcript_path"), s, "kconn")
            save(sid, s)
            if now - s.get("ksearch_failed_at", 0) <= SEARCH_FALLBACK_SECS:
                return  # Keenable failed: WebSearch is the next step
            if connected is not True and now - s.get("esearch_failed_at", 0) <= SEARCH_FALLBACK_SECS:
                return  # no Keenable (or can't tell) and Exa failed
            nxt = (f"Keenable ({KSEARCH}, same query), because an Exa search just failed"
                   if connected is True and now - s.get("esearch_failed_at", 0) <= SEARCH_FALLBACK_SECS
                   else f'Exa first, via Bash: {SEARCH} "<same query>"')
            out("deny", f"Blocked by the user's web-search hook: search with {nxt}. WebSearch is allowed only "
                f"for {SEARCH_FALLBACK_SECS // 60} minutes after a Keenable search fails (or, without Keenable, "
                "after an Exa search fails).")
            return
        if tool in OPEN_TOOLS and ti.get("url"):
            why = webfetch_first(sid, [ti["url"]], "the browser")
            if why:
                out("deny", why)
            return
        if tool in ("Bash", "PowerShell") and SCRIPT_RE.search(ti.get("command") or ""):
            step = SCRIPT_RE.search(ti["command"]).group(1)
            why = webfetch_first(sid, URL_RE.findall(ti["command"]), "Exa" if step == "exa" else "Firecrawl")
            if why:
                out("deny", why)
            return
        if tool == "mcp__firefox-devtools__get_page_text":
            if "saveTo" not in ti and (ti.get("maxLength") or 20000) < FULL:
                # default cap is 20,000 chars; Claude Code saves results over 25k tokens to a file itself
                out("allow", "web_read_guard: full page text", {**ti, "maxLength": FULL})
        elif tool == KEENABLE:
            why = missing_steps(sid, keenable_urls(ti), "keenable", has_browser(sid, d))
            if why:
                out("deny", why)
            else:
                # default is 20,000 chars total across pages; `prompt` returns an extract, not the page
                upd = {k: v for k, v in ti.items() if k != "prompt"}
                upd["max_chars"] = FULL
                out("allow", "web_read_guard: full page text", upd)
        elif tool == "WebFetch" and ti.get("url"):
            why = missing_steps(sid, [ti["url"]], "webfetch", has_browser(sid, d))
            if why:
                out("deny", why)
        elif tool in ("Agent", "Task") and ti.get("subagent_type") == "web-fetch":
            urls = URL_RE.findall(ti.get("prompt") or "")
            why = missing_steps(sid, urls, "webfetch", has_browser(sid, d)) if urls else None
            if why:
                out("deny", why)


def exa_key():
    if os.environ.get("EXA_API_KEY"):
        return os.environ["EXA_API_KEY"]
    env = os.path.join(HOOKS, ".env")
    if not os.path.exists(env):
        return None
    with open(env, encoding="utf-8") as f:
        for line in f:
            if line.startswith("EXA_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"')
    return None  # no key: exa() uses Exa's hosted MCP server, which needs none


def page_print(title, url, text):
    import hashlib, tempfile
    from pathlib import Path
    head = f"## {title or ''}\nURL: {url}\nchars: {len(text)}\n"
    if len(text) <= INLINE_MAX:
        print(head + "\n" + text + "\n")
        return
    out_dir = Path(tempfile.gettempdir()) / "web_pages"
    out_dir.mkdir(exist_ok=True)
    f = out_dir / (hashlib.sha1((url or "").encode()).hexdigest()[:12] + ".md")
    f.write_text(f"# {title or ''}\nURL: {url}\n\n{text}", encoding="utf-8")
    print(head + f"Saved full text to {f.as_posix()} - Read the whole file (all chunks), do not grep.\n")


EXA_MCP = "https://mcp.exa.ai/mcp"
EXA_MORE_RE = re.compile(r"\s*\[Showing characters \d+ to (\d+)\. (?:Call web_fetch_exa with this URL and offset=\d+ to read more|(This is the end of the page))\.\]\s*$")


def exa_mcp_page(url):
    """Whole page via Exa's hosted MCP web_fetch_exa (no key), following its offset chunks."""
    import requests
    title, parts, offset = "", [], 0
    for _ in range(100):  # 100 chunks of ~40k chars = 4M chars
        r = requests.post(EXA_MCP, timeout=90,
                          headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
                          json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                              "name": "web_fetch_exa",
                              "arguments": {"urls": [url], "maxCharacters": 40000, "offset": offset}}})
        if r.status_code != 200:
            return None, f"HTTP {r.status_code}: {r.text[:300]}"
        r.encoding = "utf-8"  # SSE reply names no charset; requests would decode it as Latin-1
        data = [l[6:] for l in r.text.splitlines() if l.startswith("data: ")]
        res = json.loads(data[-1] if data else r.text)
        res = res.get("result") or res
        text = "".join(c.get("text", "") for c in res.get("content", []))
        if res.get("isError") or "error" in res:
            return None, text or json.dumps(res)[:300]
        head, _, body = text.partition("\n\n")
        if head.startswith("# "):
            title = head.split("\n", 1)[0][2:]
        else:
            body = text
        if body.startswith("[Offset ") and "past the end" in body:
            break
        m = EXA_MORE_RE.search(body)
        parts.append(body[:m.start()] if m else body)
        if not m or m.group(2) or int(m.group(1)) <= offset:
            break
        offset = int(m.group(1))
    return (title, "".join(parts)), None


def exa(urls):
    key = exa_key()
    if not key:
        for u in urls:
            page, err = exa_mcp_page(u)
            if err:
                print(f"## {u}\nEXA FAILED: {err}\n")
            else:
                page_print(page[0], u, page[1])
        return
    import requests
    r = requests.post("https://api.exa.ai/contents", timeout=90,
                      headers={"x-api-key": key, "Content-Type": "application/json"},
                      json={"urls": urls, "text": True, "livecrawl": "preferred"})
    if r.status_code != 200:
        sys.exit(f"Exa HTTP {r.status_code}: {r.text[:500]}")
    data = r.json()
    for st in data.get("statuses", []):
        if st.get("status") != "success":
            print(f"## {st.get('id')}\nEXA FAILED: {json.dumps(st.get('error') or st)}\n")
    for x in data.get("results", []):
        page_print(x.get("title"), x.get("url"), x.get("text") or "")
    if not data.get("results") and not data.get("statuses"):
        print("EXA returned no results")


def exa_search(argv):
    """Web search via Exa. Prints numbered results; on failure prints EXA SEARCH FAILED and exits 1."""
    import argparse, requests
    ap = argparse.ArgumentParser(prog="web_read_guard.py search")
    ap.add_argument("query", nargs="+")
    ap.add_argument("--num", type=int, default=10)
    ap.add_argument("--site", action="append")
    ap.add_argument("--after")
    a = ap.parse_args(argv)
    q, key = " ".join(a.query), exa_key()
    try:
        if key:
            body = {"query": q, "numResults": a.num, "contents": {"highlights": True}}
            if a.site:
                body["includeDomains"] = a.site
            if a.after:
                body["startPublishedDate"] = a.after
            r = requests.post("https://api.exa.ai/search", timeout=60, json=body,
                              headers={"x-api-key": key, "Content-Type": "application/json"})
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            res = r.json().get("results") or []
            if not res:
                print(f"No results for: {q}")
            for n, x in enumerate(res, 1):
                hl = re.sub(r"(?m)^#+\s*", "", "\n".join(h.strip() for h in x.get("highlights") or []))
                print(f"## {n}. {x.get('title') or ''}\nURL: {x.get('url')}\n"
                      + (f"Published: {x['publishedDate'][:10]}\n" if x.get("publishedDate") else "") + f"{hl}\n")
        else:
            if a.site:
                q += " " + " ".join(f"site:{d}" for d in a.site)
            r = requests.post(EXA_MCP, timeout=60,
                              headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream"},
                              json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                                  "name": "web_search_exa", "arguments": {"query": q, "numResults": a.num}}})
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
            r.encoding = "utf-8"
            data = [l[6:] for l in r.text.splitlines() if l.startswith("data: ")]
            res = json.loads(data[-1] if data else r.text).get("result") or {}
            text = "".join(c.get("text", "") for c in res.get("content", []))
            if res.get("isError") or "rate limit" in text[:300].lower():
                raise RuntimeError(text[:300])
            print(text)
    except Exception as e:
        print(f"EXA SEARCH FAILED: {e}")
        sys.exit(1)


def firecrawl(urls):
    """Page markdown via Firecrawl /v2/scrape. Without FIRECRAWL_API_KEY it runs keyless: free, capped per IP per
    day (429 when used up). The Authorization header must be left out entirely to be keyless."""
    import requests
    key = setting("FIRECRAWL_API_KEY")
    headers = {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}
    for u in urls:
        try:
            r = requests.post("https://api.firecrawl.dev/v2/scrape", timeout=90, headers=headers,
                              json={"url": u, "formats": ["markdown"]})
            d = r.json()
        except Exception as e:
            print(f"## {u}\nFIRECRAWL FAILED: {e}\n")
            continue
        if r.status_code != 200 or not d.get("success"):
            print(f"## {u}\nFIRECRAWL FAILED: HTTP {r.status_code}: {str(d.get('error') or d)[:300]}\n")
            continue
        data = d.get("data") or {}
        page_print((data.get("metadata") or {}).get("title"), u, data.get("markdown") or "")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] not in ("exa", "firecrawl", "search") or len(sys.argv) < 3:
            sys.exit(__doc__)
        sys.stdout.reconfigure(encoding="utf-8")
        {"exa": exa, "firecrawl": firecrawl, "search": exa_search}[sys.argv[1]](sys.argv[2:])
        sys.exit(0)
    try:
        main()
    except Exception as e:  # never break Claude Code because of this hook
        print(f"web_read_guard error: {e}", file=sys.stderr)
    sys.exit(0)
