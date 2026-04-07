"""Twitter/X data collector via Bright Data datasets."""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from loguru import logger

from collectors.brightdata import bright_data
from config import config
from db.models import Mention
from db.supabase_client import db


class TwitterCollector:

    def collect_all(self) -> int:
        total = 0
        for keyword in config.twitter_keywords:
            try:
                saved = self._collect_keyword(keyword)
                total += saved
            except Exception as exc:
                logger.error(f"Twitter collection failed for '{keyword}': {exc}")
            time.sleep(config.collection_delay)
        return total

    def _collect_keyword(self, keyword: str) -> int:
        logger.info(f"Collecting Twitter posts for: {keyword}")
        inputs = [{"keyword": keyword, "days_back": 1}]
        records = bright_data.collect(
            config.brightdata.dataset_twitter_posts, inputs
        )
        saved = 0
        for record in records:
            mention = self._to_mention(record)
            if mention and db.upsert_mention(mention) is not None:
                saved += 1
        logger.info(f"Twitter '{keyword}': saved {saved}/{len(records)}")
        return saved

    def _to_mention(self, record: dict[str, Any]) -> Mention | None:
        content = record.get("text") or record.get("full_text") or ""
        url = record.get("url") or record.get("tweet_url") or ""
        if not content or not url:
            return None

        return Mention(
            platform="twitter",
            content=content,
            author=record.get("user_screen_name") or record.get("username") or "unknown",
            url=url,
            likes=int(record.get("favorite_count") or record.get("likes") or 0),
            comments=int(record.get("reply_count") or record.get("replies") or 0),
            collected_at=self._parse_date(record.get("created_at") or record.get("date")),
            raw_json=record,
        )

    @staticmethod
    def _parse_date(value: Any) -> datetime:
        if not value:
            return datetime.utcnow()
        try:
            if isinstance(value, (int, float)):
                return datetime.utcfromtimestamp(value)
            return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except Exception:
            return datetime.utcnow()


twitter_collector = TwitterCollector()
