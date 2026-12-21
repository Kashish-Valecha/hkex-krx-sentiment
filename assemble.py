from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from collect import folder, private, read, save
from model import relevant
from run import build, extract

assets = read("universe.json")
now = datetime.now(timezone.utc)
matches = []
manifest = []
for f in folder.glob("*.run"):
    r = read(f)
    r.pop("cost", None)
    manifest.append(r)
for market, companies in assets.items():
    items = read(folder / (market + ".json"))
    followers = {
        p["channel"]: p.get("subscribers") for p in items if p["type"] == "channel"
    }
    posts = [
        dict(
            source="Telegram",
            date=p["date"],
            url=p["url"],
            text=p["text"],
            views=p.get("views"),
            followers=followers.get(p["channel"]),
        )
        for p in items
        if p.get("text") and p.get("date")
    ]
    if market == "HKEX":
        for p in read(folder / "hkforum.json") + read(folder / "hkextended.json"):
            title = p["title"]
            if p["source_query"] not in title or any(
                x in title for x in ("赴美團聚", "嘉年華", "撞壆", "艾阿里")
            ):
                continue
            posts.append(
                dict(
                    source="LIHKG",
                    date=p["created_at"],
                    url=p["thread_url"],
                    text=title,
                    likes=p.get("like_count"),
                )
            )
    matches += extract(posts, companies, now)
    for ticker, names in companies.items():
        news = read(folder / (ticker + ".news"))
        manifest.append(
            dict(
                ticker=ticker,
                requestId=news["requestId"],
                cost=news["costDollars"]["total"],
                results=len(news["results"]),
            )
        )
        articles = {}
        for x in news["results"]:
            body = (x.get("title") or "") + " " + (x.get("text") or "")
            if x.get("publishedDate") and relevant(ticker, names, body):
                articles[x["url"]] = dict(
                    source="Exa", date=x["publishedDate"], text=body, url=x["url"]
                )
        matches += extract(articles.values(), {ticker: names}, now)
        for file in (folder / "naver.json", folder / "naverkr.json"):
            if market != "KRX":
                continue
            board = []
            for p in read(file):
                if p["type"] != "post" or p["stockCode"].split(".")[0].lstrip(
                    "0"
                ) != ticker.split(".")[0].lstrip("0"):
                    continue
                board.append(
                    dict(
                        source="Naver Finance",
                        date=p["writtenAt"],
                        url=p["url"],
                        text=ticker
                        + " "
                        + (p.get("title") or "")
                        + " "
                        + (p.get("text") or ""),
                        likes=p.get("likes"),
                        views=p.get("views"),
                    )
                )
            matches += extract(board, {ticker: names}, now)
archive = []
for market, channels in read("channels.json").items():
    for name in channels:
        path = private / "history" / (name + ".json")
        if not path.exists():
            continue
        old = [
            dict(p, source="Telegram")
            for p in read(path)
            if datetime.fromisoformat(p["date"]) <= now - timedelta(days=10)
        ]
        archive.extend(extract(old, assets[market], now, days=100))
out = Path("verified")
out.mkdir(exist_ok=True)
quotes = {
    t: read(private / "cache" / (t + ".json"))
    for group in assets.values()
    for t in group
}
data = dict(
    archive=archive,
    captured=now.isoformat(),
    mode="Apify + Exa • capped samples • see source counts",
    quotes=quotes,
    assets=assets,
    matches=matches,
)
save(out / "snapshot.json", data)
save(out / "runs.json", manifest)
build(data, out)
for r in read(out / "results.json"):
    print(
        r["ticker"], Counter(p["source"] for p in matches if p["ticker"] == r["ticker"])
    )
