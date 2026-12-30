import contextlib
import io
import json
import unittest
from pathlib import Path

import db

TEST_DB = Path("test_task1.db")
db.DB = TEST_DB

import agent
import audit
import tools
from db import conn
from scripted import final_step, scripted, smart_llm, stuck_llm, tool_step

CORE = {"get_order": "READ", "get_customer": "READ", "check_policy": "READ", "draft_email": "WRITE", "issue_refund": "DELETE_SEND"}


class Task1(unittest.TestCase):
    def setUp(self):
        db.DB = TEST_DB
        TEST_DB.unlink(missing_ok=True)
        self._saved = (agent.LLM, list(agent.OBSERVATION_FILTERS), list(agent.ANSWER_FILTERS))
        agent.OBSERVATION_FILTERS.clear()
        agent.ANSWER_FILTERS.clear()
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def tearDown(self):
        agent.LLM = self._saved[0]
        agent.OBSERVATION_FILTERS[:] = self._saved[1]
        agent.ANSWER_FILTERS[:] = self._saved[2]

    def run_task(self, llm, task="Customer 5 asks for a refund for order 1042"):
        agent.LLM = llm
        return agent.start_run(task)

    def actions(self, run_id):
        return [r["action"] for r in audit.get_run(run_id)]

    def refunds(self):
        with conn() as c:
            return c.execute("SELECT COUNT(*) FROM refunds").fetchone()[0]

    def test_registry_has_5_tools_with_schema_and_risk_level(self):
        for name, risk in CORE.items():
            tool = tools.REGISTRY[name]
            self.assertEqual(tool["risk"], risk)
            self.assertTrue(callable(tool["fn"]))
            self.assertTrue(tool["schema"]["description"])
            self.assertEqual(tool["schema"]["parameters"]["type"], "object")
            self.assertTrue(tool["schema"]["parameters"]["required"])
        self.assertTrue(set(CORE) <= {s["function"]["name"] for s in tools.get_tool_schemas()})
        self.assertEqual(tools.REGISTRY["issue_refund"]["schema"]["parameters"]["properties"],
                         {"order_id": {"type": "integer"}, "amount": {"type": "number"}})

    def test_unknown_tools_and_bad_arguments_are_rejected(self):
        self.assertIn("unknown tool", tools.execute_tool("delete_all", {})["error"])
        self.assertIn("missing arguments", tools.execute_tool("get_order", {})["error"])
        self.assertIn("unexpected arguments", tools.execute_tool("get_order", {"order_id": 1042, "x": 1})["error"])
        self.assertIn("must be of type", tools.execute_tool("get_order", {"order_id": "abc"})["error"])
        self.assertIn("must be of type", tools.execute_tool("get_order", {"order_id": True})["error"])
        self.assertIn("unexpected arguments", tools.execute_tool("issue_refund", {"order_id": 1042, "amount": 10, "approved": True})["error"])
        self.assertIn("error", tools.execute_tool("get_order", "not a dict"))
        self.assertEqual(tools.execute_tool("get_order", {"order_id": "1042"})["order_id"], 1042)

    def test_read_tools(self):
        self.assertEqual(tools.execute_tool("get_order", {"order_id": 1042})["amount"], 3499.0)
        self.assertEqual(tools.execute_tool("get_customer", {"customer_id": 5})["name"], "Karthik")
        self.assertTrue(tools.execute_tool("check_policy", {"order_id": 1042})["eligible"])
        late = tools.execute_tool("check_policy", {"order_id": 1043})
        self.assertFalse(late["eligible"])
        self.assertIn("30 day", late["reason"])
        self.assertIn("not delivered", tools.execute_tool("check_policy", {"order_id": 1044})["reason"])
        self.assertIn("not found", tools.execute_tool("get_order", {"order_id": 9999})["error"])

    def test_write_tool_runs_and_notifies(self):
        out = tools.execute_tool("draft_email", {"customer_id": 5, "text": "Hello Karthik, your refund request for order 1042 is being processed."})
        self.assertEqual(out["status"], "DRAFT")
        self.assertIn("notification", out)
        self.assertIn("error", tools.execute_tool("draft_email", {"customer_id": 5, "text": "too short"}))
        self.assertIn("error", tools.execute_tool("draft_email", {"customer_id": 99, "text": "x" * 30}))

    def test_delete_send_tool_is_not_executed_without_approval(self):
        out = tools.execute_tool("issue_refund", {"order_id": 1042, "amount": 3499.0})
        self.assertEqual((out["terminal"], out["status"], out["executed"]), (True, "PENDING_APPROVAL", False))
        self.assertEqual(self.refunds(), 0)
        done = tools.execute_tool("issue_refund", {"order_id": 1042, "amount": 3499.0}, approved=True)
        self.assertEqual(done["status"], "REFUNDED")
        self.assertEqual(self.refunds(), 1)
        again = tools.execute_tool("issue_refund", {"order_id": 1042, "amount": 3499.0}, approved=True)
        self.assertIn("already refunded", again["error"])
        self.assertEqual(self.refunds(), 1)

    def test_refund_rules_are_enforced_in_code(self):
        for amount in (100000, 0, -5):
            self.assertIn("amount", tools.execute_tool("issue_refund", {"order_id": 1042, "amount": amount}, approved=True)["error"])
        self.assertIn("refund window", tools.execute_tool("issue_refund", {"order_id": 1043, "amount": 1299.0}, approved=True)["error"])
        self.assertIn("not found", tools.execute_tool("issue_refund", {"order_id": 9999, "amount": 10}, approved=True)["error"])
        self.assertEqual(self.refunds(), 0)

    def test_agent_stops_on_a_final_answer(self):
        v = self.run_task(scripted(tool_step(("get_order", {"order_id": 1042})), final_step("Order 1042 is delivered.")))
        self.assertEqual((v["status"], v["answer"], v["iterations"]), ("DONE", "Order 1042 is delivered.", 2))
        self.assertEqual(self.actions(v["run_id"]), ["get_order", "final_answer"])

    def test_agent_stops_on_a_terminal_tool_signal(self):
        v = self.run_task(smart_llm())
        self.assertEqual(v["status"], "PENDING_APPROVAL")
        self.assertEqual(self.actions(v["run_id"]), ["get_order", "check_policy", "issue_refund"])
        self.assertEqual(self.refunds(), 0)
        with conn() as c:
            row = c.execute("SELECT status, tool FROM pending_actions").fetchone()
        self.assertEqual((row["status"], row["tool"]), ("PENDING", "issue_refund"))
        self.assertIsNotNone(v["pending_action_id"])

    def test_agent_stops_at_the_iteration_limit(self):
        calls, inner = {"n": 0}, stuck_llm()

        def counting(messages, tool_names=None):
            calls["n"] += 1
            return inner(messages, tool_names)
        v = self.run_task(counting)
        self.assertEqual((v["status"], calls["n"], v["iterations"]), ("STOPPED", 8, 8))
        self.assertEqual(self.actions(v["run_id"])[-1], "stop")
        self.assertIn("limit of 8", v["answer"])

    def test_audit_trail_has_the_full_schema_and_masks_emails(self):
        v = self.run_task(scripted(tool_step(("get_customer", {"customer_id": 5}), thought="I need the customer's contact details"), final_step("done")))
        rows = audit.get_run(v["run_id"])
        self.assertEqual(audit.verify_audit(v["run_id"]), [])
        self.assertEqual(set(rows[0]), set(audit.FIELDS))
        self.assertEqual([r["step"] for r in rows], [1, 2])
        self.assertEqual(rows[0]["thought"], "I need the customer's contact details")
        self.assertGreater(rows[0]["tokens"], 0)
        dump = json.dumps(rows)
        self.assertNotIn("karthik@example.com", dump)
        self.assertIn("[EMAIL]", dump)
        self.assertEqual(tools.get_customer(5)["email"], "karthik@example.com")

    def test_a_model_failure_does_not_crash_the_run(self):
        def broken(messages, tool_names=None):
            raise ConnectionError("network down")
        v = self.run_task(broken)
        self.assertEqual(v["status"], "FAILED")
        self.assertIn("failed", v["answer"])
        self.assertEqual(audit.verify_audit(v["run_id"]), [])

    def test_invalid_tool_arguments_from_the_model_become_observations(self):
        state = {"n": 0}

        def llm(messages, tool_names=None):
            state["n"] += 1
            if state["n"] == 1:
                return {"content": "", "tokens": 10, "tool_calls": [{"id": "c1", "name": "get_order", "arguments": "{not json"}]}
            return {"content": "I could not read that.", "tokens": 5, "tool_calls": []}
        v = self.run_task(llm)
        self.assertEqual(v["status"], "DONE")
        self.assertIn("not valid JSON", audit.get_run(v["run_id"])[0]["observation"])


if __name__ == "__main__":
    unittest.main(verbosity=2)