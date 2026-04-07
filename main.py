"""
Innisfree Brand Sentiment Monitor
----------------------------------
Scheduler jobs:
  • Daily 02:00 UTC  — collect SNS mentions
  • Daily 03:00 UTC  — run sentiment analysis
  • Every Monday 08:00 UTC — generate & send weekly report
"""
from __future__ import annotations

import sys
import signal

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from loguru import logger

from config import config


# ── Logging Setup ─────────────────────────────────────────────────────────────

logger.remove()
logger.add(
    sys.stdout,
    level=config.log_level,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level}</level> | {message}",
)
logger.add(
    "logs/monitor.log",
    rotation="1 week",
    retention="4 weeks",
    level="DEBUG",
    encoding="utf-8",
)


# ── Job Definitions ───────────────────────────────────────────────────────────

def job_collect() -> None:
    """Daily 02:00 — Collect mentions from all platforms."""
    logger.info("=== [JOB] Collection started ===")
    total = 0

    # Instagram
    try:
        from collectors.instagram import instagram_collector
        count = instagram_collector.collect_all()
        logger.info(f"Instagram: {count} mentions saved")
        total += count
    except Exception as exc:
        logger.error(f"Instagram collector error: {exc}")

    # Twitter/X
    try:
        from collectors.twitter import twitter_collector
        count = twitter_collector.collect_all()
        logger.info(f"Twitter: {count} mentions saved")
        total += count
    except Exception as exc:
        logger.error(f"Twitter collector error: {exc}")

    # Naver Blog
    try:
        from collectors.naver import naver_collector
        count = naver_collector.collect_all()
        logger.info(f"Naver: {count} mentions saved")
        total += count
    except Exception as exc:
        logger.error(f"Naver collector error: {exc}")

    logger.info(f"=== [JOB] Collection done — total saved: {total} ===")


def job_analyze() -> None:
    """Daily 03:00 — Run sentiment analysis on unanalyzed mentions."""
    logger.info("=== [JOB] Sentiment analysis started ===")
    try:
        from analysis.sentiment import sentiment_analyzer
        count = sentiment_analyzer.run_batch()
        logger.info(f"=== [JOB] Sentiment analysis done — {count} processed ===")
    except Exception as exc:
        logger.error(f"Sentiment analysis job error: {exc}")


def job_report() -> None:
    """Every Monday 08:00 — Generate and send weekly report."""
    logger.info("=== [JOB] Weekly report generation started ===")
    try:
        from reports.generator import report_generator
        report_generator.generate_and_send()
        logger.info("=== [JOB] Weekly report done ===")
    except Exception as exc:
        logger.error(f"Report generation job error: {exc}")


# ── Scheduler ─────────────────────────────────────────────────────────────────

def build_scheduler() -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone="UTC")

    scheduler.add_job(
        job_collect,
        CronTrigger(hour=2, minute=0),
        id="collect",
        name="Daily SNS Collection",
        max_instances=1,
        misfire_grace_time=600,
    )
    scheduler.add_job(
        job_analyze,
        CronTrigger(hour=3, minute=0),
        id="analyze",
        name="Daily Sentiment Analysis",
        max_instances=1,
        misfire_grace_time=600,
    )
    scheduler.add_job(
        job_report,
        CronTrigger(day_of_week="mon", hour=8, minute=0),
        id="report",
        name="Weekly Report",
        max_instances=1,
        misfire_grace_time=1800,
    )
    return scheduler


def handle_signal(signum, frame):
    logger.info(f"Signal {signum} received — shutting down scheduler...")
    sys.exit(0)


# ── Entry Point ───────────────────────────────────────────────────────────────

def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Innisfree Brand Monitor")
    parser.add_argument(
        "--run",
        choices=["collect", "analyze", "report"],
        help="Run a single job immediately instead of starting the scheduler",
    )
    args = parser.parse_args()

    if args.run == "collect":
        job_collect()
    elif args.run == "analyze":
        job_analyze()
    elif args.run == "report":
        job_report()
    else:
        signal.signal(signal.SIGTERM, handle_signal)
        signal.signal(signal.SIGINT, handle_signal)

        scheduler = build_scheduler()
        logger.info("Scheduler starting — jobs: collect@02:00, analyze@03:00, report@Mon 08:00 UTC")
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped.")


if __name__ == "__main__":
    main()
