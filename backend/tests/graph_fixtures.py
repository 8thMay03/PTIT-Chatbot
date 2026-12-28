"""Dữ liệu và Neo4j dùng chung cho các test đồ thị tri thức."""

from __future__ import annotations

import os
import re

import pytest

from app.graph.client import GraphClient
from app.graph.curriculum_store import SCHEMA, SourceChunk, SourceDocument

MARKDOWN = """# Chương trình đào tạo: X

## Giới thiệu

- Không phải học phần (3 tín chỉ)

## Cấu trúc chương trình

### Chuyên ngành An ninh mạng

#### Học kỳ 1

- Giải tích 1 (3 tín chỉ)
- Giáo dục quốc phòng (7.5 tín chỉ)

#### Học kỳ 2

- Toán rời rạc 2 (3 tín chỉ)
- Học phần tự chọn 1 (3 tín chỉ)
- **Các học phần tự chọn:**
  - Lập trình web (3 tín chỉ)

### Chuyên ngành: Chuyên ngành Điều tra số

#### Học kỳ 1

- Giải tích 1 (3 tín chỉ)

#### Học kỳ 2

- Pháp chứng số (2 tín chỉ)
- Nghiên cứu người chơi

## Cơ hội việc làm

- Kỹ sư (4 tín chỉ)
"""

SINGLE_BLOCK = """# Chương trình đào tạo: Y

## Cấu trúc chương trình

### Bắt buộc chung

#### Học kỳ 1

- Giải tích 1 (3 tín chỉ)
- Kinh tế vĩ mô (3 tín chỉ)
"""


def make_source(
    text: str, document_id: str = "d1", file_name: str = "ctdt.md", prefix: str = "doan"
) -> SourceDocument:
    """Tài liệu với mỗi học kỳ một đoạn, như bộ chia đoạn theo mục."""
    chunks: list[SourceChunk] = []
    block = ""
    for match in re.finditer(r"^### ([^\n]+)$|^#### (Học kỳ \d+)\n(.*?)(?=^##|\Z)", text, re.MULTILINE | re.DOTALL):
        if match.group(1):
            block = match.group(1)
            continue
        path = f"X > Cấu trúc chương trình > {block} > {match.group(2)}"
        body = match.group(3).strip()
        start = text.index(body, match.start())
        chunks.append(SourceChunk(f"{prefix}-{document_id}-{len(chunks)}", start, start + len(body), body, path))
    return SourceDocument(document_id, file_name, text, chunks)


@pytest.fixture
def neo4j_client():
    uri, password = os.environ.get("NEO4J_TEST_URI"), os.environ.get("NEO4J_TEST_PASSWORD")
    if not uri or not password:
        pytest.skip("Chưa đặt NEO4J_TEST_URI/NEO4J_TEST_PASSWORD (Neo4j riêng cho kiểm thử).")
    from neo4j import GraphDatabase

    client = GraphClient(lambda: GraphDatabase.driver(uri, auth=("neo4j", password)))
    client.schema(SCHEMA)
    client.write(lambda tx: tx.run("MATCH (n) DETACH DELETE n").consume())
    yield client
    client.close()
