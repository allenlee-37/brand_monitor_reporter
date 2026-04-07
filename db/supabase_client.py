from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from loguru import logger
from supabase import create_client, Client

from config import config
from db.models import Mention, SentimentResult


class SupabaseDB:
    def __init__(self) -> None:
        self._client: Client = create_client(
            config.supabase.url,
            config.supabase.service_key,
        )

    # ── Mentions ──────────────────────────────────────────────────────────────

    def upsert_mention(self, mention: Mention) -> int | None:
        """Insert mention, skip on url+date duplicate. Returns inserted id or None."""
        date_str = mention.collected_at.strftime("%Y-%m-%d")
        existing = (
            self._client.table("mentions")
            .select("id")
            .eq("url", mention.url)
            .gte("collected_at", date_str)
            .lt("collected_at", (mention.collected_at + timedelta(days=1)).strftime("%Y-%m-%d"))
            .execute()
        )
        if existing.data:
            logger.debug(f"Duplicate mention skipped: {mention.url}")
            return None

        result = (
            self._client.table("mentions")
            .insert(mention.to_dict())
            .execute()
        )
        if result.data:
            inserted_id = result.data[0]["id"]
            logger.debug(f"Mention inserted id={inserted_id} platform={mention.platform}")
            return inserted_id
        return None

    def get_unanalyzed_mentions(self, limit: int = 200) -> list[dict[str, Any]]:
        """Return mentions that have no corresponding sentiment_result."""
        result = (
            self._client.rpc("get_unanalyzed_mentions", {"p_limit": limit})
            .execute()
        )
        return result.data or []

    def get_mentions_last_week(self) -> list[dict[str, Any]]:
        since = (datetime.utcnow() - timedelta(days=7)).isoformat()
        result = (
            self._client.table("mentions")
            .select("*, sentiment_results(*)")
            .gte("collected_at", since)
            .execute()
        )
        return result.data or []

    # ── Sentiment Results ─────────────────────────────────────────────────────

    def insert_sentiment(self, sentiment: SentimentResult) -> int | None:
        result = (
            self._client.table("sentiment_results")
            .insert(sentiment.to_dict())
            .execute()
        )
        if result.data:
            return result.data[0]["id"]
        return None

    def get_sentiment_stats_last_week(self) -> dict[str, Any]:
        since = (datetime.utcnow() - timedelta(days=7)).isoformat()
        result = (
            self._client.rpc("get_sentiment_stats", {"p_since": since})
            .execute()
        )
        return result.data[0] if result.data else {}


# Singleton
db = SupabaseDB()
