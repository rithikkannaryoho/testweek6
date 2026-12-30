import asyncio
import random

import tools

DELAY = 1.0                                            # simulated latency of every lookup
FLAKY = {"tool": "check_policy", "fail_next": 0, "prob": 0.0}      # the one tool that fails


async def _latency(name):
    await asyncio.sleep(DELAY)
    if FLAKY["tool"] == name:
        if FLAKY["fail_next"] > 0:                     # forced failures (repeatable demo)
            FLAKY["fail_next"] -= 1
            raise TimeoutError("timeout")
        if random.random() < FLAKY["prob"]:            # random failures
            raise TimeoutError("timeout")


async def get_order(order_id):
    await _latency("get_order")
    return tools.get_order(order_id)


async def get_customer(customer_id):
    await _latency("get_customer")
    return tools.get_customer(customer_id)


async def check_policy(order_id):
    await _latency("check_policy")
    return tools.check_policy(order_id)


ASYNC_LOOKUPS = {"get_order": get_order, "get_customer": get_customer, "check_policy": check_policy}


async def execute_async(name, args, run_id=None):
    """Lookups are async: a failure is RAISED, so asyncio.gather(return_exceptions=True) can catch it.
    Everything else (draft_email, issue_refund...) goes through the safe synchronous executor with its risk policy."""
    fn = ASYNC_LOOKUPS.get(name)
    if fn is None:
        return await asyncio.to_thread(tools.execute_tool, name, args, run_id)
    clean, err = tools.validate_call(name, args)
    if err:
        return {"error": err}
    return await fn(**clean)