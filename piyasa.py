"""Gerçek Binance USDⓈ-M futures piyasa verisi (anahtarsız, herkese açık uç nokta).

Demo modu AÇIK DEĞİL: filtre ve backtest gerçek fiyatlara bakar. Testnet/demo fiyatları gerçeği tutmaz.
Emir göndermek için binance.py (demo hesap) kullanılır.
"""
import ccxt
import pandas as pd

piyasa = ccxt.binanceusdm({"enableRateLimit": True})
_marketler = None

# Kanallar bazen sembol yerine coin'in adını yazar ("ChainlinkUSD")
AD_SEMBOL = {"BITCOIN": "BTC", "ETHEREUM": "ETH", "SOLANA": "SOL", "RIPPLE": "XRP", "CHAINLINK": "LINK",
             "CARDANO": "ADA", "DOGECOIN": "DOGE", "POLKADOT": "DOT", "AVALANCHE": "AVAX", "LITECOIN": "LTC",
             "BINANCECOIN": "BNB", "POLYGON": "POL", "TRON": "TRX", "TONCOIN": "TON", "SHIBAINU": "SHIB"}


def marketler():
    global _marketler
    if _marketler is None:
        _marketler = piyasa.load_markets()
    return _marketler


def sembol_bul(coin_pair, sadece_aktif=True):
    """Sinyaldeki pariteyi Binance futures sembolüne çevirir.

    Dönüş: (sembol, carpan) ya da (None, neden).
    - "PEPE/USDT" futures'ta "1000PEPE/USDT:USDT" olarak işlem görür: carpan 1000 (fiyatlar 1000 ile çarpılır).
    - Sadece kripto perpetual kontratlar: altın (XAU), hisse, endeks gibi TradFi kontratları atlanır
      (Binance -4411 hatası; car-vs-influencer'da reklam XAU LONG sanılmıştı).
    """
    taban = coin_pair.upper().replace(" ", "").replace("-", "/").split(":")[0]
    if "/" not in taban:
        taban = (taban[:-4] if taban.endswith("USDT") else taban) + "/USDT"
    if taban.endswith("/USD"):
        taban += "T"
    if not taban.endswith("/USDT"):
        return None, f"{coin_pair}: USDT paritesi değil"
    coin = taban.split("/")[0]
    coin = AD_SEMBOL.get(coin, coin)
    m = marketler()
    for aday, carpan in ((f"{coin}/USDT:USDT", 1), (f"1000{coin}/USDT:USDT", 1000),
                         (f"1000000{coin}/USDT:USDT", 1000000)):
        market = m.get(aday)
        if not market:
            continue
        info = market.get("info") or {}
        if info.get("underlyingType") != "COIN" or info.get("contractType") != "PERPETUAL":
            return None, f"{coin}: kripto değil ({info.get('underlyingType')}), atlandı"
        if sadece_aktif and not market.get("active", True):
            return None, f"{coin}: kontrat aktif değil"
        return aday, carpan
    return None, f"{coin}: Binance futures'ta yok"


def mumlar(sembol, zaman_dilimi="1h", baslangic_ms=None, adet=200):
    """OHLCV mumları DataFrame olarak: zaman (açılış, UTC ms), acilis, yuksek, dusuk, kapanis, hacim."""
    satirlar = piyasa.fetch_ohlcv(sembol, zaman_dilimi, since=baslangic_ms, limit=adet)
    return pd.DataFrame(satirlar, columns=["zaman", "acilis", "yuksek", "dusuk", "kapanis", "hacim"])
