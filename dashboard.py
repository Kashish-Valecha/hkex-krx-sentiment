import json
import os
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock, Thread

from feeds import prices, telegram
from run import build, extract, read

PORT = int(os.environ.get("PORT", "8766"))
os.chdir(Path(__file__).resolve().parent)
out = Path("dashboard-output")
out.mkdir(exist_ok=True)
state = dict(log=[], rows=[], done=0, total=33, busy=False, phase="Ready")
lock = Lock()


def log(msg):
    state["log"] = [
        datetime.now(UTC).strftime("%H:%M:%S") + "  " + msg
    ] + state["log"][:45]


def refresh():
    try:
        data = read("verified/snapshot.json")
        channels = read("channels.json")
        start = datetime.now(UTC)
        state.update(
            done=0,
            log=[],
            phase="Refreshing public feeds",
            saved=data["captured"][:16].replace("T", " "),
        )
        log("Loaded saved Apify and Exa records")
        fresh = []
        counts = [0, 0]
        with ThreadPoolExecutor(8) as pool:
            tasks = {
                pool.submit(telegram, ch, start - timedelta(days=10), 1): (market, ch)
                for market, chs in channels.items()
                for ch in chs
            }
            tasks.update({pool.submit(prices, t): (None, t) for t in data["quotes"]})
            state["total"] = len(tasks) + 1
            for job in as_completed(tasks):
                market, key = tasks[job]
                try:
                    value = job.result()
                    if not value:
                        log(key + " · no fresh data")
                    elif market:
                        counts[1] += 1
                        items = extract(
                            [dict(p, source="Telegram") for p in value],
                            data["assets"][market],
                            datetime.now(UTC),
                        )
                        fresh.extend(items)
                        log(key + f" · {len(value)} posts checked")
                    else:
                        counts[0] += 1
                        if value["bars"][-1][0] < data["quotes"][key]["bars"][-1][0]:
                            log(
                                key
                                + " · retained newer saved close "
                                + data["quotes"][key]["bars"][-1][0]
                            )
                        else:
                            data["quotes"][key] = value
                            log(key + " · daily bars through " + value["bars"][-1][0])
                except Exception as e:
                    log(key + " · " + type(e).__name__)
                state.update(
                    done=state["done"] + 1, quotes=counts[0], channels=counts[1]
                )
        now = datetime.now(UTC)
        merged = {
            (p["ticker"], p["url"]): p
            for p in data["matches"]
            if datetime.fromisoformat(p["date"]) > now - timedelta(days=10)
        }
        n = len(merged)
        for p in fresh:
            merged.setdefault((p["ticker"], p["url"]), p)
        log(f"{len(merged) - n} new ticker mentions after deduplication")
        data["archive"].extend(
            p
            for p in data["matches"]
            if datetime.fromisoformat(p["date"]) <= now - timedelta(days=10)
        )
        data.update(
            matches=list(merged.values()),
            captured=now.isoformat(),
            mode="Public refresh with saved Apify and Exa inputs",
        )
        state.update(phase="Fitting models and checking forecasts")
        build(data, out)
        rows = read(out / "results.json")
        state.update(
            rows=[{k: v for k, v in r.items() if k != "history"} for r in rows],
            done=state["total"],
            phase="Run complete",
        )
        log(
            f"{len(rows)} forecasts · {sum(len(r['history']) for r in rows)} backtest observations"
        )
    except Exception as e:
        traceback.print_exc()
        state.update(phase="Run failed")
        log(type(e).__name__)
    finally:
        state["busy"] = False


def launch():
    with lock:
        if not state["busy"]:
            state.update(busy=True, done=0, quotes=0, channels=0)
            Thread(target=refresh, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        if (
            self.path != "/refresh"
            or self.headers.get("Origin") != f"http://127.0.0.1:{PORT}"
        ):
            return self.send_error(403)
        launch()
        self.send_response(204)
        self.end_headers()

    def do_GET(self):
        if self.path == "/status":
            body = json.dumps(state).encode()
        elif self.path == "/":
            body = Path("dashboard.html").read_bytes()
        elif self.path == "/report" and (out / "report.html").exists():
            body = (out / "report.html").read_bytes()
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header(
            "Content-Type",
            ("application/json" if self.path == "/status" else "text/html")
            + "; charset=utf-8",
        )
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Open http://127.0.0.1:{PORT}/", flush=True)
    launch()
    server.serve_forever()
