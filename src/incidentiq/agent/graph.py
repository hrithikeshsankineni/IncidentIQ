"""LangGraph-based investigation agent — powered by Groq (free tier)."""

from __future__ import annotations

from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_groq import ChatGroq
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from incidentiq.agent.prompts import SYSTEM_PROMPT
from incidentiq.agent.tools import get_investigation_tools
from incidentiq.core.config import get_settings
from incidentiq.core.logging import get_logger

logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Graph state
# ---------------------------------------------------------------------------


class InvestigationState(TypedDict):
    incident_id: str
    incident_title: str
    incident_description: str
    incident_severity: str
    messages: Annotated[list[BaseMessage], add_messages]
    step_count: int
    max_steps: int
    evidence_collected: list[dict[str, Any]]
    hypotheses: list[dict[str, Any]]
    concluded: bool


# ---------------------------------------------------------------------------
# LLM factory
# ---------------------------------------------------------------------------


def _build_llm() -> ChatGroq:
    settings = get_settings()
    return ChatGroq(
        model=settings.groq_model,
        temperature=settings.agent_temperature,
        api_key=settings.groq_api_key,
        # Groq is very fast — no need to tune max_tokens aggressively
        max_tokens=4096,
    )


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------


def agent_node(state: InvestigationState) -> dict[str, Any]:
    """Core reasoning node — Groq LLM decides next action or concludes."""
    llm = _build_llm()
    tools = get_investigation_tools()
    llm_with_tools = llm.bind_tools(tools)

    if not state["messages"]:
        # First call — inject system prompt + incident context
        initial_msg = HumanMessage(
            content=(
                f"{SYSTEM_PROMPT}\n\n"
                f"**Incident:** {state['incident_title']}\n"
                f"**Severity:** {state['incident_severity']}\n"
                f"**Description:** {state['incident_description']}\n\n"
                "Begin your investigation. What is your first observation and action?"
            )
        )
        messages = [initial_msg]
    else:
        messages = state["messages"]

    response = llm_with_tools.invoke(messages)
    logger.debug(
        "agent_step",
        incident_id=state["incident_id"],
        step=state["step_count"],
        tool_calls=len(response.tool_calls) if hasattr(response, "tool_calls") else 0,
    )
    return {
        "messages": [response],
        "step_count": state["step_count"] + 1,
    }


def should_continue(state: InvestigationState) -> str:
    """Routing: tool calls → tools node, otherwise → end."""
    if state["step_count"] >= state["max_steps"]:
        logger.info("agent_max_steps_reached", incident_id=state["incident_id"])
        return str(END)

    last_message = state["messages"][-1]
    if isinstance(last_message, AIMessage) and last_message.tool_calls:
        return "tools"
    return str(END)


# ---------------------------------------------------------------------------
# Graph assembly
# ---------------------------------------------------------------------------


def build_investigation_graph() -> Any:
    tools = get_investigation_tools()
    tool_node = ToolNode(tools)

    graph: StateGraph = StateGraph(InvestigationState)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", tool_node)

    graph.set_entry_point("agent")
    graph.add_conditional_edges("agent", should_continue, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")

    return graph.compile()


# Compiled graph singleton — built once per process
_graph: Any = None


def get_investigation_graph() -> Any:
    global _graph
    if _graph is None:
        _graph = build_investigation_graph()
    return _graph
