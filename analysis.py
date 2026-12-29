"""What the prices mean: changes, months, the link between the materials, alerts."""
import pandas as pd

ALERT_PCT = 1.5  # a daily move this big happens about once a week per material


def combine(exchange, investing):
    """Exchange history, with the last month taken from Investing.com when that is up to date.

    Investing.com is out of date when the exchange has a price for a later day.
    Returns the prices and whether Investing.com was used.
    """
    if investing is None or investing.index[-1] < exchange.index[-1]:
        return exchange, False
    return pd.concat([exchange[exchange.index < investing.index[0]], investing]), True


def same_contract_change(main, contracts):
    """Daily change of PVC, always measured inside one futures contract.

    The main (most traded) contract moves to a later month about three times a
    year. The quoted price then jumps by up to 6% although the market did not move.
    A day belongs to the contract that has the same close and the same volume.
    """
    change = main["close"].pct_change()
    for contract in contracts:
        own = contract.reindex(main.index)
        same = (own["close"] == main["close"]) & (own["volume"] == main["volume"])
        change.update(own["close"].pct_change(fill_method=None)[same])
    return change


def monthly_table(price, change):
    """Average, lowest, highest and last price of each month, and the monthly change."""
    table = price.resample("ME").agg(["mean", "min", "max", "last"])
    table["change"] = (1 + change).resample("ME").prod() - 1
    return table


def relationship(changes):
    """How closely the two materials move together, day to day and month to month."""
    # Compare only days when both exchanges traded, so both changes cover the same time.
    index = pd.concat([(1 + c.fillna(0)).cumprod().rename(m) for m, c in changes.items()], axis=1, sort=True).dropna()
    result = {}
    for step, table in {"daily": index, "monthly": index.resample("ME").last()}.items():
        change = table.pct_change().dropna()
        first, second = (change[m] for m in changes)
        r, n = first.corr(second), len(change)
        result[step] = {
            "n": n,
            "r": round(r, 2),
            "same_direction": round((first * second > 0).mean() * 100),
            "reading": reading(r, n),
        }
    return result


def reading(r, n):
    if abs(r) < 2 / n**0.5:  # a correlation this small can be pure chance
        return "No clear link"
    strength = "Weak" if abs(r) < 0.3 else "Moderate" if abs(r) < 0.7 else "Strong"
    return f"{strength} link, {'same direction' if r > 0 else 'opposite directions'}"


def alerts(latest, reported):
    """Messages for big daily moves that have not been reported yet.

    `reported` lists earlier alerts, such as "PVC 2026-12-28 rose". Each material
    gets one alert per day and direction, also when its price moves around the limit.
    Returns the messages and the new list.
    """
    messages = []
    reported = [r for r in reported if any(r.startswith(f"{m} {now['date']} ") for m, now in latest.items())]
    for material, now in latest.items():
        verb = "rose" if now["change"] > 0 else "fell"
        key = f"{material} {now['date']} {verb}"
        if abs(now["change"]) >= ALERT_PCT and key not in reported:
            arrow = "▲" if now["change"] > 0 else "▼"
            messages.append(
                f"{arrow} {material} {verb} {abs(now['change']):.1f}% from the previous trading day\n{price_line(now)}"
            )
            reported.append(key)
    return messages, reported


def price_line(now):
    return f"{now['price']:,.2f} {now['currency']} per tonne on {pd.Timestamp(now['date']):%d %b %Y}"
