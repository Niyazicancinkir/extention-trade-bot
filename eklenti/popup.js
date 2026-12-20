import { VARSAYILAN, kanalListesi } from "./varsayilan.js";

const $ = (id) => document.getElementById(id);
const saat = (ms, sn = false) => new Date(ms).toLocaleTimeString("tr-TR",
  { hour: "2-digit", minute: "2-digit", ...(sn ? { second: "2-digit" } : {}) });
const ETIKET = { onay: "İşlem", red: "Pas", hata: "Hata", bilgi: "Bilgi" };

function el(etiket, sinif, metin) {
  const e = document.createElement(etiket);
  if (sinif) e.className = sinif;
  if (metin !== undefined) e.textContent = metin;       // textContent: metin HTML olarak yorumlanmaz
  return e;
}

async function goster() {
  const { ayarlar = {}, kayitlar = [], loglar = [], sonTur } =
    await chrome.storage.local.get(["ayarlar", "kayitlar", "loglar", "sonTur"]);
  const a = { ...VARSAYILAN, ...ayarlar };
  const n = kanalListesi(a).length;
  $("aktif").checked = a.aktif;
  $("durumKanal").textContent = `${n} kanal`;
  $("aralik").textContent = (a.aktif ? `Otomatik: ${a.aralikDk} dk'da bir` : "Otomatik: kapalı") +
    (sonTur ? ` | Son tur: ${saat(sonTur)}` : "");
  $("eksik").hidden = Boolean(n && a.geminiKey && a.binanceKey && a.binanceSecret);
  kararGoster(kayitlar);
  logGoster(loglar);
}

function kararGoster(kayitlar) {
  const kutu = $("kayitlar");
  if (!kayitlar.length) {
    const tr = el("tr");
    const td = el("td", "bos", "Henüz karar yok.");
    td.colSpan = 3;
    tr.append(td);
    return kutu.replaceChildren(tr);
  }
  kutu.replaceChildren(...kayitlar.slice(0, 30).map((k) => {
    const tr = el("tr", k.tur);
    // satırların başındaki "14:22  " saat önekini at: saat zaten ilk sütunda
    tr.append(el("td", "", saat(k.zaman)), el("td", "durum", ETIKET[k.tur] || "Bilgi"),
      el("td", "ayrinti", k.satirlar.map((s) => s.replace(/^\d\d:\d\d\s+/, "")).join("\n")));
    return tr;
  }));
}

function logGoster(loglar) {
  const kutu = $("loglar");
  if (!loglar.length) return kutu.replaceChildren(el("span", "bos", "Henüz log yok."));
  kutu.replaceChildren(...loglar.slice(-300).map((l) =>
    el("div", `log ${l.seviye}${/^──/.test(l.metin) ? " ayrac" : ""}`, `[${saat(l.zaman, true)}] ${l.metin}`)));
  if ($("kaydir").checked) kutu.scrollTop = kutu.scrollHeight;
}

$("logTemizle").addEventListener("click", () => chrome.storage.local.set({ loglar: [] }));
$("ayarlarAc").addEventListener("click", () => chrome.runtime.openOptionsPage());

$("aktif").addEventListener("change", async (e) => {
  const { ayarlar = {} } = await chrome.storage.local.get("ayarlar");
  await chrome.storage.local.set({ ayarlar: { ...ayarlar, aktif: e.target.checked } });
});

$("simdi").addEventListener("click", async () => {
  $("simdi").disabled = true;
  $("simdi").textContent = "Kontrol ediliyor...";
  await chrome.runtime.sendMessage("simdi");
  $("simdi").disabled = false;
  $("simdi").textContent = "Şimdi kontrol et";
});

chrome.storage.onChanged.addListener(goster);
goster();
