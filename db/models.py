from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Mention:
    platform: str           # "instagram" | "twitter" | "naver"
    content: str
    author: str
    url: str
    likes: int = 0
    comments: int = 0
    collected_at: datetime = field(default_factory=datetime.utcnow)
    raw_json: dict[str, Any] = field(default_factory=dict)
    id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "platform": self.platform,
            "content": self.content,
            "author": self.author,
            "url": self.url,
            "likes": self.likes,
            "comments": self.comments,
            "collected_at": self.collected_at.isoformat(),
            "raw_json": self.raw_json,
        }


@dataclass
class SentimentResult:
    mention_id: int
    score: float            # -1.0 ~ 1.0
    label: str              # "positive" | "negative" | "neutral"
    keywords: list[str]
    summary: str
    analyzed_at: datetime = field(default_factory=datetime.utcnow)
    id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "mention_id": self.mention_id,
            "score": self.score,
            "label": self.label,
            "keywords": self.keywords,
            "summary": self.summary,
            "analyzed_at": self.analyzed_at.isoformat(),
        }
