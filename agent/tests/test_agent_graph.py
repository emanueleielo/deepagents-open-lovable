"""Smoke tests: the LangGraph entry point loads with the pinned dependencies."""

from src.agent import create_frontend_agent


def _tool_names(graph) -> set[str]:
    return set(graph.nodes["tools"].bound._tools_by_name)


def test_graph_builds_with_custom_tools():
    graph = create_frontend_agent()
    names = _tool_names(graph)
    assert {"http_request", "web_search", "fetch_url", "build_app"} <= names
    # Built-in deepagents filesystem + subagent tools are wired in as well.
    assert {"write_file", "read_file", "task"} <= names
