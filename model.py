import re
from datetime import datetime, timedelta
from functools import lru_cache
from statistics import mean

import numpy as np


def stance(change, error, social, news, count):
    threshold = max(0.002, error / 2)
    if not count or abs(change) <= threshold:
        return "Flat"
    if change > 0 and social + news > 0:
        return "Long"
    if change < 0 and social + news < 0:
        return "Short"
    return "Flat"


UP = ["買入", "上升", "上漲", "上扬", "看好", "利好", "增長", "大升", "反彈", "升幅", "上調", "盈喜", "突破", "強勢", "עולה", "עלתה", "עלייה", "עליה", "עליות", "זינקה", "מזנקת", "רווח", "צמיחה", "קנייה", "חיובי", "growth", "gains", "profit", "upgrade", "bullish", "buy", "상승", "매수", "급등", "강세", "호재", "반등", "수혜", "호실적"]
DOWN = ["賣出", "下跌", "下調", "看淡", "利淡", "虧損", "大跌", "跌幅", "下滑", "盈警", "弱勢", "ירידה", "ירידות", "יורדת", "ירדה", "נפלה", "הפסד", "צניחה", "שלילי", "מכירה", "loss", "losses", "downgrade", "decline", "bearish", "sell", "하락", "매도", "급락", "약세", "악재", "하향", "부진"]


def contains(word, text):
    if re.search("[一-鿿가-힣]", word):
        return word in text
    return bool(re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text, re.IGNORECASE))


def relevant(symbol, aliases, text):
    code = symbol.split(".")[0]
    if any(contains(a, text) for a in aliases + [symbol, "$" + code]):
        return True
    if code.isdigit():
        return bool(
            re.search(r"(?<!\d)0*" + code + r"(?:\.HK\b|(?=[)）\s]|$))", text, re.IGNORECASE)
        )
    return contains(code, text)


def score(text):
    pos, neg = [sum(contains(w, text) for w in words) for words in (UP, DOWN)]
    return (pos - neg) / (1 + pos + neg)


def summarize(posts):
    social = [p for p in posts if p["source"] != "Exa"]
    news = [p for p in posts if p["source"] == "Exa"]

    def avg(items):
        return mean(p["score"] for p in items) if items else 0.0

    return len(social), avg(social), avg(news)


def rank(rows):
    return sorted(
        (r for r in rows if r["mentions"]),
        key=lambda r: (-r["mentions"], -r["social"], r["ticker"]),
    )[:5]


def fit_panel(data):
    """Estimate a shared text effect using only completed returns at each cutoff."""
    captured = datetime.fromisoformat(data["captured"])
    examples = []
    for ticker, quote in data["quotes"].items():
        posts = [
            dict(p, dt=datetime.fromisoformat(p["date"]))
            for p in data["matches"] + data.get("archive", [])
            if p["ticker"] == ticker
        ]
        bars = quote["bars"]
        for (date, close), (target, nxt) in zip(bars, bars[1:]):
            end = datetime.fromisoformat(date + "T18:00:00+00:00")
            if end < captured - timedelta(days=98) or end >= captured:
                continue
            window = [p for p in posts if end - timedelta(days=2) < p["dt"] <= end]
            if not window:
                continue
            count, s, n = summarize(window)
            examples.append((target, [s, n, np.log1p(count)], nxt / close - 1))

    @lru_cache(None)
    def fit(date):
        known = [e for e in examples if e[0] <= date]
        if len(known) < 12 or len({e[0] for e in known}) < 2:
            return None
        x = np.array([e[1] for e in known])
        y = np.array([e[2] for e in known])
        centered = x - x.mean(0)
        coef = np.linalg.solve(
            centered.T @ centered + 10 * np.eye(3), centered.T @ (y - y.mean())
        )
        return coef, len(known)

    return fit


def forecast(bars, posts, captured, panel=None):
    # Each historical decision uses only texts published by 18 UTC that day.
    dates, closes = zip(*bars)
    c = np.array(closes, float)
    if len(c) < 100:
        raise ValueError("Insufficient price history")
    ret = np.diff(c) / c[:-1]
    x, signals = [], []
    for i in range(10, len(c)):
        end = datetime.fromisoformat(dates[i] + "T18:00:00+00:00")
        if i == len(c) - 1:
            end = captured
        window = [p for p in posts if end - timedelta(days=2) < p["dt"] <= end]
        count, s, n = summarize(window)
        x.append([ret[i - 1], c[i] / c[i - 5] - 1, ret[i - 10 : i].std()])
        signals.append([s, n, np.log1p(count)])
    x, signals, y = np.array(x), np.array(signals), ret[10:]

    def predict(i):
        train = x[:i]
        z = (x[: i + 1] - train.mean(0)) / np.maximum(train.std(0), 1e-6)
        b = np.linalg.solve(
            z[:-1].T @ z[:-1] + 20 * np.eye(z.shape[1]),
            z[:-1].T @ (y[:i] - y[:i].mean()),
        )
        return float(y[:i].mean() + z[-1] @ b)

    history = []
    for i in range(len(y) - 60, len(y) + 1):
        estimate = predict(i)
        if i < len(y):
            cut = datetime.fromisoformat(dates[i + 10] + "T18:00:00+00:00")
            fit = panel(dates[i + 10]) if panel else None
            eligible = (
                fit is not None
                and captured - timedelta(days=98) <= cut < captured
                and signals[i, 2] > 0
            )
            scenario = estimate + (signals[i] @ fit[0] if eligible else 0)
            history.append(
                dict(
                    date=dates[i + 10],
                    target=dates[i + 11],
                    forecast=estimate,
                    actual=float(y[i]),
                    scenario=float(scenario) if eligible else None,
                    majority=int(np.sign(np.sign(y[:i]).sum())),
                    text_model=bool(eligible),
                    training_rows=fit[1] if fit else 0,
                )
            )
    p = np.array([h["forecast"] for h in history])
    a = y[-60:]
    accuracy = float(np.mean(np.sign(p) == np.sign(a)))
    base = float(np.mean([h["majority"] for h in history] == np.sign(a)))
    mae, naive = float(abs(p - a).mean()), float(abs(a).mean())
    fit = panel(dates[-1]) if panel else None
    adjustment = signals[-1] @ fit[0] if fit else 0
    return dict(
        as_of=dates[-1],
        close=c[-1],
        support=min(c[-20:]),
        resistance=max(c[-20:]),
        price_forecast=c[-1] * (1 + estimate),
        scenario=c[-1] * (1 + estimate + adjustment),
        panel_rows=fit[1] if fit else 0,
        direction="Up"
        if estimate + adjustment > 0
        else "Down"
        if estimate + adjustment < 0
        else "Flat",
        position=stance(estimate + adjustment, mae, *signals[-1]),
        expected_return=float(estimate + adjustment),
        threshold=max(0.002, mae / 2),
        accuracy=accuracy,
        baseline=base,
        mae=mae,
        naive=naive,
        model="Price only",
        history=history,
    )
