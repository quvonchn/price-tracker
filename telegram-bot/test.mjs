// Run with: node telegram-bot/test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker from "./worker.js";

const db = new DatabaseSync(":memory:");
db.exec(readFileSync(new URL("schema.sql", import.meta.url), "utf8"));
const DB = { // the parts of Cloudflare D1 that the bot uses
  prepare: sql => {
    const query = (...values) => ({
      run: async () => ({ meta: { changes: Number(db.prepare(sql).run(...values).changes) } }),
      first: async () => db.prepare(sql).get(...values) ?? null,
      all: async () => ({ results: db.prepare(sql).all(...values) }),
    });
    return { bind: query, ...query() };
  },
  batch: queries => Promise.all(queries.map(q => q.run())),
};
const env = { DB, TELEGRAM_BOT_TOKEN: "t", WEBHOOK_SECRET: "s" };

let sent = [], live = true, aluminium = 2578.965, day = "2026-12-29", blocked = null;
let pvc = { price: 5306, volume: 325431, date: "2026-12-29", time: "230000" }, main = "V2705";
const others = { V2705: 5306, V2709: 5343 };
const quotes = () => `var hq_str_hf_AHD="${aluminium},,2575,2576,2614,2523,23:56:50,2603.5,2590,0,6,3,${day},x,24738";
` + ["V0", "V2705", "V2709"].map(code => {
  const isMain = code === "V0" || code === main;
  return `var hq_str_nf_${code}="PVC,${pvc.time},5300,5320,5285,0,5306,5308,${isMain ? pvc.price : others[code]},0,5272,14,5,928529,${isMain ? pvc.volume : 9},x,PVC,${pvc.date},1";`;
}).join("\n");
globalThis.fetch = async (url, options) => {
  if (url.includes("data.json")) return Response.json({ alert_pct: 1.5, latest: {
    Aluminium: { price: 2565, date: "2026-12-29", change: -0.7, previous: 2583, currency: "USD" },
    PVC: { price: 5310, date: "2026-12-29", change: 0.23, previous: 5298, currency: "CNY" } } });
  if (url.includes("sinajs")) { if (!live) throw new Error("down"); return new Response(quotes()); }
  const body = JSON.parse(options.body);
  if (url.endsWith("sendMessage")) sent.push(body);
  return new Response("{}", { status: body.chat_id === blocked ? 403 : 200 });
};
async function post(update, secret = "s") {
  sent = [];
  const headers = { "X-Telegram-Bot-Api-Secret-Token": secret };
  return (await worker.fetch(new Request("https://bot/", { method: "POST", headers, body: JSON.stringify(update) }), env)).status;
}
const write = (id, text) => post({ message: { chat: { id, type: "private" }, text } });
const choose = (id, data) => post({ callback_query: { id: "1", data, message: { chat: { id, type: "private" } } } });
async function check() { sent = []; await worker.scheduled({}, env); }

// Only Telegram may call the bot
assert.equal(await post({ message: { chat: { id: 1, type: "private" }, text: "/start" } }, "wrong"), 404);
assert.equal(sent.length, 0);

// Start offers three languages, and choosing one sends the live prices
await write(1, "/start");
assert.deepEqual(sent[0].reply_markup.inline_keyboard.flat().map(b => b.callback_data), ["uz", "ru", "en"]);
for (const [id, language, word] of [[1, "uz", "Hozirgi narxlar"], [2, "ru", "Текущие цены"], [3, "en", "Current prices"]]) {
  await choose(id, language);
  assert.equal(sent[0].chat_id, id);
  for (const part of [word, "2,578.97", "5,306.00", "−0.2%", "+0.2%", "29.12.2026 20:56", "29.12.2026 20:00"]) assert.ok(sent[0].text.includes(part), part);
  if (process.argv.includes("--show")) console.log(sent[0].text + "\n-----");
}
await choose(1, "toString"); // not a language
assert.equal(sent.length, 0);

// Without the live source, the site's prices are sent
live = false;
await choose(1, "uz");
assert.ok(sent[0].text.includes("2,565.00"));
live = true;

// A big move goes to everyone once, each in their own language
await check();
assert.equal(sent.length, 0);
aluminium = 2520;
await check();
assert.equal(sent.length, 3);
assert.ok(sent[1].text.includes("Алюминий снизился на 2.4%"));
if (process.argv.includes("--show")) sent.forEach(m => console.log(m.text + "\n-----"));
await check();
assert.equal(sent.length, 0);

// The site is a day behind: the bot uses the closes that it saved itself (2520 for Aluminium)
day = "2026-12-30";
aluminium = 2530;
await check();
assert.equal(sent.length, 0);
aluminium = 2570;
await check();
assert.ok(sent[2].text.includes("Aluminium rose 2.0%"), sent[2]?.text);

// The main PVC contract changes to V2709: 5306 to 5380 is no 1.4% market move, V2709 itself rose 0.7%
pvc = { price: 5306, volume: 5, date: "2026-12-29", time: "150000" };
await check(); // saves the closes of both contracts
main = "V2709";
pvc = { price: 5380, volume: 7, date: "2026-12-30", time: "100000" };
const page = await (await worker.fetch(new Request("https://bot/"), env)).json();
assert.equal(page.prices[1].change.toFixed(1), "0.7");
assert.ok(!JSON.stringify(page).includes("chat"));

// People who stop or block the bot get nothing more
await write(1, "/stop");
assert.ok(sent[0].text.includes("to'xtatildi"));
blocked = 2;
day = "2026-12-30";
aluminium = 2400;
await check();
assert.deepEqual(sent.map(m => m.chat_id), [2, 3]);
assert.deepEqual(db.prepare("SELECT chat FROM subscribers").all().map(r => r.chat), [3]);
console.log("Bot tests passed");
