from __future__ import annotations
from typing import TypedDict, Dict, Any, List
import pprint
from langgraph.graph import StateGraph, END

# ==============================
# Part 3: Stateful Agent Graph (LangGraph-only)
# ==============================

class AgentState(TypedDict, total=False):
    title: str
    content: str
    email: str
    strict: bool
    task: str
    llm: Any
    planner_proposal: Dict[str, Any]
    reviewer_feedback: Dict[str, Any]
    turn_count: int

class DummyLLM:
    def plan(self, title: str, content: str, email: str, strict: bool, task: str) -> Dict[str, Any]:
        outline = [
            f"Define scope for: {title or '(untitled)'}",
            "Gather requirements from user email (synthetic step, no real send)",
            "Draft initial plan and success criteria",
        ]
        steps = [
            {"step": 1, "action": "Clarify requirements", "owner": email or "owner@example.com"},
            {"step": 2, "action": "Produce outline & milestones", "owner": "planner@agent"},
            {"step": 3, "action": "Review against constraints", "owner": "reviewer@agent"},
        ]
        return {
            "title": title or "(untitled)",
            "assumptions": ["Timeboxed to 1 sprint", "Single reviewer"],
            "outline": outline,
            "steps": steps,
            "strict_mode": strict,
            "task_summary": (task or "")[:200],
        }

def planner_node(state: AgentState) -> Dict[str, Any]:
    print("--- NODE: Planner ---")
    llm: DummyLLM = state["llm"]
    proposal = llm.plan(
        state.get("title", ""),
        state.get("content", ""),
        state.get("email", "owner@example.com"),
        state.get("strict", False),
        state.get("task", ""),
    )
    return {"planner_proposal": proposal}

def reviewer_node(state: AgentState) -> Dict[str, Any]:
    print("--- NODE: Reviewer ---")
    proposal = state.get("planner_proposal") or {}
    strict = bool(state.get("strict", False))

    issues: List[str] = []
    outline = proposal.get("outline", [])
    steps = proposal.get("steps", [])
    title = proposal.get("title", "")

    if not title or title.strip() == "(untitled)":
        issues.append("Title is missing or placeholder.")
    if len(outline) < (2 if strict else 1):
        issues.append(f"Outline too short (len={len(outline)}).")
    if len(steps) < (3 if strict else 1):
        issues.append(f"Not enough steps (len={len(steps)}).")

    owner_emails = [s.get("owner", "") for s in steps if isinstance(s, dict)]
    if strict and not any("@" in e for e in owner_emails):
        issues.append("No step has a realistic email owner in strict mode.")

    ALWAYS_RETURN_ISSUE = True  # set True to demo the correction loop
    if ALWAYS_RETURN_ISSUE:
        issues.append("Forced issue for testing the loop.")

    has_issues = len(issues) > 0
    feedback = {
        "has_issues": has_issues,
        "issues": issues,
        "summary": "OK to proceed" if not has_issues else "Please address issues and re-plan.",
    }
    return {"reviewer_feedback": feedback}

def supervisor_node(state: AgentState) -> Dict[str, Any]:
    print("--- NODE: Supervisor (state updater) ---")
    return {"turn_count": int(state.get("turn_count", 0)) + 1}

def router_logic(state: AgentState) -> str:
    proposal = state.get("planner_proposal")
    feedback = state.get("reviewer_feedback")
    max_turns = 6

    if state.get("turn_count", 0) >= max_turns:
        print("Supervisor: max turns reached -> END")
        return "END"

    if proposal is None:
        print("Supervisor: No proposal yet -> Planner")
        return "planner"

    if feedback is None:
        print("Supervisor: Proposal exists, no feedback -> Reviewer")
        return "reviewer"

    if feedback.get("has_issues", False):
        print("Supervisor: Issues detected -> Planner (re-plan)")
        state["reviewer_feedback"] = None  # clear before re-plan
        return "planner"

    print("Supervisor: No issues -> END")
    return "END"

def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("planner", planner_node)
    graph.add_node("reviewer", reviewer_node)
    graph.set_entry_point("supervisor")

    def _router(state: AgentState) -> str | Any:
        nxt = router_logic(state)
        return nxt if nxt in {"planner", "reviewer"} else END

    graph.add_conditional_edges(
        "supervisor",
        _router,
        {
            "planner": "planner",
            "reviewer": "reviewer",
            END: END,  # 👈 map END explicitly
        },
    )
    graph.add_edge("planner", "supervisor")
    graph.add_edge("reviewer", "supervisor")
    return graph.compile()

def main():
    initial: AgentState = {
        "title": "Edge Deployed Agent for Cabin-Assist",
        "content": "Drafting a plan for an agent that plans, tests, and self-corrects.",
        "email": "owner@example.com",
        "strict": True,
        "task": "Plan a robust, loop-capable supervisor graph using LangGraph.",
        "llm": DummyLLM(),
        "planner_proposal": None,
        "reviewer_feedback": None,
        "turn_count": 0,
    }
    app = build_graph()
    print("\n[LangGraph] Streaming updates...\n")
    for state in app.stream(initial, stream_mode="values"):
        print("— state —")
        pprint.pprint(
            {k: state.get(k) for k in ("turn_count", "planner_proposal", "reviewer_feedback")},
            width=100
        )
    print("\n[LangGraph] Done.")

if __name__ == "__main__":
    main()
