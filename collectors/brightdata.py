"""Bright Data Datasets API client (snapshot-based async polling)."""
from __future__ import annotations

import time
from typing import Any

import httpx
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential

from config import config


class BrightDataClient:
    """Triggers a dataset snapshot and polls until results are ready."""

    POLL_INTERVAL = 10   # seconds between status checks
    MAX_POLL_TRIES = 30  # up to 5 minutes total

    def __init__(self) -> None:
        self._headers = {
            "Authorization": f"Bearer {config.brightdata.api_key}",
            "Content-Type": "application/json",
        }
        self._base = config.brightdata.base_url

    # ── Public ────────────────────────────────────────────────────────────────

    def collect(self, dataset_id: str, inputs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Trigger snapshot and return collected records."""
        snapshot_id = self._trigger_snapshot(dataset_id, inputs)
        if not snapshot_id:
            return []
        return self._poll_and_fetch(snapshot_id)

    # ── Private ───────────────────────────────────────────────────────────────

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def _trigger_snapshot(self, dataset_id: str, inputs: list[dict[str, Any]]) -> str | None:
        url = f"{self._base}/trigger?dataset_id={dataset_id}&include_errors=true"
        with httpx.Client(timeout=30) as client:
            resp = client.post(url, headers=self._headers, json=inputs)
        if resp.status_code != 200:
            logger.error(f"Bright Data trigger failed {resp.status_code}: {resp.text}")
            return None
        snapshot_id = resp.json().get("snapshot_id")
        logger.info(f"Bright Data snapshot triggered: {snapshot_id}")
        return snapshot_id

    def _poll_and_fetch(self, snapshot_id: str) -> list[dict[str, Any]]:
        status_url = f"{self._base}/snapshot/{snapshot_id}"
        for attempt in range(self.MAX_POLL_TRIES):
            time.sleep(self.POLL_INTERVAL)
            with httpx.Client(timeout=30) as client:
                resp = client.get(status_url, headers=self._headers)

            if resp.status_code != 200:
                logger.warning(f"Poll attempt {attempt+1} failed: {resp.status_code}")
                continue

            data = resp.json()
            status = data.get("status")
            logger.debug(f"Snapshot {snapshot_id} status: {status}")

            if status == "ready":
                return self._download_snapshot(snapshot_id)
            elif status in ("failed", "error"):
                logger.error(f"Snapshot {snapshot_id} failed: {data}")
                return []

        logger.error(f"Snapshot {snapshot_id} timed out after {self.MAX_POLL_TRIES} polls")
        return []

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=10))
    def _download_snapshot(self, snapshot_id: str) -> list[dict[str, Any]]:
        url = f"{self._base}/snapshot/{snapshot_id}?format=json"
        with httpx.Client(timeout=120) as client:
            resp = client.get(url, headers=self._headers)
        if resp.status_code != 200:
            logger.error(f"Download failed {resp.status_code}: {resp.text}")
            return []
        records = resp.json()
        logger.info(f"Downloaded {len(records)} records from snapshot {snapshot_id}")
        return records if isinstance(records, list) else []


# Singleton
bright_data = BrightDataClient()
