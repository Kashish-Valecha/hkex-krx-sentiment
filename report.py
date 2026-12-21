from html import escape as esc
from urllib.parse import urlparse


def render(data, records, folder):
    body = ""
    for market, assets in data["assets"].items():
        rows = [r for r in records if r["exchange"] == market]
        body += f"<h2>{esc(market)} <small>Top {len(rows)} of {len(assets)} candidates</small></h2>"
        if not rows:
            body += "<p>No matching posts</p>"
            continue
        body += """<div><table><thead><tr><th>Company</th><th>Mentions</th><th>Social</th><th>Exa</th>
        <th>Last close</th><th>Price baseline</th><th>Sentiment n+1</th><th>Direction</th><th>Position</th>
        <th>Support / resistance</th><th>Hit / majority</th><th>MAE / flat</th></tr></thead><tbody>"""
        for r in rows:
            weak = r["accuracy"] <= r["baseline"] or r["mae"] >= r["naive"]
            news = f"{r['news']:+.2f}" if r["articles"] else "—"
            body += f"""<tr><td><b>{esc(r["name"])}</b><small>{esc(r["ticker"])}</small></td>
            <td>{r["mentions"]}<meter max="{rows[0]["mentions"]}" value="{r["mentions"]}"></meter><small>{r["telegram"]} TG / {r["forum"]} forum</small></td>
            <td>{r["social"]:+.2f}</td><td>{news}</td><td>{r["close"]:,.2f}<small>{r["unit"]} · {r["as_of"]}</small></td>
            <td>{r["price_forecast"]:,.2f}<small>{r["model"]}</small></td><td>{r["scenario"]:,.2f}</td>
            <td>{r["direction"]}</td><td>{r["position"]}<small>{r["expected_return"]:+.2%}</small></td><td>{r["support"]:,.2f} / {r["resistance"]:,.2f}</td>
            <td class="{"weak" if weak else ""}">{r["accuracy"]:.1%} / {r["baseline"]:.1%}</td>
            <td>{r["mae"]:.2%} / {r["naive"]:.2%}</td></tr>"""
        body += "</tbody></table></div>"
        for r in rows:
            links = []
            for p in data["matches"]:
                if (
                    p["ticker"] != r["ticker"]
                    or not p["url"]
                    or urlparse(p["url"]).scheme != "https"
                ):
                    continue
                links.append(
                    f"""<a href="{esc(p["url"])}">{esc(p["source"])} {p["date"][:10]} ({p["score"]:+.2f})</a>"""
                )
            body += f"<details><summary>{esc(r['ticker'])} · matched posts and news</summary>{' · '.join(links)}</details>"
    checks = data["evaluation"]
    if checks:

        def error(key):
            return sum(abs(h[key] - h["actual"]) for h in checks) / len(checks)

        body += f"""<h2>Walk forward sentiment evaluation</h2><p>Across {len(checks)} historical ticker sessions with matching recent posts,
        the scenario had {error("scenario"):.3%} mean absolute error versus {error("forecast"):.3%} for the model on the same dates.
        The comparison includes all eligible stocks across {len(set(h["target"] for h in checks))} dates. Direction was correct in {sum((h["scenario"] > 0) == (h["actual"] > 0) and h["actual"] != 0 for h in checks) / len(checks):.1%} of cases. Coverage varies by date.</p>"""
    page = (
        """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Market mentions and next-session forecasts</title><style>
    body{font:15px/1.55 system-ui;color:#122e3d;background:#f4f7f8;margin:3vw}
    h1{font-size:clamp(24px,3vw,40px);letter-spacing:-1px;margin:8px 0}h2{margin:32px 0 10px}
    h2 small{display:inline;margin-left:12px}strong,.weak{color:#a24314}div{overflow:auto;margin-bottom:14px}
    table{width:100%;background:white;border-collapse:collapse;font:13px system-ui;font-variant-numeric:tabular-nums}
    td,th{padding:12px 9px;text-align:right;border-bottom:1px solid #dde6eb;white-space:nowrap}
    td:first-child,th:first-child{text-align:left}th{background:#163c4c;color:white}small,meter{display:block;color:#546974;font-size:12px}
    meter{width:70px;margin-left:auto}summary,a{color:#076663;cursor:pointer}p{max-width:1000px}
    </style><body>"""
        + f"""<strong>{esc(data["mode"])}</strong><h1>Market mentions and next-session forecasts</h1>
    <p>Ten days ending {data["captured"][:16].replace("T", " ")} UTC. Counts include channel broadcasts and automated alerts.
    Rankings cover the sampled candidates and posts only. TG means Telegram. Forum counts use LIHKG for HKEX and Naver Finance for KRX. News is excluded from counts. A dash means no matched news.</p>
    <p>Sentiment n+1 combines the price baseline with a pooled regression on recent social and news scores and post volume. It determines direction.
    Long or Short requires recent social activity, agreement with combined sentiment and a move exceeding half the baseline error or 0.2%, whichever is higher. Otherwise the research signal is Flat. HKD denotes Hong Kong dollars and KRW denotes Korean won.</p>
    {body}<h2>How to read the backtest</h2><p>Each row compares 60 price-only one-session forecasts with realized returns.
    Hit rate measures correct direction. Majority always predicts the most frequent historical sign in the training period.
    Mean absolute error (MAE) compares forecast returns with actual returns. Flat assumes no price change.
    Orange marks a model that failed to beat at least one benchmark. A hit rate below 50% means more misses than hits.
    A short test and selection using current popularity limit what these results establish.</p>
    <p>Support and resistance are the lowest and highest closes over 20 sessions. Sentiment ranges from −1 to +1.
    Zero can mean no recognized words. Expand a ticker to inspect source links.</p></body></html>"""
    )
    page=page.replace('</body>',"""<script>
    for(const table of document.querySelectorAll('table')){
      for(const i of [1,2,6]){
        const th=table.tHead.rows[0].cells[i],button=document.createElement('button')
        button.style='background:transparent;color:white;font:inherit;cursor:pointer;border:0'
        button.textContent=th.textContent+' ↕'
        th.replaceChildren(button)
        let order=-1
        button.onclick=()=>{
          const body=table.tBodies[0],rows=Array.from(body.rows)
          const val=r=>r.cells[i].firstChild.textContent.trim()
          rows.sort((a,b)=>order*(i===6?val(a).localeCompare(val(b)):Number(val(a))-Number(val(b))))
          body.append(...rows)
          order*=-1
        }
      }
    }
    </script></body>""")
    (folder / "report.html").write_text(page, encoding="utf8")
