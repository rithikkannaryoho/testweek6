import asyncio
import contextlib
import io
import json
import time
import unittest
from pathlib import Path

import db

TEST_DB = Path("test_task2.db")
db.DB = TEST_DB

import agent
import agent_async
import async_tools
import audit
from db import conn
from scripted import as_async, smart_llm

TASK = "Customer 5 asks for a refund for order 1042"


class Task2(unittest.TestCase):
    def setUp(self):
        db.DB = TEST_DB
        TEST_DB.unlink(missing_ok=True)
        self._delay = async_tools.DELAY
        async_tools.DELAY = 0.05
        async_tools.FLAKY.update(tool="check_policy", fail_next=0, prob=0.0)
        self._filters = (list(agent.OBSERVATION_FILTERS), list(agent.ANSWER_FILTERS))
        agent.OBSERVATION_FILTERS.clear()
        agent.ANSWER_FILTERS.clear()
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def tearDown(self):
        async_tools.DELAY = self._delay
        async_tools.FLAKY.update(fail_next=0, prob=0.0)
        agent.OBSERVATION_FILTERS[:] = self._filters[0]
        agent.ANSWER_FILTERS[:] = self._filters[1]

    def run_agent(self):
        return asyncio.run(agent_async.run_agent_async(TASK, llm=as_async(smart_llm(parallel=True))))

    def test_parallel_lookups_are_faster_than_sequential(self):
        async_tools.DELAY = 0.2

        async def seq():
            t = time.perf_counter()
            await async_tools.get_order(1042)
            await async_tools.get_customer(5)
            await async_tools.check_policy(1042)
            return time.perf_counter() - t

        async def par():
            t = time.perf_counter()
            await asyncio.gather(async_tools.get_order(1042), async_tools.get_customer(5), async_tools.check_policy(1042))
            return time.perf_counter() - t
        s, p = asyncio.run(seq()), asyncio.run(par())
        self.assertGreater(s, 0.55)
        self.assertLess(p, 0.45)
        self.assertLess(p, s * 0.6)

    def test_a_failure_is_an_observation_and_one_retry_succeeds(self):
        async_tools.FLAKY["fail_next"] = 1
        r = self.run_agent()
        self.assertEqual(r["status"], "PENDING_APPROVAL")
        self.assertEqual(r["attempts"]["check_policy"], 2)
        obs = [json.loads(x["observation"]) for x in audit.get_run(r["run_id"]) if x["action"] == "check_policy"]
        self.assertIn("timeout", obs[0]["error"])
        self.assertTrue(obs[1]["eligible"])

    def test_retries_are_limited_to_two_per_tool(self):
        async_tools.FLAKY["fail_next"] = 99
        r = self.run_agent()
        self.assertEqual(r["attempts"]["check_policy"], 3)
        self.assertEqual(r["status"], "DONE")
        self.assertIn("no refund was issued", r["answer"])
        self.assertTrue(any("retry limit" in x["observation"] for x in audit.get_run(r["run_id"])))
        with conn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM refunds").fetchone()[0], 0)

    def test_gather_with_return_exceptions_returns_errors_instead_of_raising(self):
        async_tools.FLAKY["fail_next"] = 2

        async def go():
            return await asyncio.gather(*[async_tools.check_policy(1042) for _ in range(3)], return_exceptions=True)
        res = asyncio.run(go())
        self.assertEqual(sum(isinstance(x, TimeoutError) for x in res), 2)
        self.assertEqual(sum(isinstance(x, dict) for x in res), 1)

    def test_three_runs_never_crash(self):
        statuses = []
        for fail in (1, 2, 99):
            async_tools.FLAKY["fail_next"] = fail
            statuses.append(self.run_agent()["status"])
        self.assertEqual(statuses, ["PENDING_APPROVAL", "PENDING_APPROVAL", "DONE"])
        for status in statuses:
            self.assertNotEqual(status, "FAILED")


if __name__ == "__main__":
    unittest.main(verbosity=2)