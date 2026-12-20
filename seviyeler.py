"""TP/SL seviyeleri. Canlı bot ve backtest aynı fonksiyonu kullanır, kurallar birebir aynı olsun diye."""
from ayarlar import VARSAYILAN_TP_YUZDE, VARSAYILAN_SL_YUZDE, MAKS_GIRIS_SAPMASI_YUZDE


def giris_cok_uzak_mi(sinyal_girisi, piyasa_fiyati, maks_yuzde=None):
    """Dönüş: (uzak mı, sapma %). Sinyalde giriş yoksa kontrol edilemez: uzak sayılmaz."""
    maks = MAKS_GIRIS_SAPMASI_YUZDE if maks_yuzde is None else maks_yuzde
    if not sinyal_girisi or sinyal_girisi <= 0:
        return False, 0.0
    sapma = abs(piyasa_fiyati - sinyal_girisi) / sinyal_girisi * 100
    return sapma > maks, sapma


def gecerli_seviye(yon, giris, seviye, tur):
    """Seviye giriş fiyatının doğru tarafında mı? LONG: TP üstte, SL altta. SHORT: tersi."""
    if not seviye or seviye <= 0:
        return False
    yukari = (tur == "tp") == (yon == "LONG")
    return seviye > giris if yukari else seviye < giris


def koruma_seviyeleri(yon, giris, tp, sl, tp_yuzde=None, sl_yuzde=None):
    """Sinyaldeki TP/SL geçerliyse onu, değilse varsayılan yüzdeyi kullanır.

    Dönüş: (tp, sl, kaynak) — kaynak ör. "sinyal/varsayılan" (TP'nin / SL'nin nereden geldiği).
    """
    tp_y = (VARSAYILAN_TP_YUZDE if tp_yuzde is None else tp_yuzde) / 100
    sl_y = (VARSAYILAN_SL_YUZDE if sl_yuzde is None else sl_yuzde) / 100
    isaret = 1 if yon == "LONG" else -1
    kaynak = []
    if gecerli_seviye(yon, giris, tp, "tp"):
        kaynak.append("sinyal")
    else:
        tp = giris * (1 + isaret * tp_y)
        kaynak.append("varsayılan")
    if gecerli_seviye(yon, giris, sl, "sl"):
        kaynak.append("sinyal")
    else:
        sl = giris * (1 - isaret * sl_y)
        kaynak.append("varsayılan")
    return tp, sl, "/".join(kaynak)
