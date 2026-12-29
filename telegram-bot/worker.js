// Telegram bot on Cloudflare Workers.
// Start -> choose a language -> current prices. After that, an alert on every big daily move.
// The page also reads the live prices from here.
const SITE = "https://quvonchn.github.io/price-tracker/";
const QUOTES = "https://hq.sinajs.cn/list=";

const LANGUAGES = { uz: "🇺🇿 O'zbekcha", ru: "🇷🇺 Русский", en: "🇬🇧 English" };
const TEXT = {
  uz: {
    names: { Aluminium: "Aluminiy", PVC: "PVX" },
    unit: { USD: "USD/tonna", CNY: "CNY/tonna" },
    now: "Hozirgi narxlar",
    change: "oldingi savdo kuniga nisbatan",
    rose: (name, size) => `${name} narxi ${size} oshdi`,
    fell: (name, size) => `${name} narxi ${size} tushdi`,
    subscribed: limit => `Narx bir kunda ${limit}% yoki ko'proq o'zgarsa, xabar yuboraman.\nTilni almashtirish: /start\nXabarlarni to'xtatish: /stop`,
    stopped: "Xabarlar to'xtatildi. Qayta yoqish: /start",
    more: "Grafik va tahlil",
  },
  ru: {
    names: { Aluminium: "Алюминий", PVC: "ПВХ" },
    unit: { USD: "USD/тонна", CNY: "CNY/тонна" },
    now: "Текущие цены",
    change: "к предыдущему торговому дню",
    rose: (name, size) => `${name} вырос на ${size}`,
    fell: (name, size) => `${name} снизился на ${size}`,
    subscribed: limit => `Я напишу, если цена за день изменится на ${limit}% или больше.\nСменить язык: /start\nОтключить уведомления: /stop`,
    stopped: "Уведомления отключены. Включить снова: /start",
    more: "Графики и анализ",
  },
  en: {
    names: { Aluminium: "Aluminium", PVC: "PVC" },
    unit: { USD: "USD per tonne", CNY: "CNY per tonne" },
    now: "Current prices",
    change: "from the previous trading day",
    rose: (name, size) => `${name} rose ${size}`,
    fell: (name, size) => `${name} fell ${size}`,
    subscribed: limit => `I will message you when a price moves ${limit}% or more in a day.\nChange language: /start\nStop alerts: /stop`,
    stopped: "Alerts are off. Turn them on again: /start",
    more: "Charts and analysis",
  },
};

export default {
  async fetch(request, env) {
    if (request.method === "GET") {
      const { prices } = await currentPrices(env);
      return Response.json({ checked_at: new Date().toISOString(), prices }, { headers: { "Access-Control-Allow-Origin": "*" } });
    }
    if (request.method !== "POST" || request.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
      return new Response("Not found", { status: 404 });
    }
    try {
      await answer(await request.json(), env);
    } catch (e) {
      console.error(e.message); // Telegram would repeat the update if it got an error
    }
    return new Response("ok");
  },
  async scheduled(event, env) {
    await sendAlerts(env);
  },
};

async function answer({ message, callback_query: button }, env) {
  if (button) {
    await telegram(env, "answerCallbackQuery", { callback_query_id: button.id });
    const chat = button.message?.chat;
    if (chat?.type !== "private" || !Object.hasOwn(LANGUAGES, button.data)) return;
    await env.DB.prepare("INSERT INTO subscribers (chat, language) VALUES (?1, ?2) ON CONFLICT (chat) DO UPDATE SET language = ?2")
      .bind(chat.id, button.data).run();
    const { prices, limit } = await currentPrices(env);
    await send(env, chat.id, pricesText(prices, limit, button.data));
  } else if (message?.chat.type === "private") {
    if (message.text === "/stop") {
      const row = await env.DB.prepare("DELETE FROM subscribers WHERE chat = ? RETURNING language").bind(message.chat.id).first();
      await send(env, message.chat.id, TEXT[row?.language ?? "en"].stopped);
    } else {
      await telegram(env, "sendMessage", {
        chat_id: message.chat.id,
        text: "Tilni tanlang · Выберите язык · Choose a language",
        reply_markup: { inline_keyboard: Object.entries(LANGUAGES).map(([code, name]) => [{ text: name, callback_data: code }]) },
      });
    }
  }
}

async function sendAlerts(env) {
  const { prices, limit } = await currentPrices(env, true);
  for (const p of prices) {
    if (p.change === null || Math.abs(p.change) < limit) continue;
    // One alert per material, day and direction. Only the run that adds the row sends it.
    const added = await env.DB.prepare("INSERT OR IGNORE INTO alerts (id) VALUES (?)")
      .bind(`${p.material} ${p.date} ${p.change > 0 ? "rose" : "fell"}`).run();
    if (!added.meta.changes) continue;
    // ponytail: the free plan allows 50 requests per run, so about 45 subscribers. Use Cloudflare Queues for more.
    const { results } = await env.DB.prepare("SELECT chat, language FROM subscribers").all();
    await Promise.all(results.map(s => send(env, s.chat, alertText(p, s.language))));
  }
}

/** Live exchange prices. When the live source fails, the last prices of the site are used. */
async function currentPrices(env, save = false) {
  const [data, quotes] = await Promise.all([
    fetch(SITE + "data.json").then(r => r.json()),
    fetch(QUOTES + codes().join(), { headers: { Referer: "https://finance.sina.com.cn" }, signal: AbortSignal.timeout(8000) })
      .then(r => r.text()).then(readQuotes).catch(() => ({})),
  ]);
  if (save) await saveCloses(env, quotes);

  const prices = [];
  for (const [material, site] of Object.entries(data.latest)) {
    const main = quotes[material === "PVC" ? "nf_V0" : "hf_AHD"];
    if (!main || main.date < site.date) {
      prices.push({ material, ...site });
      continue;
    }
    // The PVC change is measured inside one contract: the one that is the main (most traded) contract now
    const code = material === "PVC"
      ? Object.keys(quotes).find(c => c !== "nf_V0" && c !== "hf_AHD" && quotes[c].price === main.price && quotes[c].volume === main.volume)
      : "hf_AHD";
    const previous = main.date === site.date ? site.previous : await previousClose(env, code, main.date);
    const source = material === "PVC" ? "Sina Finance (Dalian Commodity Exchange)" : "Sina Finance (London Metal Exchange)";
    prices.push({
      material, source, currency: site.currency, price: main.price, date: main.date, at: main.at,
      change: previous ? (main.price / previous - 1) * 100 : null,
    });
  }
  return { prices, limit: data.alert_pct };
}

/** London Aluminium, the main Dalian PVC contract, and every contract that can be the main one. */
function codes() {
  const year = new Date().getUTCFullYear() % 100;
  return ["hf_AHD", "nf_V0", ...[year, year + 1].flatMap(y => ["01", "05", "09"].map(m => `nf_V${y}${m}`))];
}

export function readQuotes(text) {
  const result = {};
  for (const [, code, values] of text.matchAll(/hq_str_(\w+)="([^"]*)"/g)) {
    const f = values.split(",");
    const [price, date, time, volume] = code === "hf_AHD" ? [f[0], f[12], f[6], f[14]] : [f[8], f[17], f[1]?.replace(/(..)(..)(..)/, "$1:$2:$3"), f[14]];
    const at = new Date(`${date}T${time}+08:00`); // the source uses China time
    if (Number(price) > 0 && !isNaN(at)) result[code] = { price: Number(price), date, time, volume: Number(volume), at: at.toISOString() };
  }
  return result;
}

/** Keeps the last price of each day, so that the next day has a previous close. */
async function saveCloses(env, quotes) {
  const rows = Object.entries(quotes).filter(([code, q]) =>
    // The PVC evening session belongs to the next trading day
    code === "hf_AHD" || (code !== "nf_V0" && q.time >= "09:00:00" && q.time <= "15:05:00"));
  if (!rows.length) return;
  const query = env.DB.prepare("INSERT INTO closes (code, date, price) VALUES (?1, ?2, ?3) ON CONFLICT (code, date) DO UPDATE SET price = ?3");
  await env.DB.batch(rows.map(([code, q]) => query.bind(code, q.date, q.price)));
}

async function previousClose(env, code, date) {
  if (!code) return null;
  const row = await env.DB.prepare("SELECT price FROM closes WHERE code = ? AND date < ? ORDER BY date DESC LIMIT 1").bind(code, date).first();
  return row?.price;
}

const number = (value, digits) => value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
// A live price has a time, which is shown in Tashkent time
function timeText(p) {
  const text = p.at ? new Date(Date.parse(p.at) + 5 * 3600_000).toISOString() : p.date;
  return text.slice(0, 10).split("-").reverse().join(".") + (p.at ? " " + text.slice(11, 16) : "");
}

function priceLine(p, language) {
  return `${number(p.price, 2)} ${TEXT[language].unit[p.currency]} (${timeText(p)})`;
}

function pricesText(prices, limit, language) {
  const t = TEXT[language];
  const lines = prices.map(p => {
    const arrow = p.change >= 0.05 ? "▲ +" : p.change <= -0.05 ? "▼ −" : "";
    const change = p.change === null ? "" : `\n${arrow}${number(Math.abs(p.change), 1)}% ${t.change}`;
    return `${t.names[p.material]}: ${priceLine(p, language)}${change}`;
  });
  return [t.now, ...lines, `${t.more}: ${SITE}`, t.subscribed(limit)].join("\n\n");
}

function alertText(p, language) {
  const t = TEXT[language];
  const [arrow, moved] = p.change > 0 ? ["▲", t.rose] : ["▼", t.fell];
  return `${arrow} ${moved(t.names[p.material], number(Math.abs(p.change), 1) + "%")} (${t.change})\n${priceLine(p, language)}\n\n${t.more}: ${SITE}`;
}

async function send(env, chat, text) {
  const status = await telegram(env, "sendMessage", { chat_id: chat, text });
  if (status === 403) await env.DB.prepare("DELETE FROM subscribers WHERE chat = ?").bind(chat).run(); // blocked the bot
}

async function telegram(env, method, body) {
  try {
    const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!r.ok) console.error(method, r.status);
    return r.status;
  } catch {
    console.error(method, "failed"); // the full error could show the token
  }
}
