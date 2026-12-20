import piyasa
from telegram import bugunun_mesajlarini_cek, islenenleri_oku, islendi_olarak_kaydet
from gemini import sinyali_cozumle
from binance import emri_baslat, acik_pozisyon
from ayarlar import TELEGRAM_KANALLAR, FILTRE_ACIK, MESAJ_YAS_SAAT, KARNE_ACIK
import karne
from datetime import datetime, timezone
from piyasa import sembol_bul
from filtre import sinyali_suz
from seviyeler import giris_cok_uzak_mi
from tekrar import tekrar_bul, iz_kaydet, sure_yazi
import json
import os
import time

KRITIK_KELIMELER = ["signal", "buy", "sell", "long", "short", "entry", "tp", "sl"]

# Gemini hata verirse mesaj "görüldü" sayılmaz, sonraki turda yeniden denenir. Aynı mesaj üst üste
# GEMINI_MAKS_HATA kez hata verirse atlanır; kota (429) doluysa tur orada bırakılır.
GEMINI_MAKS_HATA = 3
HATA_DOSYASI = "gemini_hatalari.json"


class KotaDoldu(Exception):
    pass


def _hatalar():
    if not os.path.exists(HATA_DOSYASI):
        return {}
    with open(HATA_DOSYASI, encoding="utf-8") as f:
        return json.load(f)


def _hatalari_yaz(h):
    with open(HATA_DOSYASI, "w", encoding="utf-8") as f:
        json.dump(dict(list(h.items())[-500:]), f)


def gemini_hatasi(mesaj_id, analiz):
    """Hatayı sayar. Kota doluysa KotaDoldu; 3. hatada mesaj kalıcı olarak atlanır."""
    if analiz.get("kota"):
        raise KotaDoldu(analiz["hata"])
    h = _hatalar()
    h[mesaj_id] = h.get(mesaj_id, 0) + 1
    if h[mesaj_id] >= GEMINI_MAKS_HATA:
        islendi_olarak_kaydet(mesaj_id)
        h.pop(mesaj_id)
        print(f"[PAS GEÇİLDİ] Gemini bu mesajda üst üste {GEMINI_MAKS_HATA} kez hata verdi, mesaj atlandı.\n")
    else:
        print(f"[BİLGİ] Gemini hatası ({h[mesaj_id]}/{GEMINI_MAKS_HATA}), mesaj sonraki turda yeniden denenecek.\n")
    _hatalari_yaz(h)


def yeni_mesajlar(kanallar, islenen):
    """Bütün kanalların son mesajları, en yenisi önce. Kanal adı ekrana yazılmaz: K1, K2..."""
    yeniler = []
    for i, kanal in enumerate(kanallar, 1):
        etiket = f"K{i}"
        mesajlar = bugunun_mesajlarini_cek(kanal, etiket=etiket)
        yeni = [dict(m, etiket=etiket) for m in mesajlar if m["id"] not in islenen]
        print(f"[{etiket}] {len(mesajlar)} mesaj, {len(yeni)} yeni")
        yeniler += yeni
    return sorted(yeniler, key=lambda m: m["zaman"], reverse=True)


def sinyale_cevir(kayit):
    """Mesaj -> işlenebilir ters sinyal ya da None (nedeni ekrana yazılır)."""
    no = f"{kayit['etiket']} #{kayit['id'].split('/')[-1]}"
    mesaj = kayit["metin"]
    yas_saat = (datetime.now(timezone.utc) - kayit["zaman"]).total_seconds() / 3600
    if MESAJ_YAS_SAAT and yas_saat > MESAJ_YAS_SAAT:
        print(f"[PAS GEÇİLDİ - BAYAT] {no}: mesaj {yas_saat:.0f} saat önce atılmış (sınır {MESAJ_YAS_SAAT:g} saat), "
              "Gemini'ye gönderilmedi.")
        islendi_olarak_kaydet(kayit["id"])
        return None
    if not any(kelime in mesaj.lower() for kelime in KRITIK_KELIMELER):
        print(f"[PAS GEÇİLDİ - FİLTRE] {no}: finansal anahtar kelime yok.")
        islendi_olarak_kaydet(kayit["id"])
        return None

    print(f"[ANALİZ EDİLİYOR (AI)] {no} {kayit['zaman']:%d.%m %H:%M} UTC: {mesaj[:80]}...")
    analiz = sinyali_cozumle(mesaj)
    if analiz.get("hata"):
        gemini_hatasi(kayit["id"], analiz)
        return None
    islendi_olarak_kaydet(kayit["id"])
    if not analiz.get("is_signal"):
        print(f"[PAS GEÇİLDİ] AI bu mesajı sinyal onaylamadı.\n")
        return None

    sembol, carpan = sembol_bul(analiz["coin_pair"])
    if not sembol:
        print(f"[PAS GEÇİLDİ] {carpan}\n")
        return None
    analiz.update(coin_pair=sembol, mesaj_id=kayit["id"], etiket=kayit["etiket"])
    for alan in ("entry", "bizim_tp", "bizim_sl"):   # PEPE -> 1000PEPE: fiyatlar 1000x
        if analiz.get(alan):
            analiz[alan] = float(analiz[alan]) * carpan
    giris = float(analiz.get("entry") or 0)
    onceki = tekrar_bul(sembol, analiz["fenomen_yonu"], giris)
    if onceki:
        print(f"[PAS GEÇİLDİ] {no}: aynı sinyal {sure_yazi(time.time() - onceki['t'])} önce {onceki['k']} kanalında "
              f"görüldü ({analiz['fenomen_yonu']} {sembol} giriş {onceki['e']}), tekrar paylaşım.\n")
        return None
    iz_kaydet(sembol, analiz["fenomen_yonu"], giris, kayit["etiket"])
    try:
        uzak, sapma = giris_cok_uzak_mi(analiz.get("entry"), piyasa.piyasa.fetch_ticker(sembol)["last"])
    except Exception as e:
        print(f"[FİYAT_HATA] {sembol} fiyatı alınamadı, sinyal geçildi: {e}\n")
        return None
    if uzak:
        print(f"[PAS GEÇİLDİ] Sinyaldeki giriş fiyatı piyasadan %{sapma:.0f} uzak (eski sinyal?)\n")
        return None
    print(f"[BAŞARILI] Güncel bir sinyal yakalandı!\n")
    return analiz


def main():
    print(f"\n[SİSTEM MERKEZİ] Otonom Bot Başlatıldı (Kota Korumalı Tarayıcı).")
    if not TELEGRAM_KANALLAR:
        print("[AYAR_HATA] .env içinde TELEGRAM_KANAL boş.")
        return
    print(f"[TARANIYOR] {len(TELEGRAM_KANALLAR)} kanal\n")

    yeniler = yeni_mesajlar(TELEGRAM_KANALLAR, islenenleri_oku())

    # Kanal karnesi: backtest'te yeterli sinyali olmayan ya da tersi zarar eden kanal pas geçilir
    kart = karne.oku() if KARNE_ACIK else None
    if kart:
        print(f"\n[KARNE] {kart['hesaplama_tarihi']} tarihli, {kart['sure_saat']:g} saatlik backtest")
        pas = set()
        for i in range(1, len(TELEGRAM_KANALLAR) + 1):
            ters, satir = karne.karar(kart, f"K{i}")
            print(satir)
            if not ters:
                pas.add(f"K{i}")
        for kayit in [k for k in yeniler if k["etiket"] in pas]:
            islendi_olarak_kaydet(kayit["id"])
        yeniler = [k for k in yeniler if k["etiket"] not in pas]
    if not yeniler:
        print("[BİLGİ] Yeni mesaj yok, Gemini'ye istek gönderilmedi.")
        return
    print()

    for kayit in yeniler:
        try:
            sinyal = sinyale_cevir(kayit)
        except KotaDoldu as e:
            print(f"[KOTA] Gemini kotası dolu (429), tur bırakıldı; kalan mesajlar sonraki turda: {str(e)[:120]}")
            return
        if not sinyal:
            continue
        print(f"[SİSTEM ONAYI] Strateji Devrede! ({sinyal['etiket']})")
        print(f"  -> Fenomen Yönü : {sinyal['fenomen_yonu']}")
        print(f"  -> Bizim Yönümüz: {sinyal['bizim_yonumuz']} (Tersine Çevrildi)")
        print(f"  -> Hedef Parite : {sinyal['coin_pair']}")
        print(f"  -> Hesaplanan TP: {sinyal.get('bizim_tp')}")
        print(f"  -> Hesaplanan SL: {sinyal.get('bizim_sl')}\n")

        # V3: ters + filtre. Uyuşmazsa bu sinyal geçilir, diğer kanalların sinyallerine bakılmaya devam edilir.
        if FILTRE_ACIK:
            karar = sinyali_suz(sinyal)
            print()
            if not (karar and karar["onay"]):
                continue

        # Kanallar aynı sinyali paylaşabilir: aynı coin'de açık pozisyon varken ikinci işlem açılmaz
        acik = acik_pozisyon(sinyal["coin_pair"])
        if acik:
            print(f"[PAS GEÇİLDİ] {sinyal['coin_pair']} için zaten açık pozisyon var ({acik}).\n")
            continue

        sonuc = emri_baslat(sinyal["coin_pair"], sinyal["bizim_yonumuz"], sinyal.get("bizim_tp"), sinyal.get("bizim_sl"))
        if not sonuc["acildi"]:
            print("[BİLGİ] İşlem açılmadı, Excel'e 'Açılmadı' olarak kaydedildi.")
        return          # her turda en fazla bir işlem; kalan mesajlar sonraki turda

    print("[BİLGİ] İşleme uygun geçerli bir sinyal bulunamadı.")


if __name__ == "__main__":
    main()
