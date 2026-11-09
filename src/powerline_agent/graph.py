"""Connects the workflow steps into one LangGraph. The steps themselves are in steps.py."""

from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy
from openai import APIConnectionError, AsyncOpenAI, InternalServerError, RateLimitError

from .schemas import AgentState, RunSettings
from .steps import (
    ask_astra,
    detect_components,
    export_labels,
    finish_image,
    prepare_run,
    run_tool,
    start_image,
)

TEMPORARY_API_ERRORS = (APIConnectionError, RateLimitError, InternalServerError)


def follow_next_step(state: AgentState) -> str:
    return state["next_step"]


def build_graph(
    settings: RunSettings, client: AsyncOpenAI | None, detector: Any, checkpointer: Any
):
    """
    setup -> select_image -> detect -> agent <-> tools -> finish_image -> next image
    After the last image: export.
    """
    retry = RetryPolicy(max_attempts=settings.transport_retries + 1, retry_on=TEMPORARY_API_ERRORS)

    graph = StateGraph(AgentState)
    graph.add_node("setup", partial(prepare_run, settings))
    graph.add_node("select_image", partial(start_image, settings))
    graph.add_node("detect", partial(detect_components, settings, detector))
    graph.add_node("agent", partial(ask_astra, settings, client), retry_policy=retry)
    graph.add_node("tools", partial(run_tool, settings))
    graph.add_node("finish_image", partial(finish_image, settings))
    graph.add_node("export", partial(export_labels, settings))

    graph.add_edge(START, "setup")
    graph.add_edge("setup", "select_image")
    graph.add_conditional_edges("select_image", follow_next_step, ["detect", "finish_image"])
    graph.add_edge("detect", "agent")
    graph.add_conditional_edges("agent", follow_next_step, ["tools", "finish_image"])
    graph.add_conditional_edges("tools", follow_next_step, ["agent", "finish_image"])
    graph.add_conditional_edges("finish_image", follow_next_step, ["select_image", "export"])
    graph.add_edge("export", END)
    return graph.compile(checkpointer=checkpointer)
