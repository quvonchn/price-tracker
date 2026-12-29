# Aluminium and PVC price tracker

**Site: https://quvonchn.github.io/price-tracker/**

- Current price of both materials, with the time it was last fetched
- Line charts for 1 month to 5 years, by day or by month, or one chosen month day by day
- Analysis of whether the two prices move together
- **Download as Excel**: latest prices, 5 years of daily prices, monthly summary, analysis
- Telegram bot [@alu_pvc_narx_bot](https://t.me/alu_pvc_narx_bot) in Uzbek, Russian and English: current prices on Start, and a message when a price moves 1.5% or more in a day

## How it works

- **Live prices:** a Cloudflare Worker checks the exchange prices every minute. It sends the Telegram alerts and gives the page its current prices. An open page refreshes them every minute.
- **Charts, analysis and Excel:** GitHub Actions is scheduled to rebuild them every 5 minutes on working days and publishes the site on GitHub Pages. GitHub can start scheduled runs late or skip some. Three runs a day also try Investing.com. The others use only the exchange prices, because Investing.com does not open on GitHub's servers.

| File | What it does |
|---|---|
| `scraper.py` | Gets the prices: Investing.com with Selenium, exchange history from Sina Finance |
| `analysis.py` | Daily and monthly changes, correlation (pandas) |
| `excel.py` | Builds the Excel file |
| `main.py` | Runs the three above and saves `docs/data.json` and `docs/prices.xlsx` |
| `telegram-bot/` | Telegram bot and live prices (Cloudflare Worker with a D1 database) |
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

## Telegram bot

Press Start, choose a language, and the bot sends the current prices. Each material gets at most one alert per day and direction. `/stop` turns the alerts off. The bot stores only the chat ID and the language.

To run your own, create a bot with [@BotFather](https://t.me/BotFather) and a D1 database, put the database ID in `wrangler.toml`, then:

```bash
cd telegram-bot
npx wrangler d1 execute alu-pvc-bot --remote --file schema.sql
npx wrangler deploy
npx wrangler secret put TELEGRAM_BOT_TOKEN
npx wrangler secret put WEBHOOK_SECRET
```

Last, call Telegram's `setWebhook` with the Worker address as `url` and the same secret as `secret_token`.

## Run locally

Requires Python 3.11 or later and Google Chrome.

```bash
pip install -r requirements.txt
python test.py
node telegram-bot/test.mjs
python main.py
python -m http.server --directory docs
```
