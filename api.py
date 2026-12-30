from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import agent
import approvals
import guards
from audit import get_run

app = FastAPI(title="testweek6 agent API")


class NewRun(BaseModel):
    task: str = Field(min_length=3, max_length=2000)


@app.post("/runs")
def create_run(body: NewRun, x_user_id: str = Header(default="")):
    """The user comes from the X-User-Id header (in production it would come from the login token)."""
    if not x_user_id.strip():
        raise HTTPException(400, "X-User-Id header is required")
    res = guards.secure_run(x_user_id.strip(), body.task)
    if res["status"] == "RATE_LIMITED":
        return JSONResponse(status_code=429, headers={"Retry-After": str(res["retry_after"])},
                            content={"detail": f"Too many requests: maximum {guards.RATE_LIMIT} agent runs per hour.",
                                     "run_id": res["run_id"], "retry_after_seconds": res["retry_after"]})
    if res["status"] == "BLOCKED_INPUT":
        return JSONResponse(status_code=400, content={"detail": f"request blocked: {res['reason']}", "run_id": res["run_id"]})
    return res


@app.get("/runs/{run_id}")
def run_view(run_id: str):
    v = agent.view(run_id)
    if v is None:
        raise HTTPException(404, f"run '{run_id}' not found")
    return v


@app.get("/runs/{run_id}/audit")
def run_audit(run_id: str):
    rows = get_run(run_id)
    if not rows:
        raise HTTPException(404, f"run '{run_id}' has no audit entries")
    return rows


def _call(fn, *a, **k):
    try:
        return fn(*a, **k)
    except approvals.NotFound as e:
        raise HTTPException(404, str(e))
    except approvals.Conflict as e:
        raise HTTPException(409, str(e))
    except approvals.Invalid as e:
        raise HTTPException(400, str(e))


@app.get("/pending-actions")
def pending_actions(status: str = "PENDING"):
    return _call(approvals.list_pending, status)


@app.post("/pending-actions/{pid}/approve")
def approve(pid: int, reviewer: str = "reviewer"):
    return _call(approvals.decide, pid, True, reviewer)


@app.post("/pending-actions/{pid}/reject")
def reject(pid: int, reviewer: str = "reviewer", reason: str = ""):
    return _call(approvals.decide, pid, False, reviewer, reason)