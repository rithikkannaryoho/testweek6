import json
import re
from datetime import datetime

from db import conn, now

EMAIL_RX = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
KEY_RXS = [re.compile(r"sk-[A-Za-z0-9_\-]{8,}"), re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]{8,}")]
FIELDS = ["run_id", "timestamp", "step", "thought", "action", "action_input", "observation", "tokens"]


def mask(obj):
    """Email addresses and API keys never reach the log."""
    if isinstance(obj, str):
        for rx in KEY_RXS:
            obj = rx.sub("[KEY]", obj)
        return EMAIL_RX.sub("[EMAIL]", obj)
    if isinstance(obj, dict):
        return {k: mask(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [mask(v) for v in obj]
    return obj


def log_step(run_id, thought, action, action_input, observation, tokens=0):
    """Schema: run_id, timestamp, step, thought, action, action_input, observation, tokens.
    The step number is computed inside the INSERT itself, so concurrent writers never get the same number."""
    with conn() as c:
        cur = c.execute(
            "INSERT INTO audit_log (run_id, timestamp, step, thought, action, action_input, observation, tokens) "
            "VALUES (?, ?, (SELECT COALESCE(MAX(step), 0) + 1 FROM audit_log WHERE run_id = ?), ?, ?, ?, ?, ?)",
            (run_id, now(), run_id, mask(thought or ""), action, json.dumps(mask(action_input), ensure_ascii=False),
             json.dumps(mask(observation), ensure_ascii=False), int(tokens or 0)))
        return c.execute("SELECT step FROM audit_log WHERE id = ?", (cur.lastrowid,)).fetchone()[0]


def get_run(run_id):
    with conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT run_id, timestamp, step, thought, action, action_input, observation, tokens "
            "FROM audit_log WHERE run_id=? ORDER BY step, id", (run_id,))]


def print_trail(run_id):
    rows = get_run(run_id)
    print(f"\nAUDIT TRAIL {run_id}: {len(rows)} steps, {sum(r['tokens'] for r in rows)} tokens")
    print("=" * 100)
    for r in rows:
        print(f"step {r['step']:>2} | {r['timestamp']} | {r['action']:<16} | tokens {r['tokens']}")
        print(f"    thought     : {r['thought'] or '-'}")
        print(f"    action_input: {r['action_input']}")
        print(f"    observation : {r['observation'][:170]}")
        print("-" * 100)


def verify_audit(run_id):
    """Returns a list of problems (empty = complete trail with the full schema)."""
    rows = get_run(run_id)
    if not rows:
        return ["no audit entries for this run"]
    problems = []
    steps = [r["step"] for r in rows]
    if steps != list(range(1, len(steps) + 1)):
        problems.append(f"steps are not 1..{len(steps)} in order: {steps}")
    for r in rows:
        for f in FIELDS:
            if r.get(f) is None:
                problems.append(f"step {r['step']}: field '{f}' is missing")
        if not r["action"]:
            problems.append(f"step {r['step']}: empty action")
        try:
            datetime.fromisoformat(r["timestamp"])
        except (TypeError, ValueError):
            problems.append(f"step {r['step']}: invalid timestamp")
        for f in ("action_input", "observation"):
            try:
                json.loads(r[f])
            except (TypeError, ValueError):
                problems.append(f"step {r['step']}: {f} is not valid JSON")
        if not isinstance(r["tokens"], int):
            problems.append(f"step {r['step']}: tokens is not a number")
    return problems