"""Sentiment analysis using Claude API."""
from __future__ import annotations

import json
import time
from typing import Any

import anthropic
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from config import config
from db.models import SentimentResult
from db.supabase_client import db


SYSTEM_PROMPT = """당신은 뷰티/화장품 브랜드 SNS 감성 분석 전문가입니다.
주어진 텍스트에서 이니스프리(Innisfree) 브랜드에 대한 소비자 감성을 분석하세요.

다음 JSON 형식으로만 응답하세요:
{
  "score": <-1.0에서 1.0 사이의 실수. -1.0=매우부정, 0=중립, 1.0=매우긍정>,
  "label": <"positive" | "negative" | "neutral">,
  "keywords": <핵심 키워드 최대 5개 목록>,
  "summary": <50자 이내 한국어 요약>
}

판단 기준:
- 제품 품질, 성분, 효능에 대한 긍/부정 표현
- 브랜드 이미지, 친환경 철학에 대한 태도
- 가격 대비 만족도
- 고객 서비스 경험"""


class SentimentAnalyzer:
    def __init__(self) -> None:
        self._client = anthropic.Anthropic(api_key=config.claude.api_key)

    def run_batch(self) -> int:
        """Fetch unanalyzed mentions and analyze them. Returns count processed."""
        mentions = db.get_unanalyzed_mentions(limit=200)
        if not mentions:
            logger.info("No unanalyzed mentions found.")
            return 0

        logger.info(f"Analyzing {len(mentions)} mentions...")
        processed = 0
        for mention in mentions:
            try:
                result = self._analyze(mention)
                if result and db.insert_sentiment(result) is not None:
                    processed += 1
            except Exception as exc:
                logger.error(f"Sentiment analysis failed for mention {mention.get('id')}: {exc}")
            time.sleep(0.5)  # stay within API rate limits

        logger.info(f"Sentiment analysis complete: {processed}/{len(mentions)} processed")
        return processed

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=8))
    def _analyze(self, mention: dict[str, Any]) -> SentimentResult | None:
        content = mention.get("content", "").strip()
        if not content:
            return None

        # Truncate long content to avoid excessive token usage
        if len(content) > 1500:
            content = content[:1500] + "..."

        message = self._client.messages.create(
            model=config.claude.model,
            max_tokens=config.claude.max_tokens,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": f"다음 텍스트를 분석하세요:\n\n{content}",
                }
            ],
        )

        raw = message.content[0].text.strip()
        parsed = self._parse_response(raw)
        if not parsed:
            return None

        return SentimentResult(
            mention_id=mention["id"],
            score=float(parsed["score"]),
            label=parsed["label"],
            keywords=parsed.get("keywords", []),
            summary=parsed.get("summary", ""),
        )

    @staticmethod
    def _parse_response(raw: str) -> dict[str, Any] | None:
        # Strip markdown code fences if present
        clean = raw
        if "```" in clean:
            clean = clean.split("```")[1]
            if clean.startswith("json"):
                clean = clean[4:]
        try:
            data = json.loads(clean.strip())
            assert "score" in data and "label" in data
            # Clamp score
            data["score"] = max(-1.0, min(1.0, float(data["score"])))
            if data["label"] not in ("positive", "negative", "neutral"):
                data["label"] = "neutral"
            if not isinstance(data.get("keywords"), list):
                data["keywords"] = []
            return data
        except Exception as exc:
            logger.warning(f"Failed to parse Claude response: {exc}\nRaw: {raw[:200]}")
            return None


sentiment_analyzer = SentimentAnalyzer()
