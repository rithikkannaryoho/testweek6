import json
from pathlib import Path

import agent
import data
import tools
from audit import log_step
from db import conn, now

OUTBOX = Path(__file__).resolve().parent / "outbox"
LABELS = {"issue_refund": "refund was not issued", "send_email": "email was not sent"}


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class Invalid(Exception):
    pass


def send_email(draft_id):
    """Mock sender: saves the email to a file. Runs ONLY after a human approved it."""
    with conn() as c:
        d = c.execute("SELECT * FROM email_drafts WHERE id=?", (draft_id,)).fetchone()
        if d is None:
            return {"error": f"draft {draft_id} not found"}
        if d["sent_at"]:
            return {"error": f"draft {draft_id} was already sent"}
        OUTBOX.mkdir(exist_ok=True)
        path = OUTBOX / f"draft_{draft_id}.txt"
        path.write_text(f"To: {data.CUSTOMERS[d['customer_id']]['email']}\n\n{d['text']}\n", encoding="utf-8")
        c.execute("UPDATE email_drafts SET sent_at=? WHERE id=?", (now(), draft_id))
    return {"status": "sent (mock)", "draft_id": draft_id, "file": path.name}


tools.register("send_email", send_email, tools.DELETE_SEND,
               "Send a drafted email to the customer. It cannot be recalled, so a human must approve it first.", draft_id="integer")


def list_pending(status="PENDING"):
    status = (status or "PENDING").upper()
    if status not in ("PENDING", "APPROVED", "REJECTED", "ALL"):
        raise Invalid("status must be PENDING, APPROVED, REJECTED or ALL")
    with conn() as c:
        rows = c.execute("SELECT * FROM pending_actions" + ("" if status == "ALL" else " WHERE status=?") + " ORDER BY id",
                         () if status == "ALL" else (status,)).fetchall()
        out = [dict(r) for r in rows]
    for d in out:
        d["args"] = json.loads(d["args"])
        d["result"] = json.loads(d["result"]) if d["result"] else None
    return out


def decide(pid, approve, reviewer, reason=None):
    """Approve: execute the tool (the ONLY place a DELETE_SEND tool runs) and resume the agent with the result.
    Reject: give the rejection back to the agent, which then tells the customer."""
    reviewer = (reviewer or "").strip()
    if not 2 <= len(reviewer) <= 60:
        raise Invalid("reviewer name is required (2 to 60 characters)")
    new = "APPROVED" if approve else "REJECTED"
    with conn() as c:
        c.execute("BEGIN IMMEDIATE")                    # atomic: only one decision can win
        p = c.execute("SELECT * FROM pending_actions WHERE id=?", (pid,)).fetchone()
        if p is None:
            raise NotFound(f"pending action {pid} not found")
        if p["status"] != "PENDING":
            raise Conflict(f"pending action {pid} is already {p['status']}")
        p = dict(p)
        c.execute("UPDATE pending_actions SET status=?, decided_by=?, decided_at=?, reason=? WHERE id=? AND status='PENDING'",
                  (new, reviewer, now(), (reason or "").strip() or None, pid))
    args = json.loads(p["args"])
    if approve:
        result = tools.execute_tool(p["tool"], args, p["run_id"], approved=True)
    else:
        label = LABELS.get(p["tool"], "action was not done")
        result = {"status": "REJECTED", "executed": False,
                  "message": f"The reviewer rejected '{p['tool']}'. It was NOT executed. Tell the customer the {label}."}
    with conn() as c:
        c.execute("UPDATE pending_actions SET result=? WHERE id=?", (json.dumps(result), pid))
    log_step(p["run_id"], f"{reviewer} {'approved' if approve else 'rejected'} {p['tool']}", "human_decision",
             {"pending_action_id": pid, "tool": p["tool"], "reviewer": reviewer, "args": args},
             {"decision": new, "executed": approve and "error" not in result, "result": result})
    return agent.resume(p["run_id"], result)