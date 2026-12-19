"""Answers benchmark: does Claude Code answer correctly about a page, and at what cost?

Usage:  python answers.py [--arms builtin,browser,webfetch] [--pages a,b] [--reps 1,2]   run, then score
        python answers.py --score-only
Writes: runs/<arm>_<page>_<rep>.jsonl (Claude Code stream-json, not in git), results/answers.json.

Scoring: correct = every expected term in the answer (case and punctuation ignored), or a number within the
tolerance. Grounded = the answer's quote (first 60 normalised chars) is in the page text saved by reading.py
(outputs/{firefox_headless,exa,keenable_full}/<page>.md): it came from the page, not from memory.

Every arm runs `claude -p` with --setting-sources "" (no user settings, plugins, CLAUDE.md or other hooks) and
--strict-mcp-config.
  builtin   WebFetch is the only tool.
  browser   claude-code-hooks, default order (browser -> Exa -> Keenable -> WebFetch)
  webfetch  claude-code-hooks with WEB_READ_FIRST=webfetch (WebFetch first, failing sites learned)
Hook arms: install.py into a temporary CLAUDE_CONFIG_DIR, loaded with --settings; headless Firefox and keyless
Keenable MCP servers, Bash for the Exa command, Read for saved files. Hook state (learned sites) carries over
between reps in one invocation.
"""
import argparse, collections, glob, json, os, re, shutil, subprocess, sys, tempfile, time, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent.parent
PAGES_FILE = ROOT / "pages.json"
OUTPUTS = ROOT / "outputs"
PAGES = {p["id"]: p["url"] for p in json.loads(PAGES_FILE.read_text(encoding="utf-8"))}
QUESTIONS = json.loads((ROOT / "questions.json").read_text(encoding="utf-8"))
MCP = {"mcpServers": {
    "firefox-devtools": {"type": "stdio", "command": "npx", "args": ["@mozilla/firefox-devtools-mcp-moz@0.10.7", "--headless"]},
    "keenable": {"type": "http", "url": "https://api.keenable.ai/mcp"}}}

PROMPT = """Read {url} and answer the questions below about that page.
Answer ONLY from what your tools returned for this page, not from memory. For each answer include a short verbatim
quote from the page that supports it. If the content you got does not contain the answer, answer NOT FOUND.

{questions}

Reply with only a JSON object, no other text:
{{{skeleton}}}"""


def prompt(page):
    qs = QUESTIONS[page]
    return PROMPT.format(url=PAGES[page],
                         questions="\n".join(f"{q['id']}: {q['q']}" for q in qs),
                         skeleton=", ".join(f'"{q["id"]}": {{"answer": "...", "quote": "..."}}' for q in qs))


def setup_config(tmp, arm):
    """Install this arm's hooks into a throwaway config dir; return its settings.json and an MCP config file."""
    src, cdir = tmp / arm / "src", tmp / arm / "claude"
    shutil.copytree(REPO / "claude-code-hooks", src,
                    ignore=shutil.ignore_patterns("state", "sites.json", ".env", "__pycache__"))
    subprocess.run([sys.executable, str(src / "install.py")], env={**os.environ, "CLAUDE_CONFIG_DIR": str(cdir)},
                   check=True, capture_output=True)
    mcp = tmp / "mcp.json"
    mcp.write_text(json.dumps(MCP), encoding="utf-8")
    return cdir / "settings.json", mcp


def command(arm, cfg):
    base = [shutil.which("claude"), "-p", "--setting-sources=", "--strict-mcp-config",
            "--no-session-persistence", "--output-format", "stream-json", "--verbose"]
    if arm == "builtin":
        return base + ["--tools", "WebFetch", "--allowedTools", "WebFetch"]
    settings, mcp = cfg[arm]
    return base + ["--settings", str(settings), "--mcp-config", str(mcp),
                   "--allowedTools", "WebFetch", "mcp__firefox-devtools", "mcp__keenable", "Bash(python *)",
                   "Bash(python3 *)", "Read"]


def norm(s):
    s = unicodedata.normalize("NFKC", str(s)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def parse_answers(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}


def run_stats(path):
    tools, result = collections.Counter(), {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "assistant":
            for c in d["message"].get("content", []):
                if c.get("type") == "tool_use":
                    n = c["name"]
                    if n == "Bash" and " exa " in c["input"].get("command", ""):
                        n = "exa"
                    tools[n.replace("mcp__firefox-devtools__", "ff:").replace("mcp__keenable__", "keenable:")] += 1
        elif d.get("type") == "result":
            result = d
    return tools, result


def score():
    rows = []
    for f in sorted(glob.glob(str(ROOT / "runs" / "*.jsonl"))):
        arm, rest = Path(f).stem.split("_", 1)  # <arm>_<page>_<rep>; page ids contain "_"
        page, rep = rest.rsplit("_", 1)
        tools, res = run_stats(f)
        ans = parse_answers(res.get("result"))
        page_text = " | ".join(norm((OUTPUTS / t / f"{page}.md").read_text(encoding="utf-8"))
                               for t in ("firefox_headless", "exa", "keenable_full") if (OUTPUTS / t / f"{page}.md").exists())
        for q in QUESTIONS[page]:
            a = ans.get(q["id"]) or {}
            answer, quote = norm(a.get("answer", "")), norm(a.get("quote", ""))
            if "count" in q:
                nums = [int(x) for x in re.findall(r"\d+", answer)]
                correct = bool(nums) and abs(nums[0] - q["count"]) <= q["tolerance"]
            else:
                correct = all(any(norm(alt) in answer for alt in grp) for grp in q["expect"])
            grounded = bool(quote) and quote[:60] in page_text
            rows.append({"arm": arm, "page": page, "rep": rep, "q": q["id"], "correct": correct,
                         "grounded": grounded, "answer": a.get("answer", ""),
                         "cost": res.get("total_cost_usd"), "sec": (res.get("duration_ms") or 0) / 1000,
                         "turns": res.get("num_turns"), "tools": dict(tools)})
    (ROOT / "results" / "answers.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")

    by = collections.defaultdict(list)
    for r in rows:
        by[(r["arm"], r["page"], r["rep"])].append(r)
    print(f"{'arm':8} {'page':11} {'rep':>3}  {'top mid end whole':17} {'correct':>7} {'grounded':>8} {'usd':>5} {'sec':>4}  tools")
    for (arm, page, rep), rs in sorted(by.items(), key=lambda k: (k[0][1], k[0][0], k[0][2])):
        marks = " ".join(("Y" if r["correct"] else "n").center(3) for r in rs)
        print(f"{arm:8} {page:11} {rep:>3}  {marks:17} {sum(r['correct'] for r in rs):>4}/{len(rs)} "
              f"{sum(r['grounded'] for r in rs):>5}/{len(rs)} {rs[0]['cost'] or 0:5.2f} {rs[0]['sec']:4.0f}  "
              + ", ".join(f"{k} {v}" for k, v in rs[0]["tools"].items()))
    print()
    for arm in sorted({r["arm"] for r in rows}):
        rs = [r for r in rows if r["arm"] == arm]
        runs = {(r["page"], r["rep"]): r for r in rs}.values()
        print(f"{arm:8} correct {sum(r['correct'] for r in rs)}/{len(rs)}  grounded {sum(r['grounded'] for r in rs)}/{len(rs)}"
              f"  by position: " + ", ".join(f"{p} {sum(r['correct'] for r in rs if r['q'] == p)}/{sum(1 for r in rs if r['q'] == p)}"
                                             for p in ("top", "mid", "end", "whole"))
              + f"  total ${sum(r['cost'] or 0 for r in runs):.2f}, {sum(r['sec'] for r in runs):.0f} s over {len(runs)} runs")



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arms", default="builtin,browser,webfetch")
    ap.add_argument("--pages", default=",".join(QUESTIONS))
    ap.add_argument("--reps", default="1,2", help="run in order; hook state (learned sites) carries over between reps")
    ap.add_argument("--score-only", action="store_true")
    a = ap.parse_args()
    if a.score_only:
        return score()
    out = ROOT / "runs"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t)
        arms = a.arms.split(",")
        cfg = {arm: setup_config(t, arm) for arm in arms if arm != "builtin"}
        for rep in a.reps.split(","):
            for page in a.pages.split(","):
                for arm in arms:
                    t0 = time.time()
                    env = {**os.environ, "WEB_READ_FIRST": "webfetch" if arm == "webfetch" else "browser"}
                    r = subprocess.run(command(arm, cfg), input=prompt(page), capture_output=True, text=True,
                                       encoding="utf-8", timeout=1200, cwd=t, env=env)
                    (out / f"{arm}_{page}_{rep}.jsonl").write_text(r.stdout, encoding="utf-8")
                    print(f"{arm:8} {page:11} rep {rep}  {time.time() - t0:5.0f} s  rc {r.returncode}", flush=True)
        for arm in cfg:
            f = t / arm / "claude" / "hooks" / "sites.json"
            print(arm, "learned sites:", f.read_text(encoding="utf-8") if f.exists() else "none")
    score()


if __name__ == "__main__":
    main()
