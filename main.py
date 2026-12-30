"""Collect the prices, analyse them, and write docs/data.json and docs/prices.xlsx for the page."""
import json
from pathlib import Path

import pandas as pd

import excel
import investing
import scraper
from analysis import ALERT_PCT, monthly_table, relationship, same_contract_change

DOCS = Path(__file__).parent / "docs"
DATA = DOCS / "data.json"
CURRENCY = {"Aluminium": "USD", "PVC": "CNY"}
EXCHANGE = {
    "Aluminium": "Sina Finance (London Metal Exchange)",
    "PVC": "Sina Finance (Dalian Commodity Exchange)",
}


def collect():
    """Daily exchange prices and daily changes of both materials."""
    pvc, contracts = scraper.exchange_pvc()
    aluminium = scraper.exchange_aluminium()["close"]
    start = (pd.Timestamp.now() - pd.DateOffset(years=scraper.YEARS)).normalize().replace(day=1)
    prices = {"Aluminium": aluminium[start:], "PVC": pvc["close"][start:]}
    changes = {"Aluminium": aluminium.pct_change()[start:], "PVC": same_contract_change(pvc, contracts)[start:]}
    for material, price in prices.items():
        print(f"{material}: {price.iloc[-1]:,.2f} on {price.index[-1]:%Y-%m-%d} from {EXCHANGE[material]}")
    return prices, changes


def latest_price(price, change, today):
    year_ago = price.asof(today - pd.DateOffset(years=1))
    return {
        "price": price.iloc[-1],
        "date": f"{price.index[-1]:%Y-%m-%d}",
        "change": round(change.iloc[-1] * 100, 2),
        "previous": round(price.iloc[-1] / (1 + change.iloc[-1]), 2),  # inside one contract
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
    fetched_at = pd.Timestamp.now("Asia/Tashkent")
    prices, changes = collect()
    pages = json.loads(investing.FILE.read_text())  # saved by investing.py
    from_pages = {m: {**investing.latest(p), "currency": CURRENCY[m]} for m, p in pages.items()}
    today = max(price.index[-1] for price in prices.values())
    latest = {
        m: {**latest_price(prices[m], changes[m], today), "currency": CURRENCY[m], "source": EXCHANGE[m]}
        for m in prices
    }
    months = {m: monthly_table(prices[m], changes[m]) for m in prices}
    link = relationship(changes)
    # On these days the quoted PVC price jumped because the contract changed.
    switched = (prices["PVC"].pct_change() - changes["PVC"]).abs() > 0.0005

    excel.write(
        DOCS / "prices.xlsx",
        {
            "Latest": excel.latest_sheet(from_pages, latest, fetched_at),
            "Investing.com": excel.investing_sheet(pages, CURRENCY),
            "Daily": excel.daily_sheet(prices, changes, switched, CURRENCY),
            "Monthly": excel.monthly_sheet(months, CURRENCY),
            "Relationship": excel.relationship_sheet(link),
        },
    )
    data = {
        "fetched_at": fetched_at.isoformat(timespec="seconds"),
        "investing": from_pages,
        "latest": latest,
        "alert_pct": ALERT_PCT,
        "telegram": "https://t.me/alu_pvc_narx_bot",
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
