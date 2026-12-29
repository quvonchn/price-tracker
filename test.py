"""Run with: python test.py"""
import pandas as pd

from analysis import alerts, combine, monthly_table, reading, relationship, same_contract_change
from bot import message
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

# Investing.com is used only when it is as recent as the exchange
exchange = days("2026-12-21", [10, 11, 12, 13])
assert combine(exchange, None) == (exchange, False) or combine(exchange, None)[1] is False
assert combine(exchange, days("2026-12-21", [10, 11, 12]))[1] is False
prices, used = combine(exchange, days("2026-12-23", [12.5, 13.5]))
assert used and prices.tolist() == [10, 11, 12.5, 13.5]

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


# Alerts: big moves only, once per day and direction
def pvc(change, date="2026-12-28"):
    return {"PVC": {"price": 5298.0, "currency": "CNY", "date": date, "change": change}}


messages, reported = alerts(pvc(2.93), [])
assert len(messages) == 1 and reported == ["PVC 2026-12-28 rose"]
assert alerts(pvc(1.4), []) == ([], [])
assert alerts(pvc(1.4), reported) == ([], reported)  # back under the limit: remembered, so no repeat later
assert alerts(pvc(1.6), reported) == ([], reported)
assert len(alerts(pvc(-2.0), reported)[0]) == 1
assert alerts(pvc(2.93, "2026-12-29"), reported)[1] == ["PVC 2026-12-29 rose"]

# Telegram text
data = {"alerts": alerts(pvc(2.93), [])[0], "latest": pvc(2.93)}
assert message(data, False, "me/prices") == (
    "▲ PVC rose 2.9% from the previous trading day\n5,298.00 CNY per tonne on 28 Dec 2026\n\nhttps://me.github.io/prices/"
)
assert message({**data, "alerts": []}, False, None) is None
assert message({**data, "alerts": []}, True, None) == "PVC: 5,298.00 CNY per tonne on 28 Dec 2026 (+2.9%)"

print("All tests passed")
