"""LangGraph maintenance investigation agent."""

from importlib import import_module

_EXPORTS = {
    "AgentRoute": "state",
    "AgentState": "state",
    "AgentStatus": "state",
    "InvestigationToolDependencies": "tool_adapters",
    "bind_diagnosis_output": "synthesis",
    "bind_investigation_tools": "tool_binding",
    "build_agent_graph": "graph",
    "build_investigation_tools": "tool_adapters",
    "build_state_flow": "graph",
    "collect_tool_evidence": "evidence",
    "create_initial_state": "state",
    "evaluate_evidence_coverage": "policy",
    "enforce_grounded_diagnosis": "grounding",
}
__all__ = list(_EXPORTS)


def __getattr__(name: str):
    if name not in _EXPORTS:
        raise AttributeError(name)
    value = getattr(import_module(f".{_EXPORTS[name]}", __name__), name)
    globals()[name] = value
    return value
