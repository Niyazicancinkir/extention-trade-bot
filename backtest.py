"""Backtest: kanalların geçmiş mesajlarını gerçek fiyat geçmişiyle yeniden oynatır.

Stratejiler, birebir aynı kurallarla:
  1. FENOMEN          dediğini yap
  2. TERS             V1 mantığı: yönü çevir, TP ile SL yer değiştirir
  3. TERS+<strateji>  TERS, ama sadece strateji (ör. rsi_macd) ONAY verirse

Hileye karşı kurallar:
  - Giriş: mesaj saatinden SONRAKİ ilk mumun açılışı.
  - Göstergeler: sadece mesaj saatinden önce kapanmış 1 saatlik mumlar (lookahead yok).
  - Çıkış: sinyaldeki TP/SL geçerliyse o, değilse varsayılan yüzde; en fazla --sure saat (ana 72, yan 24).
  - TP ve SL aynı mumda vurulursa SL sayılır.
  - Komisyon giriş ve çıkışta. İşlem başına sabit teminat, 1x; ayrıca 10x olsaydı (likidasyon dahil).
  - Binance futures'ta olmayan coin'ler atlanır ve raporda yazılır.
Fiyatlar Binance USDⓈ-M futures GERÇEK piyasasından (demo/testnet değil, anahtarsız).
Mesajlar arsiv.py'nin indirdiği arşivden; çıktılarda kanal adı yok, K1, K2, ...

Kullanım:
  python backtest.py                           # .env'deki bütün kanallar, son 365 gün, Gemini
  python backtest.py --gun 30 --ayristirici kural
  python backtest.py --kanal k1,k2 --sure 72 --yan-sure 24
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import requests

import ayarlar
import filtre
import piyasa
from seviyeler import koruma_seviyeleri, giris_cok_uzak_mi
from telegram import mesajlari_ayikla

SONUC_KLASORU = "sonuclar"
ONBELLEK = os.path.join(SONUC_KLASORU, "cache")
STRATEJILER = ("FENOMEN", "TERS", "TERS+FİLTRE")
KRITIK_KELIMELER = ["signal", "buy", "sell", "long", "short", "entry", "tp", "sl"]  # main.py ile aynı ön filtre
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def yerel(an):
    return an.astimezone(filtre.SAAT_DILIMI)


def ms(an):
    return int(an.timestamp() * 1000)


def ms_zaman(m):
    return datetime.fromtimestamp(m / 1000, timezone.utc)


def kisa_id(mesaj_id):
    """"kanal/1234" -> "1234": çıktılarda kanal adı geçmesin."""
    return str(mesaj_id).split("/")[-1]


def _onbellek_oku(ad, varsayilan):
    yol = os.path.join(ONBELLEK, ad)
    if os.path.exists(yol):
        with open(yol, encoding="utf-8") as f:
            return json.load(f)
    return varsayilan


def _onbellek_yaz(ad, veri):
    os.makedirs(ONBELLEK, exist_ok=True)
    with open(os.path.join(ONBELLEK, ad), "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False)


# --- 1. Mesaj geçmişi --------------------------------------------------------

def kanal_mesajlari(kanallar, baslangic, bitis):
    """Arşivden (arsiv.py) mesajlar, etiketli: K1, K2, ... Arşiv yoksa ya da dönemi kapsamıyorsa indirilir."""
    import arsiv
    tum = []
    gun = (datetime.now(timezone.utc) - baslangic).total_seconds() / 86400
    for i, kanal in enumerate(kanallar, 1):
        etiket = f"K{i}"
        mesajlar = arsiv.oku(etiket)
        bilgi = {}
        if os.path.exists(arsiv.dosya(etiket)):
            with open(arsiv.dosya(etiket), encoding="utf-8") as f:
                bilgi = json.load(f)
        if not (bilgi.get("tamam") and bilgi.get("gun", 0) + 0.01 >= gun):
            print(f"[{etiket}] arşiv eksik, indiriliyor ({gun:.0f} gün)...")
            mesajlar = arsiv.arsivle(kanal, etiket, gun)
        secili = [dict(m, etiket=etiket) for m in mesajlar if baslangic <= m["zaman"] <= bitis]
        print(f"[{etiket}] {len(secili)} mesaj" + (f", {secili[0]['zaman']:%d.%m.%Y} - {secili[-1]['zaman']:%d.%m.%Y}"
                                                   if secili else ""))
        tum += secili
    return tum


def maskele(metin, kanallar):
    """Mesaj metninde geçen kanal adları *****."""
    for k in sorted(kanallar, key=len, reverse=True):
        metin = re.sub(re.escape(k), "*****", metin, flags=re.IGNORECASE)
    return metin


# --- 2. Mesajı sınıflandırma ------------------------------------------------
# Tür: sinyal / tp_duyurusu / reklam / forex_altin / sohbet. Sinyal kararı canlı botla aynı:
# ön eleme kelimesi yoksa sinyal sayılmaz, Gemini aynı KURALLAR ile karar verir, coin + yön + giriş birlikte şart.

_SAYI = r"\$?\s*([0-9][0-9,]*(?:\.[0-9]+)?)"
_ENSTRUMAN = re.compile(r"(?:instrument|pair|coin)\s*:?\s*#?\$?([A-Z0-9]{2,15}?)\s*/?\s*USDT?\b", re.IGNORECASE)
_COIN = re.compile(r"(?<![A-Za-z0-9])[#$]?([A-Z0-9]{2,15}?)\s*/?\s*USDT?\b"      # BTCUSDT, SOL/USDT, XRPUSD
                   r"|(?<![A-Za-z0-9])([A-Z][a-z]{2,14})USDT?\b")                   # ChainlinkUSD
_YON = re.compile(r"\b(?:opinion|direction|side)\s*:?\s*(buy|sell|long|short)\b"
                  r"|\b(buy|sell|long|short)\b", re.IGNORECASE)
_GIRIS = re.compile(r"\bentry(?:\s*(?:price|zone))?\s*:?\s*" + _SAYI, re.IGNORECASE)
_STOP = re.compile(r"\b(?:sl|stop(?:[\s-]*loss)?)\s*:?\s*" + _SAYI, re.IGNORECASE)
_HEDEF = re.compile(r"\b(?:tp\s*1?|targets?\s*1?|take[\s-]*profit)\s*:?\s*" + _SAYI, re.IGNORECASE)


def _f(m, grup=1):
    """84,126.321 -> 84126.321 (binlik ayırıcı); 0,05 -> 0.05 (ondalık virgül)."""
    if not m:
        return 0
    s = m.group(grup).rstrip(",")
    if re.fullmatch(r"[1-9]\d{0,2}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    return float(s.replace(",", "."))


FIAT_METAL = {"EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD", "TRY", "XAU", "XAG", "GOLD", "SILVER", "US30",
              "NAS100", "SPX500", "US100", "DXY", "OIL", "WTI", "BRENT"}


def kurala_gore_coz(metin):
    """Gemini'siz ayrıştırıcı. Aynı şart: coin + yön + giriş fiyatı birlikte yoksa sinyal değil."""
    c = _ENSTRUMAN.search(metin) or _COIN.search(metin)
    y, g = _YON.search(metin), _GIRIS.search(metin)
    if not (c and y and g):
        return {"is_signal": False}
    yon = (y.group(1) or y.group(2)).upper()
    coin = (c.group(1) or c.group(c.lastindex)).upper()
    if coin in FIAT_METAL:          # EUR/USD -> "EUR/USDT" sanılmasın: forex/altın sinyal değil
        return {"is_signal": False}
    return {"is_signal": True,
            "coin_pair": f"{coin}/USDT",
            "fenomen_yonu": "LONG" if yon in ("BUY", "LONG") else "SHORT",
            "entry": _f(g), "sl": _f(_STOP.search(metin)), "tp": _f(_HEDEF.search(metin))}


_TP_DUYURU = re.compile(r"\b(tp\s*\d?|targets?\s*\d?|take[\s-]*profit)\s*(hit|reached|done|achieved|booked)"
                       r"|\b(hit|reached)\s*(tp|targets?)|\b(all\s+)?targets?\s+(hit|reached|done)"
                       r"|profit\s*(booked|secured)|✅", re.IGNORECASE)
_FOREX = re.compile(r"\b(XAU|XAG|GOLD|SILVER)|\b(EUR|GBP|AUD|NZD)\s*/?\s*(USD|JPY|CHF|CAD|GBP)\b"
                    r"|\bUSD\s*/?\s*(JPY|CAD|CHF)\b|\b(US30|NAS100|SPX500|US100|DXY)\b", re.IGNORECASE)
_REKLAM = re.compile(r"\b(vip|premium|join|subscribe|discount|promo|academy|course|contact|dm\s+me|admin|"
                     r"membership|offer|register|bonus|referral)\b", re.IGNORECASE)


def kurala_gore_tur(metin):
    """Gemini'siz tür tahmini (sinyal değilse)."""
    if _TP_DUYURU.search(metin):
        return "tp_duyurusu"
    if _FOREX.search(metin):
        return "forex_altin"
    if _REKLAM.search(metin):
        return "reklam"
    return "sohbet"


def kurala_gore_siniflandir(metin):
    if _FOREX.search(metin) and not re.search(r"USDT\b", metin, re.IGNORECASE):
        return {"is_signal": False, "tur": "forex_altin"}
    v = kurala_gore_coz(metin)
    if v.get("is_signal"):
        return dict(v, tur="sinyal")
    c = _ENSTRUMAN.search(metin) or _COIN.search(metin)
    tur = kurala_gore_tur(metin)
    return {"is_signal": False, "tur": tur,
            "coin_pair": f"{(c.group(1) or c.group(c.lastindex)).upper()}/USDT" if c and tur == "tp_duyurusu" else None}


def _anahtar(metin):
    import hashlib
    return hashlib.sha1(metin.encode("utf-8")).hexdigest()[:16]


ALANLAR = ("tur", "is_signal", "coin_pair", "fenomen_yonu", "entry", "sl", "tp")


_SUPHELI_GIRIS = re.compile(r"\bentry\b", re.IGNORECASE)
_YON_KELIME = re.compile(r"\b(buy|sell|long|short)\b", re.IGNORECASE)


def supheli_mi(metin, v):
    """Toplu (25'li) çözümde "sohbet" denmiş ama coin, giriş ve yön kelimesi taşıyan mesaj.
    Elle kontrolde kaçırılan iki sinyal de böyleydi; tek tek sorunca Gemini ikisini de doğru buldu."""
    return (not v.get("is_signal") and v.get("tur") == "sohbet" and v.get("coin_pair") and "tekli" not in v
            and _SUPHELI_GIRIS.search(metin) and _YON_KELIME.search(metin))


def tekli_kontrol(mesajlar, onbellek, ad, yaz=print):
    """Şüpheli mesajları canlı botun yaptığı gibi tek tek sorar (dakikada 15 istek). Sonuç önbelleğe yazılır."""
    from gemini import sinyali_cozumle
    supheli = {}
    for m in mesajlar:
        a = _anahtar(m["metin"])
        if a in onbellek and supheli_mi(m["metin"], onbellek[a]):
            supheli.setdefault(a, m["metin"])
    if not supheli:
        return
    yaz(f"[TEKLİ KONTROL] Toplu çözümde sohbet denmiş {len(supheli)} şüpheli mesaj tek tek soruluyor")
    son, degisen = 0.0, 0
    for n, (a, metin) in enumerate(supheli.items(), 1):
        bekle = 60 / 14 - (time.time() - son)
        if bekle > 0:
            time.sleep(bekle)
        son = time.time()
        r = sinyali_cozumle(metin)
        if r.get("hata"):
            if r.get("kota") and "per day" in r["hata"].lower():
                yaz("[TEKLİ KONTROL] Gemini günlük kotası doldu; kalanlar sonraki çalıştırmada.")
                break
            if r.get("kota"):
                sn = re.search(r"retry in ([0-9.]+)s", r["hata"])
                time.sleep(float(sn.group(1)) + 2 if sn else 30)
            continue
        if r.get("is_signal"):
            onbellek[a] = {**{k: r.get(k) for k in ALANLAR}, "tur": "sinyal", "is_signal": True, "tekli": True}
            degisen += 1
        else:
            onbellek[a] = {**onbellek[a], "tekli": True}
        if n % 10 == 0 or n == len(supheli):
            _onbellek_yaz(ad, onbellek)
            yaz(f"[TEKLİ KONTROL] {n}/{len(supheli)}, sinyale dönen {degisen}")
    _onbellek_yaz(ad, onbellek)


def siniflandir(mesajlar, ayristirici, paket=25, yaz=print):
    """Her mesaja tür ve (sinyalse) coin/yön/giriş/TP/SL. Sonuçlar metnin özetiyle önbellekte:
    aynı metin (tekrar paylaşım) bir kez çözülür, tekrar çalıştırmak bedava ve aynı sonuç."""
    ad = f"siniflandirma_{ayristirici}.json"
    onbellek = _onbellek_oku(ad, {})
    eksik = {}
    for m in mesajlar:
        a = _anahtar(m["metin"])
        if a not in onbellek:
            eksik.setdefault(a, m["metin"])
    if eksik:
        yaz(f"[AYRIŞTIRMA] {len(eksik)} farklı mesaj metni çözülecek ({ayristirici})")
    if ayristirici == "kural":
        for a, metin in eksik.items():
            onbellek[a] = {k: v for k, v in kurala_gore_siniflandir(metin).items() if k in ALANLAR}
        _onbellek_yaz(ad, onbellek)
    else:
        from gemini import toplu_cozumle
        anahtarlar = list(eksik)
        i, son_istek, hata_ust_uste = 0, 0.0, 0
        while i < len(anahtarlar):
            parca = anahtarlar[i:i + paket]
            bekle = 60 / 14 - (time.time() - son_istek)        # ücretsiz katman: dakikada 15 istek
            if bekle > 0:
                time.sleep(bekle)
            son_istek = time.time()
            try:
                sonuc = toplu_cozumle([eksik[a] for a in parca])
            except Exception as e:
                metin = str(e)
                hata_ust_uste += 1
                if "429" in metin:
                    sn = re.search(r"retry in ([0-9.]+)s", metin)
                    if "per day" in metin.lower() or "PerDay" in metin:
                        yaz("[AYRIŞTIRMA] Gemini GÜNLÜK kotası doldu. Kalanlar önbellekte değil; yarın kaldığı yerden devam eder.")
                        break
                    time.sleep(float(sn.group(1)) + 2 if sn else 30)
                elif hata_ust_uste >= 3 and paket > 1:
                    paket = max(1, paket // 2)
                    yaz(f"[AYRIŞTIRMA] cevap bozuk ({metin[:80]}), paket {paket}'e küçültüldü")
                    hata_ust_uste = 0
                elif hata_ust_uste >= 6:
                    for a in parca:          # tek mesaj bile çözülemiyor: sohbet say, raporda sayılır
                        onbellek[a] = {"tur": "sohbet", "is_signal": False, "cozulemedi": True}
                    i += len(parca)
                    hata_ust_uste = 0
                continue
            hata_ust_uste = 0
            for a, v in zip(parca, sonuc):
                onbellek[a] = {k: v.get(k) for k in ALANLAR}
            i += len(parca)
            _onbellek_yaz(ad, onbellek)
            yaz(f"[AYRIŞTIRMA] {i}/{len(anahtarlar)}")
    if ayristirici == "gemini":
        tekli_kontrol(mesajlar, onbellek, ad, yaz)
    sonuc = []
    for m in mesajlar:
        v = onbellek.get(_anahtar(m["metin"]))
        if v is None:
            continue
        v = dict(v)
        if v.get("is_signal") and not any(k in m["metin"].lower() for k in KRITIK_KELIMELER):
            v.update(is_signal=False, tur="sohbet")      # canlı bot bu mesajı Gemini'ye hiç göndermezdi
        sonuc.append({**m, **v})
    return sonuc


# --- 3. Fiyat geçmişi --------------------------------------------------------

def mumlar_onbellekli(sembol, zaman_dilimi, baslangic_ms, adet):
    ad = re.sub(r"[^A-Za-z0-9]", "_", f"mum_{sembol}_{zaman_dilimi}_{baslangic_ms}_{adet}") + ".json"
    satirlar = _onbellek_oku(ad, None)
    if satirlar is None:
        df = piyasa.mumlar(sembol, zaman_dilimi, baslangic_ms=baslangic_ms, adet=adet)
        satirlar = df.values.tolist()
        if len(satirlar) >= adet:   # eksikse dönem henüz bitmemiştir: önbelleğe yazılmaz
            _onbellek_yaz(ad, satirlar)
    import pandas as pd
    return pd.DataFrame(satirlar, columns=["zaman", "acilis", "yuksek", "dusuk", "kapanis", "hacim"])


# --- 4. Simülasyon -----------------------------------------------------------

KALDIRAC_10X = 10
BAKIM_MARJI_YUZDE = 0.5
# 10x isolated: teminat %10 ters harekette biter; bakım marjı (~%0,5) yüzünden borsa biraz önce kapatır
LIKIDASYON_YUZDE = 100 / KALDIRAC_10X - BAKIM_MARJI_YUZDE


def likidasyon_fiyati(yon, giris):
    return giris * (1 - LIKIDASYON_YUZDE / 100) if yon == "LONG" else giris * (1 + LIKIDASYON_YUZDE / 100)


def islemi_oynat(yon, tp, sl, mumlar, giris_ms, bitis_ms, likidasyon=None):
    """Mum mum TP/SL (ve verilirse likidasyon) tarar. Dönüş: (çıkış fiyatı, çıkış ms, neden) ya da None (veri yetmedi).

    Aynı mumda TP ve SL: SL. Aynı mumda SL ve likidasyon: girişe hangisi yakınsa o önce gelir.
    Aynı mumda TP ve likidasyon: likidasyon (temkinli).
    """
    son = None
    for z, acilis, yuksek, dusuk, kapanis, _ in mumlar.itertuples(index=False):
        if z < giris_ms:
            continue
        if z >= bitis_ms:
            break
        sl_vurdu = dusuk <= sl if yon == "LONG" else yuksek >= sl
        tp_vurdu = yuksek >= tp if yon == "LONG" else dusuk <= tp
        lik_vurdu = likidasyon is not None and (dusuk <= likidasyon if yon == "LONG" else yuksek >= likidasyon)
        sl_once = sl >= likidasyon if (likidasyon is not None and yon == "LONG") else \
            sl <= likidasyon if likidasyon is not None else True
        if sl_vurdu and sl_once:
            return sl, z, "SL"
        if lik_vurdu:
            return likidasyon, z, "LİKİDASYON"
        if sl_vurdu:
            return sl, z, "SL"
        if tp_vurdu:
            return tp, z, "TP"
        son = (kapanis, z + filtre.mum_suresi_ms(ayarlar.BACKTEST_MUM))
    if son and son[1] >= bitis_ms:
        return son[0], son[1], "SÜRE"
    return None


def pnl(yon, giris, cikis, kaldirac=1):
    """İşlem başı teminat BACKTEST_TUTAR_USDT; pozisyon = teminat x kaldıraç."""
    adet = ayarlar.BACKTEST_TUTAR_USDT * kaldirac / giris
    brut = (cikis - giris) * adet * (1 if yon == "LONG" else -1)
    komisyon = (giris + cikis) * adet * ayarlar.BACKTEST_KOMISYON_YUZDE / 100
    return brut, komisyon, brut - komisyon


STRATEJILER_SECIM = "rsi_macd"     # --stratejiler; "hepsi" = stratejiler/ klasöründeki her dosya


def strateji_kararlari(ters, gosterge_mumlari, mesaj_ms):
    """Ters yöne her stratejinin kararı: {ad: (onay, neden)}. Göstergeler sadece mesajdan önce kapanmış mumlardan.
    Her strateji aynı mumları, aynı yönü görür (stratejiler/ arayüzü)."""
    import stratejiler
    kapanmis = filtre.kapanmis_mumlar(gosterge_mumlari, mesaj_ms, ayarlar.FILTRE_ZAMAN_DILIMI).reset_index(drop=True)
    sonuc = {}
    for ad, mod in stratejiler.yukle(STRATEJILER_SECIM).items():
        onay, neden = mod.karar(kapanmis.copy(), ters)
        sonuc[ad] = (bool(onay), str(neden))
    return sonuc


def sinyali_oynat(s, sureler):
    """Tek sinyal: FENOMEN, TERS ve TERS+<strateji> her süre için, 1x ve 10x. Dönüş: (kayıt, atlanma nedeni)."""
    # Bugün kaldırılmış ama o tarihte işlem gören kontratlar da oynatılır
    sembol, carpan = piyasa.sembol_bul(s["coin_pair"], sadece_aktif=False)
    if not sembol:
        return None, carpan
    mesaj_ms = ms(s["zaman"])
    sure = filtre.mum_suresi_ms(ayarlar.BACKTEST_MUM)
    en_uzun = int(max(sureler) * 3_600_000)
    sim = mumlar_onbellekli(sembol, ayarlar.BACKTEST_MUM, mesaj_ms - sure, en_uzun // sure + 5)
    sonraki = sim[sim["zaman"] > mesaj_ms]            # mesajdan SONRA açılan ilk mum
    if sonraki.empty:
        return None, "fiyat verisi yok (yeni listelenmiş ya da çok yakın tarih)"
    giris_ms = int(sonraki["zaman"].iloc[0])
    giris = float(sonraki["acilis"].iloc[0])
    uzak, sapma = giris_cok_uzak_mi(float(s.get("entry") or 0) * carpan, giris)
    if uzak:
        return None, f"giriş fiyatı piyasadan %{sapma:.0f} uzak"

    tf = ayarlar.FILTRE_ZAMAN_DILIMI
    gosterge_mumlari = mumlar_onbellekli(sembol, tf, mesaj_ms - 300 * filtre.mum_suresi_ms(tf), 300)
    fenomen = s["fenomen_yonu"].upper()
    ters = "SHORT" if fenomen == "LONG" else "LONG"
    kararlar = strateji_kararlari(ters, gosterge_mumlari, mesaj_ms)

    tp_f, sl_f = (float(s.get("tp") or 0) * carpan, float(s.get("sl") or 0) * carpan)
    planlar = {"FENOMEN": (fenomen, tp_f, sl_f), "TERS": (ters, sl_f, tp_f)}   # V1: TP ile SL yer değiştirir
    kayit = {"etiket": s["etiket"], "mesaj_id": s["mesaj_id"], "zaman": s["zaman"], "metin": s.get("metin", ""),
             "mesaj_zamani": f"{yerel(s['zaman']):%Y-%m-%d %H:%M}", "coin": filtre.coin_adi(sembol), "sembol": sembol,
             "fenomen_yonu": fenomen, "ters_yon": ters, "sinyal_giris": float(s.get("entry") or 0) * carpan,
             "sinyal_tp": tp_f, "sinyal_sl": sl_f, "giris_zamani": f"{yerel(ms_zaman(giris_ms)):%Y-%m-%d %H:%M}",
             "giris": giris, "kararlar": kararlar, "islemler": {}}
    for saat in sureler:
        bitis_ms = giris_ms + int(saat * 3_600_000)
        for plan, (yon, tp_s, sl_s) in planlar.items():
            tp, sl, kaynak = koruma_seviyeleri(yon, giris, tp_s, sl_s)
            sonuc = islemi_oynat(yon, tp, sl, sim, giris_ms, bitis_ms)
            if sonuc is None:
                return None, "işlem süresi henüz dolmadı"
            cikis, cikis_ms, neden = sonuc
            brut, komisyon, net = pnl(yon, giris, cikis)
            c10, _, neden10 = islemi_oynat(yon, tp, sl, sim, giris_ms, bitis_ms, likidasyon_fiyati(yon, giris))
            if neden10 == "LİKİDASYON":
                net10 = -ayarlar.BACKTEST_TUTAR_USDT - giris * (ayarlar.BACKTEST_TUTAR_USDT * KALDIRAC_10X / giris) \
                    * ayarlar.BACKTEST_KOMISYON_YUZDE / 100
            else:
                net10 = pnl(yon, giris, c10, KALDIRAC_10X)[2]
            islem = {"yon": yon, "tp": tp, "sl": sl, "tp_sl_kaynagi": kaynak, "cikis": cikis,
                     "cikis_zamani": f"{yerel(ms_zaman(cikis_ms)):%Y-%m-%d %H:%M}", "cikis_ms": cikis_ms,
                     "cikis_nedeni": neden, "brut": brut, "komisyon": komisyon, "net": net,
                     "net_10x": net10, "likidasyon_10x": neden10 == "LİKİDASYON"}
            kayit["islemler"][(plan, saat)] = islem
            if plan == "TERS":
                for ad, (onay, _) in kararlar.items():
                    kayit["islemler"][(f"TERS+{ad}", saat)] = islem if onay else None   # None: PAS
    return kayit, None


def tekrarlari_ayikla(sinyaller, gun=None, tolerans=0.005):
    """Canlı botla aynı tekrar paylaşım kuralı (tekrar.py), kanal içinde: aynı coin + yön + giriş %0,5 yakın,
    son 7 gün. Dönüş: (kalan sinyaller, tekrar sayılanlar)."""
    gun = ayarlar.TEKRAR_GUN if gun is None else gun
    kalan, tekrar, izler = [], [], []
    for s in sorted(sinyaller, key=lambda x: x["zaman"]):
        coin = str(s["coin_pair"]).upper().replace(" ", "")
        giris = float(s.get("entry") or 0)
        ayni = next((i for i in izler if i[0] == s["etiket"] and i[1] == coin and i[2] == s["fenomen_yonu"]
                     and (s["zaman"] - i[4]).total_seconds() < gun * 86400
                     and abs(i[3] - giris) <= max(i[3], giris) * tolerans), None)
        if ayni:
            tekrar.append(s)
        else:
            izler.append((s["etiket"], coin, s["fenomen_yonu"], giris, s["zaman"]))
            kalan.append(s)
    return kalan, tekrar


# --- 5. Rapor ----------------------------------------------------------------

def _tr(sayi, basamak=1):
    return f"{sayi:.{basamak}f}".replace(".", ",")


def _dolar(x):
    return f"{'+' if x >= 0 else '-'}{_tr(abs(x))}$"


def wilson(kazanan, adet, z=1.96):
    """Kazanma oranının %95 güven aralığı (Wilson), yüzde olarak."""
    if not adet:
        return 0.0, 0.0
    p = kazanan / adet
    payda = 1 + z * z / adet
    merkez = (p + z * z / (2 * adet)) / payda
    pay = z * ((p * (1 - p) / adet + z * z / (4 * adet * adet)) ** 0.5) / payda
    return 100 * max(0.0, merkez - pay), 100 * min(1.0, merkez + pay)


ORNEK_SINIRI = 30


def ozet(kayitlar, strateji, saat):
    islemler = [k["islemler"].get((strateji, saat)) for k in kayitlar]
    islemler = [i for i in islemler if i]
    kazanan = [i for i in islemler if i["net"] > 0]
    kaybeden = [i for i in islemler if i["net"] <= 0]
    alt, ust = wilson(len(kazanan), len(islemler))
    net = sum(i["net"] for i in islemler)
    return {
        "adet": len(islemler), "kazanan": len(kazanan),
        "oran": 100 * len(kazanan) / len(islemler) if islemler else 0, "ga_alt": alt, "ga_ust": ust,
        "net": net, "net_yuzde": 100 * net / (len(islemler) * ayarlar.BACKTEST_TUTAR_USDT) if islemler else 0,
        "komisyon": sum(i["komisyon"] for i in islemler),
        "ort_kazanc": sum(i["net"] for i in kazanan) / len(kazanan) if kazanan else 0,
        "ort_kayip": sum(i["net"] for i in kaybeden) / len(kaybeden) if kaybeden else 0,
        "nedenler": Counter(i["cikis_nedeni"] for i in islemler),
        "net_10x": sum(i["net_10x"] for i in islemler),
        "likidasyon_10x": sum(1 for i in islemler if i["likidasyon_10x"]),
    }


def strateji_adlari(kayitlar):
    ekler = sorted({ad for k in kayitlar for ad in k["kararlar"]})
    return ["FENOMEN", "TERS"] + [f"TERS+{a}" for a in ekler]


def gruplar(kayitlar):
    """[(ad, kayıtlar)]: her kanal ve hepsi birlikte (HAVUZ)."""
    etiketler = sorted({k["etiket"] for k in kayitlar}, key=lambda e: int(e[1:]))
    return [(e, [k for k in kayitlar if k["etiket"] == e]) for e in etiketler] + [("HAVUZ", kayitlar)]


def skor_tablosu(kayitlar, saat, ust_bilgi=""):
    """Tek ekran: kanal başına ve havuz. Hücre: net $ (kazanma oranı)."""
    adlar = strateji_adlari(kayitlar)
    g = 19
    def sat(ad, degerler):
        return f"{ad:<14}" + "".join(f"{d:>{g}}" for d in degerler)
    cikti = [ust_bilgi, "", sat("", ["Sinyal"] + adlar)] if ust_bilgi else [sat("", ["Sinyal"] + adlar)]
    for ad, ks in gruplar(kayitlar):
        degerler = [str(len(ks))]
        for st in adlar:
            o = ozet(ks, st, saat)
            degerler.append(f"{_dolar(o['net'])} %{o['oran']:.0f}" if o["adet"] else "-")
        uyari = "  ÖRNEK KÜÇÜK" if len(ks) < ORNEK_SINIRI and ad != "HAVUZ" else ""
        cikti.append(sat(ad, degerler) + uyari)
    return "\n".join(cikti)


def ayna_kontrolu(kayitlar, saat):
    """FENOMEN ve TERS aynı çıkış olayını paylaşır (TP <-> SL yer değiştirir): brütler birbirinin eksisidir,
    netlerin toplamı = -(iki tarafın komisyonu). Tutmuyorsa nedenini sayar."""
    f, t = ozet(kayitlar, "FENOMEN", saat), ozet(kayitlar, "TERS", saat)
    toplam, beklenen = f["net"] + t["net"], -(f["komisyon"] + t["komisyon"])
    asimetrik = Counter()
    for k in kayitlar:
        fi, ti = k["islemler"].get(("FENOMEN", saat)), k["islemler"].get(("TERS", saat))
        if not (fi and ti):
            continue
        if abs(fi["brut"] + ti["brut"]) > 1e-6:
            if "varsayılan" in fi["tp_sl_kaynagi"] or "varsayılan" in ti["tp_sl_kaynagi"]:
                asimetrik["TP/SL sinyalde yok ya da ters tarafta: varsayılan %2 kullanıldı"] += 1
            elif fi["cikis_nedeni"] == "SL" and ti["cikis_nedeni"] == "SL":
                asimetrik["TP ve SL aynı mumda: iki taraf da SL sayıldı (temkinli kural)"] += 1
            else:
                asimetrik["diğer"] += 1
    return toplam, beklenen, asimetrik


def ornekler(kayitlar, saat, strateji="TERS+rsi_macd", adet=3):
    """Video için: filtre reddetti (TERS girseydi kaybedecekti) ve filtre onayladı örnekleri."""
    red = [k for k in kayitlar if (strateji, saat) in k["islemler"] and k["islemler"][(strateji, saat)] is None
           and k["islemler"][("TERS", saat)]["net"] < 0]
    red.sort(key=lambda k: k["islemler"][("TERS", saat)]["net"])
    onay = [k for k in kayitlar if k["islemler"].get((strateji, saat))]
    onay.sort(key=lambda k: -k["islemler"][(strateji, saat)]["net"])
    return red[:adet], onay[:adet]


def _ornek_metni(k, tur, saat, strateji="TERS+rsi_macd"):
    c = k["coin"]
    karar = k["kararlar"].get(strateji.split("+", 1)[1], (None, ""))[1]
    bas = (f"{k['etiket']}  {k['mesaj_zamani']}  mesaj {k['mesaj_id']}  fenomen {k['fenomen_yonu']} {c} -> "
           f"biz {k['ters_yon']} {c}  ({karar})")
    t = k["islemler"][("TERS", saat)]
    if tur == "red":
        return bas + (f"\n    FİLTRE RED. Girseydik: {_dolar(t['net'])} ({t['cikis_nedeni']}, {t['cikis_zamani']}). "
                      f"Grafikte bak: {k['sembol']} {ayarlar.FILTRE_ZAMAN_DILIMI}, {k['giris_zamani']} TSİ")
    return bas + (f"\n    FİLTRE ONAY. Giriş {k['giris_zamani']} @ {k['giris']:g}, çıkış {t['cikis_zamani']} @ "
                  f"{t['cikis']:.6g} ({t['cikis_nedeni']}): {_dolar(t['net'])}. "
                  f"Grafikte bak: {k['sembol']} {ayarlar.FILTRE_ZAMAN_DILIMI}, {k['giris_zamani']} TSİ")


def ozet_tablosu_md(kayitlar, saat):
    adlar = strateji_adlari(kayitlar)
    satirlar = ["| Kanal | Strateji | İşlem | Kazanma | %95 GA | Net $ | Net % | Ort. kazanç / kayıp | 10x net $ | 10x likidasyon |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for ad, ks in gruplar(kayitlar):
        kucuk = " ÖRNEK KÜÇÜK" if len(ks) < ORNEK_SINIRI and ad != "HAVUZ" else ""
        for st in adlar:
            o = ozet(ks, st, saat)
            satirlar.append(f"| {ad}{kucuk} | {st} | {o['adet']} | %{_tr(o['oran'])} | %{_tr(o['ga_alt'], 0)}–"
                            f"{_tr(o['ga_ust'], 0)} | {_dolar(o['net'])} | {_tr(o['net_yuzde'], 2)} | "
                            f"{_tr(o['ort_kazanc'], 2)} / {_tr(o['ort_kayip'], 2)} | {_dolar(o['net_10x'])} | "
                            f"{o['likidasyon_10x']} |")
    return "\n".join(satirlar)


def yon_farki(kayitlar, ana, yan):
    """Ana ve yan sürede net işareti farklı çıkan (biri kâr biri zarar) kanal/strateji çiftleri."""
    farklar = []
    for ad, ks in gruplar(kayitlar):
        for st in strateji_adlari(kayitlar):
            a, y = ozet(ks, st, ana)["net"], ozet(ks, st, yan)["net"]
            if (a > 0) != (y > 0) and ozet(ks, st, ana)["adet"]:
                farklar.append(f"{ad} {st}: {ana:g} saatte {_dolar(a)}, {yan:g} saatte {_dolar(y)}")
    return farklar


TUR_ADI = {"tp_duyurusu": "TP duyurusu", "forex_altin": "forex/altın", "reklam": "reklam", "sohbet": "sohbet"}


def eleme_turu(neden):
    return ("Binance'te yok" if "futures'ta yok" in neden or "paritesi değil" in neden else
            "forex/altın" if "kripto değil" in neden else
            "eski sinyal" if "piyasadan" in neden else
            "süre dolmadı" if "henüz dolmadı" in neden else
            "fiyat verisi yok" if "veri" in neden else neden)


def calistir(kanallar, baslangic, bitis, ayristirici, sureler, yaz=print):
    """Bütün akış. Dönüş: {"mesajlar", "kayitlar", "elenenler", "sinyaller"} (Excel ve karne de bunu kullanır)."""
    mesajlar = kanal_mesajlari(kanallar, baslangic, bitis)
    sinif = siniflandir(mesajlar, ayristirici, yaz=yaz)
    from gemini import _sayi          # "65.2k", "$0.087" gibi metin fiyatlar (önbellekteki eski cevaplar dahil)
    elenenler, sinyaller = [], []
    for m in sinif:
        if m.get("is_signal"):
            sinyaller.append({"etiket": m["etiket"], "mesaj_id": kisa_id(m["id"]), "zaman": m["zaman"],
                              "coin_pair": m["coin_pair"], "fenomen_yonu": str(m["fenomen_yonu"]).upper(),
                              "entry": _sayi(m.get("entry")), "sl": _sayi(m.get("sl")), "tp": _sayi(m.get("tp")),
                              "metin": m["metin"]})
        else:
            elenenler.append({**m, "mesaj_id": kisa_id(m["id"]), "eleme": TUR_ADI.get(m.get("tur"), "sohbet")})
    sinyaller, tekrarlar = tekrarlari_ayikla(sinyaller)
    for s in tekrarlar:
        elenenler.append({**s, "eleme": "tekrar paylaşım", "is_signal": True})
    yaz(f"[BACKTEST] {len(sinyaller)} sinyal ({len(tekrarlar)} tekrar paylaşım ayıklandı), fiyat geçmişiyle oynatılıyor...")

    from concurrent.futures import ThreadPoolExecutor
    def oynat(s):
        try:
            return s, *sinyali_oynat(s, sureler)
        except Exception as e:
            return s, None, f"hata: {type(e).__name__}: {str(e)[:80]}"
    kayitlar = []
    with ThreadPoolExecutor(4) as ex:
        for n, (s, kayit, neden) in enumerate(ex.map(oynat, sinyaller), 1):
            if neden:
                elenenler.append({**s, "eleme": eleme_turu(neden), "neden": neden, "is_signal": True})
            else:
                kayitlar.append(kayit)
            if n % 50 == 0:
                yaz(f"  {n}/{len(sinyaller)} sinyal oynatıldı")
    kayitlar.sort(key=lambda k: k["zaman"])
    return {"mesajlar": mesajlar, "kayitlar": kayitlar, "elenenler": elenenler, "sinyaller": sinyaller}


def kurallar_metni(ayristirici, sureler):
    return (f"- Giriş: mesajdan sonraki ilk {ayarlar.BACKTEST_MUM} mumun açılışı\n"
            f"- Filtre: {ayarlar.FILTRE_ZAMAN_DILIMI} mumlar, sadece mesajdan önce kapanmışlar (lookahead yok)\n"
            f"- Çıkış: sinyaldeki TP/SL (geçersizse %{ayarlar.VARSAYILAN_TP_YUZDE:g} / %{ayarlar.VARSAYILAN_SL_YUZDE:g}), "
            f"en fazla {sureler[0]:g} saat (ana sonuç)" + (f", ayrıca {sureler[1]:g} saat (yan satır)" if len(sureler) > 1 else "")
            + "; TP ve SL aynı mumdaysa SL\n"
            f"- Neden 72 saat: canlı bot işlemi süreyle kapatmaz, TP ya da SL vurulana kadar tutar; 72 saat buna daha yakın\n"
            f"- Sinyaldeki giriş piyasadan %{ayarlar.MAKS_GIRIS_SAPMASI_YUZDE:g}'ten fazla uzaksa atlanır (eski sinyal)\n"
            f"- Tekrar paylaşım: aynı kanalda aynı coin + yön + giriş (%0,5) {ayarlar.TEKRAR_GUN:g} gün içinde yeniden gelirse ilk paylaşım sayılır\n"
            f"- TERS: yön çevrilir, TP = fenomenin SL'si, SL = fenomenin TP'si (V1)\n"
            f"- Komisyon: giriş ve çıkışta %{_tr(ayarlar.BACKTEST_KOMISYON_YUZDE, 2)}; işlem başı "
            f"{ayarlar.BACKTEST_TUTAR_USDT:g} USDT teminat, 1x\n"
            f"- 10x sütunu: aynı işlem 10x isolated olsaydı; likidasyon giriş fiyatından %{_tr(LIKIDASYON_YUZDE)} ters "
            f"harekette (%10 eksi ~%{_tr(BAKIM_MARJI_YUZDE)} bakım marjı, yaklaşık); likidasyonda teminatın tamamı gider\n"
            f"- Kazanma oranının yanında %95 güven aralığı (Wilson); {ORNEK_SINIRI}'dan az sinyalli kanalda \"ÖRNEK KÜÇÜK\"\n"
            f"- Fiyatlar: Binance USDⓈ-M futures gerçek piyasa; mesajlar: {ayristirici} ile ayrıştırıldı"
            + (" (canlı botla aynı kurallar; ücretsiz katman dakikada 15 istek sınırı yüzünden 25'erli paketler)"
               if ayristirici == "gemini" else ""))


def rapor_yaz(sonuc, donem, ayristirici, sureler, arsiv_notu):
    kayitlar = sonuc["kayitlar"]
    ana = sureler[0]
    os.makedirs(SONUC_KLASORU, exist_ok=True)
    md = [f"# Backtest sonucu ({donem})", "", arsiv_notu, "",
          "Bu tablo geçmişi anlatır; hiçbir kanalı takip etmeyi ya da tersini yapmayı önermez. Yatırım tavsiyesi değildir.", "",
          f"## Ana sonuç: {ana:g} saat", "", "```", skor_tablosu(kayitlar, ana), "```", "", ozet_tablosu_md(kayitlar, ana)]
    if len(sureler) > 1:
        yan = sureler[1]
        md += ["", f"## Yan satır: {yan:g} saat", "", "```", skor_tablosu(kayitlar, yan), "```", "",
               ozet_tablosu_md(kayitlar, yan)]
        farklar = yon_farki(kayitlar, ana, yan)
        md += ["", f"**{ana:g} saat ile {yan:g} saat farklı yönde çıkanlar (biri kâr, biri zarar):** "
               + ("; ".join(farklar) if farklar else "yok, ikisi aynı yönde.")]
    lik = {st: ozet(kayitlar, st, ana)["likidasyon_10x"] for st in strateji_adlari(kayitlar)}
    import stratejiler
    md += ["", "**Stratejiler:** FENOMEN = kanal ne dediyse; TERS = yönü çevir, TP ile SL yer değiştirir; " +
           "; ".join(f"TERS+{ad} = TERS, ama {m.ACIKLAMA}" for ad, m in stratejiler.yukle(STRATEJILER_SECIM).items())]
    if stratejiler.KODLANAMAYAN:
        md += ["", "**Koda dökülemedi (backtest'e girmedi):** " +
               "; ".join(f"{ad} ({neden})" for ad, neden in stratejiler.KODLANAMAYAN)]
    md += ["", f"**10x olsaydı likidasyon sayısı ({ana:g} saat):** " + ", ".join(f"{st} {n}" for st, n in lik.items())]
    toplam, beklenen, asim = ayna_kontrolu(kayitlar, ana)
    tutuyor = abs(toplam - beklenen) < 0.01 * max(1, abs(beklenen))
    md += ["", "## Komisyon aynası", "",
           f"`FENOMEN net + TERS net = {_dolar(toplam)}`, `−(iki tarafın komisyonu) = {_dolar(beklenen)}`: "
           + ("tutuyor." if tutuyor else
              f"tutmuyor, fark {_dolar(toplam - beklenen)}. Nedeni: " + "; ".join(f"{n} işlemde {a}" for a, n in asim.most_common()))]
    red, onay = ornekler(kayitlar, ana)
    md += ["", "## Filtre reddetti, haklı çıktı (TERS girseydi kaybedecekti)", ""]
    md += [f"- {_ornek_metni(k, 'red', ana)}" for k in red] or ["- yok"]
    md += ["", "## Filtre onayladı, işleme girdi", ""]
    md += [f"- {_ornek_metni(k, 'onay', ana)}" for k in onay] or ["- yok"]
    say = Counter(e["eleme"] for e in sonuc["elenenler"])
    md += ["", "## Elenen mesajlar", "", ", ".join(f"{t}: {n}" for t, n in say.most_common()), "",
           "## Kurallar", "", kurallar_metni(ayristirici, sureler), ""]
    with open(os.path.join(SONUC_KLASORU, "backtest.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md))


def arsiv_notu_yaz(mesajlar, gun):
    parcalar = []
    for e in sorted({m["etiket"] for m in mesajlar}, key=lambda e: int(e[1:])):
        ms_ = [m for m in mesajlar if m["etiket"] == e]
        parcalar.append(f"{e}: {len(ms_)} mesaj, ilk {min(m['zaman'] for m in ms_):%d.%m.%Y}")
    return f"Mesaj arşivi ({gun:g} gün, t.me/s sayfa sayfa): " + "; ".join(parcalar) + "."


def main():
    p = argparse.ArgumentParser(description="Fenomen / Ters / Ters+Filtre backtest (çok kanal)")
    p.add_argument("--gun", type=float, default=365, help="kaç gün geriye (varsayılan 365)")
    p.add_argument("--bitis", help="dönem sonu, YYYY-AA-GG (varsayılan: şimdi)")
    p.add_argument("--kanal", default=",".join(ayarlar.TELEGRAM_KANALLAR), help="virgülle; sıra K1, K2, ...")
    p.add_argument("--ayristirici", choices=["gemini", "kural"], default="gemini")
    p.add_argument("--sure", type=float, default=ayarlar.BACKTEST_MAKS_SAAT, help="ana sonuç için tutma süresi (saat)")
    p.add_argument("--yan-sure", type=float, default=24, help="yan satır süresi (saat); 0 = yok")
    p.add_argument("--stratejiler", default="rsi_macd", help='stratejiler/ klasöründen virgülle adlar ya da "hepsi"')
    a = p.parse_args()
    global STRATEJILER_SECIM
    STRATEJILER_SECIM = a.stratejiler
    kanallar = ayarlar._kanallar(a.kanal)
    if not kanallar:
        sys.exit("[AYAR_HATA] .env içinde TELEGRAM_KANAL boş (ya da --kanal ver).")
    if a.ayristirici == "gemini" and not ayarlar.GEMINI_API_KEY:
        sys.exit("[AYAR_HATA] GEMINI_API_KEY yok: --ayristirici kural ile çalıştır.")
    sureler = (a.sure,) + ((a.yan_sure,) if a.yan_sure and a.yan_sure != a.sure else ())

    bitis = datetime.fromisoformat(a.bitis).replace(tzinfo=timezone.utc) if a.bitis else datetime.now(timezone.utc)
    baslangic = bitis - timedelta(days=a.gun)
    donem = f"{yerel(baslangic):%d.%m.%Y} - {yerel(bitis):%d.%m.%Y}"
    print(f"[BACKTEST] Dönem {donem} | {len(kanallar)} kanal | ayrıştırıcı: {a.ayristirici} | "
          f"süre {' / '.join(f'{x:g} saat' for x in sureler)}")

    sonuc = calistir(kanallar, baslangic, bitis, a.ayristirici, sureler)
    sonuc.update(donem=donem, sureler=sureler, ayristirici=a.ayristirici, kanallar_sayisi=len(kanallar))
    import pickle
    os.makedirs(SONUC_KLASORU, exist_ok=True)
    with open(os.path.join(SONUC_KLASORU, "backtest_sonuc.pkl"), "wb") as f:
        pickle.dump({k: v for k, v in sonuc.items()}, f)
    rapor_yaz(sonuc, donem, a.ayristirici, sureler, arsiv_notu_yaz(sonuc["mesajlar"], a.gun))
    kaydedilen = [os.path.join(SONUC_KLASORU, "backtest.md")]
    import excel_rapor
    kaydedilen += excel_rapor.hepsini_yaz(sonuc, kanallar)
    import iddia
    iddia_sonuc, _ = iddia.hesapla(sonuc["kayitlar"], sonuc["elenenler"], sureler[0])
    with open(os.path.join(SONUC_KLASORU, "backtest.md"), "a", encoding="utf-8") as f:
        f.write("\n" + iddia.md(iddia_sonuc, sureler[0]) + "\n")
    import elle_kontrol
    kaydedilen.append(elle_kontrol.paket_yaz(sonuc, kanallar))
    import karne
    karne.uret(sonuc["kayitlar"], sureler[0])
    kaydedilen.append(ayarlar.KARNE_DOSYASI)

    ust = (f"BACKTEST  {donem}  |  {sureler[0]:g} saat  |  işlem başı {ayarlar.BACKTEST_TUTAR_USDT:g}$, 1x, "
           f"komisyon %{_tr(ayarlar.BACKTEST_KOMISYON_YUZDE, 2)}  |  hücre: net $ ve kazanma oranı")
    print("\n" + skor_tablosu(sonuc["kayitlar"], sureler[0], ust) + "\n")
    for e, s in iddia_sonuc.items():
        print(f"İDDİA  {e}: " + (f"iddia %{s['iddia']:.0f}, gerçek %{s['gercek']:.0f}" if s["durum"] == "geçerli"
                                 else s["durum"]))
    kart = karne.oku()
    for k in kart["kanallar"]:
        print(karne.karar(kart, k["etiket"])[1])
    print("\nKaydedildi: " + ", ".join(kaydedilen))

if __name__ == "__main__":
    main()
