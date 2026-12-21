import unittest
from datetime import UTC, datetime, timedelta

from model import fit_panel, forecast, rank, relevant, score, stance, summarize
from run import extract, read


class TestPipeline(unittest.TestCase):
    def test_stance(self):
        self.assertEqual(stance(0.025, 0.02, 0.3, 0.2, 4), "Long")
        self.assertEqual(stance(-0.025, 0.02, -0.3, 0.2, 4), "Short")
        self.assertEqual(stance(0.001, 0.02, 0.3, 0.2, 4), "Flat")
        self.assertEqual(stance(0.025, 0.02, -0.3, 0.2, 4), "Flat")
        self.assertEqual(stance(0.025, 0.02, 0.3, 0.2, 0), "Flat")

    def test_panel_causality(self):
        d = read("verified/snapshot.json")
        cutoff = d["quotes"]["0700.HK"]["bars"][-2][0]
        a = fit_panel(d)(cutoff)
        for quote in d["quotes"].values():
            for bar in quote["bars"]:
                if bar[0] > cutoff:
                    bar[1] *= 2
        for p in d["matches"]:
            if p["date"][:10] > cutoff:
                p["score"] = -1
        b = fit_panel(d)(cutoff)
        self.assertIsNotNone(a)
        self.assertEqual(a[1], b[1])
        self.assertTrue((a[0] == b[0]).all())

    def test_window_and_engagement(self):
        d = read("verified/snapshot.json")
        now = datetime.fromisoformat(d["captured"])
        for p in d["matches"]:
            self.assertTrue(
                now - timedelta(days=10) < datetime.fromisoformat(p["date"]) <= now
            )
            self.assertTrue({"likes", "reposts", "views", "followers"} <= p.keys())
            self.assertLessEqual(abs(p["score"]), 1)
        self.assertTrue(
            all(
                datetime.fromisoformat(p["date"]) <= now - timedelta(days=10)
                for p in d["archive"]
            )
        )

    def test_dashboard_packaged(self):
        from pathlib import Path

        self.assertTrue(Path("dashboard.py").exists())
        self.assertIn("Run again", Path("dashboard.html").read_text(encoding="utf8"))

    def test_provider_coverage(self):
        rows = read("verified/results.json")
        self.assertTrue(all(r["articles"] and r["panel_rows"] >= 12 for r in rows))
        for market in ("HKEX", "KRX"):
            self.assertTrue(
                any(
                    r["telegram"] and r["forum"]
                    for r in rows
                    if r["exchange"] == market
                )
            )
        self.assertTrue(all(r["telegram"] + r["forum"] == r["mentions"] for r in rows))

    def test_bounds(self):
        for s in ["buy profit growth gains", "跌幅 下跌", "עלייה", "", "升幅 " * 100]:
            self.assertLessEqual(abs(score(s)), 1)
        self.assertLess(score("ירידה"), 0)
        self.assertGreater(score("上升"), 0)

    def test_counts(self):
        now = datetime.now(UTC)
        p = dict(date=now.isoformat(), text="$0700 growth", source="Telegram")
        items = [
            p,
            p,
            dict(p, source="Exa"),
            dict(p, text="Tencent", date=(now - timedelta(days=11)).isoformat()),
        ]
        matches = extract(items, {"0700.HK": ["Tencent"]}, now)
        self.assertEqual(len(matches), 2)
        self.assertEqual(summarize(matches)[0], 1)
        self.assertFalse(relevant("0005.HK", ["HSBC"], "5 percent"))

    def test_selection(self):
        rows = [dict(ticker=str(i), mentions=i, social=0) for i in range(9)]
        self.assertEqual([r["ticker"] for r in rank(rows)], list("87654"))
        rows[1]["mentions"] = 10
        self.assertEqual(rank(rows)[0]["ticker"], "1")

    def test_walk_forward(self):
        d = read("verified/snapshot.json")
        bars = d["quotes"]["0700.HK"]["bars"]
        now = datetime.fromisoformat(d["captured"])
        a = forecast(bars, [], now)
        bars[-1][1] *= 1.1
        b = forecast(bars, [], now)
        self.assertEqual(len(a["history"]), 60)
        self.assertEqual(
            [h["forecast"] for h in a["history"]], [h["forecast"] for h in b["history"]]
        )
        self.assertNotEqual(a["history"][-1]["actual"], b["history"][-1]["actual"])

    def test_sample(self):
        data = read("verified/results.json")
        for market in ("HKEX", "KRX"):
            group = [r for r in data if r["exchange"] == market]
            self.assertEqual(len(group), 5)
            self.assertEqual(rank(group), group)
            self.assertTrue(all(abs(r["social"]) <= 1 for r in group))
            self.assertGreater(len(set(r["mentions"] for r in group)), 1)
