"""Read both Investing.com pages and save their daily prices in docs/investing.json.

Runs on a computer with Chrome, because Investing.com does not open on GitHub's servers.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

import scraper

FILE = Path(__file__).parent / "docs" / "investing.json"
PAGES = {"Aluminium": "aluminum", "PVC": "pvc-com-futures"}


def merge(saved, prices, fetched_at):
    """Add the new prices to the saved days. A page that did not open keeps its old prices and time."""
    if prices is None:
        return saved
    new = {f"{day:%Y-%m-%d}": price for day, price in prices.items()}
    return {"fetched_at": fetched_at, "daily": dict(sorted({**saved.get("daily", {}), **new}.items()))}


def latest(saved):
    """The newest price of one material, and its change from the day before."""
    days = list(saved["daily"].items())
    date, price = days[-1]
    return {
        "price": price,
        "date": date,
        "change": round((price / days[-2][1] - 1) * 100, 2) if len(days) > 1 else None,
        "fetched_at": saved["fetched_at"],
    }


def main():
    saved = json.loads(FILE.read_text()) if FILE.exists() else {}
    with ThreadPoolExecutor() as pool:
        pages = dict(zip(PAGES, pool.map(scraper.investing, PAGES.values())))
    if all(prices is None for prices in pages.values()):
        raise SystemExit("Investing.com did not open")
    now = pd.Timestamp.now("Asia/Tashkent").isoformat(timespec="seconds")
    result = {m: merge(saved.get(m, {}), prices, now) for m, prices in pages.items()}
    FILE.write_text(json.dumps({m: r for m, r in result.items() if r}, indent=1))
    for material, r in result.items():
        print(material, latest(r) if r else "no price yet")


if __name__ == "__main__":
    main()
