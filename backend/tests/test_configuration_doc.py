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


# ==========================================
# Cột Admin: tab chỉnh từng biến
# ==========================================
ADMIN_ROW = re.compile(r"^\| `([A-Z][A-Z0-9_]*)` \| [^|]+ \| ([^|]*) \|")
ADMIN_TABS = {"Mô hình", "Chatbot", "Tham số"}
ADMIN_VALUES = ADMIN_TABS | {"chỉ đọc", "API (cũ)", ""}
# Vẫn lưu được qua PUT /api/config để tương thích nhưng không có ô trên giao diện.
API_ONLY_FIELDS = frozenset({"retrieval_min_bm25_score"})


def _documented_admin() -> dict[str, str]:
    """Cột Admin theo trường Settings; bỏ biến docker-compose/shell (bảng 3 cột hoặc không thuộc Settings)."""
    rows: dict[str, str] = {}
    for line in DOC_PATH.read_text(encoding="utf-8").splitlines():
        match = ADMIN_ROW.match(line)
        if match and match.group(1) in ALIASES:
            rows[ALIASES[match.group(1)]] = match.group(2).strip()
    return rows


def test_admin_column_uses_known_values() -> None:
    unknown = {name: value for name, value in _documented_admin().items() if value not in ADMIN_VALUES}
    assert not unknown, unknown


def test_admin_tabs_match_persisted_fields() -> None:
    from app.core.config_store import PERSISTED_FIELDS

    admin = _documented_admin()
    on_tab = {name for name, value in admin.items() if value in ADMIN_TABS}
    expected = (PERSISTED_FIELDS - API_ONLY_FIELDS) & set(admin)
    assert on_tab == expected, {"thiếu tab": sorted(expected - on_tab), "thừa tab": sorted(on_tab - expected)}
    assert {name for name, value in admin.items() if value == "API (cũ)"} == API_ONLY_FIELDS & set(admin)
    read_only = {name for name, value in admin.items() if value == "chỉ đọc"}
    assert not read_only & PERSISTED_FIELDS, sorted(read_only & PERSISTED_FIELDS)


def test_tuning_tab_column_matches_tuning_fields() -> None:
    from app.api.schemas import ExperimentConfigPayload
    from app.core.config import TUNING_FIELDS

    admin = _documented_admin()
    assert {name for name, value in admin.items() if value == "Tham số"} == set(TUNING_FIELDS.values())
    assert {name for name, value in admin.items() if value == "Chatbot"} == set(ExperimentConfigPayload.model_fields)
