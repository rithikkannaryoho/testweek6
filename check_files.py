from pathlib import Path

TASKS = {
    "Task 1": ["db.py", "audit.py", "data.py", "tools.py", "agent.py", "scripted.py", "task1_run.py", "test_task1.py", "run_all_tests.py"],
    "Task 2": ["async_tools.py", "agent_async.py", "task2_run.py", "test_task2.py"],
    "Task 3": ["guards.py", "approvals.py", "api.py", "task3_demo.py", "test_task3.py"],
    "Task 4": ["specialists.py", "router.py", "orchestrator.py", "task4_run.py", "test_task4.py"],
}
for task, files in TASKS.items():
    missing = [f for f in files if not Path(f).exists()]
    print(f"{task}: " + ("all files present" if not missing else "MISSING -> " + ", ".join(missing)))