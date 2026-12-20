// Fenomen Filtresi: arka plan işçisi (Manifest V3 service worker).
// Python botundaki akışın aynısı: Telegram -> Gemini -> yönü ters çevir -> filtre -> Binance futures DEMO hesabı.
// Gerçek hesap modu yok: imzalı (anahtarlı) istekler yalnızca demo adresine gider.
import * as f from "./filtre.js";
import { VARSAYILAN, kanalListesi } from "./varsayilan.js";

const GERCEK_PIYASA = "https://fapi.binance.com";          // fiyat ve mumlar: her zaman gerçek piyasa (anahtarsız)
const DEMO = "https://demo-fapi.binance.com";              // emirler: yalnızca demo hesap
const KRITIK = ["signal", "buy", "sell", "long", "short", "entry", "tp", "sl"];

const ayarlar = async () => ({ ...VARSAYILAN, ...(await chrome.storage.local.get("ayarlar")).ayarlar });

// --- Kayıt ve log (popup ikisini de gösterir) ---------------------------------------
// Kanal adı hiçbir kayda ve loga açık yazılmaz: "*****" ile değiştirilir (mesaj kimliği, URL, mesaj metni dahil).
const GIZLI = "*****";
let gizlenecek = [];
const kacis = (k) => k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
export function maskele(metin, kanallar = gizlenecek) {
  let t = String(metin);
  // uzun ad önce: "abc" ve "abc_vip" ikisi de listedeyse "abc_vip" yarım kalmasın
  for (const k of [].concat(kanallar).filter(Boolean).sort((x, y) => y.length - x.length)) {
    t = t.replace(new RegExp(kacis(k), "gi"), GIZLI);
  }
  return t;
}

async function kaydet(satirlar, tur = "bilgi") {
  const { kayitlar = [] } = await chrome.storage.local.get("kayitlar");
  kayitlar.unshift({ zaman: Date.now(), tur, satirlar: [].concat(satirlar).map((x) => maskele(x)) });
  await chrome.storage.local.set({ kayitlar: kayitlar.slice(0, 200) });
}

// seviye: bilgi | onay | red | hata. Son 500 satır tutulur.
export async function log(metin, seviye = "bilgi") {
  const satir = { zaman: Date.now(), seviye, metin: maskele(metin) };
  const { loglar = [] } = await chrome.storage.local.get("loglar");
  loglar.push(satir);
  await chrome.storage.local.set({ loglar: loglar.slice(-500) });
  console.log(satir.metin);
}
const kisalt = (t, n = 70) => (t.length > n ? t.slice(0, n - 1) + "…" : t);
const mesajNo = (id) => "#" + String(id).split("/").pop();

// --- Telegram (telegram.py) -------------------------------------------------------
function htmlMetin(html) {
  return html.replace(/<br\s*\/?>/gi, " ").replace(/<[^>]+>/g, " ")
    .replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'").replace(/&nbsp;/g, " ")
    .replace(/&#x([0-9a-f]+);/gi, (_, h) => String.fromCodePoint(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (_, d) => String.fromCodePoint(Number(d))).replace(/\s+/g, " ").trim();
}

export function mesajlariAyikla(html) {
  const mesajlar = [];
  const parcalar = html.split('class="tgme_widget_message ').slice(1);
  for (const p of parcalar) {
    const id = (p.match(/data-post="([^"]+)"/) || [])[1];
    const zaman = (p.match(/<time[^>]*datetime="([^"]+)"/) || [])[1];
    const metin = (p.match(/<div class="tgme_widget_message_text[^"]*"[^>]*>([\s\S]*?)<\/div>/) || [])[1];
    if (id && zaman && metin) mesajlar.push({ id, zaman: new Date(zaman), metin: htmlMetin(metin) });
  }
  return mesajlar;
}

async function telegramOku(kanal) {
  const r = await fetch(`https://t.me/s/${encodeURIComponent(kanal)}`);
  if (!r.ok) throw new Error(`Telegram sayfasına ulaşılamadı: ${r.status}`);
  return mesajlariAyikla(await r.text()).slice(-5);
}

// --- Gemini (gemini.py ile aynı prompt ve kontroller) -----------------------------
function prompt(metin) {
  return `Aşağıdaki Telegram mesajını analiz et. Bu bir kripto para İŞLEM SİNYALİ mi?
Sinyal sayılması için ÜÇÜ BİRDEN mesajda açıkça yazmalı:
  1. tek bir kripto para paritesi (ör. SOL/USDT),
  2. yön (LONG/BUY ya da SHORT/SELL),
  3. sayı olarak giriş fiyatı (entry).
Biri bile eksikse sinyal DEĞİLDİR. Reklam, kurs/akademi tanıtımı, eğitim, haber, sonuç paylaşımı
("TP hit", "targets reached"), yorum ve genel piyasa görüşü sinyal değildir.
Altın (XAU), gümüş (XAG), hisse, endeks ve döviz kripto değildir: sinyal değildir.
Birden çok TP varsa "tp" ilk hedeftir. Sinyal değilse sadece {"is_signal": false} döndür.
Sinyal ise şu formatta JSON döndür:
{"is_signal": true, "coin_pair": "BNB/USDT", "fenomen_yonu": "LONG", "entry": 592.186, "sl": 572.249, "tp": 633.518}

Mesaj: "${metin}"`;
}

const sayiYap = (x) => (Number.isFinite(Number(x)) ? Number(x) : 0);

export function sinyaliTersCevir(veri) {
  const yon = String(veri.fenomen_yonu || "").toUpperCase();
  if (!veri.is_signal || !veri.coin_pair || !["LONG", "SHORT"].includes(yon) || sayiYap(veri.entry) <= 0) {
    return { is_signal: false };
  }
  const tp = sayiYap(veri.tp), sl = sayiYap(veri.sl);
  return {
    ...veri, fenomen_yonu: yon, bizim_yonumuz: yon === "LONG" ? "SHORT" : "LONG",
    bizim_tp: tp > 0 && sl > 0 ? sl : null,       // V1: bizim TP = fenomenin SL'si
    bizim_sl: sl > 0 ? tp || null : null,          // V1: bizim SL = fenomenin TP'si
  };
}

async function geminiCoz(metin, a) {
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${a.geminiModel}:generateContent`;
  const r = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "x-goog-api-key": a.geminiKey },
    body: JSON.stringify({ contents: [{ parts: [{ text: prompt(metin) }] }],
                           generationConfig: { responseMimeType: "application/json" } }),
  });
  if (!r.ok) {
    const e = new Error(`Gemini ${r.status}: ${(await r.text()).slice(0, 200)}`);
    e.kota = r.status === 429;
    throw e;
  }
  const j = await r.json();
  return sinyaliTersCevir(JSON.parse(j.candidates[0].content.parts[0].text));
}

// --- Binance -------------------------------------------------------------------------
let _bilgi = null;
async function borsaBilgisi() {
  if (!_bilgi) _bilgi = await (await fetch(`${GERCEK_PIYASA}/fapi/v1/exchangeInfo`)).json();
  return _bilgi;
}

const AD_SEMBOL = { BITCOIN: "BTC", ETHEREUM: "ETH", SOLANA: "SOL", RIPPLE: "XRP", CHAINLINK: "LINK",
  CARDANO: "ADA", DOGECOIN: "DOGE", POLKADOT: "DOT", AVALANCHE: "AVAX", LITECOIN: "LTC" };

// piyasa.py sembol_bul ile aynı: PEPE -> 1000PEPE (çarpan), TradFi (XAU, hisse) atlanır
export function sembolBul(coinPair, bilgi) {
  let t = String(coinPair).toUpperCase().replace(/\s/g, "").replace("-", "/").split(":")[0];
  if (!t.includes("/")) t = (t.endsWith("USDT") ? t.slice(0, -4) : t) + "/USDT";
  if (t.endsWith("/USD")) t += "T";
  if (!t.endsWith("/USDT")) return { hata: `${coinPair}: USDT paritesi değil` };
  let coin = t.split("/")[0];
  coin = AD_SEMBOL[coin] || coin;
  for (const [onek, carpan] of [["", 1], ["1000", 1000], ["1000000", 1e6]]) {
    const s = bilgi.symbols.find((x) => x.symbol === `${onek}${coin}USDT`);
    if (!s) continue;
    if (s.underlyingType !== "COIN" || s.contractType !== "PERPETUAL") return { hata: `${coin}: kripto değil (${s.underlyingType}), atlandı` };
    if (s.status !== "TRADING") return { hata: `${coin}: kontrat aktif değil` };
    return { sembol: s.symbol, carpan, bilgi: s };
  }
  return { hata: `${coin}: Binance futures'ta yok` };
}

async function imzala(sorgu, secret) {
  const anahtar = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const imza = await crypto.subtle.sign("HMAC", anahtar, new TextEncoder().encode(sorgu));
  return [...new Uint8Array(imza)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function ozel(a, yol, params, method = "POST") {
  const temel = DEMO;
  const sorgu = new URLSearchParams({ ...params, recvWindow: "10000", timestamp: String(Date.now()) }).toString();
  const url = `${temel}${yol}?${sorgu}&signature=${await imzala(sorgu, a.binanceSecret)}`;
  const r = await fetch(url, { method, headers: { "X-MBX-APIKEY": a.binanceKey } });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(`${j.code ?? r.status} ${j.msg ?? ""}`.trim());
  return j;
}

const filtreDegeri = (s, tur) => s.filters.find((x) => x.filterType === tur) || {};
function adimaYuvarla(deger, adim) {
  const basamak = Math.max(0, (String(adim).split(".")[1] || "").replace(/0+$/, "").length);
  return Number((Math.floor(deger / Number(adim) + 1e-9) * Number(adim)).toFixed(basamak));
}

async function fiyat(sembol) {
  return Number((await (await fetch(`${GERCEK_PIYASA}/fapi/v1/ticker/price?symbol=${sembol}`)).json()).price);
}

async function mumlar(sembol, tf, adet = 300) {
  const j = await (await fetch(`${GERCEK_PIYASA}/fapi/v1/klines?symbol=${sembol}&interval=${tf}&limit=${adet}`)).json();
  return j.map((m) => m.slice(0, 6).map(Number));
}

// Aynı coin'de demo hesapta açık pozisyon varsa ikinci işlem açılmaz (kanallar aynı sinyali paylaşabilir)
async function acikPozisyon(a, sembol) {
  const pozlar = await ozel(a, "/fapi/v2/positionRisk", { symbol: sembol }, "GET");
  return [].concat(pozlar).find((p) => Number(p.positionAmt) !== 0) || null;
}

// binance.py emri_baslat: 1x isolated, market emri, reduceOnly TP/SL; TP/SL gitmezse pozisyon kapatılır
async function emriBaslat(a, sb, yon, tp, sl) {
  const s = sb.bilgi, sembol = sb.sembol;
  const giris = await fiyat(sembol);
  await log(`Binance demo: ${sembol} piyasa fiyatı ${giris}`);
  try { await ozel(a, "/fapi/v1/marginType", { symbol: sembol, marginType: "ISOLATED" }); }
  catch (e) { if (!String(e.message).startsWith("-4046")) throw e; }       // -4046: zaten isolated
  await ozel(a, "/fapi/v1/leverage", { symbol: sembol, leverage: String(a.kaldirac) });
  await log(`Binance demo: ${sembol} marjin isolated, kaldıraç ${a.kaldirac}x ayarlandı`);

  const lot = filtreDegeri(s, "MARKET_LOT_SIZE").stepSize ? filtreDegeri(s, "MARKET_LOT_SIZE") : filtreDegeri(s, "LOT_SIZE");
  const minTutar = Number(filtreDegeri(s, "MIN_NOTIONAL").notional || 5);
  let miktar = Math.max(a.tutarUsdt, minTutar * 1.02) / giris;
  miktar = Math.max(adimaYuvarla(miktar, lot.stepSize), Number(lot.minQty));
  if (miktar * giris < minTutar) miktar = adimaYuvarla(miktar + Number(lot.stepSize), lot.stepSize);  // aşağı yuvarlama min tutarın altına indirmesin
  const giden = yon === "LONG" ? "BUY" : "SELL", cikis = yon === "LONG" ? "SELL" : "BUY";

  await log(`Binance demo: ${giden} MARKET ${miktar} ${sembol} (~${(miktar * giris).toFixed(2)} USDT) gönderiliyor`);
  const emir = await ozel(a, "/fapi/v1/order", { symbol: sembol, side: giden, type: "MARKET", quantity: String(miktar) });
  const gercekGiris = Number(emir.avgPrice) || giris;
  await log(`Binance demo: emir doldu, no ${emir.orderId}, giriş ${gercekGiris}`, "onay");
  const sev = f.korumaSeviyeleri(yon, gercekGiris, tp, sl, a.tpYuzde, a.slYuzde);
  const tik = filtreDegeri(s, "PRICE_FILTER").tickSize;
  try {
    for (const [tur, seviye] of [["TAKE_PROFIT_MARKET", sev.tp], ["STOP_MARKET", sev.sl]]) {
      const tetik = adimaYuvarla(seviye, tik);
      const algo = await ozel(a, "/fapi/v1/algoOrder", { algoType: "CONDITIONAL", symbol: sembol, side: cikis, type: tur,
        quantity: String(miktar), triggerPrice: String(tetik), reduceOnly: "true",
        workingType: "MARK_PRICE" });
      await log(`Binance demo: ${tur === "STOP_MARKET" ? "SL" : "TP"} borsada, tetik ${tetik} (no ${algo.algoId ?? "?"})`, "onay");
    }
  } catch (e) {
    await log(`Binance demo: TP/SL gitmedi (${e.message}), pozisyon kapatılıyor`, "hata");
    await ozel(a, "/fapi/v1/order", { symbol: sembol, side: cikis, type: "MARKET", quantity: String(miktar), reduceOnly: "true" });
    throw new Error(`TP/SL emri gitmedi, pozisyon kapatıldı: ${e.message}`);
  }
  return { emirId: emir.orderId, giris: gercekGiris, miktar, ...sev };
}

// --- Bir tur (main.py) ------------------------------------------------------------
// --- Tekrar paylaşım: kanallar aynı sinyali günlerce yeniden atar ------------------------
// Aynı coin + aynı fenomen yönü + giriş fiyatı %0.5'ten yakın ise ve son 7 günde görüldüyse "tekrar" sayılır.
export const TEKRAR_GUN = 7, TEKRAR_TOLERANS = 0.005;
export function tekrarBul(izler, sembol, yon, giris, simdi = Date.now()) {
  return izler.find((i) => i.s === sembol && i.y === yon && simdi - i.t < TEKRAR_GUN * 86_400_000 &&
    Math.abs(i.e - giris) <= Math.max(i.e, giris) * TEKRAR_TOLERANS) || null;
}
function sureYazi(ms) {
  const dk = Math.round(ms / 60000);
  return dk < 60 ? `${dk} dk` : dk < 1440 ? `${Math.round(dk / 60)} saat` : `${Math.round(dk / 1440)} gün`;
}

// Gemini hata verirse mesaj "görüldü" sayılmaz; aynı mesaj üst üste GEMINI_MAKS_HATA kez hata verirse atlanır.
export const GEMINI_MAKS_HATA = 3;

// --- Kanal karnesi (karne.py ile aynı kural) -----------------------------------------
const yuzde = (x) => `${x >= 0 ? "+" : ""}${Number(x).toFixed(Math.abs(x) < 0.1 ? 2 : 1).replace(".", ",")} %`;
export function karneKarari(karne, etiket, minSinyal = 30) {
  const k = (karne?.kanallar || []).find((x) => x.etiket === etiket);
  if (!k) return { ters: false, satir: `KARNE  ${etiket}: karnesi yok → PAS` };
  if (k.sinyal < minSinyal) return { ters: false, satir: `KARNE  ${etiket}: ${k.sinyal} sinyal, örnek küçük → PAS` };
  if (!(k.ters_net_yuzde > 0)) return { ters: false, satir: `KARNE  ${etiket}: ${k.sinyal} sinyal, ters net ${yuzde(k.ters_net_yuzde)} → PAS` };
  // Ters kazanma oranının %95 güven aralığı %50'yi içine alıyorsa fark anlamsız: işlem sürer, etiket değişir
  const ga = k.guven_araligi;
  const durum = Array.isArray(ga) && ga[0] <= 50 && 50 <= ga[1] ? "SINIRDA (fark anlamsız)" : "TERS ÇEVRİLİYOR";
  return { ters: true, satir: `KARNE  ${etiket}: ${k.sinyal} sinyal, ters net ${yuzde(k.ters_net_yuzde)} → ${durum}` };
}

let calisiyor = false;
const GEMINI_TUR_LIMITI = 15;   // bir turda Gemini'ye en fazla bu kadar mesaj; kalanlar sonraki tura kalır (kota koruması)

export async function tur(elle = false) {
  if (calisiyor) return;
  calisiyor = true;
  const t0 = Date.now();
  let geminiSayisi = 0, basladi = false;
  try {
    const a = await ayarlar();
    if (!elle && !a.aktif) return;
    const kanallar = kanalListesi(a);
    gizlenecek = kanallar;
    basladi = true;
    await log(`── Tur başladı (${elle ? "elle" : "otomatik"}) ──`);
    if (!kanallar.length || !a.geminiKey || !a.binanceKey || !a.binanceSecret) {
      await kaydet("[AYAR_HATA] Kanal, Gemini ve Binance anahtarları Ayarlar sayfasında girilmeli.", "hata");
      await log("Ayar eksik: en az bir kanal, Gemini ve Binance anahtarları girilmeli. Tur durdu.", "hata");
      return;
    }
    const { gorulen = [], sinyalIzleri = [], geminiHatalari = {} } =
      await chrome.storage.local.get(["gorulen", "sinyalIzleri", "geminiHatalari"]);
    const gorulenler = new Set(gorulen);
    const izler = sinyalIzleri.filter((i) => Date.now() - i.t < TEKRAR_GUN * 86_400_000);
    const izKaydet = (iz) => { izler.push(iz); return chrome.storage.local.set({ sinyalIzleri: izler.slice(-500) }); };

    // 1) Bütün kanalları oku. Biri okunamazsa diğerleri devam eder. Kanallar adla değil K1, K2... diye yazılır.
    await log(`Telegram: ${kanallar.length} kanal okunuyor`);
    const yeniler = [];
    for (const [i, kanal] of kanallar.entries()) {
      const etiket = `K${i + 1}`;
      try {
        const mesajlar = await telegramOku(kanal);
        const yeni = mesajlar.filter((m) => !gorulenler.has(m.id));
        await log(`${etiket}: ${mesajlar.length} mesaj, ${yeni.length} yeni`);
        yeniler.push(...yeni.map((m) => ({ ...m, etiket })));
      } catch (e) {
        await log(`${etiket}: okunamadı (${e.message})`, "hata");
      }
    }
    // Kanal karnesi: backtest'te yeterli sinyali olmayan ya da tersi zarar eden kanal pas geçilir
    if (a.karne) {
      await log(`Karne: ${a.karne.hesaplama_tarihi || "?"} tarihli${a.karne.sure_saat ? `, ${a.karne.sure_saat} saatlik backtest` : ""}`);
      const pas = new Set();
      for (let i = 1; i <= kanallar.length; i++) {
        const { ters, satir } = karneKarari(a.karne, `K${i}`, Number(a.karneMinSinyal) || 30);
        await log(satir, ters ? "onay" : "red");
        if (!ters) pas.add(`K${i}`);
      }
      for (const m of yeniler.filter((m) => pas.has(m.etiket))) gorulen.push(m.id);
      yeniler.splice(0, yeniler.length, ...yeniler.filter((m) => !pas.has(m.etiket)));
    }
    if (!yeniler.length) await log("Yeni mesaj yok → Gemini'ye istek gönderilmedi");
    yeniler.sort((x, y) => y.zaman - x.zaman);          // en yeni mesaj önce

    // 2) Yeni mesajlar: ön eleme -> Gemini -> coin -> eski sinyal mi -> filtre -> açık pozisyon -> emir
    for (const m of yeniler) {
      const no = `${m.etiket} ${mesajNo(m.id)}`;
      if (geminiSayisi >= GEMINI_TUR_LIMITI) {
        await log(`Bu turda Gemini sınırı (${GEMINI_TUR_LIMITI}) doldu, kalan mesajlar sonraki turda`);
        break;
      }
      const saat = m.zaman.toLocaleString("tr-TR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
      await log(`${no} (${saat}): "${kisalt(m.metin)}"`);
      const yasSaat = (Date.now() - m.zaman) / 3_600_000;
      if (Number(a.maksYasSaat) > 0 && yasSaat > Number(a.maksYasSaat)) {
        gorulen.push(m.id);
        await log(`${no}: mesaj ${yasSaat.toFixed(0)} saat önce atılmış (sınır ${a.maksYasSaat} saat), bayat: Gemini'ye gönderilmedi`, "red");
        continue;
      }
      if (!KRITIK.some((k) => m.metin.toLowerCase().includes(k))) {
        gorulen.push(m.id);
        await log(`${no}: sinyal kelimesi yok, Gemini'ye gönderilmedi`, "red");
        continue;
      }
      await log(`${no}: Gemini'ye gönderildi (${a.geminiModel})`);
      const g0 = Date.now();
      geminiSayisi++;
      let analiz;
      try {
        analiz = await geminiCoz(m.metin, a);
        delete geminiHatalari[m.id];
      } catch (e) {
        if (e.kota) {
          await log(`${no}: Gemini kotası dolu (429), tur bırakıldı; kalan mesajlar sonraki turda`, "hata");
          break;
        }
        geminiHatalari[m.id] = (geminiHatalari[m.id] || 0) + 1;
        if (geminiHatalari[m.id] >= GEMINI_MAKS_HATA) {
          delete geminiHatalari[m.id];
          gorulen.push(m.id);
          await log(`${no}: Gemini üst üste ${GEMINI_MAKS_HATA} kez hata verdi (${e.message.slice(0, 80)}), mesaj atlandı`, "hata");
        } else {
          await log(`${no}: Gemini hatası (${geminiHatalari[m.id]}/${GEMINI_MAKS_HATA}): ${e.message.slice(0, 80)}; ` +
            "sonraki turda yeniden denenecek", "hata");
        }
        await chrome.storage.local.set({ geminiHatalari: Object.fromEntries(Object.entries(geminiHatalari).slice(-500)),
                                         gorulen: gorulen.slice(-2000) });
        continue;
      }
      gorulen.push(m.id);
      await chrome.storage.local.set({ gorulen: gorulen.slice(-2000) });
      const sure = ((Date.now() - g0) / 1000).toFixed(1);
      if (!analiz.is_signal) { await log(`${no}: Gemini cevabı (${sure} sn): sinyal değil, pas`, "red"); continue; }
      await log(`${no}: Gemini cevabı (${sure} sn): fenomen ${analiz.fenomen_yonu} ${analiz.coin_pair} giriş ${analiz.entry}` +
        ` → biz ${analiz.bizim_yonumuz}`);

      const sb = sembolBul(analiz.coin_pair, await borsaBilgisi());
      if (sb.hata) { await kaydet(`[PAS GEÇİLDİ] ${m.etiket}: ${sb.hata}`); await log(`${no}: ${sb.hata}`, "red"); continue; }
      for (const k of ["entry", "bizim_tp", "bizim_sl"]) if (analiz[k]) analiz[k] = Number(analiz[k]) * sb.carpan;
      const onceki = tekrarBul(izler, sb.sembol, analiz.fenomen_yonu, Number(analiz.entry));
      if (onceki) {
        await log(`${no}: aynı sinyal ${sureYazi(Date.now() - onceki.t)} önce ${onceki.k} kanalında görüldü ` +
          `(${analiz.fenomen_yonu} ${sb.sembol} giriş ${onceki.e}), tekrar paylaşım: atlandı`, "red");
        continue;
      }
      await izKaydet({ s: sb.sembol, y: analiz.fenomen_yonu, e: Number(analiz.entry), t: Date.now(), k: m.etiket });
      const piyasa = await fiyat(sb.sembol);
      const { uzak, sapma } = f.girisCokUzakMi(analiz.entry, piyasa, a.maksSapma);
      if (uzak) {
        await kaydet(`[PAS GEÇİLDİ] ${m.etiket}: sinyaldeki giriş fiyatı piyasadan %${sapma.toFixed(0)} uzak (eski sinyal?)`);
        await log(`${no}: giriş ${analiz.entry}, piyasa ${piyasa}: %${sapma.toFixed(0)} uzak, eski sinyal sayıldı`, "red");
        continue;
      }
      await log(`${no}: ${sb.sembol} piyasa ${piyasa}, girişe uzaklık %${sapma.toFixed(1)}`);

      const an = new Date();
      const satirlar = [`${f.sinyalSatiri(analiz.fenomen_yonu, analiz.bizim_yonumuz, sb.sembol, an)}  (${m.etiket})`];
      let k = { onay: true };
      if (a.filtreAcik) {
        try {
          const ms = f.kapanmisMumlar(await mumlar(sb.sembol, a.tf), an.getTime(), a.tf);
          k = f.mumlardanKarar(analiz.bizim_yonumuz, ms, { rsiUst: a.rsiUst, rsiAlt: a.rsiAlt });
        } catch (e) { satirlar.push(`[FİLTRE_HATA] ${e.message}`); k = null; }
        satirlar.push(f.filtreSatiri(k, an), f.kararSatiri(k, an));
        await log(`${no}: ${f.filtreSatiri(k, an).replace(/^\S+\s+/, "")}`, k && k.onay ? "onay" : "red");
      } else {
        await log(`${no}: filtre kapalı, doğrudan işleme giriliyor`);
      }
      // RED: bu sinyal geçilir, diğer kanalların sinyallerine bakılmaya devam edilir
      if (!(k && k.onay)) { await kaydet(satirlar, "red"); await log(`${no}: PAS GEÇİLDİ`, "red"); continue; }

      try {
        const acik = await acikPozisyon(a, sb.sembol);
        if (acik) {
          satirlar.push(`[PAS GEÇİLDİ] ${sb.sembol}'de zaten açık pozisyon var (${acik.positionAmt})`);
          await kaydet(satirlar, "red");
          await log(`${no}: ${sb.sembol}'de zaten açık pozisyon var (${acik.positionAmt}), ikinci işlem açılmadı`, "red");
          continue;
        }
        const s = await emriBaslat(a, sb, analiz.bizim_yonumuz, analiz.bizim_tp, analiz.bizim_sl);
        satirlar.push(`[BORSA] DEMO ${analiz.bizim_yonumuz} ${sb.sembol} ` +
          `${s.miktar} @ ${s.giris} | TP ${s.tp.toPrecision(6)} SL ${s.sl.toPrecision(6)} (${s.kaynak})`);
        await kaydet(satirlar, "onay");
        await log(`${no}: İŞLEM AÇILDI (demo) ${analiz.bizim_yonumuz} ${sb.sembol}`, "onay");
      } catch (e) {
        satirlar.push(`[BORSA_HATA] ${sb.sembol} ${analiz.bizim_yonumuz} işlemi AÇILMADI: ${e.message}`);
        await kaydet(satirlar, "hata");
        await log(`${no}: işlem AÇILMADI: ${e.message}`, "hata");
      }
      break;          // her turda en fazla bir işlem: kalan mesajlar sonraki turda
    }
    await chrome.storage.local.set({ gorulen: gorulen.slice(-2000), sonTur: Date.now() });
  } catch (e) {
    await kaydet(`[HATA] ${e.message}`, "hata");
    await log(`HATA: ${e.message}`, "hata");
  } finally {
    if (basladi) {
      await log(`── Tur bitti (${((Date.now() - t0) / 1000).toFixed(1)} sn, Gemini isteği: ${geminiSayisi}) ──`).catch(() => {});
    }
    calisiyor = false;
  }
}

// --- Zamanlayıcı ve popup mesajları --------------------------------------------------
async function zamanlayiciKur() {
  const a = await ayarlar();
  const dk = Math.max(1, Number(a.aralikDk) || 5);
  const onceki = await chrome.alarms.get("tur");
  await chrome.alarms.clear("tur");
  if (a.aktif) chrome.alarms.create("tur", { periodInMinutes: dk });
  const simdi = a.aktif ? dk : 0;
  if ((onceki ? onceki.periodInMinutes : 0) !== simdi) {
    await log(a.aktif ? `Otomatik çalışma AÇIK: ${dk} dakikada bir tur` : "Otomatik çalışma KAPALI");
  }
}

if (globalThis.chrome?.runtime?.id) {
  chrome.runtime.onInstalled.addListener(zamanlayiciKur);
  chrome.runtime.onStartup.addListener(zamanlayiciKur);
  chrome.storage.onChanged.addListener((d) => { if (d.ayarlar) zamanlayiciKur(); });
  chrome.alarms.onAlarm.addListener((al) => { if (al.name === "tur") tur(); });
  chrome.runtime.onMessage.addListener((m, _g, cevap) => {
    if (m === "simdi") { tur(true).then(() => cevap(true)); return true; }
  });
}
