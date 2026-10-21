"""Sub-agent wiring."""

from src.subagents import DESIGNER_SUBAGENT, IMAGE_RESEARCHER_SUBAGENT


def test_image_researcher_has_the_tools_its_prompt_requires():
    names = {t.name for t in IMAGE_RESEARCHER_SUBAGENT["tools"]}
    assert {"web_search", "fetch_url", "http_request"} <= names


def test_designer_stays_tool_free():
    assert DESIGNER_SUBAGENT["tools"] == []
