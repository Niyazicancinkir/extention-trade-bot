"""Algoritma yarışı: her strateji bu klasörde tek dosya.

Arayüz (her dosyada):
    ACIKLAMA = "kuralın düz Türkçe hali"        # skor tablosunda strateji adının yanında görünür
    def karar(mumlar: DataFrame, yon: str) -> (onay: bool, neden: str)
mumlar: sinyal anından ÖNCE kapanmış 1 saatlik mumlar (zaman, acilis, yuksek, dusuk, kapanis, hacim), son satır en
yeni. yon: bizim yönümüz (fenomenin tersi), "LONG" ya da "SHORT". Onay verirse TERS işlem açılır.

Yeni algoritma = bu klasöre yeni bir .py dosyası. backtest.py --stratejiler hepsi hepsini aynı veride yarıştırır.
"""
import importlib
import pkgutil

# Koda dökülemeyecek kadar belirsiz izleyici önerileri: backtest'e girmez, raporda listelenir.
# Örnek: ("price action", "kural tanımı yok: hangi mum formasyonu, hangi seviye?")
KODLANAMAYAN = []


def adlar():
    return sorted(m.name for m in pkgutil.iter_modules(__path__) if not m.name.startswith("_"))


def yukle(secim="rsi_macd"):
    """"hepsi" ya da virgülle adlar -> {ad: modül}."""
    istenen = adlar() if secim == "hepsi" else [x.strip() for x in secim.split(",") if x.strip()]
    moduller = {}
    for ad in istenen:
        mod = importlib.import_module(f"stratejiler.{ad}")
        if not (callable(getattr(mod, "karar", None)) and isinstance(getattr(mod, "ACIKLAMA", None), str)):
            raise ValueError(f"stratejiler/{ad}.py: karar(mumlar, yon) ve ACIKLAMA olmalı")
        moduller[ad] = mod
    return moduller
