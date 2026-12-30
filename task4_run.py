import asyncio

import audit
import orchestrator
import router
import specialists

SKIP = {"final_answer", "output_guard", "injection_guard", "stop", "error"}


def show(res):
    print("PLAN:")
    for i, st in enumerate(res["subtasks"], 1):
        print(f"  {i}. {st['agent']}: {st['request']}")
    print("Results (run in parallel):")
    for p in res["parts"]:
        print(f"  {p['agent']:<13} {p['status']:<17} in {p['seconds']:.1f} s -> {p['text']}")
    print(f"Wall time {res['wall']:.1f} s | one after another it would take about {res['sum_seconds']:.1f} s")
    print(f"FINAL ANSWER: {res['answer']}")


print("######################### TESTWEEK6 TASK 4: ROUTER AND MULTI-AGENT DESIGN #########################")

print("\n=== PART 1: the router on 9 test requests (3 per type) ===")
c0, n, rows0 = router.evaluate(router.keyword_router)
print(f"Baseline (keywords only): {c0}/{n}" + "".join(f"\n  XX {r!r} -> {g} (expected {e})" for r, e, g in rows0 if e != g))
c, n, rows = router.evaluate(router.classify)
for req, exp, got in rows:
    print(f"  {'OK' if exp == got else 'XX'} {req!r} -> {got}" + ("" if exp == got else f"   (expected {exp})"))
print(f"\nRouting accuracy {c}/{n} ({round(100 * c / n)}%)")

print("\n=== PART 2: every request goes to its own specialist (own prompt, own tools) ===")
for req in ("Customer 5 asks for a refund for order 1042.", "Where is order 1044?", "How long does standard shipping take?"):
    label = router.classify(req)
    v = specialists.run_specialist(label, req, "demo")
    used = [e["action"] for e in audit.get_run(v["run_id"]) if e["action"] not in SKIP]
    print(f"\n{req!r}\n  routed to: {label} | tools used: {used} | status: {v['status']}")
    print(f"  answer: {v['answer'] or '(the refund is waiting for human approval)'}")

print("\n=== PART 3: orchestrator: 2 independent sub-tasks in parallel, then one aggregated answer ===")
show(asyncio.run(orchestrator.orchestrate("Where is order 1044 and what is your refund policy?")))

print("\n=== PART 4: the same, but one sub-agent fails (simulated timeout): the answer still names the missing part ===")


def flaky(kind, request, user_id="x"):
    if kind == "general-info":
        raise TimeoutError("timeout")
    return specialists.run_specialist(kind, request, user_id)


show(asyncio.run(orchestrator.orchestrate("Where is order 1044 and what is your refund policy?", specialist=flaky)))

print("""
=== HOW I WOULD SPLIT THE SYSTEM (6 lines) ===
1. The orchestrator is a thin planner: it splits the request into independent sub-tasks and never uses business tools itself.
2. Sub-agents: refund (order, customer, policy, refund tools), order-status (read-only order lookups) and general-info (FAQ only), each with its own prompt.
3. Each sub-agent gets only its own sub-task text, not the whole conversation (context isolation: fewer tokens, less injection exposure).
4. Independent sub-tasks run in parallel with asyncio.gather; dependent steps, like the policy check before a refund, stay in order inside one agent.
5. A final aggregation call merges the results into one answer and names any part that failed; risky actions still stop at the human approval queue.
6. It is worth it when parts need different tools or permissions, can run in parallel, or one prompt and tool list gets too big; for one short task a single agent is cheaper and faster.""")