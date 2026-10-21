"""build_app must materialise state files byte-for-byte."""

import base64

from src.tools import _file_data_to_bytes


def test_current_filedata_string_content_is_kept_verbatim():
    data = {"content": "line1\nline2\n", "encoding": "utf-8"}
    assert _file_data_to_bytes(data) == b"line1\nline2\n"


def test_legacy_list_of_lines_is_joined():
    assert _file_data_to_bytes({"content": ["a", "b"]}) == b"a\nb"


def test_base64_content_is_decoded():
    raw = b"\x89PNG\r\n\x1a\n\x00"
    data = {"content": base64.b64encode(raw).decode(), "encoding": "base64"}
    assert _file_data_to_bytes(data) == raw


def test_bare_string_and_garbage():
    assert _file_data_to_bytes("x") == b"x"
    assert _file_data_to_bytes(42) is None
    assert _file_data_to_bytes({"content": "!!", "encoding": "base64"}) is None
