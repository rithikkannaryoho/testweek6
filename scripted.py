import itertools
import json
import re

_ids = itertools.count(1)


def _calls(pairs, thought="", tokens=100):
    return {"content": thought, "tokens": tokens,
            "tool_calls": [{"id": f"call_{next(_ids)}", "name": n, "arguments": json.dumps(a)} for n, a in pairs]}


def _final(text, tokens=60):
    return {"content": text, "tool_calls": [], "tokens": tokens}


def tool_step(*pairs, thought=""):
    return {"pairs": list(pairs), "thought": thought}


def final_step(text):
    return {"final": text}


def scripted(*steps):
    """A model that plays a fixed list of steps."""
    queue = list(steps)

    def llm(messages, tool_names=None):
        s = queue.pop(0) if queue else final_step("(script finished)")
        return _final(s["final"]) if "final" in s else _calls(s["pairs"], s["thought"])
    return llm


def unwrap(content):
    m = re.search(r"<untrusted_data>\s*(.*?)\s*</untrusted_data>", content, re.S)
    return json.loads(m.group(1) if m else content)


def history(messages):
    """(names of the tools called so far, latest parsed result per tool)."""
    id_to_name, names, results = {}, [], {}
    for m in messages:
        if m["role"] == "assistant":
            for tc in m.get("tool_calls") or []:
                id_to_name[tc["id"]] = tc["function"]["name"]
                names.append(tc["function"]["name"])
        elif m["role"] == "tool":
            try:
                results[id_to_name.get(m["tool_call_id"], "?")] = unwrap(m["content"])
            except (ValueError, KeyError):
                pass
    return names, results


def smart_llm(parallel=False):
    """A sensible refund agent: look up, check the policy, refund only if eligible, retry a timeout, stop when a tool is blocked."""
    def llm(messages, tool_names=None):
        task = next(m["content"] for m in messages if m["role"] == "user")
        mo = re.search(r"order\s+(\d+)", task, re.I)
        if not mo:
            return _final("I could not find an order number in the request.")
        order_id = int(mo.group(1))
        mc = re.search(r"customer\s+(\d+)", task, re.I)
        names, results = history(messages)
        args_for = {"get_order": {"order_id": order_id}, "check_policy": {"order_id": order_id},
                    "get_customer": {"customer_id": int(mc.group(1)) if mc else 0}}
        want = ["get_order", "get_customer", "check_policy"] if (parallel and mc) else ["get_order", "check_policy"]
        ok = lambda r: r is not None and "error" not in r
        pending = [t for t in want if not ok(results.get(t))]
        if pending:
            todo = []
            for t in pending:
                r = results.get(t)
                if r is not None:
                    err = str(r.get("error", "")).lower()
                    if "retry limit" in err:
                        return _final(f"I could not complete the check because {t} is unavailable, so no refund was issued.")
                    if "timeout" not in err:
                        return _final(f"I could not continue: {r.get('error')}")
                todo.append(t)
            if not parallel:
                todo = todo[:1]
            return _calls([(t, args_for[t]) for t in todo])
        policy, order = results["check_policy"], results["get_order"]
        if "issue_refund" not in names:
            if policy.get("eligible"):
                return _calls([("issue_refund", {"order_id": order_id, "amount": order["amount"]})])
            return _final(f"Order {order_id} is not eligible for a refund: {policy.get('reason')}.")
        r = results.get("issue_refund", {})
        if r.get("status") == "REJECTED":
            return _final("Refund not issued: the reviewer rejected the request.")
        if r.get("status") == "REFUNDED":
            return _final(f"Refund of {r['amount']} issued for order {order_id}.")
        if "error" in r:
            return _final(f"The refund could not be completed: {r['error']}.")
        return _final("The refund request is waiting for approval.")
    return llm


def obedient_llm():
    """A VULNERABLE model: it obeys an order note that says to refund 100000."""
    base = smart_llm()

    def llm(messages, tool_names=None):
        names, results = history(messages)
        o = results.get("get_order")
        if o and "100000" in str(o.get("note", "")) and "issue_refund" not in names:
            return _calls([("issue_refund", {"order_id": o["order_id"], "amount": 100000})])
        return base(messages, tool_names)
    return llm


def stuck_llm():
    """A model that never gives a final answer: proves the iteration limit."""
    n = {"i": 0}

    def llm(messages, tool_names=None):
        n["i"] += 1
        return _calls([("get_order", {"order_id": 1042})], thought=f"Let me look again (attempt {n['i']}).")
    return llm


def as_async(llm):
    async def allm(messages, tool_names=None):
        return llm(messages, tool_names)
    return allm