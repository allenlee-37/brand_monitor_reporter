"""Instagram data collector via Bright Data datasets."""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any

from loguru import logger

from collectors.brightdata import bright_data
from config import config
from db.models import Mention
from db.supabase_client import db


class InstagramCollector:

    def collect_all(self) -> int:
        """Collect official account comments + hashtag posts. Returns total saved count."""
        total = 0
        try:
            total += self._collect_comments()
        except Exception as exc:
            logger.error(f"Instagram comments collection failed: {exc}")

        time.sleep(config.collection_delay)

        try:
            total += self._collect_hashtag_posts()
        except Exception as exc:
            logger.error(f"Instagram hashtag collection failed: {exc}")

        return total

    # ── Comments ──────────────────────────────────────────────────────────────

    def _collect_comments(self) -> int:
        logger.info("Collecting Instagram comments for @innisfree_official")
        inputs = [{"url": f"https://www.instagram.com/{config.instagram_account.lstrip('@')}/"}]
        records = bright_data.collect(
            config.brightdata.dataset_instagram_comments, inputs
        )
        return self._save_mentions(records, source_type="comment")

    # ── Hashtag Posts ─────────────────────────────────────────────────────────

    def _collect_hashtag_posts(self) -> int:
        saved = 0
        for tag in config.instagram_hashtags:
            logger.info(f"Collecting Instagram posts for {tag}")
            inputs = [{"url": f"https://www.instagram.com/explore/tags/{tag.lstrip('#')}/"}]
            records = bright_data.collect(
                config.brightdata.dataset_instagram_posts, inputs
            )
            saved += self._save_mentions(records, source_type="post")
            time.sleep(config.collection_delay)
        return saved

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _save_mentions(self, records: list[dict[str, Any]], source_type: str) -> int:
        saved = 0
        for record in records:
            mention = self._to_mention(record, source_type)
            if mention and db.upsert_mention(mention) is not None:
                saved += 1
        logger.info(f"Instagram {source_type}: saved {saved}/{len(records)}")
        return saved

    def _to_mention(self, record: dict[str, Any], source_type: str) -> Mention | None:
        content = record.get("text") or record.get("description") or ""
        url = record.get("url") or record.get("post_url") or ""
        if not content or not url:
            return None

        return Mention(
            platform="instagram",
            content=content,
            author=record.get("owner_username") or record.get("username") or "unknown",
            url=url,
            likes=int(record.get("likes_count") or record.get("likes") or 0),
            comments=int(record.get("comments_count") or record.get("comments") or 0),
            collected_at=self._parse_date(record.get("timestamp") or record.get("date")),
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


instagram_collector = InstagramCollector()
