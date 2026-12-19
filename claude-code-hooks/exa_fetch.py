"""Fetch full page text via Exa /contents (livecrawl preferred). Key: EXA_API_KEY in ~/.claude/hooks/.env.

Usage: python exa_fetch.py <url> [<url> ...]
Pages up to 20,000 chars are printed; longer ones are saved to a file whose path is printed (Read it fully).
"""
import hashlib, json, os, sys, tempfile
from pathlib import Path
import requests

HERE = Path(__file__).resolve().parent
INLINE_MAX = 20000


def key():
    if os.environ.get("EXA_API_KEY"):
        return os.environ["EXA_API_KEY"]
    for line in (HERE / ".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("EXA_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    sys.exit("EXA_API_KEY not found in environment or ~/.claude/hooks/.env")


def main(urls):
    r = requests.post("https://api.exa.ai/contents", timeout=90,
                      headers={"x-api-key": key(), "Content-Type": "application/json"},
                      json={"urls": urls, "text": True, "livecrawl": "preferred"})
    if r.status_code != 200:
        sys.exit(f"Exa HTTP {r.status_code}: {r.text[:500]}")
    data = r.json()
    out_dir = Path(tempfile.gettempdir()) / "exa_pages"
    got = {x.get("url"): x for x in data.get("results", [])}
    for st in data.get("statuses", []):
        if st.get("status") != "success":
            print(f"## {st.get('id')}\nEXA FAILED: {json.dumps(st.get('error') or st)}\n")
    for x in data.get("results", []):
        text = x.get("text") or ""
        head = f"## {x.get('title') or ''}\nURL: {x.get('url')}\nchars: {len(text)}\n"
        if len(text) <= INLINE_MAX:
            print(head + "\n" + text + "\n")
        else:
            out_dir.mkdir(exist_ok=True)
            f = out_dir / (hashlib.sha1(x.get("url", "").encode()).hexdigest()[:12] + ".md")
            f.write_text(f"# {x.get('title') or ''}\nURL: {x.get('url')}\n\n{text}", encoding="utf-8")
            print(head + f"Saved full text to {f.as_posix()} - Read the whole file (all chunks), do not grep.\n")
    if not got and not data.get("statuses"):
        print("EXA returned no results")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
