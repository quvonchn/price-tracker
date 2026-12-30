"""Run with: python test.py"""
import pandas as pd

from analysis import monthly_table, reading, relationship, same_contract_change
from investing import latest, merge
from scraper import parse_history, to_price


def days(start, values):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


# Prices from a page
assert to_price("2,602.90") == 2602.90
for bad in ("0", "", "Just a moment..."):
    try:
        to_price(bad)
    except ValueError:
        pass
    else:
        raise AssertionError(bad)

# Both answer formats of the exchange history, and a contract that does not exist
assert parse_history('x=([{"d":"2026-12-28","c":"5298.000","v":"1120091"}]);')["close"].iloc[0] == 5298
assert parse_history('x=([{"date":"2026-12-24","close":"2583.000","volume":"16862"}]);')["volume"].iloc[0] == 16862
assert parse_history("x=(null);").empty

# Investing.com: new days are added, today's price is replaced, a failed page keeps the old prices
saved = merge({}, days("2026-12-21", [10, 11]), "t1")
assert latest(saved) == {"price": 11, "date": "2026-12-22", "change": 10.0, "fetched_at": "t1"}
assert merge(saved, None, "t2") == saved
assert merge(saved, days("2026-12-22", [12, 13]), "t2")["daily"] == {"2026-12-21": 10, "2026-12-22": 12, "2026-12-23": 13}
assert latest(merge({}, days("2025-03-07", [4809]), "t1"))["change"] is None

# A contract switch: the quoted price jumps 100 to 110, but the new contract rose only 1%
main = pd.DataFrame({"close": days("2026-12-14", [100, 110.0, 121.0]), "volume": days("2026-12-14", [5, 6, 7])})
old = pd.DataFrame({"close": days("2026-12-14", [100, 101.0, 102.0]), "volume": days("2026-12-14", [5, 1, 1])})
new = pd.DataFrame({"close": days("2026-12-14", [110 / 1.01, 110.0, 121.0]), "volume": days("2026-12-14", [2, 6, 7])})
assert same_contract_change(main, [old, new]).round(4).tolist()[1:] == [0.01, 0.1]

# The monthly change is last price against last price
price = days("2026-10-01", range(100, 165))
table = monthly_table(price, price.pct_change())
assert abs(table["change"].iloc[-1] - (table["last"].iloc[-1] / table["last"].iloc[-2] - 1)) < 1e-9

# Relationship
wave = days("2024-01-01", [0.01, -0.02, 0.015, -0.005] * 130)
assert relationship({"A": wave, "B": wave})["daily"]["r"] == 1
assert relationship({"A": wave, "B": -wave})["daily"]["same_direction"] == 0
assert reading(0.2, 12) == "No clear link"
assert reading(0.4, 60) == "Moderate link, same direction"
assert reading(-0.8, 60) == "Strong link, opposite directions"

print("All tests passed")
