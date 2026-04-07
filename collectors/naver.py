"""Naver Blog collector via Firecrawl scraping."""
from __future__ import annotations

import time
from datetime import datetime
from typing import Any
from urllib.parse import quote

from firecrawl import FirecrawlApp
from loguru import logger

from config import config
from db.models import Mention
from db.supabase_client import db


class NaverCollector:
    NAVER_BLOG_SEARCH = "https://search.naver.com/search.naver?where=blog&query={query}&sm=tab_opt&nso=so%3Add%2Cp%3A1d"
    MAX_PAGES = 3

    def __init__(self) -> None:
        self._client = FirecrawlApp(api_key=config.firecrawl.api_key)

    def collect_all(self) -> int:
        total = 0
        for keyword in config.naver_keywords:
            try:
                saved = self._collect_keyword(keyword)
                total += saved
            except Exception as exc:
                logger.error(f"Naver collection failed for '{keyword}': {exc}")
            time.sleep(config.collection_delay)
        return total

    def _collect_keyword(self, keyword: str) -> int:
        logger.info(f"Collecting Naver blog posts for: {keyword}")
        search_url = self.NAVER_BLOG_SEARCH.format(query=quote(keyword))

        saved = 0
        for page in range(self.MAX_PAGES):
            paginated_url = f"{search_url}&start={page * 10 + 1}"
            posts = self._scrape_search_page(paginated_url)
            for post in posts:
                mention = self._to_mention(post, keyword)
                if mention and db.upsert_mention(mention) is not None:
                    saved += 1
            time.sleep(config.collection_delay)

        logger.info(f"Naver '{keyword}': saved {saved}")
        return saved

    def _scrape_search_page(self, url: str) -> list[dict[str, Any]]:
        try:
            result = self._client.scrape_url(
                url,
                params={
                    "formats": ["links", "markdown"],
                    "actions": [{"type": "wait", "milliseconds": 2000}],
                },
            )
            return self._parse_blog_links(result)
        except Exception as exc:
            logger.error(f"Firecrawl scrape failed for {url}: {exc}")
            return []

    def _parse_blog_links(self, scrape_result: Any) -> list[dict[str, Any]]:
        """Extract blog post links and scrape their content."""
        posts = []
        links = getattr(scrape_result, "links", None) or []
        blog_links = [
            lnk for lnk in links
            if "blog.naver.com" in str(lnk) or "m.blog.naver.com" in str(lnk)
        ][:5]  # limit per page

        for link_url in blog_links:
            post = self._scrape_blog_post(str(link_url))
            if post:
                posts.append(post)
            time.sleep(config.collection_delay)

        return posts

    def _scrape_blog_post(self, url: str) -> dict[str, Any] | None:
        try:
            result = self._client.scrape_url(url, params={"formats": ["markdown"]})
            content = getattr(result, "markdown", None) or ""
            if not content or len(content) < 50:
                return None
            return {
                "url": url,
                "content": content[:3000],   # cap for sentiment analysis
                "author": self._extract_author(url),
            }
        except Exception as exc:
            logger.debug(f"Failed to scrape blog post {url}: {exc}")
            return None

    @staticmethod
    def _extract_author(url: str) -> str:
        # blog.naver.com/{username}/...
        parts = url.replace("https://", "").replace("http://", "").split("/")
        if len(parts) >= 2 and "naver.com" in parts[0]:
            return parts[1]
        return "unknown"

    def _to_mention(self, post: dict[str, Any], keyword: str) -> Mention | None:
        content = post.get("content", "")
        url = post.get("url", "")
        if not content or not url:
            return None
        return Mention(
            platform="naver",
            content=content,
            author=post.get("author", "unknown"),
            url=url,
            collected_at=datetime.utcnow(),
            raw_json={"keyword": keyword, **post},
        )


naver_collector = NaverCollector()
