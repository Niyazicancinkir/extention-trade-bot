"""Filtre katmanı: "ters + filtre".

Sinyal tersine çevrildikten sonra coin'in kendi grafiğine bakılır. İkisi uyuşursa işleme girilir,
uyuşmazsa pas geçilir. Göstergeler sadece pandas ile hesaplanır (TA-Lib yok).

Varsayılan kural (.env'den değişir):
  biz LONG  -> RSI < 70  ve MACD histogramı > 0
  biz SHORT -> RSI > 30  ve MACD histogramı < 0
Göstergeler sadece verilen andan ÖNCE kapanmış mumlarla hesaplanır (lookahead yok).
EMA/RMA pandas ewm(adjust=False) ile; 200+ mumla TradingView değerlerine yakınsar (canlıda 300 mum çekilir).
"""
import math
from datetime import datetime, timedelta, timezone

import pandas as pd

import ayarlar

SAAT_DILIMI = timezone(timedelta(hours=ayarlar.SAAT_FARKI))
_SURE_MS = {"m": 60_000, "h": 3_600_000, "d": 86_400_000}


def mum_suresi_ms(zaman_dilimi):
    return int(zaman_dilimi[:-1]) * _SURE_MS[zaman_dilimi[-1]]


# --- Göstergeler ve karar: stratejiler/rsi_macd.py'de (bu dosya geriye uyumlu sarmalayıcı) ---
from stratejiler.rsi_macd import rsi, macd, karar_ver, mumlardan_karar  # noqa: E402,F401


def kapanmis_mumlar(df, an_ms, zaman_dilimi):
    """Sadece `an_ms` anından önce (ya da tam o anda) KAPANMIŞ mumlar. Açık mum göstergeye girmez."""
    return df[df["zaman"] + mum_suresi_ms(zaman_dilimi) <= an_ms]


def canli_kontrol(sembol, yon, an=None):
    """Canlı bot için: gerçek futures mumlarını çeker, o ana kadar kapanmış mumlarla karar verir."""
    import piyasa  # ağ istemcisi sadece gerektiğinde
    an_ms = int((an or datetime.now(timezone.utc)).timestamp() * 1000)
    df = piyasa.mumlar(sembol, ayarlar.FILTRE_ZAMAN_DILIMI, adet=300)
    return mumlardan_karar(yon, kapanmis_mumlar(df, an_ms, ayarlar.FILTRE_ZAMAN_DILIMI))


# --- Terminal satırları (videoda çekilecek: sade düz metin) ------------------

def coin_adi(sembol):
    """SOL/USDT:USDT -> SOL, 1000PEPE/USDT:USDT -> PEPE"""
    c = sembol.split("/")[0]
    for onek in ("1000000", "1000"):
        if c.startswith(onek) and c[len(onek):].isalpha():
            return c[len(onek):]
    return c


def satir(etiket, metin, an=None):
    saat = (an or datetime.now(timezone.utc)).astimezone(SAAT_DILIMI)
    return f"{saat:%H:%M}  {etiket:<8}{metin}"


def sinyal_satiri(fenomen_yonu, bizim_yon, sembol, an=None):
    c = coin_adi(sembol)
    return satir("SİNYAL", f"fenomen {fenomen_yonu} {c}  ->  biz {bizim_yon} {c}", an)


def _sayi(x):
    """+0.12, küçük coin'lerde bilimsel gösterim yerine -0.0000084 (en az 2 anlamlı basamak)."""
    if x == 0 or abs(x) >= 0.01:
        return f"{x:+.2f}"
    basamak = -math.floor(math.log10(abs(x))) + 1
    return f"{x:+.{basamak}f}"


def filtre_satiri(k, an=None):
    if k is None:
        return satir("FİLTRE", "VERİ YOK  yeterli kapanmış mum yok", an)
    rsi_m = f"RSI {k['rsi']:.1f} " + ("uygun" if k["rsi_uygun"] else f"uygun değil ({k['yon']} için {k['rsi_kosul']} gerekli)")
    macd_m = f"MACD hist {_sayi(k['macd_hist'])} " + ("uygun" if k["macd_uygun"] else f"uygun değil ({k['yon']} için {k['macd_kosul']} gerekli)")
    return satir("FİLTRE", f"{'ONAY' if k['onay'] else 'RED':<5} {rsi_m} | {macd_m}", an)


def karar_satiri(k, an=None):
    return satir("KARAR", "İŞLEME GİRİLİYOR" if k and k["onay"] else "PAS GEÇİLDİ", an)


# --- Canlı akış: main.py ve app.py buradan çağırır ----------------------------

KARAR_DOSYASI = "filtre_kararlari.jsonl"


def karari_kaydet(sinyal, k, an):
    import json
    kayit = {"zaman": an.isoformat(), "kanal": sinyal.get("etiket", ""),
             "mesaj_id": str(sinyal.get("mesaj_id", "")).split("/")[-1],
             "coin": coin_adi(sinyal["coin_pair"]), "fenomen_yonu": sinyal["fenomen_yonu"],
             "bizim_yon": sinyal["bizim_yonumuz"], "karar": ("ONAY" if k["onay"] else "RED") if k else "VERİ YOK",
             "rsi": round(k["rsi"], 2) if k else None, "macd_hist": k["macd_hist"] if k else None,
             "satir": filtre_satiri(k, an)}
    with open(KARAR_DOSYASI, "a", encoding="utf-8") as f:
        f.write(json.dumps(kayit, ensure_ascii=False) + "\n")


def karar_gecmisi(adet=50):
    import json
    import os
    if not os.path.exists(KARAR_DOSYASI):
        return []
    with open(KARAR_DOSYASI, encoding="utf-8") as f:
        return [json.loads(s) for s in f.readlines()[-adet:]][::-1]


def sinyali_suz(sinyal, an=None, yaz=print):
    """Tersine çevrilmiş sinyali grafikle karşılaştırır, üç satırı yazar, kararı kaydeder.
    Veri yoksa ya da hata olursa işleme girilmez (temkinli). `yaz`: satırların gideceği yer (panel için)."""
    an = an or datetime.now(timezone.utc)
    yaz(sinyal_satiri(sinyal["fenomen_yonu"], sinyal["bizim_yonumuz"], sinyal["coin_pair"], an))
    try:
        k = canli_kontrol(sinyal["coin_pair"], sinyal["bizim_yonumuz"], an)
    except Exception as e:
        yaz(f"[FİLTRE_HATA] {e}")
        k = None
    yaz(filtre_satiri(k, an))
    yaz(karar_satiri(k, an))
    karari_kaydet(sinyal, k, an)
    return k
