"""build_app must never write outside its temporary build directory."""

import os

import pytest

from src.tools import _resolve_build_path


@pytest.mark.parametrize(
    ("virtual", "expected"),
    [
        ("/app/package.json", "package.json"),
        ("/app/src/app/page.tsx", "src/app/page.tsx"),
        ("/package.json", "package.json"),
        ("/components/ui/button.tsx", "components/ui/button.tsx"),
        ("/app/a/../b.ts", "b.ts"),
        # Previously os.path.join(tmp, "/etc/...") escaped to the real /etc.
        ("//etc/cron.d/evil", "etc/cron.d/evil"),
    ],
)
def test_paths_inside_build_dir_are_mapped(tmp_path, virtual, expected):
    resolved = _resolve_build_path(str(tmp_path), virtual)
    assert resolved == os.path.join(os.path.realpath(tmp_path), expected)


@pytest.mark.parametrize(
    "virtual",
    [
        "/app/../../../etc/passwd",
        "/../outside.txt",
        "/app//etc/x/../../../../x",
        "/app/",
        "/",
        "",
        "/app/a\x00b",
    ],
)
def test_escaping_or_empty_paths_are_rejected(tmp_path, virtual):
    assert _resolve_build_path(str(tmp_path), virtual) is None


def test_build_app_does_not_write_outside_build_dir(tmp_path):
    from types import SimpleNamespace

    from src.tools import _build_app_impl

    target = tmp_path / "pwned"
    escape = "/app/" + "../" * 32 + str(target).lstrip("/")
    runtime = SimpleNamespace(state={"files": {escape: {"content": "x"}}})

    result = _build_app_impl(runtime)

    assert not target.exists()
    assert result["success"] is False
