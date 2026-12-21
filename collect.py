"""Capped, resumable collection. Keep private datasets outside the repository."""

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

from feeds import fetch
from live import load_keys

private = Path(os.getenv("MARKET_WORK", ".private"))
folder = private / "provider"
folder.mkdir(exist_ok=True, parents=True)
load_keys(private / "market-keys.env")


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def save(p, d):
    p.write_text(json.dumps(d), encoding="utf8")


channels = read("channels.json")
since = (datetime.now(UTC) - timedelta(days=10)).isoformat()
jobs = {
    market: (
        "thatmike1/telegram-channel-scraper",
        0.45,
        dict(channels=names, maxItems=40, since=since, maxScannedMessages=100),
    )
    for market, names in channels.items()
}
jobs["naver"] = (
    "hgservices/naver-stock-discussion-scraper",
    0.36,
    dict(
        stocks=[t.split(".")[0] for t in read("universe.json")["KRX"]],
        maxResults=20,
        dateFrom=since[:10],
    ),
)
jobs["hkforum"] = (
    "claude_code_reviewer/lihkg-scraper",
    0.105,
    dict(
        mode="search",
        keywords=[a[1] for a in read("universe.json")["HKEX"].values()],
        maxItems=4,
        order="desc_create_time",
        dateFrom="10d",
    ),
)
jobs["hkextended"] = (
    "claude_code_reviewer/lihkg-scraper",
    0.22,
    dict(
        mode="search",
        keywords=[
            "騰訊控股",
            "阿里",
            "匯豐",
            "美團",
            "友邦保險",
            "700",
            "9988",
            "1299",
            "3690",
            "1810",
            "$0700",
            "$9988",
            "$1299",
            "$3690",
            "$1810",
        ],
        maxItems=7,
        order="desc_create_time",
        dateFrom="10d",
    ),
)
jobs["naverkr"] = (
    "hgservices/naver-stock-discussion-scraper",
    0.17,
    dict(
        stocks=[t.split(".")[0] for t in list(read("universe.json")["KRX"])[7:]],
        maxResults=20,
        dateFrom=since[:10],
    ),
)


def api(path, payload=None):
    return json.loads(
        fetch(
            "https://api.apify.com/v2/" + path,
            payload,
            {"Authorization": "Bearer " + os.environ["APIFY_TOKEN"]},
        )
    )


def run(key):
    actor, limit, payload = jobs[key]
    file = folder / (key + ".run")
    out = folder / (key + ".json")
    try:
        if out.exists():
            return
        if not file.exists():
            with file.open("x") as f:
                f.write("{}")
            state = api(
                "acts/"
                + actor.replace("/", "~")
                + "/runs?timeout=150&maxTotalChargeUsd="
                + str(limit),
                payload,
            )["data"]
            save(file, dict(actor=actor, id=state["id"], input=payload, cap=limit))
        record = read(file)
        for _ in range(32):
            state = api("actor-runs/" + record["id"])["data"]
            record.update(
                status=state["status"],
                cost=state.get("usageTotalUsd"),
                dataset=state["defaultDatasetId"],
                started=state["startedAt"],
            )
            save(file, record)
            if state["status"] not in ("READY", "RUNNING"):
                break
            time.sleep(5)
        data = api("datasets/" + record["dataset"] + "/items?clean=true&format=json")
        if data:
            save(out, data)
        print(
            key,
            record["status"],
            record["cost"],
            len(data),
            list(data[0]) if data else [],
            flush=True,
        )
    except Exception as e:
        print(key, type(e).__name__, getattr(e, "code", None), flush=True)
        if getattr(e, "code", 0) == 400:
            print(json.loads(e.read())["error"]["message"][:250])


if __name__ == "__main__":
    if not all(os.environ.get(k) for k in ("APIFY_TOKEN", "EXA_API_KEY")):
        sys.exit("Missing credentials")
    keys = sys.argv[1:]
    if not keys or not set(keys) <= jobs.keys():
        sys.exit("Specify jobs from " + str(list(jobs)))
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(run, keys))
    if any(not (folder / (key + ".json")).exists() for key in keys):
        sys.exit("Incomplete run. Inspect job status before retrying.")
