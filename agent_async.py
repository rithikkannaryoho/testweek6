import asyncio
import json
import time

import agent
import async_tools
from audit import log_step

SYSTEM_ASYNC = (agent.SYSTEM + " Call get_order, get_customer and check_policy together in your FIRST step: they are independent. "
                "If a tool returns a temporary error such as a timeout, call that same tool again with the same arguments. "
                "If an observation says the retry limit was reached, do not call that tool again. If it is check_policy you cannot "
                "verify the policy, so do NOT issue the refund and say clearly that the policy check is unavailable.")


async def real_llm_async(messages, tool_names=None):
    return await asyncio.to_thread(agent.real_llm, messages, tool_names)


def _a(args):
    return ", ".join(repr(v) for v in args.values())


async def run_agent_async(task, llm=real_llm_async, max_iterations=8, max_retries=2, run_id=None, user_id="async-demo", quiet=False):
    """Agent loop with parallel tool calls and bounded retries. It never raises: every failure becomes an observation."""
    say = (lambda *a: None) if quiet else print
    run_id = run_id or agent.create_run(task, user_id)
    agent.set_status(run_id, "RUNNING")
    say(f"\nTASK: {task}   (run {run_id})")
    messages = [{"role": "system", "content": SYSTEM_ASYNC}, {"role": "user", "content": task}]
    failures, last_err, attempts, tokens = {}, {}, {}, 0

    def result(status, answer, iteration):
        agent.set_status(run_id, status, answer=answer)
        return {"run_id": run_id, "status": status, "answer": answer, "tokens": tokens, "attempts": attempts, "iterations": iteration}

    for iteration in range(1, max_iterations + 1):
        try:
            resp = await llm(messages, None)
        except Exception as e:
            msg = f"The run stopped: the model call failed ({type(e).__name__})."
            log_step(run_id, "", "error", {"where": "model call"}, {"error": type(e).__name__}, 0)
            return result("FAILED", msg, iteration)
        tokens += resp["tokens"]
        calls = resp["tool_calls"]
        if not calls:
            step = log_step(run_id, "the model gave the final answer", "final_answer", {}, resp["content"], resp["tokens"])
            say(f"Step {step}: final_answer -> {resp['content']}")
            return result("DONE", resp["content"], iteration)
        messages.append({"role": "assistant", "content": resp["content"] or None, "tool_calls": [
            {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in calls]})

        parsed, obs, jobs, slots = {}, {}, [], []
        for i, c in enumerate(calls):
            name = c["name"]
            try:
                args = json.loads(c["arguments"] or "{}")
            except json.JSONDecodeError:
                parsed[i], obs[i] = (name, {}), {"error": "arguments were not valid JSON"}
                continue
            parsed[i] = (name, args)
            if failures.get(name, 0) > max_retries:          # the first try and 2 retries have all failed
                obs[i] = {"error": f"retry limit reached for '{name}' ({max_retries} retries). Do not call it again; "
                                   "use the other results or report it as unavailable.", "retries_left": 0}
                say(f"  Tool '{name}' BLOCKED: retry limit ({max_retries}) reached")
                continue
            attempts[name] = attempts.get(name, 0) + 1
            jobs.append(async_tools.execute_async(name, args, run_id))
            slots.append(i)

        t0 = time.perf_counter()
        results = await asyncio.gather(*jobs, return_exceptions=True)          # a failing tool is returned, not raised
        took = time.perf_counter() - t0
        if jobs:
            say(f"  ({len(jobs)} tool call(s) ran in parallel in {took:.1f} s)")
        for i, res in zip(slots, results):
            name = parsed[i][0]
            if isinstance(res, Exception):
                failures[name] = failures.get(name, 0) + 1
                last_err[name] = str(res) or type(res).__name__
                left = max(0, max_retries + 1 - failures[name])
                obs[i] = {"error": f"{last_err[name]}: the tool '{name}' did not answer. This is a temporary error, you may call it again.",
                          "retries_left": left}
                say(f"  Tool failed: {last_err[name]} -> observation sent to the model (retries left: {left})")
            else:
                obs[i] = res
                if failures.get(name):
                    say(f"  Tool failed: {last_err[name]} -> observation sent to the model -> retry {failures[name]} succeeded")
                    failures[name] = 0

        terminal = False
        for i, c in enumerate(calls):
            name, args = parsed[i]
            o = obs[i]
            if isinstance(o, dict) and o.get("terminal"):
                terminal = True
            else:
                for f in agent.OBSERVATION_FILTERS:
                    o = f(run_id, name, o)
            step = log_step(run_id, resp["content"] if i == 0 else "", name, args, o, resp["tokens"] if i == 0 else 0)
            say(f"Step {step}: {name}({_a(args)}) -> {agent.summarize(name, o)}")
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": agent.wrap(o)})
        if terminal:
            say("  Terminal signal: the action needs human approval, so the run stops here.")
            return result("PENDING_APPROVAL", None, iteration)
    log_step(run_id, "", "stop", {"reason": "max iterations"}, {"iterations": max_iterations}, 0)
    return result("STOPPED", f"Stopped: reached the limit of {max_iterations} iterations.", max_iterations)