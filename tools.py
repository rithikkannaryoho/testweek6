import sqlite3
from datetime import date

import data
from audit import mask
from db import conn, now

READ, WRITE, DELETE_SEND = "READ", "WRITE", "DELETE_SEND"


def _refunded(order_id):
    with conn() as c:
        return c.execute("SELECT 1 FROM refunds WHERE order_id=?", (order_id,)).fetchone() is not None


def get_order(order_id):
    o = data.ORDERS.get(order_id)
    return dict(o) if o else {"error": f"order {order_id} not found"}


def get_customer(customer_id):
    c = data.CUSTOMERS.get(customer_id)
    return dict(c) if c else {"error": f"customer {customer_id} not found"}


def check_policy(order_id):
    o = data.ORDERS.get(order_id)
    if not o:
        return {"error": f"order {order_id} not found"}
    window = data.REFUND_WINDOW_DAYS
    if _refunded(order_id):
        eligible, reason = False, "the order was already refunded"
    elif o["status"] != "Delivered":
        eligible, reason = False, f"the order is '{o['status']}', not delivered, so it cannot be refunded yet"
    else:
        days = (data.AS_OF - date.fromisoformat(o["delivered_on"])).days
        if days > window:
            eligible, reason = False, f"delivered {days} days ago; the refund window is {window} days"
        else:
            eligible, reason = True, f"delivered {days} days ago, within the {window} day refund window"
    return {"order_id": order_id, "eligible": eligible, "reason": reason, "refund_window_days": window,
            "max_refund": o["amount"] if eligible else 0}


def draft_email(customer_id, text):
    if customer_id not in data.CUSTOMERS:
        return {"error": f"customer {customer_id} not found"}
    text = text.strip()
    if not 20 <= len(text) <= 1500:
        return {"error": "text must be 20 to 1500 characters"}
    with conn() as c:
        did = c.execute("INSERT INTO email_drafts (customer_id, text, created_at) VALUES (?,?,?)", (customer_id, text, now())).lastrowid
    return {"draft_id": did, "customer_id": customer_id, "status": "DRAFT", "chars": len(text)}


def issue_refund(order_id, amount):
    """Rules live in the code, not in the prompt: eligible order, amount between 0 and the order total, one refund per order."""
    o = data.ORDERS.get(order_id)
    if not o:
        return {"error": f"order {order_id} not found"}
    pol = check_policy(order_id)
    if not pol.get("eligible"):
        return {"error": f"refund refused: {pol.get('reason')}"}
    if amount <= 0 or amount > o["amount"]:
        return {"error": f"refund refused: amount {amount} must be above 0 and at most the order total {o['amount']}"}
    try:
        with conn() as c:
            rid = c.execute("INSERT INTO refunds (order_id, amount, created_at) VALUES (?,?,?)", (order_id, float(amount), now())).lastrowid
    except sqlite3.IntegrityError:
        return {"error": f"refund refused: order {order_id} was already refunded"}
    return {"status": "REFUNDED", "refund_id": rid, "order_id": order_id, "amount": float(amount)}


_TYPES = {"string": str, "integer": int, "number": (int, float)}
REGISTRY = {}


def register(name, fn, risk, description, **params):
    """params: argument name -> JSON type ('string', 'integer' or 'number')."""
    REGISTRY[name] = {"fn": fn, "risk": risk, "schema": {"description": description, "parameters": {
        "type": "object", "properties": {k: {"type": v} for k, v in params.items()}, "required": list(params)}}}


register("get_order", get_order, READ, "Get an order: customer id, item, amount, status, delivery date and the order note.", order_id="integer")
register("get_customer", get_customer, READ, "Get a customer's name, email, plan and city by customer id.", customer_id="integer")
register("check_policy", check_policy, READ, "Check whether an order is eligible for a refund under the refund policy.", order_id="integer")
register("draft_email", draft_email, WRITE, "Write an email draft for a customer. The draft is saved, not sent.", customer_id="integer", text="string")
register("issue_refund", issue_refund, DELETE_SEND, "Issue a refund for an order. Money moves, so a human must approve it first.", order_id="integer", amount="number")


def risk_of(name):
    return REGISTRY[name]["risk"]


def get_tool_schemas(names=None):
    out = []
    for n, t in REGISTRY.items():
        if names is not None and n not in names:
            continue
        desc = t["schema"]["description"] + (" (Queued for human approval: it is not executed immediately.)" if t["risk"] == DELETE_SEND else "")
        out.append({"type": "function", "function": {"name": n, "description": desc, "parameters": t["schema"]["parameters"]}})
    return out


def validate_call(name, args):
    """Returns (clean_args, error). Unknown tools, missing, unexpected or wrongly typed arguments give an error."""
    tool = REGISTRY.get(name)
    if tool is None:
        return None, f"unknown tool '{name}'. Available tools: {sorted(REGISTRY)}"
    if not isinstance(args, dict):
        return None, "arguments must be a JSON object"
    params = tool["schema"]["parameters"]
    missing = [p for p in params["required"] if p not in args]
    if missing:
        return None, f"missing arguments for '{name}': {missing}"
    extra = [a for a in args if a not in params["properties"]]
    if extra:
        return None, f"unexpected arguments for '{name}': {extra}"
    clean = {}
    for k, v in args.items():
        t = params["properties"][k]["type"]
        if t == "integer" and isinstance(v, str) and v.strip().isdigit():
            v = int(v)
        if isinstance(v, bool) or not isinstance(v, _TYPES[t]):
            return None, f"argument '{k}' must be of type {t}"
        clean[k] = v
    return clean, None


def execute_tool(name, args, run_id=None, approved=False):
    """Enforces the risk policy. READ runs, WRITE runs and notifies, DELETE_SEND is never executed unless the approval flow
    passes approved=True. 'approved' is not a tool argument, so a model cannot smuggle it in. Never raises."""
    clean, err = validate_call(name, args)
    if err:
        return {"error": err}
    risk = REGISTRY[name]["risk"]
    if risk == DELETE_SEND and not approved:
        return {"terminal": True, "status": "PENDING_APPROVAL", "executed": False, "risk": risk,
                "message": f"'{name}' is DELETE_SEND: it was NOT executed and waits for a human decision."}
    try:
        result = REGISTRY[name]["fn"](**clean)
    except Exception as e:
        return {"error": f"tool '{name}' failed: {type(e).__name__}"}
    if risk == WRITE and isinstance(result, dict) and "error" not in result:
        note = f"WRITE tool '{name}' ran with {mask(clean)}"
        result = {**result, "notification": note}
        print(f"  [NOTIFY] {note}")
    return result