"""The agent stops a run after MAX_MODEL_CALLS_PER_RUN model calls."""

import sys

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult


class LoopingModel(BaseChatModel):
    """Always asks for another tool call, like an agent stuck in a loop."""

    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "looping-fake"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.calls += 1
        message = AIMessage(
            content="",
            tool_calls=[{"name": "write_todos", "args": {"todos": []}, "id": f"call_{self.calls}"}],
        )
        return ChatResult(generations=[ChatGeneration(message=message)])


@pytest.fixture
def agent_module():
    # src/__init__.py re-exports the compiled graph as `src.agent`.
    return sys.modules["src.agent"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, 150), ("", 150), ("abc", 150), ("0", 150), ("-3", 150), ("40", 40), (" 7 ", 7)],
)
def test_budget_from_env(monkeypatch, agent_module, raw, expected):
    if raw is None:
        monkeypatch.delenv("MAX_MODEL_CALLS_PER_RUN", raising=False)
    else:
        monkeypatch.setenv("MAX_MODEL_CALLS_PER_RUN", raw)
    assert agent_module.max_model_calls_per_run() == expected


def test_looping_run_ends_at_budget(monkeypatch, agent_module):
    model = LoopingModel()
    monkeypatch.setattr(agent_module, "build_model", lambda spec: model)
    monkeypatch.setenv("MAX_MODEL_CALLS_PER_RUN", "3")

    graph = agent_module.create_frontend_agent()
    # A client-chosen recursion limit far above the budget does not matter.
    result = graph.invoke(
        {"messages": [{"role": "user", "content": "build an app"}]},
        {"recursion_limit": 10_000},
    )

    assert model.calls == 3
    assert "limit" in result["messages"][-1].content.lower()
