from __future__ import annotations

import os
from dataclasses import dataclass, field
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class BrightDataConfig:
    api_key: str = field(default_factory=lambda: os.environ["BRIGHTDATA_API_KEY"])
    dataset_instagram_comments: str = field(
        default_factory=lambda: os.getenv(
            "BRIGHTDATA_DATASET_INSTAGRAM_COMMENTS", "gd_ltppn085pokosxh13"
        )
    )
    dataset_instagram_posts: str = field(
        default_factory=lambda: os.getenv(
            "BRIGHTDATA_DATASET_INSTAGRAM_POSTS", "gd_lk5ns7kz21pck8jpis"
        )
    )
    dataset_twitter_posts: str = field(
        default_factory=lambda: os.environ["BRIGHTDATA_DATASET_TWITTER_POSTS"]
    )
    base_url: str = "https://api.brightdata.com/datasets/v3"


@dataclass(frozen=True)
class FirecrawlConfig:
    api_key: str = field(default_factory=lambda: os.environ["FIRECRAWL_API_KEY"])


@dataclass(frozen=True)
class SupabaseConfig:
    url: str = field(default_factory=lambda: os.environ["SUPABASE_URL"])
    service_key: str = field(default_factory=lambda: os.environ["SUPABASE_SERVICE_KEY"])


@dataclass(frozen=True)
class ClaudeConfig:
    api_key: str = field(default_factory=lambda: os.environ["ANTHROPIC_API_KEY"])
    model: str = "claude-sonnet-4-20250514"
    max_tokens: int = 1024


@dataclass(frozen=True)
class SlackConfig:
    webhook_url: str = field(default_factory=lambda: os.environ["SLACK_WEBHOOK_URL"])


@dataclass(frozen=True)
class AppConfig:
    brightdata: BrightDataConfig = field(default_factory=BrightDataConfig)
    firecrawl: FirecrawlConfig = field(default_factory=FirecrawlConfig)
    supabase: SupabaseConfig = field(default_factory=SupabaseConfig)
    claude: ClaudeConfig = field(default_factory=ClaudeConfig)
    slack: SlackConfig = field(default_factory=SlackConfig)

    log_level: str = field(
        default_factory=lambda: os.getenv("LOG_LEVEL", "INFO")
    )
    collection_delay: float = field(
        default_factory=lambda: float(os.getenv("COLLECTION_DELAY_SECONDS", "1.5"))
    )

    # Instagram targets
    instagram_account: str = "@innisfree_official"
    instagram_hashtags: list[str] = field(
        default_factory=lambda: ["#이니스프리", "#innisfree"]
    )

    # Twitter/X keywords
    twitter_keywords: list[str] = field(
        default_factory=lambda: ["이니스프리", "innisfree", "#이니스프리"]
    )

    # Naver Blog search keywords
    naver_keywords: list[str] = field(
        default_factory=lambda: ["이니스프리", "innisfree 리뷰"]
    )


# Singleton
config = AppConfig()
