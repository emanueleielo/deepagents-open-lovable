"""Frontend Agent factory."""

import os
from pathlib import Path

from deepagents import create_deep_agent
from deepagents.backends import StateBackend
from langchain.agents.middleware import ModelCallLimitMiddleware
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
# Model calls allowed per run (MAX_MODEL_CALLS_PER_RUN). Matches the GUI's
# default recursion limit of 300 steps (~2 steps per model call).
DEFAULT_MAX_MODEL_CALLS_PER_RUN = 150


def max_model_calls_per_run() -> int:
    """Per-run model-call budget from MAX_MODEL_CALLS_PER_RUN (default 150).

    The run's recursion_limit is chosen by the client (and the LangGraph
    server defaults it to 10011), so it is not a server-side bound on how
    much a looping agent can spend. This budget is.
    """
    raw = os.environ.get("MAX_MODEL_CALLS_PER_RUN", "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_MODEL_CALLS_PER_RUN
    return value if value > 0 else DEFAULT_MAX_MODEL_CALLS_PER_RUN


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
        # Ends the run with a message once the budget is used up.
        ModelCallLimitMiddleware(run_limit=max_model_calls_per_run(), exit_behavior="end"),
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
