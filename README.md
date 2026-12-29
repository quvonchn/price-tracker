# Aluminium and PVC price tracker

**Site: https://quvonchn.github.io/price-tracker/**

- Current price of both materials, with the time it was last fetched
- Line charts for 1 month to 5 years, by day or by month
- Analysis of whether the two prices move together
- **Download as Excel**: latest prices, 5 years of daily prices, monthly summary, analysis
- Telegram message when a price moves 1.5% or more in a day

## How it works

GitHub Actions is scheduled to run this every 5 minutes on working days, and publishes the site on GitHub Pages. GitHub can start scheduled runs late or skip some. An open page loads new prices by itself.

Three runs a day also try Investing.com. The others use only the exchange prices, because Investing.com does not open on GitHub's servers.

| File | What it does |
|---|---|
| `scraper.py` | Gets the prices: Investing.com with Selenium, exchange history from Sina Finance |
| `analysis.py` | Daily and monthly changes, correlation, alerts (pandas) |
| `excel.py` | Builds the Excel file |
| `main.py` | Runs the three above and saves `docs/data.json` and `docs/prices.xlsx` |
| `bot.py` | Sends the alerts to Telegram |
| `docs/index.html` | The page, with charts by Chart.js |
| `test.py` | Checks the calculations |

## Where the prices come from

| Material | Investing.com | Exchange history |
|---|---|---|
| Aluminium, USD per tonne | [aluminum](https://www.investing.com/commodities/aluminum) | London Metal Exchange, 3-month (`AHD`) |
| PVC, CNY per tonne | [pvc-com-futures](https://www.investing.com/commodities/pvc-com-futures) | Dalian Commodity Exchange, most traded contract (`V0`) |

Investing.com is used when its price is as recent as the exchange's. Otherwise the exchange price is used, and the page names the source.

## Two problems in the data

**The Investing.com PVC page is out of date.** On 29 December 2026 it still showed 4,809 CNY from 7 March 2025. The scraper compares dates, so it takes the Dalian price instead.

**PVC futures jump when the contract changes.** Three times a year the most traded contract moves to a later month and the quoted price can jump by up to 6% without a market move. On 16 December 2025 the quote rose 8.2%, but the same contract rose only 1.9%. All daily and monthly changes, the correlation and the alerts are therefore measured inside one contract. The charts show the quoted price and mark these days with circles.

## Do the two prices move together?

Changes from December 2021 to 29 December 2026:

| | Correlation | Reading |
|---|---|---|
| Day to day | +0.16 | Weak |
| Month to month | +0.38 | Moderate, same direction |

There is no rule that one falls when the other rises. The monthly link also held in earlier data (+0.52 for 2017-2021).

## Telegram alerts

1. Create a bot with [@BotFather](https://t.me/BotFather), open it and press Start.
2. Save two repository secrets: the token as `TELEGRAM_BOT_TOKEN`, and your chat ID as `TELEGRAM_CHAT_ID`. The chat ID is `message.chat.id` in the bot's `getUpdates` answer.
3. Start the workflow by hand. The bot sends the current prices and a link to the site.

To send the alerts to a public channel instead, add the bot to it as an administrator and use the channel name, such as `@my_channel`, as `TELEGRAM_CHAT_ID`. The page then shows a link to the channel.

## Run locally

Requires Python 3.11 or later and Google Chrome.

```bash
pip install -r requirements.txt
python test.py
python main.py
python -m http.server --directory docs
```
