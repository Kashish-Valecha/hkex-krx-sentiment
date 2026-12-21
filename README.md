# Hong Kong and Korea sentiment forecasting

This Python project ranks five HKEX and five KRX stocks from two 12-stock watchlists, then estimates each next trading session's closing price. Start with [the saved report](verified/report.html) in a browser after cloning. The saved snapshot runs offline without credentials.

## Run the agent

From the repository root with Python 3.11 or newer, preferably inside a virtual environment, run

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python run.py
python dashboard.py
```

Open [the local dashboard](http://127.0.0.1:8766/) and watch the feed counts and progress log. **Run again** requests fresh Yahoo daily bars and public Telegram previews. The dashboard reuses saved forum and Exa records within the ten-day window, preserves newer saved closes when a feed lags and makes no paid calls. The data are daily closes in HKD and KRW. Stop with Ctrl+C. For an offline run, open replay/report.html after the third command.

## Reproduce collection

The following optional commands consume provider credits. Check prices and limits first. Set APIFY_TOKEN and EXA_API_KEY as environment variables or store them in .private/market-keys.env, one NAME=value per line. Keep that folder outside version control. Run from a disposable clone because assembly replaces the verified snapshot. MARKET_WORK overrides .private if a different working folder is needed.

```sh
python feeds.py .private/cache
python collect.py HKEX KRX hkforum hkextended naver naverkr
python news.py
python history.py
python assemble.py
```

With MARKET_WORK set, pass its cache subdirectory to feeds.py. The provider scripts cache job IDs and raw datasets for resumption. Use an empty work directory for a new capture. Check saved job states and the output count for each source. The runs manifest includes earlier failed attempts for transparency. Exa uses standard news search for each candidate. The additional public Telegram history only supplies older observations for validation.

| Platform | Apify actor | Actor ID |
|---|---|---|
| Telegram, both markets | [thatmike1/telegram-channel-scraper](https://apify.com/thatmike1/telegram-channel-scraper) | viHlIpAUs71LHodeG |
| LIHKG, Hong Kong | [claude_code_reviewer/lihkg-scraper](https://apify.com/claude_code_reviewer/lihkg-scraper) | pwCnD34epqg3YfeMB |
| Naver Finance, Korea | [hgservices/naver-stock-discussion-scraper](https://apify.com/hgservices/naver-stock-discussion-scraper) | xXFbG2oX6UpaPtcTC |

## Evidence and coverage

- [Run manifest](verified/runs.json) records Apify inputs, job and dataset IDs, and Exa request IDs. Project code reads text from private responses. The distributed [snapshot](verified/snapshot.json) retains timestamps, evidence links, scores, available engagement data and price bars. Replay begins at the scored records.
- [Full screen](verified/screen.csv) lists every candidate. [Ranking](verified/ranking.csv) shows the selected ten, their source counts, support, resistance, research position and forecasts. The scenario column is the sentiment-adjusted price.
- [Price checks](verified/backtest.csv) include 60 expanding-window forecasts per selected ticker. [Sentiment checks](verified/all_candidates.csv) include every eligible ticker and date across both watchlists. Historical forecast and actual values are decimal returns.

Ten-day mention counts exclude Exa. Each source is deduplicated by normalized text within the collection batch. Multiple stocks can appear in one post. LIHKG uses names, codes and cashtags. Naver posts inherit their board ticker. Local matching also checks native aliases and ignores URL text. Search caps and platform availability limit coverage. Xiaomi and HSBC have both social platforms in the selected Hong Kong set. The other three have Telegram and Exa. All five Korean selections have both social sources and Exa. Channel subscribers approximate audience. Missing likes, reposts, views and follower data stay null. The providers supplied no repost counts in this capture.

## Forecast design

The saved run contains 461 paired predictions over 60 target dates. Mean absolute return error was 2.755% with sentiment and 2.733% for the price baseline. Sentiment did not improve average error on this sample. The longer history primarily measures Telegram activity because the forum and Exa pulls cover only the recent window. All ten current signals are Flat. The tests cover Long, Short and Flat independently.

For each matching section, the number of positive terms minus negative terms is divided by one plus total hits. Section scores are averaged per post and posts are equally weighted. A zero can reflect unrecognized language. Automated alerts and product news can influence scores. The ranking uses mentions, then sentiment and ticker for ties. Support and resistance are 20-session closing extremes.

The baseline fits standardized ridge regression to trailing one-day and five-day returns and ten-day volatility. A separate pooled ridge model estimates slopes from centered social sentiment, news sentiment and log mention count over the preceding 48 hours. It adds the fitted contribution relative to zero activity to the baseline. The pool requires 12 observations across at least two outcome dates. Direction follows the forecast. Long and Short require recent posts, agreement with combined sentiment and an expected move exceeding both 0.2% and half the historical baseline mean absolute error. Otherwise the position is Flat. The agent places no trades.

Historical decisions use 18 UTC as the text cutoff and only completed outcomes through that day. The current forecast uses capture time. Earlier Telegram previews extend the history up to 100 days, with uneven coverage. The historical comparison scores the same dates for both forecasts, including stocks outside today's top five. Temporal splits address look-ahead, but historical post edits, delayed availability, limited forum and news depth, correlated stocks and unadjusted prices remain limitations. The reported comparison is exploratory. The most recent prediction awaits the next close.
