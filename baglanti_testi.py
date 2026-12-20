"""Bağlantı testi: Telegram, Gemini ve Binance demo hesabını dener. EMİR GÖNDERMEZ.

Kullanım:  .\.venv\Scripts\python.exe baglanti_testi.py
Her adım "TAMAM" ya da hatanın kendisini yazar. Anahtarlar ekrana basılmaz.
"""
import sys

import ayarlar

ORNEK = ("Free Signal! Instrument: SOLUSDT My opinion: Buy (Instant Execution) "
         "Entry price: $150 Stop: $145 Target: $165")
REKLAM = "Gold Trading Academy: learn to trade XAU LONG and SHORT, set your SL and TP like a pro! Join VIP"
sonuclar = []


def adim(ad, fonk):
    print(f"\n[{len(sonuclar) + 1}] {ad}")
    try:
        mesaj = fonk()
        print(f"    TAMAM  {mesaj}")
        sonuclar.append(True)
    except Exception as e:
        print(f"    HATA   {type(e).__name__}: {str(e)[:400]}")
        sonuclar.append(False)


def ayar():
    eksik = [ad for ad in ("BINANCE_API_KEY", "BINANCE_SECRET_KEY", "GEMINI_API_KEY", "TELEGRAM_KANAL")
             if not getattr(ayarlar, ad)]
    if eksik:
        raise RuntimeError(f".env içinde boş: {', '.join(eksik)}")
    return f".env okundu, {len(ayarlar.TELEGRAM_KANALLAR)} kanal, Gemini modeli {ayarlar.GEMINI_MODEL}"


def telegram():
    """Her kanal ayrı denenir; kanal adı yazılmaz (K1, K2...)."""
    from telegram import bugunun_mesajlarini_cek
    bos = []
    satirlar = []
    for i, kanal in enumerate(ayarlar.TELEGRAM_KANALLAR, 1):
        m = bugunun_mesajlarini_cek(kanal, etiket=f"K{i}")
        if not m:
            bos.append(f"K{i}")
            continue
        satirlar.append(f"K{i}: {len(m)} mesaj, en yenisi {m[-1]['zaman']:%d.%m %H:%M} UTC")
    if bos:
        raise RuntimeError(f"{', '.join(bos)} kanalından mesaj gelmedi (ad doğru mu, kanal herkese açık mı?)")
    return "; ".join(satirlar)


def gemini():
    from gemini import sinyali_cozumle
    s = sinyali_cozumle(ORNEK)
    if s.get("hata"):
        raise RuntimeError(s["hata"])
    if not s.get("is_signal"):
        raise RuntimeError(f"örnek sinyali tanımadı: {s}")
    r = sinyali_cozumle(REKLAM)
    if r.get("hata"):
        raise RuntimeError(r["hata"])
    reklam = "reklamı sinyal saymadı" if not r.get("is_signal") else "DİKKAT: reklamı sinyal saydı"
    return (f"örnek: fenomen {s['fenomen_yonu']} {s['coin_pair']} -> biz {s['bizim_yonumuz']}, "
            f"TP {s.get('bizim_tp')} SL {s.get('bizim_sl')}; {reklam}")


def binance_demo():
    from binance import borsa, futures_sembol
    bakiye = borsa.fetch_balance()
    usdt = bakiye.get("USDT", {})
    pozisyonlar = [p for p in borsa.fetch_positions() if float(p.get("contracts") or 0)]
    return (f"demo hesaba bağlanıldı: USDT serbest {usdt.get('free')}, toplam {usdt.get('total')}; "
            f"açık pozisyon {len(pozisyonlar)}")


def binance_ayar():
    from binance import kaldirac_ayarla
    kaldirac_ayarla("SOL/USDT:USDT")
    return "SOLUSDT için 1x isolated ayarlandı (emir gönderilmedi)"


def filtre():
    import filtre as f
    k = f.canli_kontrol("SOL/USDT:USDT", "SHORT")
    return f.filtre_satiri(k)


if __name__ == "__main__":
    print("BAĞLANTI TESTİ  (emir gönderilmez)")
    adim(".env ayarları", ayar)
    if not sonuclar[-1]:
        sys.exit(1)
    adim("Telegram kanalları", telegram)
    adim("Gemini", gemini)
    adim("Binance demo hesabı", binance_demo)
    adim("Binance kaldıraç ayarı", binance_ayar)
    adim("Filtre (gerçek piyasa mumları)", filtre)
    print(f"\nSonuç: {sum(sonuclar)}/{len(sonuclar)} adım tamam")
    sys.exit(0 if all(sonuclar) else 1)
