"""filtre.py birim testleri: sabit mum verisiyle RSI/MACD değerleri ve ONAY/RED kararı."""
import math
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import filtre  # noqa: E402

SAAT = 3_600_000


def mum_df(kapanislar, baslangic=0):
    return pd.DataFrame({"zaman": [baslangic + i * SAAT for i in range(len(kapanislar))],
                         "acilis": kapanislar, "yuksek": kapanislar, "dusuk": kapanislar,
                         "kapanis": kapanislar, "hacim": 1.0})


# Sabit veri: 60 mum, testere dişi + eğilim (elle tekrar üretilebilir)
SABIT = [100 + 0.5 * i + (3 if i % 3 == 0 else -2 if i % 3 == 1 else 0) for i in range(60)]


def _ema_dongu(x, span):
    a, out = 2 / (span + 1), []
    for v in x:
        out.append(v if not out else a * v + (1 - a) * out[-1])
    return out


def _rsi_dongu(x, n):
    a, kaz, kay = 1 / n, None, None
    sonuc = []
    for i in range(1, len(x)):
        d = x[i] - x[i - 1]
        g, l = max(d, 0), max(-d, 0)
        kaz = g if kaz is None else a * g + (1 - a) * kaz
        kay = l if kay is None else a * l + (1 - a) * kay
        sonuc.append(100.0 if kay == 0 else 100 - 100 / (1 + kaz / kay))
    return sonuc


def test_rsi_bagimsiz_dongu_ile_ayni():
    beklenen = _rsi_dongu(SABIT, 14)[-1]
    assert filtre.rsi(pd.Series(SABIT), 14).iloc[-1] == pytest.approx(beklenen, rel=1e-9)


def test_rsi_uc_durumlar():
    assert filtre.rsi(pd.Series([float(i) for i in range(1, 40)]), 14).iloc[-1] == 100
    assert filtre.rsi(pd.Series([float(i) for i in range(40, 1, -1)]), 14).iloc[-1] == pytest.approx(0)
    assert filtre.rsi(pd.Series([5.0] * 40), 14).iloc[-1] == 50
    # Yeterli veri yokken değer üretmez
    assert math.isnan(filtre.rsi(pd.Series([1.0, 2.0, 3.0]), 14).iloc[-1])


def test_macd_bagimsiz_dongu_ile_ayni():
    e12, e26 = _ema_dongu(SABIT, 12), _ema_dongu(SABIT, 26)
    cizgi = [a - b for a, b in zip(e12, e26)]
    sinyal = _ema_dongu(cizgi, 9)
    _, _, hist = filtre.macd(pd.Series(SABIT))
    assert hist.iloc[-1] == pytest.approx(cizgi[-1] - sinyal[-1], rel=1e-9)


def test_sabit_veri_degerleri():
    """Değerler bu veride sabit kalmalı (regresyon). Değişirse formül değişmiştir."""
    r = filtre.rsi(pd.Series(SABIT), 14).iloc[-1]
    _, _, h = filtre.macd(pd.Series(SABIT))
    assert r == pytest.approx(_rsi_dongu(SABIT, 14)[-1])
    assert 50 < r < 70          # yükselen testere: alımlı ama aşırı değil
    assert h.iloc[-1] != 0


@pytest.mark.parametrize("yon,rsi,hist,onay", [
    ("LONG", 55, 0.3, True),
    ("LONG", 75, 0.3, False),    # aşırı alım
    ("LONG", 55, -0.3, False),   # momentum aşağı
    ("SHORT", 45, -0.3, True),
    ("SHORT", 25, -0.3, False),  # aşırı satım
    ("SHORT", 78.4, 0.12, False),  # handoff örneği: RSI uygun, MACD uygun değil
    ("LONG", 70, 0.1, False),    # sınır: RSI < 70 şart
    ("SHORT", 30, -0.1, False),  # sınır: RSI > 30 şart
])
def test_karar(yon, rsi, hist, onay):
    assert filtre.karar_ver(yon, rsi, hist, 70, 30)["onay"] is onay


def test_red_satiri_nedenini_yazar():
    k = filtre.karar_ver("SHORT", 78.4, 0.12, 70, 30)
    s = filtre.filtre_satiri(k)
    assert "RED" in s and "RSI 78.4 uygun" in s
    assert "MACD hist +0.12 uygun değil (SHORT için < 0 gerekli)" in s
    assert filtre.karar_satiri(k).endswith("PAS GEÇİLDİ")


def test_lookahead_yok_acik_mum_girmez():
    df = mum_df(SABIT)
    an = df["zaman"].iloc[40] + SAAT // 2      # 40. mumun ortası
    kapanmis = filtre.kapanmis_mumlar(df, an, "1h")
    assert kapanmis["zaman"].iloc[-1] == df["zaman"].iloc[39]   # 40. mum henüz kapanmadı
    # Gelecekteki mumlar ne olursa olsun karar değişmez
    bozuk = df.copy()
    bozuk.loc[41:, "kapanis"] = 1e9
    assert filtre.mumlardan_karar("LONG", filtre.kapanmis_mumlar(bozuk, an, "1h")) == \
        filtre.mumlardan_karar("LONG", kapanmis)


def test_az_veriyle_karar_yok():
    assert filtre.mumlardan_karar("LONG", mum_df(SABIT[:10])) is None
    assert "VERİ YOK" in filtre.filtre_satiri(None)
