"""Collect public Telegram history for time-based evaluation, without provider billing."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from feeds import telegram
from run import save

if __name__ == "__main__":
    dest = Path(os.environ.get("MARKET_WORK", ".private")) / "history"
    dest.mkdir(exist_ok=True, parents=True)
    since = datetime.now(UTC) - timedelta(days=100)

    def collect_channel(channel):
        rows = telegram(channel, since, pages=28)
        if rows:
            save(dest / (channel + ".json"), rows)

    with ThreadPoolExecutor(3) as pool:
        list(
            pool.map(
                collect_channel,
                [
                    "StockIntelligence",
                    "shmstory",
                    "daishinstrategy",
                    "stock_messenger",
                    "wowtv_official",
                    "JOYLI917",
                ],
            )
        )
