// node eklenti/test/akis_test.mjs  -> eklentinin bir turu: örnek Telegram HTML + sahte Gemini + sahte Binance (ağ yok)
import assert from "node:assert/strict";

const depo = {};
globalThis.chrome = {   // runtime.id yok: arka_plan.js dinleyici kurmaz
  storage: { local: {
    get: async (k) => Object.fromEntries([].concat(k).filter((x) => x in depo).map((x) => [x, structuredClone(depo[x])])),
    set: async (o) => Object.assign(depo, structuredClone(o)),
  } },
};

const HTML = `
<div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="GizliKanal/101">
 <div class="tgme_widget_message_text js-message_text" dir="auto">Gold Trading Academy &amp; VIP (t.me/gizlikanal): learn XAU LONG/SHORT with SL and TP!</div>
 <a class="tgme_widget_message_date"><time datetime="2026-12-15T09:00:00+00:00" class="time">09:00</time></a>
</div>
<div class="tgme_widget_message text_not_supported_wrap js-widget_message" data-post="GizliKanal/102">
 <div class="tgme_widget_message_text js-message_text" dir="auto">Free Signal&#33;<br/>Instrument: SOLUSDT My opinion: Buy<br/>Entry price: $150 Stop: $145 Target: $165</div>
 <a class="tgme_widget_message_date"><time datetime="2026-12-15T10:00:00+00:00" class="time">10:00</time></a>
</div>`;

const BILGI = { symbols: [
  { symbol: "SOLUSDT", underlyingType: "COIN", contractType: "PERPETUAL", status: "TRADING", filters: [
    { filterType: "PRICE_FILTER", tickSize: "0.0100" }, { filterType: "LOT_SIZE", stepSize: "0.01", minQty: "0.01" },
    { filterType: "MARKET_LOT_SIZE", stepSize: "0.01", minQty: "0.01" }, { filterType: "MIN_NOTIONAL", notional: "5" }] },
  { symbol: "XAUUSDT", underlyingType: "COMMODITY", contractType: "TRADIFI_PERPETUAL", status: "TRADING", filters: [] },
] };

// Mumlar: SHORT için ONAY ya da RED üretecek kapanış dizileri
const mum = (kapanislar) => kapanislar.map((k, i) => [Date.now() - (kapanislar.length - i + 1) * 3_600_000, k, k, k, k, 1].map(String));
const DUSUS = Array.from({ length: 120 }, (_, i) => 160 - i * 0.05 + (i % 2 ? 0.4 : -0.4));   // yavaş düşüş
for (let j = 0; j < 8; j++) DUSUS[112 + j] = DUSUS[111] - (j + 1) * 0.35 + (j % 2 ? 0.3 : 0);  // sonda hızlanır: RSI ~37, MACD hist < 0
const YUKSELIS = Array.from({ length: 120 }, (_, i) => 100 + i * 0.5);                            // sert yükseliş

const HTML_K2 = `
<div class="tgme_widget_message js-widget_message" data-post="IkinciGizli/55">
 <div class="tgme_widget_message_text js-message_text" dir="auto">(IkinciGizli VIP) Instrument: SOLUSDT My opinion: Buy Entry price: $150 Stop: $145 Target: $165</div>
 <a class="tgme_widget_message_date"><time datetime="2026-12-15T11:00:00+00:00" class="time">11:00</time></a>
</div>`;

let geminiHata = 0, istekler = [], mumlarSimdi = DUSUS, piyasaFiyati = 151, acikMiktar = "0";
globalThis.fetch = async (url, secenek = {}) => {
  const u = new URL(url);
  istekler.push({ yol: u.pathname, host: u.host, method: secenek.method || "GET", params: Object.fromEntries(u.searchParams),
                  anahtar: secenek.headers?.["X-MBX-APIKEY"], govde: secenek.body || "" });
  const json = (j, ok = true) => ({ ok, status: ok ? 200 : 400, json: async () => j, text: async () => JSON.stringify(j) });
  if (u.host === "t.me") {
    if (u.pathname.includes("bozuk")) return { ok: false, status: 404, text: async () => "" };
    return { ok: true, text: async () => (u.pathname.includes("IkinciGizli") ? HTML_K2 : HTML) };
  }
  if (u.host === "generativelanguage.googleapis.com") {
    if (geminiHata) return { ok: false, status: geminiHata, text: async () => (geminiHata === 429 ? "quota" : "API key not valid") };
    const metin = JSON.parse(secenek.body).contents[0].parts[0].text;
    const cevap = metin.includes("Instrument: SOLUSDT")
      ? { is_signal: true, coin_pair: "SOL/USDT", fenomen_yonu: "LONG", entry: 150, sl: 145, tp: 165 }
      : { is_signal: false };
    return json({ candidates: [{ content: { parts: [{ text: JSON.stringify(cevap) }] } }] });
  }
  if (u.pathname === "/fapi/v1/exchangeInfo") return json(BILGI);
  if (u.pathname === "/fapi/v1/ticker/price") return json({ price: String(piyasaFiyati) });
  if (u.pathname === "/fapi/v1/klines") return json(mum(mumlarSimdi));
  if (u.pathname === "/fapi/v1/marginType") return json({ code: -4046, msg: "No need to change margin type." }, false);
  if (u.pathname === "/fapi/v2/positionRisk") return json([{ symbol: u.searchParams.get("symbol"), positionAmt: acikMiktar }]);
  if (u.pathname === "/fapi/v1/leverage") return json({ leverage: 1 });
  if (u.pathname === "/fapi/v1/order") return json({ orderId: 777, avgPrice: "150.50" });
  if (u.pathname === "/fapi/v1/algoOrder") return json({ algoId: 1 });
  throw new Error("beklenmeyen istek " + url);
};

const { tur, sembolBul, sinyaliTersCevir, mesajlariAyikla } = await import("../arka_plan.js");

// --- saf fonksiyonlar
const m = mesajlariAyikla(HTML);
assert.equal(m.length, 2);
assert.equal(m[1].id, "GizliKanal/102");
assert.match(m[1].metin, /Instrument: SOLUSDT My opinion: Buy Entry price: \$150/);
assert.equal(m[0].metin.includes("&amp;"), false);
assert.match(m[1].metin, /^Free Signal! Instrument/);   // &#33; -> !
assert.deepEqual(sinyaliTersCevir({ is_signal: true, coin_pair: "XAU/USDT", fenomen_yonu: "LONG" }), { is_signal: false });
assert.equal(sembolBul("XAU/USDT", BILGI).hata, "XAU: kripto değil (COMMODITY), atlandı");
assert.equal(sembolBul("solusdt", BILGI).sembol, "SOLUSDT");

// --- 1. tur: ayarsız -> hata kaydı, istek yok
await tur(true);
assert.match(depo.kayitlar[0].satirlar[0], /AYAR_HATA/);

depo.ayarlar = { kanal: "gizlikanal", geminiKey: "g", binanceKey: "KEY", binanceSecret: "SECRET", maksYasSaat: 0 };

// --- 2. tur: filtre ONAY -> DEMO hesapta SHORT, TP/SL algo emirleri
await tur(true);
let son = depo.kayitlar[0];
assert.equal(son.tur, "onay", son.satirlar.join("\n"));
assert.match(son.satirlar[0], /SİNYAL  fenomen LONG SOL  ->  biz SHORT SOL/);
assert.match(son.satirlar[1], /FİLTRE  ONAY/);
const emirler = istekler.filter((i) => i.method === "POST" && i.yol.startsWith("/fapi"));
assert.ok(emirler.every((i) => i.host === "demo-fapi.binance.com"), "emirler demo adrese gitmeli");
assert.ok(emirler.every((i) => i.anahtar === "KEY" && /^[0-9a-f]{64}$/.test(i.params.signature)));
const ana = emirler.find((i) => i.yol === "/fapi/v1/order");
assert.deepEqual([ana.params.side, ana.params.type], ["SELL", "MARKET"]);
assert.ok(Number(ana.params.quantity) * 151 >= 5, `en küçük emir tutarı (5$) altında: ${ana.params.quantity}`);
assert.equal(emirler.find((i) => i.yol === "/fapi/v1/leverage").params.leverage, "1");
const algo = emirler.filter((i) => i.yol === "/fapi/v1/algoOrder");
assert.deepEqual(algo.map((i) => [i.params.type, i.params.triggerPrice, i.params.reduceOnly, i.params.side]),
  [["TAKE_PROFIT_MARKET", "145", "true", "BUY"], ["STOP_MARKET", "165", "true", "BUY"]]);   // TP = fenomenin SL'si
assert.ok(istekler.filter((i) => ["/fapi/v1/klines", "/fapi/v1/ticker/price"].includes(i.yol)).every((i) => i.host === "fapi.binance.com"),
  "fiyatlar gerçek piyasadan");

// --- 3. tur: aynı mesaj tekrar işlenmez (sadece sırası gelmemiş reklam Gemini'ye gider, emir yok)
istekler = [];
await tur(true);
const geminiye = istekler.filter((i) => i.host === "generativelanguage.googleapis.com");
assert.equal(geminiye.some((i) => i.govde.includes("SOLUSDT")), false);
assert.equal(istekler.filter((i) => i.method === "POST" && i.yol.startsWith("/fapi")).length, 0);

// --- 4. tur: yeni mesaj, filtre RED -> emir yok
depo.gorulen = [];
depo.sinyalIzleri = [];
mumlarSimdi = YUKSELIS;
istekler = [];
await tur(true);
son = depo.kayitlar[0];
assert.equal(son.tur, "red", son.satirlar.join("\n"));
assert.match(son.satirlar[2], /KARAR   PAS GEÇİLDİ/);
assert.equal(istekler.filter((i) => i.method === "POST" && i.yol.startsWith("/fapi")).length, 0);

// --- 5. tur: eski sinyal (piyasa 100, sinyal 150) -> pas
depo.gorulen = [];
depo.sinyalIzleri = [];
piyasaFiyati = 100;
istekler = [];
await tur(true);
assert.match(depo.kayitlar[0].satirlar[0], /piyasadan %33 uzak/);
assert.equal(istekler.filter((i) => i.method === "POST" && i.yol.startsWith("/fapi")).length, 0);

// --- 6. gerçek hesap modu yok: eski sürümden "gercek" ayarı kalsa bile imzalı istekler yalnızca demo adrese gider
depo.gorulen = [];
depo.sinyalIzleri = [];
piyasaFiyati = 151;
mumlarSimdi = DUSUS;
depo.ayarlar.mod = "gercek";
depo.ayarlar.gercekOnay = "GERÇEK HESAPTA İŞLEM AÇ";
istekler = [];
await tur(true);
const imzali = istekler.filter((i) => i.params.signature);
assert.ok(imzali.length > 0, "emir denenmeli");
assert.ok(imzali.every((i) => i.host === "demo-fapi.binance.com"), "imzalı istekler yalnızca demo adrese gitmeli");
assert.match(depo.kayitlar[0].satirlar.at(-1), /\[BORSA\] DEMO SHORT/);

// --- 7. yeni mesaj yok -> Gemini'ye istek gitmez, logda yazar
await tur(true);            // 6. turda işlem açılınca tur bitmişti: kalan reklam bu turda işlenir
istekler = [];
await tur(true);
assert.equal(istekler.filter((i) => i.host === "generativelanguage.googleapis.com").length, 0);
assert.match(depo.loglar.at(-2).metin, /Yeni mesaj yok → Gemini'ye istek gönderilmedi/);
assert.match(depo.loglar.at(-1).metin, /Tur bitti .*Gemini isteği: 0/);

// --- log: her adım yazılır, kanal adı hiçbir yerde açık görünmez
const tumLog = depo.loglar.map((l) => l.metin).join("\n");
for (const beklenen of [/Tur başladı \(elle\)/, /Telegram: 1 kanal okunuyor/, /K1: 2 mesaj, 2 yeni/, /K1 #102: Gemini'ye gönderildi/,
  /K1 #102: Gemini cevabı .*fenomen LONG SOL\/USDT giriş 150 → biz SHORT/, /K1 #101: .*sinyal değil, pas/,
  /marjin isolated, kaldıraç 1x/, /TP borsada, tetik 145/, /SL borsada, tetik 165/, /İŞLEM AÇILDI \(demo\) SHORT SOLUSDT/,
  /FİLTRE|RSI/, /PAS GEÇİLDİ/, /t\.me\/\*\*\*\*\*/]) assert.match(tumLog, beklenen);
const kayitMetni = JSON.stringify(depo.kayitlar) + JSON.stringify(depo.loglar);
assert.equal(/gizlikanal/i.test(kayitMetni), false, "kanal adı loga ya da kararlara açık yazılmamalı");
assert.ok(depo.loglar.every((l) => ["bilgi", "onay", "red", "hata"].includes(l.seviye)));

// --- 8. üç kanal: biri bozuk, ikisinde SOL sinyali; SOL'de açık pozisyon varken işlem açılmaz
depo.ayarlar.kanallar = ["gizlikanal", "@IkinciGizli", "https://t.me/s/bozukkanal", "GIZLIKANAL"];   // tekrar atılır
delete depo.ayarlar.kanal;
depo.gorulen = [];
depo.sinyalIzleri = [];
depo.loglar = [];
mumlarSimdi = DUSUS;
acikMiktar = "-0.04";
istekler = [];
await tur(true);
let metin = depo.loglar.map((l) => l.metin).join("\n");
assert.match(metin, /Telegram: 3 kanal okunuyor/);
assert.match(metin, /K1: 2 mesaj, 2 yeni/);
assert.match(metin, /K2: 1 mesaj, 1 yeni/);
assert.match(metin, /K3: okunamadı \(Telegram sayfasına ulaşılamadı: 404\)/);
assert.ok(metin.indexOf("K2 #55: Gemini") < metin.indexOf("K1 #102: Gemini"), "en yeni mesaj (K2 11:00) önce işlenmeli");
assert.match(metin, /K2 #55: SOLUSDT'de zaten açık pozisyon var \(-0\.04\), ikinci işlem açılmadı/);
// K1 #102 aynı sinyal (SOL LONG 150): tekrar paylaşım, filtreye ve borsaya hiç gitmez
assert.match(metin, /K1 #102: aynı sinyal 0 dk önce K2 kanalında görüldü \(LONG SOLUSDT giriş 150\), tekrar paylaşım: atlandı/);
assert.equal(istekler.filter((i) => i.yol === "/fapi/v1/order").length, 0);
const pozSorgu = istekler.filter((i) => i.yol === "/fapi/v2/positionRisk");
assert.ok(pozSorgu.length === 1 && pozSorgu.every((i) => i.host === "demo-fapi.binance.com" && i.method === "GET" && i.params.signature));
assert.equal(/gizlikanal|ikincigizli|bozukkanal/i.test(JSON.stringify(depo.loglar) + JSON.stringify(depo.kayitlar)), false,
  "hiçbir kanal adı loga ya da kararlara açık yazılmamalı");
assert.match(metin, /\(\*\*\*\*\* VIP\)/);                     // mesaj metnindeki kanal adı da gizlendi

// pozisyon kapanınca: K2'nin sinyali işleme girer
depo.gorulen = [];
depo.sinyalIzleri = [];
acikMiktar = "0";
istekler = [];
await tur(true);
assert.match(depo.kayitlar[0].satirlar[0], /biz SHORT SOL  \(K2\)/);
assert.equal(istekler.filter((i) => i.yol === "/fapi/v1/order").length, 1);

// kanal listesi yardımcıları
const { kanalListesi, kanalTemizle } = await import("../varsayilan.js");
assert.equal(kanalTemizle(" https://t.me/s/abc/123 "), "abc");
assert.deepEqual(kanalListesi({ kanal: "@eski" }), ["eski"]);                       // eski sürümün tek kanal ayarı
assert.deepEqual(kanalListesi({ kanallar: ["a", "", "A", "b"] }), ["a", "b"]);
assert.equal(kanalListesi({ kanallar: Array.from({ length: 14 }, (_, i) => `k${i}`) }).length, 10);

// --- Gemini hataları: 400 üst üste 3 kez -> mesaj atlanır; 429 -> tur bırakılır
for (const k of Object.keys(depo)) delete depo[k];
depo.ayarlar = { kanallar: ["gizlikanal"], geminiKey: "yanlis", binanceKey: "KEY", binanceSecret: "SECRET", maksYasSaat: 0 };
geminiHata = 400;
for (let i = 0; i < 3; i++) { istekler = []; await tur(true); }
let gLog = depo.loglar.map((l) => l.metin).join("\n");
assert.match(gLog, /Gemini hatası \(1\/3\)/);
assert.match(gLog, /Gemini hatası \(2\/3\)/);
assert.match(gLog, /Gemini üst üste 3 kez hata verdi .*mesaj atlandı/);
istekler = []; await tur(true);
assert.equal(istekler.filter((i) => i.host === "generativelanguage.googleapis.com").length, 0);   // artık gönderilmiyor
assert.deepEqual(depo.geminiHatalari, {});
for (const k of Object.keys(depo)) delete depo[k];
depo.ayarlar = { kanallar: ["gizlikanal"], geminiKey: "g", binanceKey: "KEY", binanceSecret: "SECRET", maksYasSaat: 0 };
geminiHata = 429; istekler = []; await tur(true);
assert.equal(istekler.filter((i) => i.host === "generativelanguage.googleapis.com").length, 1);   // ilk 429'da durdu
assert.match(depo.loglar.map((l) => l.metin).join("\n"), /Gemini kotası dolu \(429\), tur bırakıldı/);
assert.equal((depo.gorulen || []).length, 0);
geminiHata = 0;

// --- İlk kez görülen bayat mesaj: yaş sınırı (6 saat) aşılırsa Gemini'ye gitmez, görüldü sayılır
for (const k of Object.keys(depo)) delete depo[k];
depo.ayarlar = { kanallar: ["gizlikanal"], geminiKey: "g", binanceKey: "KEY", binanceSecret: "SECRET", maksYasSaat: 6 };
istekler = []; await tur(true);
assert.equal(istekler.filter((i) => i.host === "generativelanguage.googleapis.com").length, 0);
assert.match(depo.loglar.map((l) => l.metin).join("\n"), /K1 #102: mesaj \d+ saat önce atılmış \(sınır 6 saat\), bayat: Gemini'ye gönderilmedi/);
assert.deepEqual(depo.gorulen, ["GizliKanal/102", "GizliKanal/101"]);

// --- Kanal karnesi: K1 örnek küçük -> pas, mesajları Gemini'ye gitmez
const { karneKarari } = await import("../arka_plan.js");
const KARNE = { hesaplama_tarihi: "2026-12-19 12:00", sure_saat: 72, kanallar: [
  { etiket: "K1", sinyal: 11, ters_net_yuzde: 9 }, { etiket: "K2", sinyal: 142, ters_net_yuzde: 3.1 },
  { etiket: "K3", sinyal: 88, ters_net_yuzde: -2.4 }] };
assert.deepEqual(karneKarari(KARNE, "K2"), { ters: true, satir: "KARNE  K2: 142 sinyal, ters net +3,1 % → TERS ÇEVRİLİYOR" });
assert.equal(karneKarari(KARNE, "K1").satir, "KARNE  K1: 11 sinyal, örnek küçük → PAS");
assert.equal(karneKarari(KARNE, "K3").satir, "KARNE  K3: 88 sinyal, ters net -2,4 % → PAS");
assert.equal(karneKarari(KARNE, "K4").satir, "KARNE  K4: karnesi yok → PAS");
assert.equal(karneKarari({ kanallar: [{ etiket: "K5", sinyal: 99, ters_net_yuzde: 0.025 }] }, "K5").satir,
  "KARNE  K5: 99 sinyal, ters net +0,03 % → TERS ÇEVRİLİYOR");
{
  const k = karneKarari({ kanallar: [{ etiket: "K6", sinyal: 217, ters_net_yuzde: 0.22, guven_araligi: [49.1, 62.2] }] }, "K6");
  assert.equal(k.ters, true);
  assert.equal(k.satir, "KARNE  K6: 217 sinyal, ters net +0,2 % → SINIRDA (fark anlamsız)");
  assert.ok(karneKarari({ kanallar: [{ etiket: "K7", sinyal: 300, ters_net_yuzde: 1.5, guven_araligi: [52, 63] }] }, "K7")
    .satir.endsWith("→ TERS ÇEVRİLİYOR"));
}
for (const k of Object.keys(depo)) delete depo[k];
depo.ayarlar = { kanallar: ["gizlikanal"], geminiKey: "g", binanceKey: "KEY", binanceSecret: "SECRET", maksYasSaat: 0, karne: KARNE };
istekler = []; await tur(true);
assert.equal(istekler.filter((i) => i.host === "generativelanguage.googleapis.com").length, 0);
assert.match(depo.loglar.map((l) => l.metin).join("\n"), /KARNE  K1: 11 sinyal, örnek küçük → PAS/);
assert.equal(depo.gorulen.length, 2);

// tekrar paylaşım kuralları
const { tekrarBul } = await import("../arka_plan.js");
const iz = [{ s: "SOLUSDT", y: "LONG", e: 150, t: 0, k: "K1" }];
assert.ok(tekrarBul(iz, "SOLUSDT", "LONG", 150.7, 1000));
assert.equal(tekrarBul(iz, "SOLUSDT", "LONG", 151, 1000), null);
assert.equal(tekrarBul(iz, "SOLUSDT", "SHORT", 150, 1000), null);
assert.equal(tekrarBul(iz, "SOLUSDT", "LONG", 150, 8 * 86_400_000), null);

console.log("eklenti akışı: tüm kontroller geçti");
for (const k of (depo.kayitlar || []).slice(0, 4).reverse()) console.log(k.satirlar.join("\n") + "\n");
