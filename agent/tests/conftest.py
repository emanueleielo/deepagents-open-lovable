"""Shared pytest setup for the agent tests."""

import os

# The graph is built at import time (langgraph.json entry point) and
# ChatAnthropic requires a key to be present; no request is ever sent.
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-test-dummy")
