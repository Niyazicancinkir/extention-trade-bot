"""Tüm ayarlar .env dosyasından okunur. Anahtarlar ve kanal adı koda yazılmaz."""
import os
from dotenv import load_dotenv

load_dotenv()


def _metin(ad, varsayilan=""):
    return os.getenv(ad, varsayilan).strip().strip('"').strip("'")


BINANCE_API_KEY = _metin("BINANCE_API_KEY")
BINANCE_SECRET_KEY = _metin("BINANCE_SECRET_KEY")
GEMINI_API_KEY = _metin("GEMINI_API_KEY")
GEMINI_MODEL = _metin("GEMINI_MODEL", "gemini-3.1-flash-lite")

# Takip edilen Telegram kanalları (t.me/s/<kanal>), virgülle ayrılır: TELEGRAM_KANAL=kanal1,kanal2
# Repoda geçmez. En fazla 10 kanal; tekrar edenler atılır.
def _kanallar(metin):
    temiz = []
    for k in metin.replace(";", ",").split(","):
        k = k.strip().lstrip("@").removeprefix("https://").removeprefix("t.me/").removeprefix("s/").split("/")[0]
        if k and k.lower() not in [t.lower() for t in temiz]:
            temiz.append(k)
    return temiz[:10]


TELEGRAM_KANALLAR = _kanallar(_metin("TELEGRAM_KANAL"))
TELEGRAM_KANAL = TELEGRAM_KANALLAR[0] if TELEGRAM_KANALLAR else ""   # backtest tek kanalla çalışır

# Kanal karnesi (backtest üretir): en az bu kadar sinyal ve ters net > 0 ise kanal ters çevrilir, değilse pas
KARNE_DOSYASI = _metin("KARNE_DOSYASI", "kanal_karnesi.json")
KARNE_MIN_SINYAL = int(_metin("KARNE_MIN_SINYAL", "30"))
KARNE_ACIK = _metin("KARNE_ACIK", "1") == "1"      # dosya yoksa karne zaten devre dışı

# Aynı sinyal (coin + yön + giriş) bu kadar gün içinde tekrar paylaşılırsa işlenmez
TEKRAR_GUN = float(_metin("TEKRAR_GUN", "7"))

# İşlem riski: hesabın varsayılanına güvenilmez, her emirde açıkça ayarlanır.
KALDIRAC = int(_metin("KALDIRAC", "1"))
MARJIN_MODU = _metin("MARJIN_MODU", "isolated")
ISLEM_TUTARI_USDT = float(_metin("ISLEM_TUTARI_USDT", "6"))

# Sinyaldeki TP/SL yoksa ya da yanlış taraftaysa kullanılan varsayılan (fiyat hareketi, %)
VARSAYILAN_TP_YUZDE = float(_metin("VARSAYILAN_TP_YUZDE", "2"))
VARSAYILAN_SL_YUZDE = float(_metin("VARSAYILAN_SL_YUZDE", "2"))
# Sinyaldeki giriş fiyatı piyasadan bu kadar uzaksa (eski sinyalin tekrar paylaşılması vb.) işleme girilmez
MAKS_GIRIS_SAPMASI_YUZDE = float(_metin("MAKS_GIRIS_SAPMASI_YUZDE", "15"))
# İlk kez görülen mesaj bundan eskiyse işlenmez (kanal yeni eklendiğinde günlerce önceki sinyaller). 0 = sınır yok
MESAJ_YAS_SAAT = float(_metin("MESAJ_YAS_SAAT", "6"))

# Filtre (ters + filtre): tersine çevrilen yön coin'in kendi grafiğiyle uyuşuyor mu?
FILTRE_ACIK = _metin("FILTRE_ACIK", "1") == "1"
FILTRE_ZAMAN_DILIMI = _metin("FILTRE_ZAMAN_DILIMI", "1h")
RSI_PERIYOT = int(_metin("RSI_PERIYOT", "14"))
RSI_UST = float(_metin("RSI_UST", "70"))   # LONG için RSI bunun altında olmalı (aşırı alım değil)
RSI_ALT = float(_metin("RSI_ALT", "30"))   # SHORT için RSI bunun üstünde olmalı (aşırı satım değil)
MACD_HIZLI = int(_metin("MACD_HIZLI", "12"))
MACD_YAVAS = int(_metin("MACD_YAVAS", "26"))
MACD_SINYAL = int(_metin("MACD_SINYAL", "9"))

# Backtest (kanalın geçmiş mesajları + gerçek futures fiyat geçmişi)
BACKTEST_GUN = int(_metin("BACKTEST_GUN", "90"))
BACKTEST_TUTAR_USDT = float(_metin("BACKTEST_TUTAR_USDT", "100"))     # işlem başına sabit, 1x
BACKTEST_KOMISYON_YUZDE = float(_metin("BACKTEST_KOMISYON_YUZDE", "0.05"))  # giriş ve çıkışta taker
BACKTEST_MAKS_SAAT = float(_metin("BACKTEST_MAKS_SAAT", "72"))      # en fazla tutma süresi (ana sonuç)
BACKTEST_MUM = _metin("BACKTEST_MUM", "5m")                          # TP/SL taraması için mum
BACKTEST_GEMINI_BEKLE = float(_metin("BACKTEST_GEMINI_BEKLE", "4"))  # Gemini çağrıları arası saniye

# Terminal saatleri (Türkiye UTC+3)
SAAT_FARKI = float(_metin("SAAT_FARKI", "3"))
