"""npm runs model-written code: it must not see secrets or run install scripts."""

import subprocess
from types import SimpleNamespace

from src import tools


def test_subprocess_env_drops_secrets(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-secret")
    monkeypatch.setenv("LANGSMITH_API_KEY", "ls-secret")
    monkeypatch.setenv("PATH", "/usr/bin")
    monkeypatch.setenv("npm_config_registry", "https://registry.example")

    env = tools._subprocess_env(CI="true")

    assert "ANTHROPIC_API_KEY" not in env
    assert "TAVILY_API_KEY" not in env
    assert "LANGSMITH_API_KEY" not in env
    assert env["PATH"] == "/usr/bin"
    assert env["npm_config_registry"] == "https://registry.example"
    assert env["CI"] == "true"


def test_build_app_installs_without_scripts_and_secrets(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret")
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(tools.subprocess, "run", fake_run)
    runtime = SimpleNamespace(
        state={"files": {"/app/package.json": {"content": "{}", "encoding": "utf-8"}}}
    )

    result = tools._build_app_impl(runtime)

    assert result["success"] is True
    install_cmd, install_kwargs = calls[0]
    assert install_cmd[:2] == ["npm", "install"]
    assert "--ignore-scripts" in install_cmd
    for _, kwargs in calls:
        assert "env" in kwargs
        assert "ANTHROPIC_API_KEY" not in kwargs["env"]
