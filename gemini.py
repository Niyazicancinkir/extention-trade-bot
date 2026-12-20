import google.generativeai as genai
import json
import re
import os
from ayarlar import GEMINI_API_KEY, GEMINI_MODEL

genai.configure(api_key=GEMINI_API_KEY)

ai_model = genai.GenerativeModel(GEMINI_MODEL,
generation_config={"response_mime_type": "application/json"}
)

def _sayi(deger):
    """Sayı ya da metin: 0.087, "$0.087", "65.2k", "H1 close below 65.2k", "84,126.3" -> float; okunamazsa 0."""
    if isinstance(deger, (int, float)):
        return float(deger)
    metin = str(deger or "").replace(" ", "")
    m = re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)([kKmM])?(?![a-zA-Z])", metin) or \
        re.search(r"([0-9][0-9,]*(?:\.[0-9]+)?)([kKmM])?", metin)
    if not m:
        return 0
    sayi = m.group(1)
    sayi = sayi.replace(",", "") if re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+(\.\d+)?", sayi) else sayi.replace(",", ".")
    try:
        return float(sayi) * {"k": 1e3, "m": 1e6}.get((m.group(2) or "").lower(), 1)
    except ValueError:
        return 0

def sinyal_tam_mi(veri):
    """Kod tarafında ikinci kontrol: Gemini "sinyal" dese bile coin, yön ve giriş fiyatı birlikte olmalı."""
    coin = str(veri.get("coin_pair") or "").strip()
    yon = str(veri.get("fenomen_yonu") or "").upper()
    return bool(coin) and yon in ("LONG", "SHORT") and _sayi(veri.get("entry")) > 0

KURALLAR = """
    Sinyal sayılması için ÜÇÜ BİRDEN mesajda açıkça yazmalı:
      1. tek bir kripto para paritesi (ör. SOL/USDT),
      2. yön (LONG/BUY ya da SHORT/SELL),
      3. sayı olarak giriş fiyatı (entry).
    Biri bile eksikse sinyal DEĞİLDİR. Reklam, kurs/akademi tanıtımı, eğitim, haber, sonuç paylaşımı
    ("TP hit", "targets reached"), yorum ve genel piyasa görüşü sinyal değildir.
    Altın (XAU), gümüş (XAG), hisse, endeks ve döviz kripto değildir: sinyal değildir.
    Birden çok TP varsa "tp" ilk hedeftir."""


def sonucu_isle(veri, yaz=print):
    """Gemini cevabına kod tarafı kontroller ve ters çevirme (tekli ve toplu çözümde aynı)."""
    if veri.get("is_signal") and not sinyal_tam_mi(veri):
        yaz(f"[PAS GEÇİLDİ] Sinyal eksik (coin + yön + giriş fiyatı birlikte yok): {veri}")
        veri = {"is_signal": False}

    if veri.get("is_signal"):
        for alan in ("entry", "sl", "tp"):          # "65.2k", "$0.087" gibi metinler sayıya çevrilir
            veri[alan] = _sayi(veri.get(alan)) or None
        fenomen_yonu = veri["fenomen_yonu"].upper()
        veri["fenomen_yonu"] = fenomen_yonu

        veri["bizim_yonumuz"] = "SHORT" if fenomen_yonu == "LONG" else "LONG"

        eski_tp = _sayi(veri.get("tp"))
        eski_sl = _sayi(veri.get("sl"))

        if eski_tp > 0:
            veri["bizim_tp"] = eski_sl if eski_sl > 0 else None
        else:
            veri["bizim_tp"] = None

        if eski_sl > 0:
            veri["bizim_sl"] = eski_tp
        else:
            veri["bizim_sl"] = None

    return veri


def sinyali_cozumle(mesaj_metni):
    prompt = f"""
    Aşağıdaki Telegram mesajını analiz et. Bu bir kripto para İŞLEM SİNYALİ mi?{KURALLAR}
    Sinyal değilse sadece {{"is_signal": false}} döndür.
    Sinyal ise şu formatta JSON döndür:
    {{
        "is_signal": true,
        "coin_pair": "BNB/USDT",
        "fenomen_yonu": "LONG",
        "entry": 592.186,
        "sl": 572.249,
        "tp": 633.518
    }}
    
    Mesaj: "{mesaj_metni}"
    """
    
    try:
        response = ai_model.generate_content(prompt)
        veri = json.loads(response.text)
        
        veri = sonucu_isle(veri)
        return veri
    except Exception as e:
        print(f"[AI_HATA] {e}")
        metin = str(e)
        kota = "429" in metin or "ResourceExhausted" in type(e).__name__ or "quota" in metin.lower()
        return {"is_signal": False, "hata": metin, "kota": kota}

TURLER = ("sinyal", "tp_duyurusu", "reklam", "forex_altin", "sohbet")


def toplu_cozumle(metinler):
    """Backtest için: birden çok mesaj tek istekte, canlı botla AYNI kurallarla (KURALLAR).

    Ücretsiz katmanda dakikada 15 istek var; 12 aylık arşivi tek tek göndermek saatler sürer.
    Her mesaj için ek olarak "tur" döner: sinyal / tp_duyurusu / reklam / forex_altin / sohbet.
    Dönüş: metinlerle aynı sırada liste. Hata olursa istisna fırlatır (çağıran yeniden dener).
    """
    numarali = "\n\n".join(f"### MESAJ {i + 1}\n{m[:1500]}" for i, m in enumerate(metinler))
    prompt = f"""
    Aşağıda numaralı {len(metinler)} Telegram mesajı var. Her birini AYRI AYRI değerlendir:
    bu bir kripto para İŞLEM SİNYALİ mi?{KURALLAR}
    Her mesaj için "tur" alanı da ver:
      "sinyal"      : yukarıdaki şartlarla işlem sinyali,
      "tp_duyurusu" : bir sinyalin hedefine/TP'sine ulaştığını, kâr ettiğini duyuruyor ("TP1 hit", "target reached", "✅ +40%"),
      "reklam"      : VIP/premium/kurs/üyelik/indirim tanıtımı, başka kanala davet,
      "forex_altin" : altın, gümüş, döviz, hisse, endeks sinyali ya da yorumu,
      "sohbet"      : diğer her şey (analiz, haber, yorum, selamlaşma).
    tp_duyurusu ise mesajda geçiyorsa coin_pair'i de yaz.
    SADECE JSON dizi döndür, her mesaj için bir nesne, sırası aynı:
    [{{"no": 1, "tur": "sinyal", "is_signal": true, "coin_pair": "BNB/USDT", "fenomen_yonu": "LONG",
       "entry": 592.186, "sl": 572.249, "tp": 633.518}},
     {{"no": 2, "tur": "tp_duyurusu", "is_signal": false, "coin_pair": "ETH/USDT"}},
     {{"no": 3, "tur": "reklam", "is_signal": false}}]

    {numarali}
    """
    response = ai_model.generate_content(prompt)
    dizi = json.loads(response.text)
    if isinstance(dizi, dict):
        dizi = next((v for v in dizi.values() if isinstance(v, list)), [dizi])
    sonuc = {int(d.get("no", 0)): d for d in dizi if isinstance(d, dict)}
    cikti = []
    for i in range(len(metinler)):
        d = sonuc.get(i + 1)
        if d is None:
            raise ValueError(f"toplu cevapta {i + 1}. mesaj yok ({len(sonuc)}/{len(metinler)})")
        tur = d.get("tur") if d.get("tur") in TURLER else ("sinyal" if d.get("is_signal") else "sohbet")
        islenmis = sonucu_isle(dict(d), yaz=lambda *a: None)
        if tur == "sinyal" and not islenmis.get("is_signal"):
            tur = "sohbet"           # sinyal dedi ama coin + yön + giriş tam değil
        islenmis["tur"] = tur
        if not islenmis.get("is_signal") and d.get("coin_pair"):
            islenmis["coin_pair"] = d["coin_pair"]
        cikti.append(islenmis)
    return cikti
