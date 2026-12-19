"""Claude Code hook: read web pages in this order: Firefox -> Exa -> Keenable -> WebFetch.

One script for every event (configured in ~/.claude/settings.json):
  SessionStart                              -> tell Claude the policy
  PostToolUse/Failure firefox navigate/new  -> record "firefox tried <url>"
  PostToolUse/Failure Bash exa_fetch.py     -> record "exa tried <url>"
  PostToolUse/Failure keenable fetch        -> record "keenable tried <url>"
  PreToolUse firefox get_page_text          -> lift the 20,000-char default cap
  PreToolUse keenable fetch_page_content    -> deny unless Firefox and Exa tried every URL;
                                               otherwise lift the 20,000-char cap, drop `prompt`
  PreToolUse WebFetch / web-fetch agent     -> deny unless Keenable tried every URL
  PostToolUse/Failure keenable search       -> record a failed search (error / rate limit)
  PreToolUse WebSearch                      -> deny unless a Keenable search failed in the last 10 min,
                                               or Keenable is not connected in this session (fail open)
State: ~/.claude/hooks/state/<session_id>.json
"""
import json, re, sys, time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

HOOKS = Path(__file__).resolve().parent
STATE = HOOKS / "state"
EXA = (HOOKS / "exa_fetch.py").as_posix()
FULL = 5_000_000
URL_RE = re.compile(r"https?://[^\s\"'<>()\[\]{}`]+")
KEENABLE = "mcp__keenable__fetch_page_content"
KSEARCH = "mcp__keenable__search_web_pages"
SEARCH_FALLBACK_SECS = 600
ORDER = ["firefox", "exa", "keenable"]

POLICY = f"""Web search and page reading policy (set by the user via hooks):
To search the web, use Keenable ({KSEARCH}). WebSearch is blocked by a hook unless a Keenable search
just failed (error or rate limit), when it is allowed for 10 minutes, or Keenable is not connected.
To read a web page (e.g. URLs found with WebSearch or Keenable search during research), use this order:
1. Firefox (headless): mcp__firefox-devtools__new_page or navigate_page with the URL, then
   mcp__firefox-devtools__get_page_text. For infinite-scroll / "load more" pages, scroll first with
   evaluate_script (window.scrollTo(0, document.body.scrollHeight) repeatedly until the height stops changing).
2. Only if Firefox returned an error, an empty page, a block/captcha page or clearly incomplete text:
   Exa via Bash: python "{EXA}" "<url>"
3. Only if Exa also failed: Keenable {KEENABLE}, one URL per call.
4. Only if Keenable also failed: WebFetch (it returns a summary, not the full page).
A hook enforces this: Keenable page fetches are blocked until Firefox and Exa tried the URL, and WebFetch
and the web-fetch agent are blocked until Keenable tried it. Keenable search (search_web_pages) is not affected.
Read pages completely: if a tool result was saved to a file because it was large, Read the whole file
(every chunk, using offset/limit), do not grep or sample it."""

HOW = {
    "firefox": "Firefox first: mcp__firefox-devtools__navigate_page then get_page_text",
    "exa": 'Exa next: python "%s" "{u}"' % EXA,
    "keenable": f"Keenable next: {KEENABLE} with this URL",
}


def norm(u):
    u = u.strip().rstrip(".,;:")
    try:
        p = urlsplit(u)
    except ValueError:
        return u
    path = p.path.rstrip("/") or "/"
    return urlunsplit((p.scheme.lower(), p.netloc.lower(), path, p.query, ""))


def load(sid):
    try:
        return json.loads((STATE / f"{sid}.json").read_text(encoding="utf-8"))
    except Exception:
        return {}


def record(sid, kind, urls):
    STATE.mkdir(exist_ok=True)
    s = load(sid)
    lst = s.setdefault(kind, [])
    for u in urls:
        n = norm(u)
        if n not in lst:
            lst.append(n)
    (STATE / f"{sid}.json").write_text(json.dumps(s), encoding="utf-8")


def cleanup():
    cutoff = time.time() - 7 * 86400
    for f in STATE.glob("*.json"):
        try:
            if f.stat().st_mtime < cutoff:
                f.unlink()
        except OSError:
            pass


def out(decision, reason, updated=None):
    h = {"hookEventName": "PreToolUse", "permissionDecision": decision, "permissionDecisionReason": reason}
    if updated is not None:
        h["updatedInput"] = updated
    print(json.dumps({"hookSpecificOutput": h}))


def missing_steps(sid, urls, needed):
    """Return deny text if any URL hasn't been through every step in `needed`, else None."""
    s = load(sid)
    lines = []
    for u in urls:
        todo = next((k for k in needed if norm(u) not in s.get(k, [])), None)
        if todo:
            lines.append(f"- {u}: " + HOW[todo].format(u=u))
    if not lines:
        return None
    return ("Blocked by the user's web-reading hook: read pages with Firefox, then Exa, then Keenable, "
            "and WebFetch only after all three failed.\n" + "\n".join(lines))


def keenable_connected(transcript_path):
    """True/False from the session transcript's deferred_tools_delta entries (tool names added/removed,
    failed MCP servers); None if it can't tell."""
    status = None
    try:
        with open(transcript_path, encoding="utf-8") as f:
            for line in f:
                if KSEARCH not in line and "failedMcpServers" not in line:
                    continue
                try:
                    a = json.loads(line).get("attachment") or {}
                except ValueError:
                    continue
                if a.get("type") != "deferred_tools_delta":
                    if KSEARCH in line:
                        status = True  # e.g. an actual call to the tool
                    continue
                if KSEARCH in (a.get("addedNames") or []) + (a.get("readdedNames") or []):
                    status = True
                if KSEARCH in (a.get("removedNames") or []):
                    status = False
                if any("keenable" in json.dumps(x).lower() for x in a.get("failedMcpServers") or []):
                    status = False
    except (OSError, TypeError):
        return None
    return status


def keenable_urls(ti):
    return list(ti.get("urls") or []) + ([ti["url"]] if ti.get("url") else [])


def main():
    d = json.load(sys.stdin)
    ev = d.get("hook_event_name", "")
    sid = re.sub(r"[^A-Za-z0-9_-]", "_", d.get("session_id") or "nosession")
    tool = d.get("tool_name", "")
    ti = d.get("tool_input") or {}

    if ev == "SessionStart":
        STATE.mkdir(exist_ok=True)
        cleanup()
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": POLICY}}))

    elif ev in ("PostToolUse", "PostToolUseFailure"):
        if tool.startswith("mcp__firefox-devtools__") and ti.get("url"):
            record(sid, "firefox", [ti["url"]])
        elif tool in ("Bash", "PowerShell") and "exa_fetch.py" in (ti.get("command") or ""):
            record(sid, "exa", URL_RE.findall(ti["command"]))
        elif tool == KEENABLE:
            record(sid, "keenable", keenable_urls(ti))
        elif tool == KSEARCH:
            resp = json.dumps(d.get("tool_response") or d.get("error") or "")[:3000].lower()
            failed = ev == "PostToolUseFailure" or any(w in resp for w in (
                "too many requests", "rate limit", "rate_limit", "\"iserror\": true", "\"is_error\": true"))
            if failed:
                s = load(sid)
                s["ksearch_failed_at"] = time.time()
                STATE.mkdir(exist_ok=True)
                (STATE / f"{sid}.json").write_text(json.dumps(s), encoding="utf-8")

    elif ev == "PreToolUse":
        if tool == "WebSearch":
            failed_at = load(sid).get("ksearch_failed_at", 0)
            if keenable_connected(d.get("transcript_path")) is not True:
                return  # Keenable not connected (or can't tell): fail open, allow WebSearch
            if time.time() - failed_at > SEARCH_FALLBACK_SECS:
                out("deny", "Blocked by the user's web-search hook: search with Keenable first "
                    f"({KSEARCH}, same query). WebSearch is allowed only for "
                    f"{SEARCH_FALLBACK_SECS // 60} minutes after a Keenable search fails, or when Keenable "
                    "is not connected.")
            return
        if tool == "mcp__firefox-devtools__get_page_text":
            if "saveTo" not in ti and (ti.get("maxLength") or 20000) < FULL:
                # default cap is 20,000 chars; Claude Code saves results over 25k tokens to a file itself
                out("allow", "web_read_guard: full page text", {**ti, "maxLength": FULL})
        elif tool == KEENABLE:
            why = missing_steps(sid, keenable_urls(ti), ["firefox", "exa"])
            if why:
                out("deny", why)
            else:
                # default is 20,000 chars total across pages; `prompt` returns an extract, not the page
                upd = {k: v for k, v in ti.items() if k != "prompt"}
                upd["max_chars"] = FULL
                out("allow", "web_read_guard: full page text", upd)
        elif tool == "WebFetch" and ti.get("url"):
            why = missing_steps(sid, [ti["url"]], ORDER)
            if why:
                out("deny", why)
        elif tool in ("Agent", "Task") and ti.get("subagent_type") == "web-fetch":
            urls = URL_RE.findall(ti.get("prompt") or "")
            why = missing_steps(sid, urls, ORDER) if urls else None
            if why:
                out("deny", why)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # never break Claude Code because of this hook
        print(f"web_read_guard error: {e}", file=sys.stderr)
    sys.exit(0)
