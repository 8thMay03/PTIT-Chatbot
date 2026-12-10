"""Chuyển giá trị `.env` đang có hiệu lực vào ``app_config_overrides`` để dọn `.env`.

Bảng override chỉ lưu phần khác `.env` lúc khởi động, nên xoá một dòng `.env` có giá trị khác
mặc định code thì trường đó âm thầm về mặc định. Script ghi các trường ``PERSISTED_FIELDS``
có giá trị hiệu lực khác mặc định code (và chưa có dòng DB) thành override, rồi liệt kê dòng
`.env` xoá được mà không đổi hành vi. Dòng **không** xoá được khi:

- là URL mà origin của nó đang giữ một URL khác lọt allowlist mặc định (override đã có trong
  DB, dòng sắp chuyển, hoặc hồ sơ mô hình): xoá thì ``load_overrides`` bỏ override đó và hồ sơ
  bị chặn. Script in origin còn thiếu và giá trị ``LLM_BASE_URL_ALLOWLIST`` đề xuất;
- là ``*_API_KEY`` còn làm khoá dự phòng cho hồ sơ LLM openai/gemini/azure không lưu khoá,
  hoặc (``OPENAI_API_KEY``) cho embedding openai không có khoá riêng;
- là secret mà không mã hoá được (thiếu ``CONFIG_ENCRYPTION_KEY``).

Chạy cùng môi trường với backend (trong container nếu backend chạy container) để thấy đúng
biến môi trường. Từ lúc ``--apply`` tới khi restart xong, không bấm Lưu hay Khôi phục mặc định
trên trang Cấu hình: tiến trình cũ so với `.env` cũ sẽ xoá lại các dòng vừa ghi.

Ví dụ::

    python -m scripts.materialize_env_overrides            # chạy thử: chỉ in bảng
    python -m scripts.materialize_env_overrides --apply    # ghi override vào DB
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import (
    DEFAULT_ALLOWLIST_URL_FIELDS,
    ConfigValidationError,
    Settings,
    _default_llm_url_allowlist,
    code_default,
    url_origin,
    validate_llm_url,
)
from app.core.config_crypto import encrypt_secret, is_secret_encryption_configured
from app.core.config_store import _URL_FIELDS, PERSISTED_FIELDS, SECRET_FIELDS
from app.core.model_profiles import _LLM_ENV_KEY_FALLBACK, _LLM_KEY_FIELDS
from app.db.models import AppConfigOverride, ModelProfile

WRITE = "ghi DB"
IN_DB = "đã có DB"
DEFAULT = "trùng mặc định"
LEGACY = "legacy"
SECRET_SKIPPED = "bỏ qua (thiếu khoá mã hoá)"

ALIASES = {name: info.alias for name, info in Settings.model_fields.items() if info.alias}


@dataclass
class FieldPlan:
    field: str
    alias: str
    action: str
    value: object = field(repr=False)
    removable: bool = True
    reasons: list[str] = field(default_factory=list)

    def keep(self, reason: str) -> None:
        self.removable = False
        self.reasons.append(reason)


@dataclass
class Plan:
    fields: list[FieldPlan]
    # origin còn thiếu sau khi dọn `.env` → nơi dùng URL đó.
    missing_origins: dict[str, list[str]] = field(default_factory=dict)
    suggested_allowlist: str | None = None

    @property
    def writes(self) -> list[FieldPlan]:
        return [item for item in self.fields if item.action == WRITE]

    @property
    def removable_aliases(self) -> list[str]:
        return [item.alias for item in self.fields if item.removable]


def env_snapshot(env: Settings | None = None) -> tuple[dict, set[str]]:
    """Giá trị hiệu lực từ `.env`/biến môi trường (không gồm override DB) và tên các trường được đặt."""
    env = env or Settings()
    return env.model_dump(), set(env.model_fields_set)


def _same_as_default(name: str, value: object) -> bool:
    default = code_default(name)
    # Dòng `KEY=` cho "" chứ không phải None, trừ các trường trong _blank_threshold_is_unset.
    if default is None and isinstance(value, str) and not value.strip():
        return True
    return value == default


def _classify(name: str, value: object, rows: Mapping[str, object], can_encrypt: bool) -> tuple[str, str]:
    from app.generation.confidence import effective_vector_override

    if name in rows:
        return IN_DB, "DB đã ghi đè, dòng `.env` không còn tác dụng"
    if name == "retrieval_min_bm25_score":
        return LEGACY, "gate không dùng BM25 thô"
    if name == "retrieval_min_vector_score" and value is not None and effective_vector_override(value) is None:
        return LEGACY, "0.30 cũ được coi như chưa đặt"
    if _same_as_default(name, value):
        return DEFAULT, ""
    if name in SECRET_FIELDS and not can_encrypt:
        return SECRET_SKIPPED, "thiếu CONFIG_ENCRYPTION_KEY: không ghi bản rõ vào DB"
    return WRITE, ""


def build_plan(
    values: Mapping[str, object],
    set_fields: Iterable[str],
    rows: Mapping[str, AppConfigOverride],
    profiles: Iterable[ModelProfile],
    *,
    can_encrypt: bool,
) -> Plan:
    """Tính trường cần ghi DB và dòng `.env` xoá được; không ghi gì."""
    set_fields = set(set_fields)
    profiles = list(profiles)
    rows = {key: row for key, row in rows.items() if key in PERSISTED_FIELDS}
    plans: dict[str, FieldPlan] = {}
    for name in sorted(PERSISTED_FIELDS):
        alias = ALIASES.get(name)
        if alias is None:
            continue
        action, reason = _classify(name, values[name], rows, can_encrypt)
        # Chỉ trường đặt trong `.env`/môi trường mới có dòng để xoá; trường không đặt thì
        # giá trị hiệu lực chính là mặc định code.
        if name not in set_fields and action != WRITE:
            continue
        item = FieldPlan(name, alias, action, values[name])
        if reason:
            item.reasons.append(reason)
        if action == SECRET_SKIPPED:
            item.removable = False
        plans[name] = item

    _keep_fallback_keys(plans, values, profiles)
    missing, suggested = _keep_allowlist_origins(plans, values, rows, profiles)
    return Plan(list(plans.values()), missing, suggested)


def _keep_fallback_keys(plans: dict[str, FieldPlan], values: Mapping[str, object], profiles: list[ModelProfile]) -> None:
    # Gom đủ mọi nơi còn dùng khoá (không dừng ở lý do đầu) để người dùng xử lý một lượt.
    def keep(key_field: str, reason: str) -> None:
        item = plans.get(key_field)
        if item is not None and not _same_as_default(key_field, values[key_field]):
            item.keep(reason)

    no_embedding_key = not str(values.get("embedding_api_key") or "").strip()
    for row in profiles:
        if row.encrypted_api_key is not None:
            continue
        if row.kind == "llm" and row.provider in _LLM_ENV_KEY_FALLBACK:
            keep(_LLM_KEY_FIELDS[row.provider], f"khoá dự phòng của hồ sơ LLM '{row.name}' (hồ sơ không lưu khoá)")
        if row.kind == "embedding" and row.provider == "openai" and no_embedding_key:
            keep("openai_api_key", f"khoá dự phòng của hồ sơ embedding '{row.name}' (hồ sơ không lưu khoá)")
    if str(values.get("embedding_provider") or "").lower() == "openai" and no_embedding_key:
        keep("openai_api_key", "EMBEDDING_PROVIDER=openai dùng OPENAI_API_KEY khi EMBEDDING_API_KEY trống")


def _urls_in_use(
    plans: dict[str, FieldPlan], rows: Mapping[str, AppConfigOverride], profiles: list[ModelProfile]
) -> list[tuple[str, str]]:
    """(URL, nguồn) sẽ phải qua allowlist sau khi dọn `.env`."""
    urls: list[tuple[str, str]] = []
    for key, row in rows.items():
        if key in _URL_FIELDS and row.value:
            urls.append((str(row.value), f"override DB {key}"))
    for item in plans.values():
        if item.action == WRITE and item.field in _URL_FIELDS and item.value:
            urls.append((str(item.value), f"dòng sắp chuyển {item.alias}"))
    for row in profiles:
        params = row.params or {}
        for key in ("base_url", "endpoint"):
            if params.get(key):
                urls.append((str(params[key]), f"hồ sơ {row.kind} '{row.name}'"))
    return urls


def _keep_allowlist_origins(
    plans: dict[str, FieldPlan],
    values: Mapping[str, object],
    rows: Mapping[str, AppConfigOverride],
    profiles: list[ModelProfile],
) -> tuple[dict[str, list[str]], str | None]:
    if str(values.get("llm_base_url_allowlist") or "").strip():
        # Allowlist tường minh không phụ thuộc dòng URL nào trong `.env`.
        return {}, None
    urls = _urls_in_use(plans, rows, profiles)
    # origin sẽ thiếu nếu xoá mọi dòng xoá được, gộp qua các vòng.
    missing: dict[str, list[str]] = {}
    # Giữ một dòng URL thì origin của nó quay lại allowlist; lặp tới khi ổn định.
    while True:
        after = dict(values)
        for item in plans.values():
            if item.removable and item.field in DEFAULT_ALLOWLIST_URL_FIELDS:
                after[item.field] = code_default(item.field)
        allowlist = _default_llm_url_allowlist(after)
        failing: dict[str, list[str]] = {}
        for url, source in urls:
            try:
                validate_llm_url(url, allowlist)
            except ConfigValidationError:
                failing.setdefault(url_origin(url) or url, []).append(source)
        for origin, sources in failing.items():
            missing.setdefault(origin, sources)
        changed = False
        for origin, sources in failing.items():
            for item in plans.values():
                if item.removable and item.field in DEFAULT_ALLOWLIST_URL_FIELDS and url_origin(item.value) == origin:
                    item.keep(f"origin {origin} cần cho allowlist ({'; '.join(sources)})")
                    changed = True
        if not changed:
            break
    if not missing:
        return {}, None
    origins = [url_origin(url) for url, _ in urls]
    origins += [url_origin(values.get(name)) for name in DEFAULT_ALLOWLIST_URL_FIELDS if name not in plans]
    suggested = ",".join(dict.fromkeys(origin for origin in origins if origin))
    return missing, suggested


def apply_plan(session: Session, plan: Plan, encrypt: Callable[[str], str] = encrypt_secret) -> list[str]:
    """Ghi thẳng các dòng ``WRITE`` vào bảng (không qua ``save_overrides``: hàm đó xoá dòng trùng
    `.env` của tiến trình hiện tại). Dòng đã có thì bỏ qua, nên chạy lại không ghi thêm."""
    existing = set(session.scalars(select(AppConfigOverride.key)))
    written: list[str] = []
    for item in plan.writes:
        if item.field in existing:
            continue
        if item.field in SECRET_FIELDS:
            row = AppConfigOverride(key=item.field, value=None, encrypted_value=encrypt(str(item.value)))
        else:
            row = AppConfigOverride(key=item.field, value=item.value, encrypted_value=None)
        session.add(row)
        written.append(item.field)
    session.commit()
    return written


def _display(item: FieldPlan) -> str:
    if item.field in SECRET_FIELDS:
        return "(secret)"
    return repr(item.value)


def format_plan(plan: Plan) -> str:
    lines = ["ALIAS | giá trị | hành động | xoá được? | lý do"]
    for item in plan.fields:
        removable = "có" if item.removable else "KHÔNG"
        lines.append(f"{item.alias} | {_display(item)} | {item.action} | {removable} | {'; '.join(item.reasons)}")
    lines.append("")
    if plan.missing_origins:
        lines.append("Origin sẽ rơi khỏi allowlist mặc định nếu xoá dòng URL tương ứng:")
        for origin, sources in plan.missing_origins.items():
            lines.append(f"  {origin}: {'; '.join(sources)}")
        lines.append("Thêm vào .env để xoá được các dòng URL đó (gồm mọi origin đang dùng), rồi chạy lại:")
        lines.append(f"  LLM_BASE_URL_ALLOWLIST={plan.suggested_allowlist}")
        lines.append("")
    removable = plan.removable_aliases
    lines.append("Dòng .env xoá được sau khi --apply: " + (", ".join(removable) if removable else "(không có)"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="ghi override vào DB (mặc định chỉ chạy thử)")
    args = parser.parse_args(argv)

    from app.core import config_store

    values, set_fields = env_snapshot()
    with config_store.SessionLocal() as session:
        rows = {row.key: row for row in session.scalars(select(AppConfigOverride))}
        profiles = list(session.scalars(select(ModelProfile)))
        plan = build_plan(values, set_fields, rows, profiles, can_encrypt=is_secret_encryption_configured())
        print(format_plan(plan))
        if not args.apply:
            print(f"\nChạy thử: {len(plan.writes)} trường sẽ được ghi. Thêm --apply để ghi.")
            return 0
        written = apply_plan(session, plan)
    print(f"\nĐã ghi {len(written)} trường: {', '.join(written) if written else '(không có)'}.")
    if written:
        print("Restart backend sau khi xoá dòng .env; trước đó đừng bấm Lưu/Khôi phục trên trang Cấu hình.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
