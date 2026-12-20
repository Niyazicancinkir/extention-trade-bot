"""main.py canlı akışı: örnek Telegram HTML'i + sahte Gemini + sahte borsa (ağ yok, para yok)."""
import json
import os
import sys
import types

import pytest

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

ORNEK_HTML = """
<div class="tgme_widget_message" data-post="kanal/101">
  <div class="tgme_widget_message_text">Gold Trading Academy: learn to trade XAU LONG and SHORT with SL and TP!</div>
  <time datetime="2026-12-15T09:00:00+00:00"></time>
</div>
<div class="tgme_widget_message" data-post="kanal/102">
  <div class="tgme_widget_message_text">Free Signal! Instrument: SOLUSDT My opinion: Buy Entry price: $150 Stop: $145 Target: $165</div>
  <time datetime="2026-12-15T10:00:00+00:00"></time>
</div>
"""


IKINCI_KANAL_HTML = """
<div class="tgme_widget_message" data-post="ikincikanal/7">
  <div class="tgme_widget_message_text">Signal: ETH/USDT SHORT Entry 3000 SL 3100 TP 2800</div>
  <time datetime="2026-12-15T11:00:00+00:00"></time>
</div>
"""


TEKRAR_HTML = """
<div class="tgme_widget_message" data-post="tekrarkanal/1">
  <div class="tgme_widget_message_text">Free Signal! Instrument: SOLUSDT My opinion: Buy Entry price: $150 Stop: $145 Target: $165</div>
  <time datetime="2026-12-14T10:00:00+00:00"></time>
</div>
<div class="tgme_widget_message" data-post="tekrarkanal/2">
  <div class="tgme_widget_message_text">REPOST Free Signal! Instrument: SOLUSDT My opinion: Buy Entry price: $150.4 Stop: $145 Target: $165</div>
  <time datetime="2026-12-15T10:00:00+00:00"></time>
</div>
"""


class SahteYanit:
    status_code = 200

    def __init__(self, url):
        self.text = (IKINCI_KANAL_HTML if "ikincikanal" in url else TEKRAR_HTML if "tekrarkanal" in url
                     else ORNEK_HTML)


class SahteModel:
    """Gemini yerine: reklama false, sinyale JSON döner."""
    def generate_content(self, prompt):
        cevap = {"is_signal": False}
        if "Instrument: SOLUSDT" in prompt:
            cevap = {"is_signal": True, "coin_pair": "SOL/USDT", "fenomen_yonu": "LONG",
                     "entry": 150, "sl": 145, "tp": 165}
        elif "ETH/USDT SHORT" in prompt:
            cevap = {"is_signal": True, "coin_pair": "ETH/USDT", "fenomen_yonu": "SHORT",
                     "entry": 3000, "sl": 3100, "tp": 2800}
        return types.SimpleNamespace(text=json.dumps(cevap))


@pytest.fixture
def kanal_env():
    return "kanal"      # .env'deki TELEGRAM_KANAL; çok kanallı testler parametrize ile değiştirir


@pytest.fixture
def akis(tmp_path, monkeypatch, kanal_env):
    monkeypatch.chdir(tmp_path)                      # seen_messages.json vb. geçici klasöre
    emirler, acik = [], {}
    sahte_borsa = types.ModuleType("binance")
    sahte_borsa.emri_baslat = lambda *a: emirler.append(a) or {"acildi": True, "emir_id": "1"}
    sahte_borsa.acik_pozisyon = lambda s: acik.get(s)
    monkeypatch.setitem(sys.modules, "binance", sahte_borsa)
    monkeypatch.setenv("TELEGRAM_KANAL", kanal_env)
    monkeypatch.setenv("MESAJ_YAS_SAAT", "0")      # örnek mesajlar sabit tarihli; yaş sınırı kendi testinde

    for ad in ("ayarlar", "main", "telegram", "gemini", "filtre", "piyasa"):
        sys.modules.pop(ad, None)
    import piyasa
    coin = {"active": True, "info": {"underlyingType": "COIN", "contractType": "PERPETUAL"}}
    piyasa._marketler = {"SOL/USDT:USDT": coin, "ETH/USDT:USDT": coin}
    monkeypatch.setattr(piyasa.piyasa, "fetch_ticker", lambda s: {"last": 3010.0 if s.startswith("ETH") else 151.0})
    import telegram
    monkeypatch.setattr(telegram.requests, "get", lambda url, **k: SahteYanit(url))
    import gemini
    monkeypatch.setattr(gemini, "ai_model", SahteModel())
    import filtre
    import main
    return types.SimpleNamespace(main=main, filtre=filtre, emirler=emirler, acik=acik)


def test_filtre_onay_verirse_ters_yonde_emir_gider(akis, monkeypatch, capsys):
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, -0.3))
    akis.main.main()
    assert akis.emirler == [("SOL/USDT:USDT", "SHORT", 145, 165)]   # ters yön, TP/SL yer değişti
    cikti = capsys.readouterr().out
    assert "SİNYAL  fenomen LONG SOL  ->  biz SHORT SOL" in cikti
    assert "FİLTRE  ONAY" in cikti and "KARAR   İŞLEME GİRİLİYOR" in cikti
    assert akis.filtre.karar_gecmisi()[0]["karar"] == "ONAY"


def test_filtre_red_verirse_emir_gitmez(akis, monkeypatch, capsys):
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 78.4, 0.12))
    akis.main.main()
    assert akis.emirler == []
    cikti = capsys.readouterr().out
    assert "MACD hist +0.12 uygun değil (SHORT için < 0 gerekli)" in cikti
    assert "KARAR   PAS GEÇİLDİ" in cikti


def test_veri_yoksa_emir_gitmez(akis, monkeypatch):
    def patla(*a):
        raise ConnectionError("ağ yok")
    monkeypatch.setattr(akis.filtre, "canli_kontrol", patla)
    akis.main.main()
    assert akis.emirler == []


def test_eski_sinyal_piyasadan_uzaksa_gecilir(akis, monkeypatch, capsys):
    import piyasa
    monkeypatch.setattr(piyasa.piyasa, "fetch_ticker", lambda s: {"last": 100.0})   # sinyal 150 diyor
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, -0.3))
    akis.main.main()
    assert akis.emirler == []
    assert "piyasadan %33 uzak" in capsys.readouterr().out


def test_ayni_mesaj_iki_kez_islenmez(akis, monkeypatch):
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, -0.3))
    akis.main.main()
    akis.main.main()
    assert len(akis.emirler) == 1


IKI_KANAL = pytest.mark.parametrize("kanal_env", ["kanal, @ikincikanal, kanal"])   # tekrar eden atılır


@IKI_KANAL
def test_iki_kanal_okunur_en_yeni_sinyal_once_islenir(akis, monkeypatch, capsys):
    import ayarlar
    assert ayarlar.TELEGRAM_KANALLAR == ["kanal", "ikincikanal"]
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, 0.3 if y == "LONG" else -0.3))
    akis.main.main()
    assert akis.emirler == [("ETH/USDT:USDT", "LONG", 3100, 2800)]   # K2'nin 11:00 sinyali en yeni
    akis.main.main()                                                 # sonraki tur: K1'in SOL sinyali
    assert akis.emirler[-1] == ("SOL/USDT:USDT", "SHORT", 145, 165)
    cikti = capsys.readouterr().out
    assert "[K1] 2 mesaj, 2 yeni" in cikti and "[K2] 1 mesaj, 1 yeni" in cikti
    assert "ikincikanal" not in cikti                                # kanal adı ekrana yazılmaz


@IKI_KANAL
def test_filtre_red_verince_diger_kanalin_sinyaline_bakilir(akis, monkeypatch):
    # ETH LONG için RED, SOL SHORT için ONAY: aynı turda SOL işlemi açılır
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, -0.3))
    akis.main.main()
    assert akis.emirler == [("SOL/USDT:USDT", "SHORT", 145, 165)]


def test_ayni_coinde_acik_pozisyon_varsa_ikinci_islem_acilmaz(akis, monkeypatch, capsys):
    akis.acik["SOL/USDT:USDT"] = "short 0.1"
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, -0.3))
    akis.main.main()
    assert akis.emirler == []
    assert "zaten açık pozisyon var" in capsys.readouterr().out


@pytest.mark.parametrize("kanal_env", ["tekrarkanal"])
def test_ayni_sinyal_tekrar_paylasilinca_islenmez(akis, monkeypatch, capsys):
    monkeypatch.setattr(akis.filtre, "canli_kontrol", lambda s, y, an: akis.filtre.karar_ver(y, 45, -0.3))
    akis.main.main()                       # en yeni (tekrar) mesaj işlenir, işlem açılır
    akis.main.main()                       # bir gün önceki aynı sinyal: giriş %0.3 farklı -> tekrar
    assert akis.emirler == [("SOL/USDT:USDT", "SHORT", 145, 165)]
    cikti = capsys.readouterr().out
    assert "tekrar paylaşım" in cikti and "K1 kanalında görüldü" in cikti


def test_tekrar_bul_kurallari(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sys.modules.pop("tekrar", None)
    import tekrar
    tekrar.iz_kaydet("SOL/USDT:USDT", "LONG", 150.0, "K1", simdi=1000)
    assert tekrar.tekrar_bul("SOL/USDT:USDT", "LONG", 150.7, simdi=2000)            # %0.47 fark: aynı
    assert not tekrar.tekrar_bul("SOL/USDT:USDT", "LONG", 151.0, simdi=2000)        # %0.66: farklı sinyal
    assert not tekrar.tekrar_bul("SOL/USDT:USDT", "SHORT", 150.0, simdi=2000)       # yön farklı
    assert not tekrar.tekrar_bul("ETH/USDT:USDT", "LONG", 150.0, simdi=2000)        # coin farklı
    assert not tekrar.tekrar_bul("SOL/USDT:USDT", "LONG", 150.0, simdi=1000 + 8 * 86400)   # 7 günden eski


class HataliModel:
    def __init__(self, hata):
        self.hata, self.cagri = hata, 0

    def generate_content(self, prompt):
        self.cagri += 1
        raise self.hata


def test_gemini_ust_uste_3_hatada_mesaj_atlanir(akis, monkeypatch, capsys):
    model = HataliModel(ValueError("400 API key not valid"))
    monkeypatch.setattr(sys.modules["gemini"], "ai_model", model)
    for _ in range(3):
        akis.main.main()
    cagri_3 = model.cagri
    akis.main.main()                         # 4. tur: iki mesaj da artık "görüldü", Gemini'ye gitmez
    assert model.cagri == cagri_3 and akis.emirler == []
    cikti = capsys.readouterr().out
    assert "Gemini hatası (1/3)" in cikti and "(2/3)" in cikti and "üst üste 3 kez hata verdi" in cikti
    assert "Yeni mesaj yok" in cikti


def test_gemini_kota_dolunca_tur_birakilir(akis, monkeypatch, capsys):
    model = HataliModel(RuntimeError("429 Resource has been exhausted (e.g. check quota)."))
    monkeypatch.setattr(sys.modules["gemini"], "ai_model", model)
    akis.main.main()
    assert model.cagri == 1                  # ilk 429'da durdu, ikinci mesaja geçmedi
    assert "Gemini kotası dolu (429), tur bırakıldı" in capsys.readouterr().out
    assert not os.path.exists("gemini_hatalari.json")   # kota hatası mesajın hata sayısına eklenmez


def test_ilk_kez_gorulen_bayat_mesaj_islenmez(akis, monkeypatch, capsys):
    monkeypatch.setattr(akis.main, "MESAJ_YAS_SAAT", 6)
    gemini_cagrisi = []
    monkeypatch.setattr(akis.main, "sinyali_cozumle", lambda m: gemini_cagrisi.append(m) or {"is_signal": False})
    akis.main.main()
    assert gemini_cagrisi == [] and akis.emirler == []
    assert "[PAS GEÇİLDİ - BAYAT] K1 #102: mesaj" in capsys.readouterr().out
    akis.main.main()
    assert "Yeni mesaj yok" in capsys.readouterr().out      # bayat mesaj görüldü sayıldı, tekrar bakılmaz


def test_karne_kurali():
    import karne
    kart = {"kanallar": [{"etiket": "K1", "sinyal": 11, "ters_net_yuzde": 5.0},
                         {"etiket": "K2", "sinyal": 142, "ters_net_yuzde": 3.1},
                         {"etiket": "K3", "sinyal": 88, "ters_net_yuzde": -2.4}]}
    assert karne.karar(kart, "K1", 30) == (False, "KARNE  K1: 11 sinyal, örnek küçük → PAS")
    assert karne.karar(kart, "K2", 30) == (True, "KARNE  K2: 142 sinyal, ters net +3,1 % → TERS ÇEVRİLİYOR")
    assert karne.karar(kart, "K3", 30) == (False, "KARNE  K3: 88 sinyal, ters net -2,4 % → PAS")
    assert karne.karar(kart, "K4", 30) == (False, "KARNE  K4: karnesi yok → PAS")
    kart["kanallar"].append({"etiket": "K5", "sinyal": 99, "ters_net_yuzde": 0.025})
    assert karne.karar(kart, "K5", 30)[1] == "KARNE  K5: 99 sinyal, ters net +0,03 % → TERS ÇEVRİLİYOR"
    kart["kanallar"].append({"etiket": "K6", "sinyal": 217, "ters_net_yuzde": 0.22, "guven_araligi": [49.1, 62.2]})
    assert karne.karar(kart, "K6", 30) == (True, "KARNE  K6: 217 sinyal, ters net +0,2 % → SINIRDA (fark anlamsız)")
    kart["kanallar"].append({"etiket": "K7", "sinyal": 300, "ters_net_yuzde": 1.5, "guven_araligi": [52.0, 63.0]})
    assert karne.karar(kart, "K7", 30)[1].endswith("→ TERS ÇEVRİLİYOR")


@pytest.mark.parametrize("kanal_env", ["kanal, @ikincikanal"])
def test_karne_pas_kanalin_mesajlari_islenmez(akis, monkeypatch, capsys):
    import json as _json
    with open("kanal_karnesi.json", "w", encoding="utf-8") as f:
        _json.dump({"hesaplama_tarihi": "2026-12-19 12:00", "sure_saat": 72, "kanallar": [
            {"etiket": "K1", "sinyal": 11, "ters_net_yuzde": 9.0},
            {"etiket": "K2", "sinyal": 142, "ters_net_yuzde": 3.1}]}, f)
    monkeypatch.setattr(akis.filtre, "canli_kontrol",
                        lambda s, y, an: akis.filtre.karar_ver(y, 45, 0.3 if y == "LONG" else -0.3))
    akis.main.main()
    cikti = capsys.readouterr().out
    assert "KARNE  K1: 11 sinyal, örnek küçük → PAS" in cikti
    assert "KARNE  K2: 142 sinyal, ters net +3,1 % → TERS ÇEVRİLİYOR" in cikti
    assert akis.emirler == [("ETH/USDT:USDT", "LONG", 3100, 2800)]        # K1'in SOL sinyali hiç işlenmedi
    akis.main.main()
    assert akis.emirler == [("ETH/USDT:USDT", "LONG", 3100, 2800)]        # K1 mesajları görüldü sayıldı


def test_gemini_metin_fiyatlari_sayiya_cevrilir():
    sys.modules.pop("gemini", None)
    import gemini
    v = gemini.sonucu_isle({"is_signal": True, "coin_pair": "BTC/USDT", "fenomen_yonu": "short",
                            "entry": "45.8k", "sl": "H1 close above 47.5k", "tp": "$44,400"}, yaz=lambda *a: None)
    assert (v["entry"], v["sl"], v["tp"]) == (45800, 47500, 44400)
    assert (v["bizim_yonumuz"], v["bizim_tp"], v["bizim_sl"]) == ("LONG", 47500, 44400)
