"""backtest.py kuralları: giriş sonraki mumda, aynı mumda TP+SL -> SL, süre dolunca kapanış, komisyon."""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ayarlar  # noqa: E402
import backtest  # noqa: E402

M = 300_000  # 5 dk


def mumlar(satirlar):
    return pd.DataFrame([(i * M, *s, 1.0) for i, s in enumerate(satirlar)],
                        columns=["zaman", "acilis", "yuksek", "dusuk", "kapanis", "hacim"])


def test_ayni_mumda_tp_ve_sl_ise_sl_sayilir():
    df = mumlar([(100, 111, 89, 100)])
    assert backtest.islemi_oynat("LONG", 110, 90, df, 0, 10 * M)[2] == "SL"
    assert backtest.islemi_oynat("SHORT", 90, 110, df, 0, 10 * M)[2] == "SL"


def test_tp_ve_sure():
    df = mumlar([(100, 101, 99, 100), (100, 105, 99, 104), (104, 111, 103, 110)])
    assert backtest.islemi_oynat("LONG", 200, 50, df, 0, 10 * M) is None          # vurmadı, veri yetmedi
    assert backtest.islemi_oynat("LONG", 110, 90, df, 0, 3 * M) == (110, 2 * M, "TP")
    cikis, z, neden = backtest.islemi_oynat("LONG", 200, 50, df, 0, 2 * M)
    assert (cikis, neden) == (104, "SÜRE")                                     # 2. mumun kapanışı


def test_giris_oncesi_mumlar_sayilmaz():
    df = mumlar([(100, 200, 1, 100), (100, 101, 99, 100), (100, 101, 99, 100)])
    assert backtest.islemi_oynat("LONG", 150, 50, df, 1 * M, 3 * M)[2] == "SÜRE"


def test_pnl_komisyon_dahil(monkeypatch):
    monkeypatch.setattr(ayarlar, "BACKTEST_TUTAR_USDT", 100)
    monkeypatch.setattr(ayarlar, "BACKTEST_KOMISYON_YUZDE", 0.05)
    brut, kom, net = backtest.pnl("SHORT", 100, 90)
    assert brut == pytest.approx(10)
    assert kom == pytest.approx((100 + 90) * 1 * 0.0005)
    assert net == pytest.approx(brut - kom)


@pytest.mark.parametrize("metin,beklenen", [
    ("Chainlink Trade Signal Instrument: LINKUSDT My opinion: Buy Entry price: $12.5 Stop: $12 Target: $14",
     ("LINK/USDT", "LONG", 12.5, 12, 14)),
    ("SIGNAL ACTIVATED Buy BTCUSD Now 📍 Entry: 84,126.321 🛑 SL: 83,683.926 🎯 TP: 85,112.231",
     ("BTC/USDT", "LONG", 84126.321, 83683.926, 85112.231)),
    ("Instrument: ARBUSDT My opinion: Sell Entry price: 0,05 Stop: 0,054, Target: 0,038",
     ("ARB/USDT", "SHORT", 0.05, 0.054, 0.038)),
    ("SIGNAL ACTIVATED Sell Limit XRPUSD 📍 Entry: 1.4877 🛑 SL: 1.5019 🎯 TP: 1.4584",
     ("XRP/USDT", "SHORT", 1.4877, 1.5019, 1.4584)),
])
def test_kural_ayristirici(metin, beklenen):
    v = backtest.kurala_gore_coz(metin)
    assert (v["coin_pair"], v["fenomen_yonu"], v["entry"], v["sl"], v["tp"]) == beklenen


def test_reklam_sinyal_degil():
    reklam = "Gold Trading Academy: learn to trade XAU LONG and SHORT, how to set SL and TP! Join VIP"
    assert backtest.kurala_gore_coz(reklam)["is_signal"] is False


def test_coin_adi_sembole_cevrilir():
    v = backtest.kurala_gore_coz("Sell Limit ChainlinkUSD Entry: 10.005 SL: 10.225 TP: 9.621")
    assert v["coin_pair"] == "CHAINLINK/USDT"
    import piyasa
    assert piyasa.AD_SEMBOL["CHAINLINK"] == "LINK"


def test_forex_kripto_sanilmaz():
    assert backtest.kurala_gore_coz("EUR/USD Buy Entry 1.0850 SL 1.0800 TP 1.0900")["is_signal"] is False
    assert backtest.kurala_gore_siniflandir("XAUUSD sell entry 2650 sl 2660 tp 2600")["tur"] == "forex_altin"
    assert backtest.kurala_gore_siniflandir("GBPJPY buy now entry 190")["tur"] == "forex_altin"


def test_10x_likidasyon():
    liq = backtest.likidasyon_fiyati("LONG", 100)
    assert liq == pytest.approx(100 * (1 - backtest.LIKIDASYON_YUZDE / 100))
    df = mumlar([(100, 101, 99, 100), (100, 100, 85, 88), (88, 130, 88, 125)])
    # SL %20 aşağıda: 1x'te SL vurur, 10x'te önce likidasyon (SL'den yakın)
    assert backtest.islemi_oynat("LONG", 120, 80, df, 0, 3 * M) == (120, 2 * M, "TP")
    assert backtest.islemi_oynat("LONG", 120, 80, df, 0, 3 * M, liq)[2] == "LİKİDASYON"
    # SL likidasyondan yakınsa SL önce gelir
    assert backtest.islemi_oynat("LONG", 120, 95, df, 0, 3 * M, liq)[2] == "SL"


def test_wilson_guven_araligi():
    alt, ust = backtest.wilson(50, 100)
    assert alt == pytest.approx(40.4, abs=0.1) and ust == pytest.approx(59.6, abs=0.1)
    assert backtest.wilson(0, 0) == (0.0, 0.0)


def test_tekrar_paylasim_kanal_icinde():
    from datetime import datetime, timedelta, timezone
    t = datetime(2026, 6, 1, tzinfo=timezone.utc)
    s = lambda e, gun, giris: {"etiket": e, "zaman": t + timedelta(days=gun), "coin_pair": "BTC/USDT",
                               "fenomen_yonu": "SHORT", "entry": giris}
    kalan, tekrar = backtest.tekrarlari_ayikla([s("K1", 0, 47650), s("K1", 2, 47650), s("K2", 2, 47650),
                                                s("K1", 3, 47000), s("K1", 9, 47650)])
    assert len(tekrar) == 1 and tekrar[0]["zaman"] == t + timedelta(days=2) and tekrar[0]["etiket"] == "K1"
    assert len(kalan) == 4


def test_toplu_cozumde_kacan_sinyal_tek_tek_sorulur(monkeypatch, tmp_path):
    import gemini
    monkeypatch.setattr(backtest, "ONBELLEK", str(tmp_path))
    metin = "Free Signal! Instrument: TNSRUSDT My opinion: Sell Entry price: $0.04916 Stop: $0.05116 Target: $0.04316"
    sohbet = "Bitcoin consolidating, support 83k, resistance 93k"
    backtest._onbellek_yaz("siniflandirma_gemini.json", {
        backtest._anahtar(metin): {"tur": "sohbet", "is_signal": False, "coin_pair": "TNSR/USDT"},
        backtest._anahtar(sohbet): {"tur": "sohbet", "is_signal": False, "coin_pair": "BTC/USDT"}})
    sorulan = []
    monkeypatch.setattr(gemini, "sinyali_cozumle", lambda m: sorulan.append(m) or {
        "is_signal": True, "coin_pair": "TNSR/USDT", "fenomen_yonu": "SHORT", "entry": 0.04916, "sl": 0.05116, "tp": 0.04316})
    monkeypatch.setattr(backtest.time, "sleep", lambda s: None)
    sonuc = backtest.siniflandir([{"id": 1, "metin": metin}, {"id": 2, "metin": sohbet}], "gemini", yaz=lambda *a: None)
    assert sorulan == [metin]                       # giriş/yön kelimesi olmayan sohbet sorulmaz
    assert sonuc[0]["is_signal"] and sonuc[0]["fenomen_yonu"] == "SHORT" and not sonuc[1]["is_signal"]
    backtest.siniflandir([{"id": 1, "metin": metin}], "gemini", yaz=lambda *a: None)
    assert len(sorulan) == 1                        # sonuç önbellekte, ikinci kez sorulmaz


def test_elle_kontrol_cevaplari_yeniden_yazimda_korunur(tmp_path):
    import elle_kontrol
    from datetime import datetime, timezone
    z = datetime(2026, 1, 1, tzinfo=timezone.utc)
    kayit = {"etiket": "K1", "mesaj_id": "5", "zaman": z, "metin": "LONG SOL entry 150", "fenomen_yonu": "LONG",
             "coin": "SOL", "sinyal_giris": 150}
    sonuc = {"kayitlar": [kayit], "elenenler": []}
    dosya = str(tmp_path / "elle.xlsx")
    elle_kontrol.paket_yaz(sonuc, [], dosya)
    from openpyxl import load_workbook
    wb = load_workbook(dosya); wb.active["H2"] = "E"; wb.save(dosya)
    elle_kontrol.paket_yaz(sonuc, [], dosya)
    assert elle_kontrol.hesapla(dosya)["dolu"] == 1
    assert (tmp_path / "elle_onceki.xlsx").exists()
