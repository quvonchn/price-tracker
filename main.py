"""Collect the prices, analyse them, and write docs/data.json and docs/prices.xlsx for the page."""
import json
import os
from pathlib import Path

import pandas as pd

import excel
import scraper
from analysis import ALERT_PCT, alerts, combine, monthly_table, relationship, same_contract_change

DOCS = Path(__file__).parent / "docs"
DATA = DOCS / "data.json"
# The 5-minute checks on GitHub use only the exchange prices, because Investing.com does not open there.
SKIP_INVESTING = os.getenv("SKIP_INVESTING") == "true"
CURRENCY = {"Aluminium": "USD", "PVC": "CNY"}


def collect():
    """Daily prices, daily changes and the source of the latest price, for both materials."""
    pvc, contracts = scraper.exchange_pvc()
    prices, changes, sources = {}, {}, {}
    start = (pd.Timestamp.now() - pd.DateOffset(years=scraper.YEARS)).normalize().replace(day=1)
    for material, slug, exchange, exchange_name in (
        ("Aluminium", "aluminum", scraper.exchange_aluminium(), "Sina Finance (London Metal Exchange)"),
        ("PVC", "pvc-com-futures", pvc, "Sina Finance (Dalian Commodity Exchange)"),
    ):
        price, from_investing = combine(exchange["close"], None if SKIP_INVESTING else scraper.investing(slug))
        change = price.pct_change()
        if material == "PVC" and not from_investing:
            change = same_contract_change(pvc, contracts)
        prices[material], changes[material] = price[start:], change[start:]
        sources[material] = "Investing.com" if from_investing else exchange_name
        print(f"{material}: {price.iloc[-1]:,.2f} on {price.index[-1]:%Y-%m-%d} from {sources[material]}")
    return prices, changes, sources


def latest_price(price, change, today):
    year_ago = price.asof(today - pd.DateOffset(years=1))
    return {
        "price": price.iloc[-1],
        "date": f"{price.index[-1]:%Y-%m-%d}",
        "change": round(change.iloc[-1] * 100, 2),
        "year_change": round((price.iloc[-1] / year_ago - 1) * 100, 2),
    }


def for_charts(prices, changes, date_format):
    """While a market is closed, its last price stays and the change is empty."""
    table = pd.concat(prices, axis=1, sort=True).ffill().dropna()
    result = {"dates": [f"{day:{date_format}}" for day in table.index]}
    for material in prices:
        change = (changes[material] * 100).round(2).reindex(table.index)
        result[material] = {
            "price": table[material].round(2).tolist(),
            "change": [None if pd.isna(c) else c for c in change],
        }
    return result


def main():
    previous = json.loads(DATA.read_text()) if DATA.exists() else {}
    fetched_at = pd.Timestamp.now("Asia/Tashkent")
    prices, changes, sources = collect()
    today = max(price.index[-1] for price in prices.values())
    latest = {
        m: {**latest_price(prices[m], changes[m], today), "currency": CURRENCY[m], "source": sources[m]}
        for m in prices
    }
    months = {m: monthly_table(prices[m], changes[m]) for m in prices}
    link = relationship(changes)
    # On these days the quoted PVC price jumped because the contract changed.
    switched = (prices["PVC"].pct_change() - changes["PVC"]).abs() > 0.0005

    excel.write(
        DOCS / "prices.xlsx",
        {
            "Latest": excel.latest_sheet(latest, fetched_at),
            "Daily": excel.daily_sheet(prices, changes, switched, CURRENCY),
            "Monthly": excel.monthly_sheet(months, CURRENCY),
            "Relationship": excel.relationship_sheet(link),
        },
    )
    messages, reported = alerts(latest, previous.get("reported", []))
    channel = os.getenv("TELEGRAM_CHAT_ID", "")
    data = {
        "fetched_at": fetched_at.isoformat(timespec="seconds"),
        "latest": latest,
        "alert_pct": ALERT_PCT,
        "alerts": messages,
        "reported": reported,
        "telegram": f"https://t.me/{channel[1:]}" if channel.startswith("@") else None,
        "relationship": link,
        "pvc_switches": [f"{day:%Y-%m-%d}" for day in switched.index[switched]],
        "daily": for_charts(prices, changes, "%Y-%m-%d"),
        "monthly": for_charts(
            {m: t["last"] for m, t in months.items()}, {m: t["change"] for m, t in months.items()}, "%Y-%m"
        ),
    }
    DATA.write_text(json.dumps(data, allow_nan=False))


if __name__ == "__main__":
    main()
