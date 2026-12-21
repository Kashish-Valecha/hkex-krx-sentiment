import argparse
import csv
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from model import fit_panel, forecast, rank, relevant, score, summarize
from report import render


def read(p):
    return json.loads(Path(p).read_text(encoding="utf8"))


def save(path, value):
    path.write_text(
        json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf8",
    )


def extract(items, assets, now, days=10):
    seen, output = set(), []
    for post in items:
        dt = datetime.fromisoformat(post["date"].replace("Z", "+00:00"))
        if not dt.tzinfo:
            raise ValueError("Timestamp requires UTC offset")
        dt = dt.astimezone(UTC)
        if not now - timedelta(days=days) < dt <= now:
            continue
        body = " ".join(re.sub(r"https?://\S+", "", post["text"]).split())
        key = (post["source"], body.casefold())
        if key in seen:
            continue
        seen.add(key)
        for t, names in assets.items():
            parts = [
                s for s in re.split(r"-{4,}|[。！？\n]", body) if relevant(t, names, s)
            ]
            if not parts:
                continue
            output.append(
                dict(
                    ticker=t,
                    date=dt.isoformat(),
                    score=sum(
                        score(
                            s
                            + " "
                            + ("上升" if "↑" in s else "下跌" if "↓" in s else "")
                        )
                        for s in parts
                    )
                    / len(parts),
                    **{
                        k: post.get(k)
                        for k in (
                            "source",
                            "url",
                            "likes",
                            "views",
                            "reposts",
                            "followers",
                        )
                    },
                )
            )
    return output


def build(data, folder):
    now = datetime.fromisoformat(data["captured"])
    records, screen = [], []
    panel = fit_panel(data)
    evaluation = []
    for market, assets in data["assets"].items():
        candidates = []
        for t, names in assets.items():
            posts = [
                dict(p, dt=datetime.fromisoformat(p["date"]))
                for p in data["matches"]
                if p["ticker"] == t
            ]
            count, s, n = summarize(posts)
            row = dict(
                exchange=market,
                ticker=t,
                name=names[0],
                mentions=count,
                social=s,
                news=n,
                telegram=sum(p["source"] == "Telegram" for p in posts),
                forum=sum(p["source"] in ("LIHKG", "Naver Finance") for p in posts),
                articles=sum(p["source"] == "Exa" for p in posts),
            )
            screen.append(row)
            candidates.append(row)
        selected = rank(candidates)
        for row in candidates:
            t = row["ticker"]
            quote = data["quotes"][t]
            posts = [
                dict(p, dt=datetime.fromisoformat(p["date"]))
                for p in data["matches"]
                if p["ticker"] == t
            ]
            bars = [
                b
                for b in quote["bars"]
                if b[0] < now.date().isoformat()
                or (
                    b[0] == now.date().isoformat()
                    and now.hour >= {"HKEX": 9, "KRX": 8}[market]
                )
            ]
            posts.extend(
                dict(p, dt=datetime.fromisoformat(p["date"]))
                for p in data.get("archive", [])
                if p["ticker"] == t
            )
            result = dict(
                **row, unit=quote["currency"], **forecast(bars, posts, now, panel)
            )
            evaluation.extend(
                dict(ticker=t, **h)
                for h in result["history"]
                if h["scenario"] is not None
            )
            if row in selected:
                records.append(result)
    records.sort(
        key=lambda r: (r["exchange"], -r["mentions"], -r["social"], r["ticker"])
    )
    if evaluation:
        with (folder / "all_candidates.csv").open(
            "w", newline="", encoding="utf8"
        ) as stream:
            w = csv.DictWriter(stream, fieldnames=list(evaluation[0]))
            w.writeheader()
            w.writerows(evaluation)
    data["evaluation"] = evaluation
    save(folder / "results.json", records)
    for name, rows in [
        ("screen", screen),
        ("ranking", records),
        (
            "backtest",
            [dict(ticker=r["ticker"], **h) for r in records for h in r["history"]],
        ),
    ]:
        if not rows:
            raise ValueError("No matches")
        with (folder / (name + ".csv")).open("w", newline="", encoding="utf8") as f:
            w = csv.DictWriter(
                f, [k for k in rows[0] if k != "history"], extrasaction="ignore"
            )
            w.writeheader()
            w.writerows(rows)
    render(data, records, folder)
    print([(r["ticker"], r["mentions"], round(r["social"], 2)) for r in records])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("replay"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    build(read("verified/snapshot.json"), args.out)
