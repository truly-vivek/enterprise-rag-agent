from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/operations", tags=["enterprise-operations"])
DB_PATH = Path(os.getenv("OPS_DB_PATH", "./data/operations.db"))


class AgentRequest(BaseModel):
    request: str = Field(min_length=8, max_length=2000)
    customer_id: str = Field(min_length=1, max_length=80)


class ApprovalRequest(BaseModel):
    approved: bool


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                customer_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                account_status TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                status TEXT NOT NULL,
                total REAL NOT NULL,
                FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
            );
            CREATE TABLE IF NOT EXISTS agent_runs (
                run_id TEXT PRIMARY KEY,
                request TEXT NOT NULL,
                customer_id TEXT NOT NULL,
                status TEXT NOT NULL,
                summary TEXT NOT NULL,
                proposed_action TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS follow_up_tasks (
                task_id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.execute(
            "INSERT OR IGNORE INTO customers VALUES (?, ?, ?, ?)",
            ("CUST-1001", "Northstar Labs", "ops@northstar.example", "active"),
        )
        conn.execute(
            "INSERT OR IGNORE INTO orders VALUES (?, ?, ?, ?)",
            ("ORD-9001", "CUST-1001", "shipped", 249.00),
        )


def lookup_customer(customer_id: str) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        customer = conn.execute(
            "SELECT customer_id, name, email, account_status FROM customers WHERE customer_id = ?",
            (customer_id,),
        ).fetchone()
        if customer is None:
            return None
        orders = conn.execute(
            "SELECT order_id, status, total FROM orders WHERE customer_id = ? ORDER BY order_id",
            (customer_id,),
        ).fetchall()
    return {"customer": dict(customer), "orders": [dict(row) for row in orders]}


def _save_run(request: str, customer_id: str, status: str, summary: str, action: str | None) -> str:
    run_id = str(uuid4())
    with _connect() as conn:
        conn.execute(
            "INSERT INTO agent_runs VALUES (?, ?, ?, ?, ?, ?, ?)",
            (run_id, request, customer_id, status, summary, action,
             datetime.now(timezone.utc).isoformat()),
        )
    return run_id


def _plan_with_llm(request: str, customer_id: str) -> dict[str, Any]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        action = "create_follow_up" if any(
            word in request.lower()
            for word in ("follow up", "follow-up", "task", "call back", "callback")
        ) else "lookup_customer"
        return {"action": action, "description": request[:500], "mode": "demo"}

    from openai import OpenAI

    client = OpenAI(api_key=api_key)
    tools = [
        {
            "type": "function",
            "function": {
                "name": "lookup_customer",
                "description": "Retrieve a customer's account and recent orders. Read-only operation.",
                "parameters": {
                    "type": "object",
                    "properties": {"customer_id": {"type": "string"}},
                    "required": ["customer_id"],
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "propose_follow_up",
                "description": "Propose a follow-up task. This only creates a pending approval; it must not execute until a human approves it.",
                "parameters": {
                    "type": "object",
                    "properties": {"description": {"type": "string"}},
                    "required": ["description"],
                    "additionalProperties": False,
                },
            },
        },
    ]
    response = client.chat.completions.create(
        model=os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini"),
        temperature=0,
        tools=tools,
        tool_choice="required",
        messages=[
            {
                "role": "system",
                "content": (
                    "You are an enterprise operations agent. Choose exactly one appropriate tool. "
                    "Use lookup_customer for information requests. Use propose_follow_up when the "
                    "user asks to create, schedule, or assign a follow-up. Never claim an action "
                    "has been completed."
                ),
            },
            {"role": "user", "content": f"Customer ID: {customer_id}\nRequest: {request}"},
        ],
    )
    call = response.choices[0].message.tool_calls[0]
    args = json.loads(call.function.arguments)
    if call.function.name == "propose_follow_up":
        return {"action": "create_follow_up", "description": args["description"], "mode": "llm"}
    return {"action": "lookup_customer", "description": request, "mode": "llm"}


@router.post("/agent/execute", status_code=202)
def execute_agent(payload: AgentRequest) -> dict[str, Any]:
    init_db()
    customer = lookup_customer(payload.customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer was not found")
    try:
        plan = _plan_with_llm(payload.request, payload.customer_id)
    except Exception as exc:
        raise HTTPException(status_code=502, detail="AI planning failed; no business action was executed") from exc

    if plan["action"] == "create_follow_up":
        summary = "Follow-up task proposed and waiting for human approval."
        run_id = _save_run(payload.request, payload.customer_id, "awaiting_approval", summary, plan["description"])
        return {
            "run_id": run_id,
            "status": "awaiting_approval",
            "summary": summary,
            "customer": customer["customer"],
            "orders": customer["orders"],
            "proposed_action": {"type": "create_follow_up", "description": plan["description"]},
            "planner_mode": plan["mode"],
        }

    summary = "Customer account and order information retrieved successfully."
    run_id = _save_run(payload.request, payload.customer_id, "completed", summary, None)
    return {
        "run_id": run_id,
        "status": "completed",
        "summary": summary,
        "customer": customer["customer"],
        "orders": customer["orders"],
        "proposed_action": None,
        "planner_mode": plan["mode"],
    }


@router.post("/agent/runs/{run_id}/approval")
def approve_action(run_id: str, payload: ApprovalRequest) -> dict[str, Any]:
    init_db()
    with _connect() as conn:
        run = conn.execute("SELECT * FROM agent_runs WHERE run_id = ?", (run_id,)).fetchone()
        if run is None:
            raise HTTPException(status_code=404, detail="Agent run was not found")
        if run["status"] != "awaiting_approval":
            raise HTTPException(status_code=409, detail="This run is not awaiting approval")
        if not payload.approved:
            conn.execute("UPDATE agent_runs SET status = 'rejected' WHERE run_id = ?", (run_id,))
            return {
                "run_id": run_id,
                "status": "rejected",
                "message": "Proposed action was rejected; no task was created.",
            }
        task_id = str(uuid4())
        conn.execute(
            "INSERT INTO follow_up_tasks VALUES (?, ?, ?, ?)",
            (
                task_id,
                run["customer_id"],
                run["proposed_action"],
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.execute("UPDATE agent_runs SET status = 'completed' WHERE run_id = ?", (run_id,))
    return {
        "run_id": run_id,
        "task_id": task_id,
        "status": "completed",
        "message": "Approved follow-up task created.",
    }


@router.get("/agent/runs")
def list_agent_runs() -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT run_id, request, customer_id, status, summary, proposed_action, created_at "
            "FROM agent_runs ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    return [dict(row) for row in rows]


@router.get("/tasks")
def list_tasks() -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT task_id, customer_id, description, created_at "
            "FROM follow_up_tasks ORDER BY created_at DESC"
        ).fetchall()
    return [dict(row) for row in rows]
