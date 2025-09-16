"""
Part 3: Stateful Agent Graph — Supervisor Pattern with LangGraph
- Implements AgentState (TypedDict)
- Planner and Reviewer as nodes
- Supervisor node + routing logic
- Graph assembly with conditional edges
- .stream() run with a demo task
- Test toggle to force reviewer issues (to observe loopback)

How to run:
    python part3_stateful_agent_graph.py

If 'langgraph' is not installed, the script falls back to a tiny simulator
so you can still generate outputs for screenshots.
"""

from __future__ import annotations
from typing import TypedDict, Dict, Any, List, Optional
import copy
import pprint

# -----------------------------
# Step 2: Agent State (TypedDict)
# -----------------------------
class AgentState(TypedDict, total=False):
    # Inputs (example)
    title: str
    content: str
    email: str
    strict: bool
    task: str

    # Shared tools / objects
    llm: Any

    # Working memory between agents
    planner_proposal: Dict[str, Any]
    reviewer_feedback: Dict[str, Any]

    # Safety
    turn_count: int


# -----------------------------
# Tiny "LLM" stub so this runs offline
# -----------------------------
class DummyLLM:
    """
    A deterministic stub that 'plans' from task inputs.
    Replace with your real LLM (e.g., OpenAI) if desired.
    """

    def plan(self, title: str, content: str, email: str, strict: bool, task: str) -> Dict[str, Any]:
        # Build a predictable, JSON-like "proposal"
        outline = [
            f"Define scope for: {title}",
            "Gather requirements from user email (synthetic step, no real send)",
            "Draft initial plan and success criteria",
        ]
        steps = [
            {"step": 1, "action": "Clarify requirements", "owner": email},
            {"step": 2, "action": "Produce outline & milestones", "owner": "planner@agent"},
            {"step": 3, "action": "Review against constraints", "owner": "reviewer@agent"},
        ]
        return {
            "title": title or "(untitled)",
            "assumptions": ["Timeboxed to 1 sprint", "Single reviewer"],
            "outline": outline,
            "steps": steps,
            "strict_mode": strict,
            "task_summary": task[:200],
        }


# -----------------------------
# Step 3: Agent Nodes
# Each node takes state: AgentState and returns partial updates
# -----------------------------
def planner_node(state: AgentState) -> Dict[str, Any]:
    print("--- NODE: Planner ---")
    llm: Optional[DummyLLM] = state.get("llm")
    if llm is None:
        raise ValueError("Missing 'llm' in state.")
    proposal = llm.plan(
        state.get("title", ""),
        state.get("content", ""),
        state.get("email", "unknown@example.com"),
        state.get("strict", False),
        state.get("task", ""),
    )
    return {"planner_proposal": proposal}


def reviewer_node(state: AgentState) -> Dict[str, Any]:
    print("--- NODE: Reviewer ---")
    proposal = state.get("planner_proposal") or {}
    strict = bool(state.get("strict", False))

    issues: List[str] = []

    # Basic structural checks (demonstrates 'strict' behavior)
    outline = proposal.get("outline", [])
    steps = proposal.get("steps", [])
    title = proposal.get("title", "")

    if not title or title.strip() == "(untitled)":
        issues.append("Title is missing or placeholder.")

    if len(outline) < (2 if strict else 1):
        issues.append(f"Outline too short (len={len(outline)}).")

    if len(steps) < (3 if strict else 1):
        issues.append(f"Not enough steps (len={len(steps)}).")

    # Email sanity check
    owner_emails = [s.get("owner", "") for s in steps if isinstance(s, dict)]
    if strict and not any("@" in e for e in owner_emails):
        issues.append("No step has a realistic email owner in strict mode.")

    # OPTIONAL: toggle for testing the correction loop
    ALWAYS_RETURN_ISSUE = False  # set to True to force loop (Step 6 suggestion)
    if ALWAYS_RETURN_ISSUE:
        issues.append("Forced issue for testing the loop.")

    has_issues = len(issues) > 0
    feedback = {
        "has_issues": has_issues,
        "issues": issues,
        "summary": "OK to proceed" if not has_issues else "Please address issues and re-plan.",
    }
    return {"reviewer_feedback": feedback}


# -----------------------------
# Step 4: Supervisor node & router
# - supervisor_node: only updates state (e.g., turn counter)
# - router_logic: returns "planner", "reviewer", or END
# -----------------------------
def supervisor_node(state: AgentState) -> Dict[str, Any]:
    print("--- NODE: Supervisor (state updater) ---")
    turn = int(state.get("turn_count", 0)) + 1
    return {"turn_count": turn}


def router_logic(state: AgentState) -> str:
    """
    Decide the next hop based on current state.
    Flow per assignment:
      if no proposal -> planner
      else -> reviewer
      reviewer: if issues -> planner else -> END
    We'll encode this with a small state machine driven by flags.
    """
    proposal = state.get("planner_proposal")
    feedback = state.get("reviewer_feedback")
    max_turns = 6  # safety

    if state.get("turn_count", 0) >= max_turns:
        print("Supervisor: max turns reached -> END")
        return "END"

    if proposal is None:
        print("Supervisor: No proposal yet -> Planner")
        return "planner"

    # We have a proposal. If no feedback yet, go to reviewer.
    if feedback is None:
        print("Supervisor: Proposal exists, no feedback -> Reviewer")
        return "reviewer"

    # We have feedback: route by issues
    if feedback.get("has_issues", False):
        print("Supervisor: Issues detected -> Planner (re-plan)")
        # Clear feedback so the next reviewer run is on the new plan
        state["reviewer_feedback"] = None  # type: ignore
        return "planner"

    print("Supervisor: No issues -> END")
    return "END"


# -----------------------------
# Step 5: Assemble the graph
# -----------------------------
def build_graph_with_langgraph():
    """
    Build the actual LangGraph graph if the library is available.
    """
    from langgraph.graph import StateGraph, END  # type: ignore

    graph = StateGraph(AgentState)

    # Register nodes
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("planner", planner_node)
    graph.add_node("reviewer", reviewer_node)

    # Start at supervisor
    graph.set_entry_point("supervisor")

    # From supervisor, route conditionally
    def _router(state: AgentState) -> str:
        nxt = router_logic(state)
        return nxt if nxt in {"planner", "reviewer"} else END

    graph.add_conditional_edges("supervisor", _router, {
        "planner": "planner",
        "reviewer": "reviewer",
    })

    # After planner, go back to supervisor
    graph.add_edge("planner", "supervisor")
    # After reviewer, go back to supervisor (which may END)
    graph.add_edge("reviewer", "supervisor")

    app = graph.compile()
    return app


# -----------------------------
# Fallback mini-simulator (if LangGraph not installed)
# -----------------------------
def run_fallback_simulator(initial_state: AgentState):
    """
    Simulate the same routing without LangGraph so you can still
    generate outputs for your PDF if the package isn't available.
    """
    print("\n[Fallback Simulator] LangGraph not found — simulating flow.\n")
    state: AgentState = copy.deepcopy(initial_state)

    def dump(label: str, st: AgentState):
        print(f"\n== {label} ==")
        # Pretty-print only a subset to keep output readable
        show = {
            k: v for k, v in st.items()
            if k in ("turn_count", "planner_proposal", "reviewer_feedback")
        }
        pprint.pprint(show, width=100)

    # Supervisor as entry
    updates = supervisor_node(state)
    state.update(updates)  # type: ignore[arg-type]
    dump("After Supervisor", state)

    while True:
        hop = router_logic(state)
        if hop == "END":
            print("\nReached END.")
            break

        if hop == "planner":
            updates = planner_node(state)
            state.update(updates)
            dump("After Planner", state)

        elif hop == "reviewer":
            updates = reviewer_node(state)
            state.update(updates)
            dump("After Reviewer", state)

        # back through supervisor each time
        updates = supervisor_node(state)
        state.update(updates)
        dump("After Supervisor", state)


# -----------------------------
# Step 6: Run & Test (.stream())
# -----------------------------
def main():
    # Initial state (example values)
    initial: AgentState = {
        "title": "Edge Deployed Agent for Cabin-Assist",
        "content": "Drafting a plan for an agent that plans, tests, and self-corrects.",
        "email": "owner@example.com",
        "strict": True,  # turn to False to relax checks
        "task": "Plan a robust, loop-capable supervisor graph using LangGraph.",
        "llm": DummyLLM(),
        "planner_proposal": {},       # filled by planner_node
        "reviewer_feedback": {},      # filled by reviewer_node
        "turn_count": 0,
    }

    # Try to run with LangGraph; if unavailable, use fallback
    try:
        app = build_graph_with_langgraph()
        print("\n[LangGraph] Streaming updates...\n")
        # app.stream yields state updates over time; we print a compact subset per chunk
        for event in app.stream(initial):
            # event is a dict of partial updates; we fold them into a local view for printing
            print("— stream event —")
            pprint.pprint(
                {k: v for k, v in event.items() if k in ("planner_proposal", "reviewer_feedback", "turn_count")},
                width=100
            )
        print("\n[LangGraph] Done.")
    except Exception as e:
        # If import or runtime fails, simulate the logic so you still have output for screenshots
        print(f"[LangGraph unavailable or failed: {e}]")
        run_fallback_simulator(initial)


if __name__ == "__main__":
    main()
