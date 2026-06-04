from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List
import re


_HEADING_RE = re.compile(r"^\s*#{1,6}\s+(.+?)\s*$")


@dataclass(frozen=True)
class KnowledgeChunk:
    source: str
    title: str
    content: str
    order: int

    @property
    def combined_text(self) -> str:
        return f"{self.title}\n{self.content}"


class MarkdownKnowledgeBase:
    def __init__(self, knowledge_dir: Path | None = None) -> None:
        default_dir = Path(__file__).resolve().parents[2] / "knowledge"
        self.knowledge_dir = knowledge_dir or default_dir

    def load_chunks(self) -> List[KnowledgeChunk]:
        chunks: List[KnowledgeChunk] = []
        if not self.knowledge_dir.exists():
            return chunks

        for md_file in sorted(self.knowledge_dir.glob("*.md")):
            chunks.extend(self._parse_file(md_file))
        return chunks

    def _parse_file(self, path: Path) -> List[KnowledgeChunk]:
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = path.stem
        buffer: List[str] = []
        chunks: List[KnowledgeChunk] = []
        order = 0

        def flush() -> None:
            nonlocal order
            text = "\n".join(buffer).strip()
            buffer.clear()
            if not text:
                return
            chunks.append(
                KnowledgeChunk(
                    source=path.name,
                    title=title,
                    content=text,
                    order=order,
                )
            )
            order += 1

        for line in lines:
            heading_match = _HEADING_RE.match(line)
            if heading_match:
                flush()
                title = heading_match.group(1).strip()
                continue
            if not line.strip():
                flush()
                continue
            buffer.append(line.rstrip())

        flush()
        return chunks
