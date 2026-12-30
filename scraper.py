"""Where the prices come from.

Investing.com, opened in Chrome with Selenium, gives the current price and about
a month of daily prices of the two pages named in the task. Sina Finance gives years of daily prices from the
exchanges: London (LME) for Aluminium and Dalian (DCE) for PVC.
"""
import json
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests
from requests.adapters import HTTPAdapter, Retry
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

YEARS = 5
HISTORY = "https://stock2.finance.sina.com.cn/futures/api/jsonp.php/x=/"
# Sina sometimes does not answer in time, so each request is tried up to 4 times.
session = requests.Session()
session.mount("https://", HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])))


def to_price(text):
    price = float(text.replace(",", "").strip())
    if not 0 < price < 1_000_000:
        raise ValueError(f"Implausible price: {text!r}")
    return price


def investing(slug):
    """Daily prices from the Historical Data tab, ending with the current price.

    Returns None when the page is blocked or has changed.
    """
    options = webdriver.ChromeOptions()
    options.page_load_strategy = "eager"  # do not wait for ads and images
    driver = None
    try:
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(60)
        driver.get(f"https://www.investing.com/commodities/{slug}-historical-data")
        current = WebDriverWait(driver, 30).until(
            lambda d: d.find_element(By.CSS_SELECTOR, '[data-test="instrument-price-last"]')
        )
        prices = {}
        for row in driver.find_elements(By.XPATH, "//tr[td/time]"):
            day, price = row.find_elements(By.TAG_NAME, "td")[:2]
            prices[pd.Timestamp(day.text)] = to_price(price.text)
        traded = driver.find_element(By.CSS_SELECTOR, '[data-test="trading-time-label"]')
        prices[pd.Timestamp(traded.get_attribute("datetime")[:10])] = to_price(current.text)
        return pd.Series(prices).sort_index()
    except Exception as e:  # whatever went wrong, the last saved prices are kept
        print(f"Investing.com {slug}: {type(e).__name__}")
        return None
    finally:
        if driver:
            driver.quit()


def sina(url, **params):
    r = session.get(url, params=params, headers={"Referer": "https://finance.sina.com.cn"}, timeout=15)
    r.raise_for_status()
    return r.text


def parse_history(text):
    """Daily closing price and volume. Empty when the contract does not exist."""
    rows = json.loads(text[text.index("(") + 1 : text.rindex(")")]) or []
    table = pd.DataFrame(
        {
            "close": [float(r.get("c") or r["close"]) for r in rows],
            "volume": [float(r.get("v") or r["volume"]) for r in rows],
        },
        index=pd.DatetimeIndex([r.get("d") or r["date"] for r in rows]),
    )
    return table[table["close"] > 0]


def exchange_aluminium():
    """London Metal Exchange, 3-month Aluminium. Today's price is included."""
    return parse_history(sina(HISTORY + "GlobalFuturesService.getGlobalFuturesDailyKLine", symbol="AHD"))


def exchange_pvc():
    """Dalian PVC: the main (most traded) contract, and every contract that was the main one."""
    today = pd.Timestamp.now("Asia/Shanghai").normalize().tz_localize(None)
    symbols = ["V0"] + [f"V{y % 100:02}{m:02}" for y in range(today.year - YEARS, today.year + 2) for m in (1, 5, 9)]
    service = HISTORY + "InnerFuturesNewService.getDailyKLine"
    with ThreadPoolExecutor(6) as pool:
        tables = list(pool.map(lambda s: parse_history(sina(service, symbol=s)), symbols))
    # The history lacks today's price until the exchange has closed, so add the live quote.
    quotes = sina("https://hq.sinajs.cn/list=" + ",".join("nf_" + s for s in symbols)).splitlines()
    for table, quote in zip(tables, quotes):
        fields = quote.split('"')[1].split(",")
        if len(table) and len(fields) > 17 and table.index[-1] < pd.Timestamp(fields[17]) <= today:
            table.loc[pd.Timestamp(fields[17])] = [to_price(fields[8]), float(fields[14])]
    return tables[0], [t for t in tables[1:] if len(t)]
