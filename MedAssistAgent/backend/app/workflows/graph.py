"""LangGraph workflow:

START -> input_guardrail -(reject)-> reject -> END
      -> gateway -> supervisor -> data -> research -> domain -> reasoning -> risk -> validation
      -(valid)-> communication -> output_guardrail -(pass)-> human_review_gate -> END
      -(invalid, attempts left)-> regenerate -> reasoning ...
      -(invalid / failure / guardrail fail)-> escalate -> END
Conditional edges exist only where the path genuinely differs.
"""
from typing import Any, Callable

from langgraph.graph import END, START, StateGraph

from app.workflows.nodes import WorkflowDeps, WorkflowNodes
from app.workflows.routing import make_routers
from app.workflows.state import MedAssistState


def build_graph(deps: WorkflowDeps):
    n = WorkflowNodes(deps)
    after_input, after_agent, after_validation, after_output = make_routers(deps.supervisor)
    g = StateGraph(MedAssistState)
    for name, fn in [
        ("input_guardrail", n.input_guardrail), ("gateway", n.gateway), ("supervisor", n.supervisor),
        ("data", n.data), ("research", n.research), ("domain", n.domain), ("reasoning", n.reasoning),
        ("risk", n.risk), ("validation", n.validation), ("regenerate", n.regenerate),
        ("communication", n.communication), ("output_guardrail", n.output_guardrail),
        ("human_review_gate", n.human_review_gate), ("reject", n.reject), ("escalate", n.escalate),
    ]:
        g.add_node(name, fn)

    g.add_edge(START, "input_guardrail")
    g.add_conditional_edges("input_guardrail", after_input, {"continue": "gateway", "reject": "reject"})
    g.add_conditional_edges("gateway", after_agent, {"continue": "supervisor", "escalate": "escalate"})
    g.add_edge("supervisor", "data")
    g.add_conditional_edges("data", after_agent, {"continue": "research", "escalate": "escalate"})
    # Retrieval failure degrades to empty evidence inside the agent; any OTHER failure (e.g. a budget stop) escalates cleanly.
    g.add_conditional_edges("research", after_agent, {"continue": "domain", "escalate": "escalate"})
    g.add_conditional_edges("domain", after_agent, {"continue": "reasoning", "escalate": "escalate"})
    g.add_conditional_edges("reasoning", after_agent, {"continue": "risk", "escalate": "escalate"})
    g.add_edge("risk", "validation")
    g.add_conditional_edges("validation", after_validation, {"communicate": "communication", "regenerate": "regenerate", "escalate": "escalate"})
    g.add_edge("regenerate", "reasoning")
    g.add_conditional_edges("communication", after_agent, {"continue": "output_guardrail", "escalate": "escalate"})
    g.add_conditional_edges("output_guardrail", after_output, {"review": "human_review_gate", "escalate": "escalate"})
    g.add_edge("human_review_gate", END)
    g.add_edge("reject", END)
    g.add_edge("escalate", END)
    return g.compile()


def make_runner(deps: WorkflowDeps) -> Callable[[dict[str, Any]], dict[str, Any]]:
    graph = build_graph(deps)
    return lambda initial: graph.invoke(initial)
