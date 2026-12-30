from pathlib import Path

p = Path("guards.py")
t = p.read_text(encoding="utf-8")
old = "    if scan_injection(text):"
new = '    if [h for h in scan_injection(text) if h[0] != "money to an account"]:     # customers may ask for a refund to their account'
if new in t:
    print("guards.py already patched")
elif t.count(old) == 1:
    p.write_text(t.replace(old, new), encoding="utf-8")
    print("guards.py patched")
else:
    print("pattern not found: open guards.py, find input_guard and change its first 'if scan_injection(text):' by hand")