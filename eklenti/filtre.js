// Ters + filtre: Python'daki filtre.py ve seviyeler.py ile birebir aynı formüller.
// Hem eklentide (arka_plan.js) hem Node testinde (test/filtre_test.mjs) kullanılır.

export const SAAT_MS = { m: 60_000, h: 3_600_000, d: 86_400_000 };
export const mumSuresiMs = (tf) => parseInt(tf, 10) * SAAT_MS[tf.slice(-1)];

// pandas ewm(adjust=False): ilk değer tohum, sonra a*x + (1-a)*önceki
function ewm(dizi, alfa, minPeriyot = 1) {
  const sonuc = [];
  let onceki = null, sayac = 0;
  for (const x of dizi) {
    if (x === null || Number.isNaN(x)) { sonuc.push(onceki === null ? NaN : onceki); continue; }
    onceki = onceki === null ? x : alfa * x + (1 - alfa) * onceki;
    sayac += 1;
    sonuc.push(sayac >= minPeriyot ? onceki : NaN);
  }
  return sonuc;
}

export function rsi(kapanis, periyot = 14) {
  const kazanc = [NaN], kayip = [NaN];
  for (let i = 1; i < kapanis.length; i++) {
    const d = kapanis[i] - kapanis[i - 1];
    kazanc.push(Math.max(d, 0));
    kayip.push(Math.max(-d, 0));
  }
  const k = ewm(kazanc, 1 / periyot, periyot), z = ewm(kayip, 1 / periyot, periyot);
  return k.map((g, i) => {
    if (Number.isNaN(g)) return NaN;
    if (g === 0 && z[i] === 0) return 50;
    if (z[i] === 0) return 100;
    return 100 - 100 / (1 + g / z[i]);
  });
}

export function macd(kapanis, hizli = 12, yavas = 26, sinyal = 9) {
  const h = ewm(kapanis, 2 / (hizli + 1)), y = ewm(kapanis, 2 / (yavas + 1));
  const cizgi = h.map((v, i) => v - y[i]);
  const s = ewm(cizgi, 2 / (sinyal + 1));
  return { cizgi, sinyal: s, hist: cizgi.map((v, i) => v - s[i]) };
}

export function kararVer(yon, rsiDegeri, macdHist, rsiUst = 70, rsiAlt = 30) {
  let rsiUygun, rsiKosul, macdUygun, macdKosul;
  if (yon === "LONG") {
    rsiUygun = rsiDegeri < rsiUst; rsiKosul = `< ${rsiUst}`;
    macdUygun = macdHist > 0; macdKosul = "> 0";
  } else if (yon === "SHORT") {
    rsiUygun = rsiDegeri > rsiAlt; rsiKosul = `> ${rsiAlt}`;
    macdUygun = macdHist < 0; macdKosul = "< 0";
  } else throw new Error(`yön LONG ya da SHORT olmalı: ${yon}`);
  return { onay: rsiUygun && macdUygun, yon, rsi: rsiDegeri, rsiUygun, rsiKosul, macdHist, macdUygun, macdKosul };
}

// mumlar: [[açılış ms, açılış, yüksek, düşük, kapanış, hacim], ...]  (Binance klines biçimi, sayıya çevrilmiş)
export function kapanmisMumlar(mumlar, anMs, tf) {
  const sure = mumSuresiMs(tf);
  return mumlar.filter((m) => m[0] + sure <= anMs);
}

export function mumlardanKarar(yon, mumlar, ayar = {}) {
  const { rsiPeriyot = 14, rsiUst = 70, rsiAlt = 30, hizli = 12, yavas = 26, sinyal = 9 } = ayar;
  if (mumlar.length < Math.max(yavas + sinyal, rsiPeriyot + 1)) return null;
  const kapanis = mumlar.map((m) => Number(m[4]));
  const r = rsi(kapanis, rsiPeriyot).at(-1);
  if (Number.isNaN(r)) return null;
  const h = macd(kapanis, hizli, yavas, sinyal).hist.at(-1);
  return kararVer(yon, r, h, rsiUst, rsiAlt);
}

// --- TP/SL (seviyeler.py) -----------------------------------------------------
export function gecerliSeviye(yon, giris, seviye, tur) {
  if (!seviye || seviye <= 0) return false;
  const yukari = (tur === "tp") === (yon === "LONG");
  return yukari ? seviye > giris : seviye < giris;
}

export function korumaSeviyeleri(yon, giris, tp, sl, tpYuzde = 2, slYuzde = 2) {
  const isaret = yon === "LONG" ? 1 : -1, kaynak = [];
  if (gecerliSeviye(yon, giris, tp, "tp")) kaynak.push("sinyal");
  else { tp = giris * (1 + isaret * tpYuzde / 100); kaynak.push("varsayılan"); }
  if (gecerliSeviye(yon, giris, sl, "sl")) kaynak.push("sinyal");
  else { sl = giris * (1 - isaret * slYuzde / 100); kaynak.push("varsayılan"); }
  return { tp, sl, kaynak: kaynak.join("/") };
}

export function girisCokUzakMi(sinyalGirisi, piyasaFiyati, maksYuzde = 15) {
  if (!sinyalGirisi || sinyalGirisi <= 0) return { uzak: false, sapma: 0 };
  const sapma = Math.abs(piyasaFiyati - sinyalGirisi) / sinyalGirisi * 100;
  return { uzak: sapma > maksYuzde, sapma };
}

// --- Terminal benzeri satırlar (filtre.py ile aynı biçim) ------------------------
export function coinAdi(sembol) {
  const c = sembol.replace(/USDT$/, "").split("/")[0];
  for (const onek of ["1000000", "1000"]) {
    if (c.startsWith(onek) && /^[A-Z]+$/.test(c.slice(onek.length))) return c.slice(onek.length);
  }
  return c;
}

export function sayi(x) {
  if (x === 0 || Math.abs(x) >= 0.01) return (x >= 0 ? "+" : "") + x.toFixed(2);
  const basamak = -Math.floor(Math.log10(Math.abs(x))) + 1;
  return (x >= 0 ? "+" : "") + x.toFixed(basamak);
}

export function saat(an = new Date(), saatFarki = 3) {
  const d = new Date(an.getTime() + saatFarki * 3_600_000);
  return `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
}

const satir = (etiket, metin, an) => `${saat(an)}  ${etiket.padEnd(8)}${metin}`;

export const sinyalSatiri = (fenomen, biz, sembol, an) =>
  satir("SİNYAL", `fenomen ${fenomen} ${coinAdi(sembol)}  ->  biz ${biz} ${coinAdi(sembol)}`, an);

export function filtreSatiri(k, an) {
  if (!k) return satir("FİLTRE", "VERİ YOK  yeterli kapanmış mum yok", an);
  const r = `RSI ${k.rsi.toFixed(1)} ` + (k.rsiUygun ? "uygun" : `uygun değil (${k.yon} için ${k.rsiKosul} gerekli)`);
  const m = `MACD hist ${sayi(k.macdHist)} ` + (k.macdUygun ? "uygun" : `uygun değil (${k.yon} için ${k.macdKosul} gerekli)`);
  return satir("FİLTRE", `${(k.onay ? "ONAY" : "RED").padEnd(5)} ${r} | ${m}`, an);
}

export const kararSatiri = (k, an) => satir("KARAR", k && k.onay ? "İŞLEME GİRİLİYOR" : "PAS GEÇİLDİ", an);
