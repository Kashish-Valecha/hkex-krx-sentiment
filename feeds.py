import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import Request, urlopen



def fetch(url, payload=None, headers=None):
    req = Request(
        url,
        json.dumps(payload).encode() if payload else None,
        {
            "User-Agent": "Mozilla/5.0",
            "Content-Type": "application/json",
            **(headers or {}),
        },
    )
    with urlopen(req, timeout=18) as f:
        return f.read().decode()


def telegram(channel, since, pages=20):
    base = "https://t.me/s/" + channel
    url = base
    posts = {}
    for _ in range(pages):
        try:
            page = fetch(url)
        except OSError as e:
            print(channel, str(e))
            break
        ids = []
        for part in re.split(
            'data-post="' + re.escape(channel) + "/", page, flags=re.IGNORECASE
        )[1:]:
            key = part.split('"')[0]
            if not key.isdigit():
                continue
            ids.append(int(key))
            stamp = re.search(r'<time[^>]*datetime="([^"]+)', part)
            body = re.search(
                r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', part, re.DOTALL
            )
            views = re.search(r'message_views">([^<]+)', part)
            if not stamp or not body:
                continue
            dt = datetime.fromisoformat(stamp[1]).astimezone(UTC)
            posts[key] = dict(
                date=dt.isoformat(),
                text=html.unescape(re.sub("<[^>]+>", " ", body[1])),
                url=f"https://t.me/{channel}/{key}",
                views=views[1] if views else None,
            )
        if (
            not ids
            or not posts
            or min(p["date"] for p in posts.values()) <= since.isoformat()
        ):
            break
        nxt = base + "?before=" + str(min(ids))
        if nxt == url:
            break
        url = nxt
        time.sleep(0.45)
    print(
        channel,
        len(posts),
        min((p["date"] for p in posts.values()), default="-"),
        flush=True,
    )
    return list(posts.values())


def prices(symbol):
    url = (
        "https://query1.finance.yahoo.com/v8/finance/chart/"
        + symbol
        + "?range=1y&interval=1d"
    )
    try:
        result = json.loads(fetch(url))["chart"]["result"][0]
        meta = result["meta"]
        bars = [
            [datetime.fromtimestamp(t, UTC).date().isoformat(), c]
            for t, c in zip(
                result["timestamp"], result["indicators"]["quote"][0]["close"]
            )
            if c and c > 0
        ]
        print(
            symbol,
            meta.get("shortName", "").encode("ascii", "ignore"),
            meta["currency"],
            bars[-1],
            flush=True,
        )
        return dict(currency=meta["currency"], bars=bars, url=url)
    except Exception as exc:
        print(symbol, str(exc))
        return None


if __name__ == "__main__":
    import sys

    now = datetime.now(UTC)
    folder = Path(sys.argv[1])
    folder.mkdir(exist_ok=True, parents=True)

    def save(key):
        data = (
            telegram(key, now - timedelta(days=10)) if "." not in key else prices(key)
        )
        if data:
            (folder / (key + ".json")).write_text(json.dumps(data), encoding="utf8")

    keys = sys.argv[2:] or [
        k
        for file in ["channels.json", "universe.json"]
        for group in json.loads(Path(file).read_text(encoding="utf8")).values()
        for k in group
    ]
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(save, keys))
