"""Helper: print long prose lines at quantiles of a file, to hand-pick canaries."""
import sys, re
f, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12
lines = [l.strip() for l in open(f, encoding="utf-8")]
prose = [(i, l) for i, l in enumerate(lines) if len(l) > 120 and not l.startswith(("[", "!", "|", "*", "-"))]
for k in range(n):
    i, l = prose[min(len(prose) - 1, k * len(prose) // (n - 1))] if prose else (0, "")
    print(f"{i:6} {re.sub(r'\]\([^)]*\)', ']', l)[:150]}")
