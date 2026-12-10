"""docs/configuration.md phải liệt kê đủ biến của ``Settings`` với mặc định đúng như code.

``.env.example`` chỉ giữ biến cần đặt để chạy; mọi biến còn lại chỉ được mô tả trong tài liệu,
nên tài liệu lệch code thì người dùng không còn chỗ nào khác để tra.
"""

from __future__ import annotations

import re

import pytest

from app.core.config import PROJECT_ROOT, Settings

DOC_PATH = PROJECT_ROOT / "docs" / "configuration.md"
ROW = re.compile(r"^\| `([A-Z][A-Z0-9_]*)` \| (?:`([^`]*)`|\(trống\)) \|")
ALIASES = {info.alias: name for name, info in Settings.model_fields.items() if info.alias}


def _documented_defaults() -> dict[str, str | None]:
    rows: dict[str, str | None] = {}
    for line in DOC_PATH.read_text(encoding="utf-8").splitlines():
        match = ROW.match(line)
        if match:
            alias, default = match.groups()
            assert alias not in rows, f"{alias} được mô tả hai lần"
            rows[alias] = default
    return rows


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for alias in ALIASES:
        monkeypatch.delenv(alias, raising=False)


def test_every_setting_is_documented() -> None:
    missing = sorted(set(ALIASES) - set(_documented_defaults()))
    assert not missing, f"Thiếu trong docs/configuration.md: {missing}"


def test_documented_defaults_match_code(clean_env: None) -> None:
    defaults = Settings(_env_file=None)
    for alias, documented in _documented_defaults().items():
        name = ALIASES.get(alias)
        if name is None:
            continue  # biến docker-compose / shell, không thuộc Settings
        if documented is None:
            assert Settings.model_fields[name].default in (None, ""), f"{alias}: mặc định không trống"
            continue
        parsed = Settings(_env_file=None, **{alias: documented})
        assert getattr(parsed, name) == getattr(defaults, name), alias


def test_env_example_only_lists_known_variables() -> None:
    documented = set(_documented_defaults())
    keys = [
        line.split("=", 1)[0]
        for line in (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and "=" in line
    ]
    assert keys and set(keys) <= documented, sorted(set(keys) - documented)
