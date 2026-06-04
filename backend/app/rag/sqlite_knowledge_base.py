from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, List, Sequence

from .knowledge_base import KnowledgeChunk, MarkdownKnowledgeBase

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "electricity_knowledge.db"
DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parents[2] / "knowledge"

SOURCE_CATEGORY_MAP = {
    "tenant-electricity-disputes.md": "tenant_dispute",
    "inverter-ac-saving-tips.md": "air_conditioner_saving",
    "water-heater-saving-tips.md": "water_heater_saving",
}

CATEGORY_KEYWORDS = {
    "tariff_and_split_bill": "电价 分摊 电费 账单 峰谷 计费",
    "tenant_dispute": "租房 房东 电费 纠纷 分摊 电价 协商 抄表",
    "air_conditioner_saving": "空调 省电 变频 定频 温度 清洗 滤网 睡眠模式",
    "water_heater_saving": "热水器 省电 保温 洗澡 功率 定时 温控",
    "refrigerator_washer_common": "冰箱 洗衣机 耗电 24小时 工作周期 kwh",
    "ocr_review": "OCR 复核 拍照 模糊 反光 重新拍摄 手动输入",
    "landlord_roommate_script": "房东 室友 沟通 话术 协商 电费",
}

BUILTIN_SEEDS = [
    {
        "source": "builtin://tariff-and-split-bill",
        "title": "电价与分摊核对清单",
        "category": "tariff_and_split_bill",
        "content": (
            "先确认合同电价和本月实际计费电价是否一致；"
            "核对是否按人头/房间/用电量分摊；"
            "保留电表读数和账单截图作为证据。"
        ),
    },
    {
        "source": "builtin://refrigerator-washer-common",
        "title": "冰箱与洗衣机常见耗电排查",
        "category": "refrigerator_washer_common",
        "content": (
            "冰箱按24小时连续运行估算，不依赖每天使用小时；"
            "洗衣机按每次耗电和本月使用次数计算，缺次数时先补录。"
        ),
    },
    {
        "source": "builtin://ocr-review",
        "title": "OCR识别不稳时的复核步骤",
        "category": "ocr_review",
        "content": (
            "补拍时让铭牌占画面更大，避免反光和斜拍；"
            "如果关键字段缺失，先手动补充功率或使用次数，再做电费估算。"
        ),
    },
    {
        "source": "builtin://landlord-roommate-script",
        "title": "房东与室友沟通话术模板",
        "category": "landlord_roommate_script",
        "content": (
            "沟通时先给出本月总电费、主要高耗电设备、分摊依据；"
            "重点要求对方确认电价口径和抄表周期，避免口头争议。"
        ),
    },
]

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]{2,16}")


@dataclass(frozen=True)
class RetrievedKnowledge:
    id: str
    title: str
    category: str
    content: str
    score: float
    source: str


class SQLiteKnowledgeBase:
    def __init__(
        self,
        *,
        db_path: Path | None = None,
        knowledge_dir: Path | None = None,
    ) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self.knowledge_dir = knowledge_dir or DEFAULT_KNOWLEDGE_DIR
        self._md_base = MarkdownKnowledgeBase(self.knowledge_dir)
        self._initialized = False

    def ensure_initialized(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            self._create_schema(conn)
            seed_rows = self._build_seed_rows()
            seed_checksum = self._compute_checksum(seed_rows)
            stored_checksum = self._get_meta(conn, "seed_checksum")
            row_count = int(conn.execute("SELECT COUNT(1) FROM knowledge_chunks").fetchone()[0])
            if row_count == 0 or stored_checksum != seed_checksum:
                self._reseed(conn, seed_rows)
                self._set_meta(conn, "seed_checksum", seed_checksum)
                self._set_meta(conn, "seed_updated_at", _utc_now())
            conn.commit()
        self._initialized = True

    def search(
        self,
        *,
        query: str,
        top_k: int = 5,
        categories: Sequence[str] | None = None,
    ) -> List[RetrievedKnowledge]:
        if not self._initialized:
            self.ensure_initialized()
        tokens = _extract_tokens(query)
        if not tokens:
            return []

        match_query = " OR ".join(_quote_fts_token(token) for token in tokens[:16])
        params: list[object] = [match_query]
        sql = (
            "SELECT kc.id, kc.title, kc.category, kc.content, kc.source, "
            "bm25(knowledge_chunks_fts, 1.8, 1.0, 1.2) AS raw_score "
            "FROM knowledge_chunks_fts "
            "JOIN knowledge_chunks kc ON kc.id = knowledge_chunks_fts.id "
            "WHERE knowledge_chunks_fts MATCH ?"
        )
        if categories:
            placeholders = ", ".join("?" for _ in categories)
            sql += f" AND kc.category IN ({placeholders})"
            params.extend(categories)
        sql += " ORDER BY raw_score LIMIT ?"
        params.append(int(max(1, min(20, top_k))))

        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(sql, params).fetchall()

        results: List[RetrievedKnowledge] = []
        for row in rows:
            raw_score = float(row["raw_score"]) if row["raw_score"] is not None else 0.0
            # FTS5 bm25 returns lower-is-better values; convert to positive score.
            score = max(0.0, -raw_score)
            results.append(
                RetrievedKnowledge(
                    id=str(row["id"]),
                    title=str(row["title"]),
                    category=str(row["category"]),
                    content=str(row["content"]),
                    score=round(score, 6),
                    source=str(row["source"]),
                )
            )
        return results

    def chunk_count(self) -> int:
        if not self._initialized:
            self.ensure_initialized()
        with sqlite3.connect(self.db_path) as conn:
            return int(conn.execute("SELECT COUNT(1) FROM knowledge_chunks").fetchone()[0])

    def _build_seed_rows(self) -> List[dict[str, str]]:
        rows: List[dict[str, str]] = []
        chunks = self._md_base.load_chunks()
        for chunk in chunks:
            rows.append(self._chunk_to_row(chunk))
        for idx, seed in enumerate(BUILTIN_SEEDS):
            category = seed["category"]
            row_id = hashlib.sha1(f"builtin:{idx}:{seed['title']}".encode("utf-8")).hexdigest()[:20]
            rows.append(
                {
                    "id": row_id,
                    "title": seed["title"],
                    "category": category,
                    "content": seed["content"],
                    "keywords": CATEGORY_KEYWORDS.get(category, ""),
                    "source": seed["source"],
                    "updated_at": _utc_now(),
                }
            )
        return rows

    def _chunk_to_row(self, chunk: KnowledgeChunk) -> dict[str, str]:
        category = SOURCE_CATEGORY_MAP.get(chunk.source, "tariff_and_split_bill")
        row_id = hashlib.sha1(f"{chunk.source}:{chunk.order}:{chunk.title}".encode("utf-8")).hexdigest()[:20]
        return {
            "id": row_id,
            "title": chunk.title.strip() or chunk.source,
            "category": category,
            "content": chunk.content.strip(),
            "keywords": CATEGORY_KEYWORDS.get(category, ""),
            "source": chunk.source,
            "updated_at": _utc_now(),
        }

    def _create_schema(self, conn: sqlite3.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS knowledge_chunks (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                keywords TEXT NOT NULL,
                source TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS knowledge_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts
            USING fts5(
                id UNINDEXED,
                title,
                content,
                keywords,
                tokenize='unicode61'
            )
            """
        )

    def _reseed(self, conn: sqlite3.Connection, rows: Sequence[dict[str, str]]) -> None:
        conn.execute("DELETE FROM knowledge_chunks")
        conn.execute("DELETE FROM knowledge_chunks_fts")
        for row in rows:
            conn.execute(
                """
                INSERT INTO knowledge_chunks (id, title, category, content, keywords, source, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["id"],
                    row["title"],
                    row["category"],
                    row["content"],
                    row["keywords"],
                    row["source"],
                    row["updated_at"],
                ),
            )
            conn.execute(
                """
                INSERT INTO knowledge_chunks_fts (id, title, content, keywords)
                VALUES (?, ?, ?, ?)
                """,
                (
                    row["id"],
                    row["title"],
                    row["content"],
                    row["keywords"],
                ),
            )

    def _compute_checksum(self, rows: Iterable[dict[str, str]]) -> str:
        payload = []
        for row in rows:
            payload.append(
                "|".join(
                    [
                        row["id"],
                        row["title"],
                        row["category"],
                        row["content"],
                        row["keywords"],
                        row["source"],
                    ]
                )
            )
        material = "\n".join(sorted(payload))
        return hashlib.sha1(material.encode("utf-8")).hexdigest()

    def _get_meta(self, conn: sqlite3.Connection, key: str) -> str | None:
        row = conn.execute("SELECT value FROM knowledge_meta WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        return str(row["value"])

    def _set_meta(self, conn: sqlite3.Connection, key: str, value: str) -> None:
        conn.execute(
            """
            INSERT INTO knowledge_meta (key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            (key, value),
        )


def _extract_tokens(text: str) -> List[str]:
    if not text:
        return []
    tokens: List[str] = []
    seen = set()
    for token in TOKEN_RE.findall(text.lower()):
        cleaned = token.strip()
        if len(cleaned) < 2:
            continue
        if cleaned in seen:
            continue
        seen.add(cleaned)
        tokens.append(cleaned)
    return tokens


def _quote_fts_token(token: str) -> str:
    escaped = token.replace('"', '""')
    return f'"{escaped}"'


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
