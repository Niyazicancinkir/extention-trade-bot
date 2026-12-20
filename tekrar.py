"""Tekrar paylaşım koruması: kanallar aynı sinyali günlerce yeniden atar.

Aynı coin + aynı fenomen yönü + giriş fiyatı %0.5'ten yakın ise ve son TEKRAR_GUN günde görüldüyse
sinyal "tekrar" sayılır ve işlenmez. İzler sinyal_izleri.json'da tutulur (repoya girmez).
"""
import json
import os
import time

from ayarlar import TEKRAR_GUN

IZ_DOSYASI = "sinyal_izleri.json"
TOLERANS = 0.005


def _oku():
    if not os.path.exists(IZ_DOSYASI):
        return []
    with open(IZ_DOSYASI, encoding="utf-8") as f:
        return json.load(f)


def tekrar_bul(sembol, yon, giris, simdi=None):
    """Aynı sinyal daha önce görüldüyse o iz ({"s","y","e","t","k"}), yoksa None."""
    simdi = simdi or time.time()
    for iz in _oku():
        if (iz["s"] == sembol and iz["y"] == yon and simdi - iz["t"] < TEKRAR_GUN * 86400
                and abs(iz["e"] - giris) <= max(iz["e"], giris) * TOLERANS):
            return iz
    return None


def iz_kaydet(sembol, yon, giris, etiket, simdi=None):
    simdi = simdi or time.time()
    izler = [i for i in _oku() if simdi - i["t"] < TEKRAR_GUN * 86400]
    izler.append({"s": sembol, "y": yon, "e": giris, "t": simdi, "k": etiket})
    with open(IZ_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(izler[-500:], f, ensure_ascii=False)


def sure_yazi(saniye):
    dk = round(saniye / 60)
    return f"{dk} dk" if dk < 60 else f"{round(dk / 60)} saat" if dk < 1440 else f"{round(dk / 1440)} gün"
