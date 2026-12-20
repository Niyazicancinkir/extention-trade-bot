"""Kanal arşivi: t.me/s/<kanal> sayfalarını geriye doğru gezip son N günün mesajlarını indirir.

Dosya: sonuclar/arsiv/<etiket>.json (kanal adı dosya adında geçmez). Yarıda kesilirse kaldığı yerden devam eder.
Kullanım:  python arsiv.py --gun 365            (.env'deki kanallar, K1, K2, ...)
"""
import argparse
import json
import os
import time
from datetime import datetime, timedelta, timezone

import requests

import ayarlar
from telegram import mesajlari_ayikla

KLASOR = os.path.join("sonuclar", "arsiv")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def dosya(etiket):
    return os.path.join(KLASOR, f"{etiket}.json")


def oku(etiket):
    """[{"id", "zaman" (datetime UTC), "metin", "goruntulenme", "duzenlendi"}], eskiden yeniye."""
    if not os.path.exists(dosya(etiket)):
        return []
    with open(dosya(etiket), encoding="utf-8") as f:
        veri = json.load(f)
    return [dict(m, zaman=datetime.fromisoformat(m["zaman"])) for m in veri["mesajlar"]]


def _kaydet(etiket, mesajlar, tamam, en_eski_id, gun):
    os.makedirs(KLASOR, exist_ok=True)
    sirali = sorted({m["id"]: m for m in mesajlar}.values(), key=lambda m: m["zaman"])
    veri = {"etiket": etiket, "gun": gun, "tamam": tamam, "en_eski_id": en_eski_id,
            "guncelleme": datetime.now(timezone.utc).isoformat(),
            "mesajlar": [dict(m, zaman=m["zaman"].isoformat()) for m in sirali]}
    gecici = dosya(etiket) + ".tmp"
    with open(gecici, "w", encoding="utf-8") as f:
        json.dump(veri, f, ensure_ascii=False)
    os.replace(gecici, dosya(etiket))


def _sayfa(kanal, once):
    url = f"https://t.me/s/{kanal}" + (f"?before={once}" if once else "")
    for deneme in range(6):
        try:
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.status_code == 200:
                return mesajlari_ayikla(r.text)
            bekle = 30 * (deneme + 1) if r.status_code == 429 else 5 * (deneme + 1)
        except requests.RequestException:
            bekle = 5 * (deneme + 1)
        time.sleep(bekle)
    raise RuntimeError(f"sayfa alınamadı (before={once})")


def arsivle(kanal, etiket, gun, yaz=print):
    sinir = datetime.now(timezone.utc) - timedelta(days=gun)
    mevcut = oku(etiket)
    eski = {}
    if os.path.exists(dosya(etiket)):
        with open(dosya(etiket), encoding="utf-8") as f:
            eski = json.load(f)
    # Önce en yeni sayfa (yeni mesajlar ve güncel görüntülenme), sonra kaldığı en eski yerden geriye
    mesajlar = {m["id"]: m for m in mevcut}
    for m in _sayfa(kanal, None):
        mesajlar[m["id"]] = m
    bitti = eski.get("tamam") and eski.get("gun", 0) >= gun          # daha önce bu kadar geriye inildi
    once = eski.get("en_eski_id") or (min(int(i.split("/")[-1]) for i in mesajlar) if mesajlar else None)
    sayfa_no = 0
    while not bitti and once:
        parca = _sayfa(kanal, once)
        sayfa_no += 1
        if not parca:
            break
        for m in parca:
            mesajlar[m["id"]] = m
        yeni_once = min(int(m["id"].split("/")[-1]) for m in parca)
        en_eski = min(m["zaman"] for m in parca)
        if sayfa_no % 10 == 0:
            yaz(f"[{etiket}] {len(mesajlar)} mesaj, {en_eski:%d.%m.%Y} tarihine inildi")
            _kaydet(etiket, list(mesajlar.values()), False, yeni_once, gun)
        if en_eski < sinir or yeni_once == once:
            break
        once = yeni_once
        time.sleep(1.0)
    secili = [m for m in mesajlar.values() if m["zaman"] >= sinir]
    en_eski_id = min((int(m["id"].split("/")[-1]) for m in mesajlar.values()), default=None)
    _kaydet(etiket, secili, True, en_eski_id, gun)
    ilk = min((m["zaman"] for m in secili), default=None)
    yaz(f"[{etiket}] TAMAM: {len(secili)} mesaj" + (f", ilk {ilk:%d.%m.%Y}" if ilk else ""))
    return secili


def main():
    p = argparse.ArgumentParser(description="Kanal arşivini indir (kanal adı çıktıda geçmez)")
    p.add_argument("--gun", type=float, default=365)
    p.add_argument("--kanal", default=",".join(ayarlar.TELEGRAM_KANALLAR), help="virgülle; sıra K1, K2, ...")
    a = p.parse_args()
    kanallar = ayarlar._kanallar(a.kanal)
    t0 = time.time()
    for i, kanal in enumerate(kanallar, 1):
        try:
            arsivle(kanal, f"K{i}", a.gun)
        except Exception as e:
            print(f"[K{i}] HATA: {str(e).replace(kanal, '*****')}")
    print(f"Bitti: {(time.time() - t0) / 60:.1f} dk")


if __name__ == "__main__":
    main()
