"""RSI + MACD (V3'ün ilk filtresi).

Kural: RSI 70'in altında ve MACD histogramı pozitifse LONG'a onay; RSI 30'un üstünde ve MACD histogramı
negatifse SHORT'a onay. Sınırlar .env'den (RSI_UST, RSI_ALT, RSI_PERIYOT, MACD_HIZLI/YAVAS/SINYAL).
Göstergeler sadece pandas ile hesaplanır; EMA/RMA ewm(adjust=False), 200+ mumla TradingView'e yakınsar.
"""
import pandas as pd

import ayarlar

ACIKLAMA = "RSI 70'in altında ve MACD histogramı pozitifse LONG'a onay; RSI 30'un üstünde ve histogram negatifse SHORT'a onay"


def rsi(kapanis, periyot=14):
    """Wilder RSI. Kayıp hiç yoksa 100, kazanç hiç yoksa 0."""
    fark = kapanis.diff()
    kazanc = fark.clip(lower=0).ewm(alpha=1 / periyot, adjust=False, min_periods=periyot).mean()
    kayip = (-fark).clip(lower=0).ewm(alpha=1 / periyot, adjust=False, min_periods=periyot).mean()
    deger = 100 - 100 / (1 + kazanc / kayip)
    deger = deger.where(kayip != 0, 100.0)
    deger = deger.where(~((kazanc == 0) & (kayip == 0)), 50.0)
    return deger.where(kazanc.notna())


def macd(kapanis, hizli=12, yavas=26, sinyal=9):
    """Dönüş: (macd çizgisi, sinyal çizgisi, histogram)."""
    cizgi = kapanis.ewm(span=hizli, adjust=False).mean() - kapanis.ewm(span=yavas, adjust=False).mean()
    sinyal_cizgisi = cizgi.ewm(span=sinyal, adjust=False).mean()
    return cizgi, sinyal_cizgisi, cizgi - sinyal_cizgisi


# --- Karar -------------------------------------------------------------------

def karar_ver(yon, rsi_degeri, macd_hist, rsi_ust=None, rsi_alt=None):
    """Saf fonksiyon: değerlere göre ONAY/RED. Dönüş sözlüğü terminal satırı için gerekenleri taşır."""
    rsi_ust = ayarlar.RSI_UST if rsi_ust is None else rsi_ust
    rsi_alt = ayarlar.RSI_ALT if rsi_alt is None else rsi_alt
    if yon == "LONG":
        rsi_uygun, rsi_kosul = rsi_degeri < rsi_ust, f"< {rsi_ust:g}"
        macd_uygun, macd_kosul = macd_hist > 0, "> 0"
    elif yon == "SHORT":
        rsi_uygun, rsi_kosul = rsi_degeri > rsi_alt, f"> {rsi_alt:g}"
        macd_uygun, macd_kosul = macd_hist < 0, "< 0"
    else:
        raise ValueError(f"yön LONG ya da SHORT olmalı: {yon}")
    return {
        "onay": bool(rsi_uygun and macd_uygun),
        "yon": yon,
        "rsi": float(rsi_degeri), "rsi_uygun": bool(rsi_uygun), "rsi_kosul": rsi_kosul,
        "macd_hist": float(macd_hist), "macd_uygun": bool(macd_uygun), "macd_kosul": macd_kosul,
    }


def mumlardan_karar(yon, df):
    """Kapanmış mumlardan (son satır = son kapanmış mum) göstergeleri hesaplar ve karar verir."""
    en_az = max(ayarlar.MACD_YAVAS + ayarlar.MACD_SINYAL, ayarlar.RSI_PERIYOT + 1)
    if len(df) < en_az:
        return None
    kapanis = df["kapanis"].astype(float)
    r = rsi(kapanis, ayarlar.RSI_PERIYOT).iloc[-1]
    _, _, hist = macd(kapanis, ayarlar.MACD_HIZLI, ayarlar.MACD_YAVAS, ayarlar.MACD_SINYAL)
    if pd.isna(r):
        return None
    return karar_ver(yon, r, hist.iloc[-1])




def karar(mumlar: pd.DataFrame, yon: str):
    """Strateji arayüzü: kapanmış mumlar (son satır = son kapanmış mum) ve bizim yön -> (onay, neden)."""
    k = mumlardan_karar(yon, mumlar)
    if k is None:
        return False, "VERİ YOK"
    return k["onay"], f"RSI {k['rsi']:.1f} ({'uygun' if k['rsi_uygun'] else 'uygun değil'}), " \
                      f"MACD hist {k['macd_hist']:.6g} ({'uygun' if k['macd_uygun'] else 'uygun değil'})"
