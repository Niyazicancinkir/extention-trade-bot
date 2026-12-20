// Ayarların varsayılanları: DEMO hesap (gerçek hesap modu yok), 1x, küçük tutar. arka_plan.js, popup.js ve ayarlar.js kullanır.
export const VARSAYILAN = {
  aktif: false, aralikDk: 5, kanallar: [], geminiKey: "", geminiModel: "gemini-3.1-flash-lite",
  binanceKey: "", binanceSecret: "",
  tutarUsdt: 6, kaldirac: 1, filtreAcik: true, tf: "1h", rsiUst: 70, rsiAlt: 30,
  tpYuzde: 2, slYuzde: 2, maksSapma: 15, maksYasSaat: 6, karne: null, karneMinSinyal: 30,
};

export const MAKS_KANAL = 10;

// "@ad", "t.me/ad", "https://t.me/s/ad" -> "ad"
export const kanalTemizle = (k) => String(k || "").trim().replace(/^@/, "").replace(/^(https?:\/\/)?t\.me\/(s\/)?/i, "").split(/[/?#]/)[0];

// Eski sürümdeki tek "kanal" alanı da okunur. Tekrarlar atılır, en fazla MAKS_KANAL.
export function kanalListesi(a) {
  const ham = Array.isArray(a.kanallar) && a.kanallar.length ? a.kanallar : [a.kanal];
  const temiz = ham.map(kanalTemizle).filter(Boolean);
  const gorulen = new Set();
  return temiz.filter((k) => !gorulen.has(k.toLowerCase()) && gorulen.add(k.toLowerCase())).slice(0, MAKS_KANAL);
}
