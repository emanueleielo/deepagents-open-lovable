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


def test_model_spec_defaults_to_anthropic():
    from langchain_anthropic import ChatAnthropic

    from src.agent import build_model

    for spec in ("claude-sonnet-4-5-20250929", "anthropic:claude-sonnet-4-5-20250929"):
        model = build_model(spec)
        assert isinstance(model, ChatAnthropic)
        assert model.model == "claude-sonnet-4-5-20250929"
        assert model.max_tokens == 20000


def test_model_spec_honours_other_providers(monkeypatch):
    import sys

    # src/__init__.py re-exports the compiled graph as `src.agent`, which
    # shadows the module attribute; fetch the module itself.
    agent_module = sys.modules["src.agent"]
    seen = {}

    def fake_init_chat_model(spec, **kwargs):
        seen["spec"] = spec
        return object()

    monkeypatch.setattr(agent_module, "init_chat_model", fake_init_chat_model)
    agent_module.build_model("openai:gpt-4o")
    # Previously the provider was stripped and "gpt-4o" was sent to Anthropic.
    assert seen["spec"] == "openai:gpt-4o"
