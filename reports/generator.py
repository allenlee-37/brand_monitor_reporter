"""Weekly report generator: HTML → PDF + Slack notification."""
from __future__ import annotations

import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from jinja2 import Environment, FileSystemLoader
from loguru import logger

from config import config
from db.supabase_client import db

try:
    from weasyprint import HTML as WeasyHTML
    WEASYPRINT_AVAILABLE = True
except ImportError:
    WEASYPRINT_AVAILABLE = False
    logger.warning("WeasyPrint not available — HTML report only, no PDF")

TEMPLATE_DIR = Path(__file__).parent / "templates"
OUTPUT_DIR = Path(__file__).parent.parent / "reports_output"
OUTPUT_DIR.mkdir(exist_ok=True)


class ReportGenerator:
    def __init__(self) -> None:
        self._jinja = Environment(
            loader=FileSystemLoader(str(TEMPLATE_DIR)),
            autoescape=True,
        )

    def generate_and_send(self) -> None:
        logger.info("Generating weekly report...")
        data = self._build_report_data()
        html_path = self._render_html(data)
        pdf_path = self._render_pdf(html_path)
        self._send_slack(data, pdf_path or html_path)
        logger.info("Weekly report sent.")

    # ── Data Assembly ─────────────────────────────────────────────────────────

    def _build_report_data(self) -> dict[str, Any]:
        now = datetime.utcnow()
        week_ago = now - timedelta(days=7)
        mentions = db.get_mentions_last_week()

        total = len(mentions)
        positive = [m for m in mentions if self._label(m) == "positive"]
        negative = [m for m in mentions if self._label(m) == "negative"]
        neutral  = [m for m in mentions if self._label(m) == "neutral"]

        def pct(n: int) -> str:
            return f"{round(n / total * 100, 1)}" if total else "0"

        # Platform breakdown
        platform_map: dict[str, list] = {}
        for m in mentions:
            platform_map.setdefault(m["platform"], []).append(m)

        platform_stats = []
        for plat, items in platform_map.items():
            scores = [self._score(i) for i in items]
            pos_count = sum(1 for i in items if self._label(i) == "positive")
            platform_stats.append({
                "platform": plat,
                "count": len(items),
                "avg_score": sum(scores) / len(scores) if scores else 0,
                "positive_pct": round(pos_count / len(items) * 100, 1) if items else 0,
            })

        # Top keywords (from sentiment results)
        all_keywords: list[str] = []
        for m in mentions:
            for sr in m.get("sentiment_results", []):
                all_keywords.extend(sr.get("keywords", []))
        top_keywords = [kw for kw, _ in Counter(all_keywords).most_common(20)]

        # Top positive/negative mentions
        top_positive = sorted(
            [m for m in mentions if self._label(m) == "positive"],
            key=lambda m: self._score(m),
            reverse=True,
        )[:3]
        top_negative = sorted(
            [m for m in mentions if self._label(m) == "negative"],
            key=lambda m: self._score(m),
        )[:3]

        def flatten(m: dict) -> dict:
            sr_list = m.get("sentiment_results", [{}])
            sr = sr_list[0] if sr_list else {}
            return {
                **m,
                "score": sr.get("score", 0),
                "label": sr.get("label", "neutral"),
                "collected_at": m.get("collected_at", "")[:10],
            }

        ai_summary = self._generate_ai_summary(mentions, positive, negative)

        return {
            "week_label": f"{week_ago.strftime('%Y-W%V')}",
            "date_from": week_ago.strftime("%Y-%m-%d"),
            "date_to": now.strftime("%Y-%m-%d"),
            "generated_at": now.strftime("%Y-%m-%d %H:%M UTC"),
            "stats": {
                "total_mentions": total,
                "positive_count": len(positive),
                "negative_count": len(negative),
                "neutral_count": len(neutral),
                "positive_pct": pct(len(positive)),
                "negative_pct": pct(len(negative)),
                "neutral_pct": pct(len(neutral)),
            },
            "platform_stats": platform_stats,
            "top_keywords": top_keywords,
            "top_positive": [flatten(m) for m in top_positive],
            "top_negative": [flatten(m) for m in top_negative],
            "ai_summary": ai_summary,
        }

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _score(mention: dict) -> float:
        results = mention.get("sentiment_results", [])
        return results[0].get("score", 0.0) if results else 0.0

    @staticmethod
    def _label(mention: dict) -> str:
        results = mention.get("sentiment_results", [])
        return results[0].get("label", "neutral") if results else "neutral"

    def _generate_ai_summary(
        self,
        all_mentions: list,
        positive: list,
        negative: list,
    ) -> str:
        import anthropic
        total = len(all_mentions)
        if total == 0:
            return "이번 주 수집된 언급이 없습니다."

        pos_pct = round(len(positive) / total * 100, 1)
        neg_pct = round(len(negative) / total * 100, 1)

        sample_pos = " | ".join(
            m.get("content", "")[:100] for m in positive[:2]
        )
        sample_neg = " | ".join(
            m.get("content", "")[:100] for m in negative[:2]
        )

        client = anthropic.Anthropic(api_key=config.claude.api_key)
        prompt = (
            f"이번 주 이니스프리 SNS 언급 분석 결과:\n"
            f"- 총 언급: {total}건 (긍정 {pos_pct}%, 부정 {neg_pct}%)\n"
            f"- 긍정 예시: {sample_pos}\n"
            f"- 부정 예시: {sample_neg}\n\n"
            "위 데이터를 바탕으로 브랜드 매니저를 위한 200자 이내 한국어 종합 분석을 작성하세요."
        )
        try:
            msg = client.messages.create(
                model=config.claude.model,
                max_tokens=512,
                messages=[{"role": "user", "content": prompt}],
            )
            return msg.content[0].text.strip()
        except Exception as exc:
            logger.error(f"AI summary generation failed: {exc}")
            return f"긍정 {pos_pct}%, 부정 {neg_pct}% — 상세 분석을 확인하세요."

    # ── Rendering ─────────────────────────────────────────────────────────────

    def _render_html(self, data: dict) -> Path:
        tmpl = self._jinja.get_template("weekly_report.html")
        html = tmpl.render(**data)
        fname = f"report_{data['week_label']}.html"
        path = OUTPUT_DIR / fname
        path.write_text(html, encoding="utf-8")
        logger.info(f"HTML report saved: {path}")
        return path

    def _render_pdf(self, html_path: Path) -> Path | None:
        if not WEASYPRINT_AVAILABLE:
            return None
        pdf_path = html_path.with_suffix(".pdf")
        try:
            WeasyHTML(filename=str(html_path)).write_pdf(str(pdf_path))
            logger.info(f"PDF report saved: {pdf_path}")
            return pdf_path
        except Exception as exc:
            logger.error(f"PDF generation failed: {exc}")
            return None

    # ── Slack ─────────────────────────────────────────────────────────────────

    def _send_slack(self, data: dict, report_path: Path) -> None:
        stats = data["stats"]
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"🌿 이니스프리 주간 브랜드 리포트 — {data['week_label']}",
                },
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*총 언급수*\n{stats['total_mentions']}건"},
                    {"type": "mrkdwn", "text": f"*긍정률*\n{stats['positive_pct']}%"},
                    {"type": "mrkdwn", "text": f"*부정률*\n{stats['negative_pct']}%"},
                    {"type": "mrkdwn", "text": f"*분석기간*\n{data['date_from']} ~ {data['date_to']}"},
                ],
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": f"*AI 분석*\n{data['ai_summary']}"},
            },
            {
                "type": "context",
                "elements": [
                    {"type": "mrkdwn", "text": f"보고서 파일: `{report_path.name}`"}
                ],
            },
        ]

        try:
            resp = httpx.post(
                config.slack.webhook_url,
                json={"blocks": blocks},
                timeout=10,
            )
            if resp.status_code != 200:
                logger.error(f"Slack notification failed: {resp.status_code} {resp.text}")
            else:
                logger.info("Slack notification sent.")
        except Exception as exc:
            logger.error(f"Slack send error: {exc}")


report_generator = ReportGenerator()
