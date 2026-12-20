import { VARSAYILAN, MAKS_KANAL, kanalListesi, kanalTemizle } from "./varsayilan.js";

const form = document.getElementById("form");
const SAYILAR = ["tutarUsdt", "kaldirac", "rsiUst", "rsiAlt", "tpYuzde", "slYuzde", "maksSapma", "maksYasSaat", "karneMinSinyal", "aralikDk"];

const kutu = document.getElementById("kanallar");
const ekle = document.getElementById("kanalEkle");

function numarala() {
  [...kutu.children].forEach((satir, i) => { satir.querySelector(".kanal-no").textContent = `K${i + 1}`; });
  ekle.hidden = kutu.children.length >= MAKS_KANAL;
}

function kanalSatiri(deger = "") {
  const satir = document.createElement("div");
  satir.className = "kanal-satir";
  const no = document.createElement("span");
  no.className = "kanal-no";
  const girdi = document.createElement("input");
  Object.assign(girdi, { type: "password", autocomplete: "off", spellcheck: false, placeholder: "kanal_adi", value: deger });
  girdi.className = "kanal-girdi";            // name yok: form döngüsü bunu ayrı toplar
  const sil = document.createElement("button");
  Object.assign(sil, { type: "button", className: "metin-dugme", textContent: "Kaldır" });
  sil.addEventListener("click", () => {
    satir.remove();
    if (!kutu.children.length) kutu.append(kanalSatiri());
    numarala();
  });
  satir.append(no, girdi, sil);
  return satir;
}

ekle.addEventListener("click", () => {
  if (kutu.children.length >= MAKS_KANAL) return;
  const satir = kanalSatiri();
  kutu.append(satir);
  numarala();
  satir.querySelector("input").focus();
});

async function yukle() {
  const { ayarlar = {} } = await chrome.storage.local.get("ayarlar");
  const a = { ...VARSAYILAN, ...ayarlar };
  for (const [ad, deger] of Object.entries(a)) {
    const alan = form.elements[ad];
    if (!alan) continue;
    if (alan.type === "checkbox") alan.checked = Boolean(deger);
    else alan.value = deger;
  }
  document.getElementById("karneMetni").value = a.karne ? JSON.stringify(a.karne, null, 1) : "";
  const kanallar = kanalListesi(a);
  kutu.replaceChildren(...(kanallar.length ? kanallar : [""]).map((k) => kanalSatiri(k)));
  numarala();
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const { ayarlar = {} } = await chrome.storage.local.get("ayarlar");
  const yeni = { ...VARSAYILAN, ...ayarlar };
  for (const alan of form.elements) {
    if (!alan.name) continue;
    yeni[alan.name] = alan.type === "checkbox" ? alan.checked
      : SAYILAR.includes(alan.name) ? Number(alan.value) : alan.value.trim();
  }
  const durum = document.getElementById("durum");
  yeni.kanallar = kanalListesi({ kanallar: [...kutu.querySelectorAll(".kanal-girdi")].map((g) => kanalTemizle(g.value)) });
  if (!yeni.kanallar.length) {
    durum.textContent = "En az bir kanal gir.";
    durum.classList.add("hata");
    return;
  }
  const karneMetni = document.getElementById("karneMetni").value.trim();
  try {
    yeni.karne = karneMetni ? JSON.parse(karneMetni) : null;
    if (yeni.karne && !Array.isArray(yeni.karne.kanallar)) throw new Error("\"kanallar\" listesi yok");
  } catch (hata) {
    durum.textContent = `Karne okunamadı: ${hata.message}`;
    durum.classList.add("hata");
    return;
  }
  durum.classList.remove("hata");
  delete yeni.kanal;        // eski sürümün tek kanal alanı
  delete yeni.mod;          // eski sürümden kalan ayarlar
  delete yeni.gercekOnay;
  durum.textContent = `Kaydedildi · ${new Date().toLocaleTimeString("tr-TR")}`;
  clearTimeout(durum._t);
  durum._t = setTimeout(() => { durum.textContent = ""; }, 4000);
  await chrome.storage.local.set({ ayarlar: yeni });
});

yukle();
