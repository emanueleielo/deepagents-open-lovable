"""Frontend Agent factory."""

import os
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from src.prompts import SYSTEM_PROMPT
from src.skills import SkillsMiddleware
from src.subagents import SUBAGENTS
from src.tools import build_app, fetch_url, http_request, web_search

# Skills directory path
SKILLS_DIR = Path(__file__).parent.parent / "skills"
ASSISTANT_ID = "frontend-agent"
DEFAULT_MODEL = "anthropic:claude-sonnet-4-5-20250929"


def build_model(spec: str) -> BaseChatModel:
    """Build the chat model from a "provider:model" spec (MODEL env var).

    A bare model name is treated as Anthropic. Other providers need their
    LangChain integration installed (e.g. langchain-openai for "openai:").
    """
    spec = spec.strip()
    if ":" not in spec:
        spec = f"anthropic:{spec}"
    return init_chat_model(spec, max_tokens=20000)


def create_frontend_agent():
    """Create frontend development agent with StateBackend.

    All files stored in LangGraph state and streamed to UI.
    File organization by path convention:
    - /memory/* → Agent memory files (shown in memory panel)
    - Everything else → App/code files (shown in filesystem panel)

    No persistent filesystem - everything is per-session and virtual.
    """
    tools = [http_request, web_search, fetch_url, build_app]

    # Single StateBackend - paths are preserved as-is.
    # deepagents >= 0.7 takes a backend instance (factories were removed).
    backend = StateBackend()

    middleware = [
        SkillsMiddleware(
            skills_dir=SKILLS_DIR,
            assistant_id=ASSISTANT_ID,
            auto_inject_skills=["frontend-design"],  # Always inject this skill
        ),
    ]

    model = build_model(os.environ.get("MODEL", DEFAULT_MODEL))

    return create_deep_agent(
        model=model,
        system_prompt=SYSTEM_PROMPT,
        tools=tools,
        middleware=middleware,
        backend=backend,
        subagents=SUBAGENTS,
    )


# Entry point for langgraph.json
agent = create_frontend_agent()
