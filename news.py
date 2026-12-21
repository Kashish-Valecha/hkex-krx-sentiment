from collect import ThreadPoolExecutor, fetch, folder, json, os, read, save, since, time


def search(pair):
    ticker, aliases = pair
    file = folder / (ticker + ".news")
    if file.exists():
        return
    payload = dict(
        query=f"{aliases[0]} {ticker} stock earnings shares",
        category="news",
        type="auto",
        numResults=8,
        startPublishedDate=since,
        contents={"text": {"maxCharacters": 700}},
    )
    try:
        data = json.loads(
            fetch(
                "https://api.exa.ai/search",
                payload,
                {"x-api-key": os.environ["EXA_API_KEY"]},
            )
        )
        save(file, data)
        print(
            ticker,
            len(data["results"]),
            data.get("costDollars", {}).get("total"),
            flush=True,
        )
    except Exception as e:
        print(ticker, type(e).__name__, getattr(e, "code", None))
    time.sleep(0.6)


if __name__ == "__main__":
    tasks = [pair for group in read("universe.json").values() for pair in group.items()]
    assert len(tasks) <= 24
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(search, tasks))
