"""Kanal karnesi: backtest sonunda üretilir, canlı bot (ve eklenti) kanal başına karar verir.

Kural (ayarlar.py / .env): en az KARNE_MIN_SINYAL sinyal VE ters net > 0 ise kanalın sinyali ters çevrilir;
değilse o kanal pas geçilir. Ters kazanma oranının %95 güven aralığı %50'yi içine alıyorsa satır
"SINIRDA (fark anlamsız)" der: bot demo'da işlem açmaya devam eder, sadece etiket değişir. Karne dosyası yoksa bot eskisi gibi her kanalı ters çevirir.
Karnede kanal adı yok, etiket var (K1, K2, ...): .env'deki kanal sırası backtest'teki sırayla aynı olmalı.
"""
import json
import os
from datetime import datetime

import ayarlar


def _yuzde(x):
    """+3,1 %; sıfıra çok yakınsa iki basamak (+0,02 %), "+0,0 %" ile pas/ters karışmasın."""
    return f"{x:+.{2 if abs(x) < 0.1 else 1}f}".replace(".", ",") + " %"


def uret(kayitlar, saat, yol=None):
    import backtest
    yol = yol or ayarlar.KARNE_DOSYASI
    kanallar = []
    for ad, grup in backtest.gruplar(kayitlar):
        if ad == "HAVUZ":
            continue
        o = backtest.ozet(grup, "TERS", saat)
        kanallar.append({"etiket": ad, "sinyal": len(grup), "ters_net_yuzde": round(o["net_yuzde"], 2),
                         "ters_net_usdt": round(o["net"], 2), "ters_kazanma": round(o["oran"], 1),
                         "guven_araligi": [round(o["ga_alt"], 1), round(o["ga_ust"], 1)]})
    veri = {"hesaplama_tarihi": datetime.now().strftime("%Y-%m-%d %H:%M"), "sure_saat": saat,
            "aciklama": "ters_net_yuzde: TERS stratejisinin komisyon sonrası neti / toplam teminat",
            "kanallar": kanallar}
    with open(yol, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False, indent=2)
    return veri


def oku(yol=None):
    yol = yol or ayarlar.KARNE_DOSYASI
    if not os.path.exists(yol):
        return None
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


def karar(karne, etiket, min_sinyal=None):
    """Dönüş: (ters çevrilsin mi, terminal/popup satırı)."""
    min_sinyal = ayarlar.KARNE_MIN_SINYAL if min_sinyal is None else min_sinyal
    k = next((x for x in (karne or {}).get("kanallar", []) if x["etiket"] == etiket), None)
    if k is None:
        return False, f"KARNE  {etiket}: karnesi yok → PAS"
    if k["sinyal"] < min_sinyal:
        return False, f"KARNE  {etiket}: {k['sinyal']} sinyal, örnek küçük → PAS"
    if k["ters_net_yuzde"] <= 0:
        return False, f"KARNE  {etiket}: {k['sinyal']} sinyal, ters net {_yuzde(k['ters_net_yuzde'])} → PAS"
    ga = k.get("guven_araligi")
    durum = "SINIRDA (fark anlamsız)" if ga and ga[0] <= 50 <= ga[1] else "TERS ÇEVRİLİYOR"
    return True, f"KARNE  {etiket}: {k['sinyal']} sinyal, ters net {_yuzde(k['ters_net_yuzde'])} → {durum}"
