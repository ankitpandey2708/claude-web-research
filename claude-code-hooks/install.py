"""Install (or remove) the web-research hooks for Claude Code.

  python install.py              copy web_read_guard.py to <claude dir>/hooks/ and merge hooks + permissions
                                 into <claude dir>/settings.json (backup written first)
  python install.py --dry-run    show what would change, write nothing
  python install.py --uninstall  remove this setup's hooks and permissions (the script and state stay)

<claude dir> is $CLAUDE_CONFIG_DIR if set, else ~/.claude. Other hooks and settings are left as they are;
re-running replaces this setup's entries instead of adding copies. MCP servers are not touched: add them
with the `claude mcp add` commands in README.md.
"""
import argparse, datetime, importlib.util, json, os, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = "web_read_guard.py"
PRE_MATCHER = "|".join([
    "WebFetch", "WebSearch", "mcp__firefox-devtools__get_page_text", "mcp__keenable__fetch_page_content",
    "mcp__keenable__search_web_pages",
    "mcp__firefox-devtools__navigate_page", "mcp__firefox-devtools__new_page",
    "mcp__chrome-devtools__navigate_page", "mcp__chrome-devtools__new_page"])
POST_MATCHER = "|".join([
    "mcp__firefox-devtools__navigate_page", "mcp__firefox-devtools__new_page",
    "mcp__firefox-devtools__get_page_text", "mcp__firefox-devtools__evaluate_script",
    "mcp__chrome-devtools__navigate_page", "mcp__chrome-devtools__new_page",
    "mcp__chrome-devtools__evaluate_script", "mcp__chrome-devtools__take_snapshot",
    "mcp__keenable__fetch_page_content", "mcp__keenable__search_web_pages",
    "WebSearch", "WebFetch", "Agent", "Task"])
MCP_ALLOW = ["mcp__firefox-devtools__new_page", "mcp__firefox-devtools__navigate_page",
             "mcp__firefox-devtools__get_page_text", "mcp__firefox-devtools__evaluate_script",
             "mcp__chrome-devtools__new_page", "mcp__chrome-devtools__navigate_page",
             "mcp__chrome-devtools__evaluate_script", "mcp__chrome-devtools__take_snapshot"]


def python_name():
    """The interpreter name the hook script tells Claude to use for Exa (its PY constant), so the `if`
    filters below match the command Claude runs."""
    spec = importlib.util.spec_from_file_location("web_read_guard", HERE / SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.PY


def ours(hook):
    return any(SCRIPT in str(a) for a in [hook.get("command", "")] + list(hook.get("args") or []))


def build(py, target):
    def h(**extra):
        return {"type": "command", "command": py, "args": [target], "timeout": 10, **extra}
    shells = ["Bash"] + (["PowerShell"] if sys.platform == "win32" else [])
    # Claude running the script's search and read steps: `{py} "{target}" search|exa|firecrawl ...`
    exa = {sh: f'{sh}({py} "{target}" *)' for sh in shells}
    post = [{"matcher": POST_MATCHER, "hooks": [h()]}] + \
           [{"matcher": sh, "hooks": [h(**{"if": exa[sh]})]} for sh in shells]
    hooks = {
        "SessionStart": [{"hooks": [h()]}],
        "Stop": [{"hooks": [h()]}],
        "PreToolUse": [{"matcher": PRE_MATCHER, "hooks": [h()]}, {"matcher": "Agent|Task", "hooks": [h()]}] +
                      [{"matcher": sh, "hooks": [h(**{"if": exa[sh]})]} for sh in shells],
        "PostToolUse": post,
        "PostToolUseFailure": json.loads(json.dumps(post)),
    }
    return hooks, [exa["Bash"]] + MCP_ALLOW


def strip(settings):
    """Remove this setup's hooks and permission rules; return how many were removed."""
    n = 0
    for ev, entries in list((settings.get("hooks") or {}).items()):
        kept = []
        for e in entries:
            hs = [x for x in e.get("hooks", []) if not ours(x)]
            n += len(e.get("hooks", [])) - len(hs)
            if hs:
                kept.append({**e, "hooks": hs})
        if kept:
            settings["hooks"][ev] = kept
        else:
            del settings["hooks"][ev]
    if "hooks" in settings and not settings["hooks"]:
        del settings["hooks"]
    allow = (settings.get("permissions") or {}).get("allow")
    if allow is not None:
        keep = [r for r in allow if SCRIPT not in r and r not in MCP_ALLOW]
        n += len(allow) - len(keep)
        settings["permissions"]["allow"] = keep
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    a = ap.parse_args()

    cdir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    spath = cdir / "settings.json"
    target = (cdir / "hooks" / SCRIPT).as_posix()
    try:
        old = json.loads(spath.read_text(encoding="utf-8")) if spath.exists() else {}
    except ValueError as e:
        sys.exit(f"{spath} is not valid JSON ({e}); fix it first, nothing was changed.")
    new = json.loads(json.dumps(old))
    removed = strip(new)
    if not a.uninstall:
        py = python_name()
        hooks, allow = build(py, target)
        for ev, entries in hooks.items():
            new.setdefault("hooks", {}).setdefault(ev, []).extend(entries)
        perms = new.setdefault("permissions", {}).setdefault("allow", [])
        perms.extend(r for r in allow if r not in perms)

    if new == old:
        print(f"{spath}: already up to date.")
    elif a.uninstall:
        print(f"{spath}: removing {removed} entries")
    else:
        print(f"{spath}: adding this setup's hooks and permissions ({removed} existing entries of it replaced)")
    if a.dry_run:
        print(json.dumps({k: new.get(k) for k in ("hooks", "permissions")}, indent=2))
        print("dry run: nothing written.")
        return
    if not a.uninstall:
        try:
            import requests  # noqa: F401  (the Exa and Firecrawl steps need it)
        except ImportError:
            print(f"warning: the Exa and Firecrawl steps need `requests`: {sys.executable} -m pip install requests")
        (cdir / "hooks").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(HERE / SCRIPT, target)
        print(f"copied {SCRIPT} -> {target}")
    if new != old:
        if spath.exists():
            bak = spath.with_name(f"settings.json.bak-{datetime.datetime.now():%Y%m%d-%H%M%S}")
            shutil.copyfile(spath, bak)
            print(f"backup: {bak}")
        cdir.mkdir(parents=True, exist_ok=True)
        spath.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"updated {spath}")
    print("Start a new Claude Code session; /hooks lists the hooks." if not a.uninstall else "Done.")


if __name__ == "__main__":
    main()
