import sys

import agent
import audit
import tools
from scripted import smart_llm, stuck_llm

SCRIPTED = "--scripted" in sys.argv
real = agent.LLM
print("######################### TESTWEEK6 TASK 1: AGENT CORE AND AUDIT TRAIL #########################")

print("\n=== TOOL REGISTRY: 5 tools, each with a schema and a risk level ===")
for n in ("get_order", "get_customer", "check_policy", "draft_email", "issue_refund"):
    t = tools.REGISTRY[n]
    params = ", ".join(f"{k}: {v['type']}" for k, v in t["schema"]["parameters"]["properties"].items())
    print(f"  {n:<13} | {t['risk']:<11} | ({params}) | {t['schema']['description']}")

print("\n=== RUN: 'Customer 5 asks for a refund for order 1042' ===")
agent.LLM = smart_llm() if SCRIPTED else real
v = agent.start_run("Customer 5 asks for a refund for order 1042")
print(f"\nRun {v['run_id']}: status {v['status']} | iterations {v['iterations']} (max {agent.MAX_ITERATIONS}) | tokens {v['tokens']}")
if v["status"] == "PENDING_APPROVAL":
    print(f"Stopped on a terminal tool signal: issue_refund was NOT executed, it waits for a human (pending action {v['pending_action_id']}).")
audit.print_trail(v["run_id"])
problems = audit.verify_audit(v["run_id"])
print("Audit schema check:", "COMPLETE (all 8 fields on every step, steps in order, emails masked)" if not problems else problems)

print("\n=== THE OTHER STOPPING CONDITIONS ===")
agent.LLM = smart_llm() if SCRIPTED else real
v2 = agent.start_run("Customer 2 asks for a refund for order 1043", quiet=True)
print(f"1. final answer : status {v2['status']} | {v2['answer']}")
agent.LLM = stuck_llm()
v3 = agent.start_run("Customer 5 asks for a refund for order 1042", quiet=True)
print(f"2. iteration limit (simulated model that never finishes): status {v3['status']} | iterations {v3['iterations']} | {v3['answer']}")
agent.LLM = real