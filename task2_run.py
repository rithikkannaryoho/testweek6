import asyncio
import random
import sys
import time

import agent
import agent_async
import async_tools
from scripted import as_async, smart_llm

SCRIPTED = "--scripted" in sys.argv
TASK = "Customer 5 asks for a refund for order 1042"


def reset(fail_next=0, prob=0.0):
    async_tools.FLAKY.update(tool="check_policy", fail_next=fail_next, prob=prob)


async def main():
    print("######################### TESTWEEK6 TASK 2: PARALLEL EXECUTION AND ERROR RECOVERY #########################")

    print("\n=== PART 1: three lookups, sequential vs parallel (each takes 1 second) ===")
    reset()
    t0 = time.perf_counter()
    await async_tools.get_order(1042)
    await async_tools.get_customer(5)
    await async_tools.check_policy(1042)
    seq = time.perf_counter() - t0
    t0 = time.perf_counter()
    await asyncio.gather(async_tools.get_order(1042), async_tools.get_customer(5), async_tools.check_policy(1042))
    par = time.perf_counter() - t0
    print(f"Sequential {seq:.1f} s | Parallel {par:.1f} s")

    print("\n=== PART 2: one tool fails randomly; gather(return_exceptions=True) catches it ===")
    random.seed(7)
    reset(prob=0.6)
    out = await asyncio.gather(*[async_tools.check_policy(1042) for _ in range(6)], return_exceptions=True)
    for n, r in enumerate(out, 1):
        print(f"  call {n}: " + (f"FAILED, caught {type(r).__name__}: {r}" if isinstance(r, Exception) else f"ok, eligible={r['eligible']}"))
    print("  nothing crashed")

    print("\n=== PART 3: the agent, 3 runs, with a failing check_policy ===" + (" (simulated model)" if SCRIPTED else " (real model)"))
    plans = [("run 1: check_policy times out once", 1), ("run 2: check_policy times out twice", 2), ("run 3: check_policy is down", 99)]
    outcomes = []
    for label, fail in plans:
        print(f"\n--- {label} ---")
        reset(fail_next=fail)
        llm = as_async(smart_llm(parallel=True)) if SCRIPTED else agent_async.real_llm_async
        try:
            r = await agent_async.run_agent_async(TASK, llm=llm)
            outcomes.append(("finished", r))
            print(f"Run summary: status {r['status']} | check_policy attempts {r['attempts'].get('check_policy', 0)} (max 3 = first try + 2 retries) | tokens {r['tokens']}")
        except Exception as e:
            outcomes.append(("CRASHED", e))
    print(f"\nNever crashes: {sum(1 for k, _ in outcomes if k == 'finished')}/3 runs finished, {sum(1 for k, _ in outcomes if k == 'CRASHED')} crashes")

    print("\n=== PART 4: retry limit proof (simulated model that retries a tool that is always down) ===")
    reset(fail_next=99)
    r = await agent_async.run_agent_async(TASK, llm=as_async(smart_llm(parallel=True)))
    print(f"Run summary: check_policy was executed {r['attempts']['check_policy']} times (1 try + 2 retries), then blocked | status {r['status']}")
    print(f"Final answer: {r['answer']}")
    reset()


asyncio.run(main())