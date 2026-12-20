import ccxt
import os
import time
from excel_logger import islemi_excel_kaydet
from seviyeler import koruma_seviyeleri
from ayarlar import BINANCE_API_KEY, BINANCE_SECRET_KEY, KALDIRAC, MARJIN_MODU, ISLEM_TUTARI_USDT

borsa = ccxt.binance({
    'apiKey': BINANCE_API_KEY,
    'secret': BINANCE_SECRET_KEY,
    'enableRateLimit': True,
    'options': {
        'defaultType': 'future',
        'adjustForTimeDifference': True
    }
})
borsa.enable_demo_trading(True)
borsa.load_time_difference()

def futures_sembol(coin_pair):
    """BTC/USDT -> BTC/USDT:USDT. ccxt'de 'BTC/USDT' spot piyasadır; futures için ':USDT' şart."""
    coin_pair = coin_pair.upper().replace(" ", "").replace("-", "/")
    if "/" not in coin_pair and coin_pair.endswith("USDT"):
        coin_pair = coin_pair[:-4] + "/USDT"
    return coin_pair if ":" in coin_pair else f"{coin_pair}:USDT"

def kaldirac_ayarla(coin_pair):
    """Hesabın varsayılan kaldıracı kullanılmaz: her emirden önce 1x ve isolated ayarlanır.
    Ayarlanamazsa emir gönderilmez."""
    try:
        borsa.set_margin_mode(MARJIN_MODU, coin_pair)
    except Exception as e:
        if "-4046" not in str(e):  # -4046: zaten bu modda
            raise
    borsa.set_leverage(KALDIRAC, coin_pair)
    print(f"[BORSA] {coin_pair}: kaldıraç {KALDIRAC}x, marjin {MARJIN_MODU}")

def koruma_emirleri(coin_pair, yon, miktar, tp, sl):
    """TP ve SL borsaya reduceOnly koşullu emir olarak gider (V2 trader.py'deki gibi).
    V1 bunları sadece ekrana yazıyordu, pozisyon korumasız açık kalıyordu."""
    cikis_yonu = "buy" if yon == "SHORT" else "sell"
    for tur, seviye in (("TAKE_PROFIT_MARKET", tp), ("STOP_MARKET", sl)):
        fiyat = float(borsa.price_to_precision(coin_pair, seviye))
        borsa.create_order(coin_pair, tur, cikis_yonu, miktar, None,
                           params={"stopPrice": fiyat, "reduceOnly": True, "workingType": "MARK_PRICE"})
        print(f"[BORSA] {tur} emri borsada: {fiyat}")

def pozisyonu_kapat(coin_pair, yon, miktar):
    cikis_yonu = "buy" if yon == "SHORT" else "sell"
    return borsa.create_market_order(coin_pair, cikis_yonu, miktar, None, {"reduceOnly": True})

def acik_pozisyon(coin_pair):
    """Demo hesapta bu coin'de açık pozisyon varsa miktarı (ör. "-0.1"), yoksa None.
    Sorgu başarısızsa temkinli davranılır: açık sayılır, işlem açılmaz."""
    try:
        for p in borsa.fetch_positions([futures_sembol(coin_pair)]):
            if float(p.get("contracts") or 0):
                return f"{p.get('side')} {p.get('contracts')}"
        return None
    except Exception as e:
        return f"sorgulanamadı: {e}"

def emri_baslat(coin_pair, yon, bizim_tp, bizim_sl):
    """Dönüş: {"acildi": True, "emir_id": ...} ya da {"acildi": False, "hata": ...}.
    Hata sessizce yutulmaz: [BORSA_HATA] yazılır, Excel'e "Açılmadı" olarak kaydedilir."""
    try:
        coin_pair = futures_sembol(coin_pair)
        ccxt_yon = "sell" if yon == "SHORT" else "buy"
        kaldirac_ayarla(coin_pair)
        
        ticker = borsa.fetch_ticker(coin_pair)
        giris_fiyati = ticker['last']
        
        markets = borsa.load_markets()
        market_info = markets.get(coin_pair, {})
        min_amount = market_info.get('limits', {}).get('amount', {}).get('min') or 0
        min_tutar = market_info.get('limits', {}).get('cost', {}).get('min') or 0
        
        # Sabit tutar (.env: ISLEM_TUTARI_USDT), borsanın en küçük emir tutarının altına inmez
        min_hacim_adedi = max(ISLEM_TUTARI_USDT, min_tutar * 1.02) / giris_fiyati
        
        miktar = max(min_amount, min_hacim_adedi)
        
        miktar = float(borsa.amount_to_precision(coin_pair, miktar))
        adim = market_info.get('precision', {}).get('amount') or 0
        if min_tutar and miktar * giris_fiyati < min_tutar and adim:
            # amount_to_precision aşağı yuvarlar: en küçük emir tutarının altına düşerse bir adım ekle
            miktar = float(borsa.amount_to_precision(coin_pair, miktar + adim))
        
        print(f"[BORSA] Emir iletiliyor: {coin_pair} | Yön: {yon} | Miktar: {miktar} (~${miktar * giris_fiyati:.2f})")
        
        emir = borsa.create_market_order(coin_pair, ccxt_yon, miktar)
        giris_fiyati = float(emir.get('average') or giris_fiyati)
        
        bizim_tp, bizim_sl, kaynak = koruma_seviyeleri(yon, giris_fiyati, bizim_tp, bizim_sl)
        try:
            koruma_emirleri(coin_pair, yon, miktar, bizim_tp, bizim_sl)
        except Exception as e:
            # Korumasız pozisyon bırakılmaz: TP/SL gitmezse pozisyon hemen kapatılır
            print(f"[BORSA_HATA] TP/SL emri gitmedi, pozisyon kapatılıyor: {e}")
            pozisyonu_kapat(coin_pair, yon, miktar)
            raise
        
        print("\n" + "="*60)
        print(f">>> [ORDER_EXECUTED] Ana Pozisyon Açıldı! <<<")
        print(f">>> Borsa Yanıt ID : {emir['id']}")
        print(f">>> Parite         : {coin_pair}")
        print(f">>> Pozisyon Yönü  : {yon} ({miktar} birim)")
        print(f">>> Giriş Fiyatı   : ${giris_fiyati}")
        print(f">>> Inverse TP     : ${bizim_tp:.6g}")
        print(f">>> Inverse SL     : ${bizim_sl:.6g}  (TP/SL kaynağı: {kaynak})")
        print("="*60 + "\n")
        
        islemi_excel_kaydet(coin_pair, yon, giris_fiyati, bizim_tp, bizim_sl, emir['id'], miktar)
        return {"acildi": True, "emir_id": emir['id'], "giris": giris_fiyati, "tp": bizim_tp, "sl": bizim_sl}
        
    except Exception as e:
        print(f"[BORSA_HATA] {coin_pair} {yon} işlemi AÇILMADI: {e}")
        try:
            islemi_excel_kaydet(coin_pair, yon, None, bizim_tp, bizim_sl, "-", 0, durum="Açılmadı", aciklama=str(e)[:300])
        except Exception as kayit_hatasi:
            print(f"[EXCEL_HATA] {kayit_hatasi}")
        return {"acildi": False, "hata": str(e)}