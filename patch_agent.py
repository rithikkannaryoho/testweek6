from pathlib import Path

p = Path("agent.py")
t = p.read_text(encoding="utf-8")
old = "obs = tools.execute_tool(name, args, run_id)"
new = """obs = ({"error": f"tool '{name}' is not available to this agent"} if state.get("tool_names") and name not in state["tool_names"] else tools.execute_tool(name, args, run_id))"""
if new in t:
    print("agent.py already patched")
elif t.count(old) == 1:
    p.write_text(t.replace(old, new), encoding="utf-8")
    print("agent.py patched")
else:
    print("pattern not found: tell me and I will give you the full agent.py")