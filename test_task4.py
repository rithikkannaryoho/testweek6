import asyncio
import contextlib
import io
import json
import time
import unittest
from pathlib import Path

import db

TEST_DB = Path("test_task4.db")
db.DB = TEST_DB

import agent
import audit
import orchestrator
import router
import specialists
from db import conn
from scripted import final_step, scripted, smart_llm, tool_step

TWO = json.dumps({"subtasks": [{"agent": "order-status", "request": "Where is order 1044?"},
                               {"agent": "general-info", "request": "What is your refund policy?"}]})
BOTH = "Where is order 1044 and what is your refund policy?"


class Task4(unittest.TestCase):
    def setUp(self):
        db.DB = TEST_DB
        TEST_DB.unlink(missing_ok=True)
        self._saved = (agent.LLM, router.CALL, orchestrator.PLAN_CALL, orchestrator.AGG_CALL)
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def tearDown(self):
        agent.LLM, router.CALL, orchestrator.PLAN_CALL, orchestrator.AGG_CALL = self._saved

    # ---------- router ----------
    def test_parse_label(self):
        cases = {"refund": "refund", " Refund. ": "refund", "order-status": "order-status", "Order status": "order-status",
                 "order_status": "order-status", "general-info": "general-info", "General info": "general-info",
                 "general-info (it mentions a refund policy)": "general-info", "banana": None, "": None, None: None}
        for raw, expected in cases.items():
            self.assertEqual(router.parse_label(raw), expected, raw)

    def test_classify_uses_the_model_answer_and_fails_safe(self):
        router.CALL = lambda request: "order-status"
        self.assertEqual(router.classify("Where is order 1044?"), "order-status")
        router.CALL = lambda request: "I think this is about something else"
        self.assertEqual(router.classify("hello"), "general-info")

        def broken(request):
            raise ConnectionError("down")
        router.CALL = broken
        self.assertEqual(router.classify("Please refund order 1042"), "general-info")    # the specialist with the fewest permissions

    def test_nine_test_requests_three_per_type(self):
        counts = {label: sum(1 for _, e in router.TESTS if e == label) for label in router.LABELS}
        self.assertEqual((len(router.TESTS), counts), (9, {"refund": 3, "order-status": 3, "general-info": 3}))

    def test_routing_accuracy_is_computed(self):
        expected = dict(router.TESTS)
        self.assertEqual(router.evaluate(lambda req: expected[req])[:2], (9, 9))
        self.assertEqual(router.evaluate(lambda req: "refund")[:2], (3, 9))
        c, n, _ = router.evaluate(router.keyword_router)
        self.assertEqual(n, 9)
        self.assertLess(c, 9)                       # the keyword baseline sends "What is your refund policy?" to the refund agent

    # ---------- specialists ----------
    def test_each_specialist_has_its_own_prompt_and_minimum_tools(self):
        seen, got = {}, {}

        def llm(messages, tool_names=None):
            seen["tools"], seen["system"] = tool_names, messages[0]["content"]
            return {"content": "ok", "tool_calls": [], "tokens": 5}
        agent.LLM = llm
        for kind in router.LABELS:
            specialists.run_specialist(kind, "Where is order 1044?")
            got[kind] = (list(seen["tools"]), seen["system"])
        self.assertEqual(got["order-status"][0], ["get_order", "get_customer"])
        self.assertEqual(got["general-info"][0], ["get_faq"])
        self.assertIn("issue_refund", got["refund"][0])
        self.assertNotIn("issue_refund", got["order-status"][0] + got["general-info"][0])
        self.assertEqual(len({s for _, s in got.values()}), 3)
        with self.assertRaises(ValueError):
            specialists.run_specialist("hacker", "x")

    def test_a_specialist_cannot_use_a_tool_outside_its_toolset(self):
        agent.LLM = scripted(tool_step(("issue_refund", {"order_id": 1042, "amount": 3499.0})), final_step("I cannot issue refunds."))
        v = specialists.run_specialist("order-status", "Where is order 1042?")
        self.assertEqual(v["status"], "DONE")
        row = audit.get_run(v["run_id"])[0]
        self.assertEqual(row["action"], "issue_refund")
        self.assertIn("not available to this agent", row["observation"])
        with conn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pending_actions").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM refunds").fetchone()[0], 0)

    def test_the_refund_specialist_still_stops_at_human_approval(self):
        agent.LLM = smart_llm()
        v = specialists.run_specialist("refund", "Customer 5 asks for a refund for order 1042.")
        self.assertEqual(v["status"], "PENDING_APPROVAL")
        with conn() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM refunds").fetchone()[0], 0)

    def test_general_info_specialist_answers_from_the_faq(self):
        agent.LLM = scripted(tool_step(("get_faq", {"topic": "shipping"})), final_step("Standard shipping takes 3 to 5 business days."))
        v = specialists.run_specialist("general-info", "How long does shipping take?")
        self.assertEqual((v["status"], v["answer"]), ("DONE", "Standard shipping takes 3 to 5 business days."))

    def test_get_faq_matching(self):
        self.assertIn("30 days", specialists.get_faq("refund policy")["answer"])
        self.assertIn("returned", specialists.get_faq("return policy")["answer"])
        self.assertIn("3 to 5", specialists.get_faq("shipping time")["answer"])
        self.assertIn("error", specialists.get_faq("privacy policy"))
        self.assertIn("error", specialists.get_faq("a"))

    # ---------- orchestrator ----------
    def test_plan_parsing_and_fallback(self):
        self.assertEqual(len(orchestrator.parse_plan(TWO)), 2)
        for bad in ("not json", "{}", json.dumps({"subtasks": [{"agent": "hacker", "request": "x"}]}), json.dumps({"subtasks": "x"}), None):
            self.assertEqual(orchestrator.parse_plan(bad), [], bad)
        many = json.dumps({"subtasks": [{"agent": "general-info", "request": f"q{i}"} for i in range(6)]})
        self.assertEqual(len(orchestrator.parse_plan(many)), orchestrator.MAX_SUBTASKS)
        router.CALL = lambda r: "order-status"
        orchestrator.PLAN_CALL = lambda r: "garbage"
        self.assertEqual(orchestrator.make_plan("Where is order 1044?"), [{"agent": "order-status", "request": "Where is order 1044?"}])

    def test_two_independent_subtasks_run_in_parallel_and_are_aggregated(self):
        def slow(kind, request, user_id="x"):
            time.sleep(0.3)
            return {"run_id": f"run_{kind}", "status": "DONE", "answer": f"{kind} result"}
        orchestrator.PLAN_CALL = lambda r: TWO
        res = asyncio.run(orchestrator.orchestrate(BOTH, specialist=slow, aggregate=lambda req, parts: " + ".join(p["text"] for p in parts)))
        self.assertEqual(res["answer"], "order-status result + general-info result")
        self.assertLess(res["wall"], 0.5)                       # two 0.3 s tasks overlapped
        self.assertGreaterEqual(res["sum_seconds"], 0.55)

    def test_one_failing_subtask_still_gives_an_answer_that_names_the_missing_part(self):
        def flaky(kind, request, user_id="x"):
            if kind == "general-info":
                raise TimeoutError("timeout")
            return {"run_id": "r1", "status": "DONE", "answer": "Order 1044 is Out for delivery."}
        seen = {}

        def agg(req, parts):
            seen["parts"] = parts
            return "partial"
        orchestrator.PLAN_CALL = lambda r: TWO
        res = asyncio.run(orchestrator.orchestrate(BOTH, specialist=flaky, aggregate=agg))
        self.assertEqual({p["agent"]: p["status"] for p in seen["parts"]}, {"order-status": "DONE", "general-info": "FAILED"})
        failed = [p for p in seen["parts"] if p["agent"] == "general-info"][0]
        self.assertIn("could not be completed", failed["text"])
        self.assertEqual(res["answer"], "partial")

    def test_the_aggregation_call_sees_every_result_and_has_a_fallback(self):
        parts = [{"agent": "order-status", "request": "q1", "status": "DONE", "text": "Order 1044 is Out for delivery."},
                 {"agent": "general-info", "request": "q2", "status": "FAILED", "text": "This part could not be completed (TimeoutError)."}]
        seen = {}

        def good(payload):
            seen["payload"] = json.loads(payload)
            return "One combined answer."
        orchestrator.AGG_CALL = good
        self.assertEqual(orchestrator.combine(BOTH, parts), "One combined answer.")
        self.assertEqual([r["status"] for r in seen["payload"]["results"]], ["DONE", "FAILED"])

        def broken(payload):
            raise ConnectionError("down")
        orchestrator.AGG_CALL = broken
        fallback = orchestrator.combine(BOTH, parts)
        self.assertIn("Out for delivery", fallback)
        self.assertIn("could not be completed", fallback)

    def test_part_text(self):
        self.assertIn("waiting for human approval", orchestrator.part_text({"status": "PENDING_APPROVAL", "answer": None}))
        self.assertEqual(orchestrator.part_text({"status": "DONE", "answer": "ok"}), "ok")
        self.assertIn("STOPPED", orchestrator.part_text({"status": "STOPPED", "answer": None}))


if __name__ == "__main__":
    unittest.main(verbosity=2)