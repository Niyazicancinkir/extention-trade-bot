# Fenomen Filtresi (Binance Reverse Trade Bot V3)

Telegram sinyal kanalındaki "fenomen" sinyallerini okur, yönünü tersine çevirir ve **ters yön coin'in kendi grafiğiyle uyuşuyorsa** Binance USDⓈ-M futures **demo** hesabında işlem açar.

- **V1**: Telegram → Gemini → sinyali ters çevir → Binance demo.
- **V3** (bu repo): V1'in hataları düzeltildi, üstüne **filtre** (RSI + MACD), **backtest** ve **Chrome eklentisi** eklendi.

> **Yatırım tavsiyesi değildir.** Bu bir deney aracıdır; para kazandırdığı iddia edilmez. Backtest ve canlı sonuçlar, kayıplar da dahil, olduğu gibi gösterilir. Geçmiş sonuçlar gelecekteki sonuçları göstermez. Ayrıntı: [Sorumluluk reddi](#sorumluluk-reddi).

## Nasıl çalışır?

```
14:32  SİNYAL  fenomen LONG SOL  ->  biz SHORT SOL
14:32  FİLTRE  RED   RSI 78.4 uygun | MACD hist +0.12 uygun değil (SHORT için < 0 gerekli)
14:32  KARAR   PAS GEÇİLDİ
```

1. Takip edilen kanalların (en fazla 10) herkese açık sayfaları (`t.me/s/<kanal>`) okunur. Bütün kanalların yeni mesajları birleştirilir, en yenisi önce işlenir. Mesaj kimliği ve saati tutulur, aynı mesaj iki kez işlenmez. Kanal adları ekrana ve loga yazılmaz; K1, K2… diye görünür.
2. Gemini mesajın sinyal olup olmadığına karar verir. **Coin + yön + giriş fiyatı** birlikte yoksa sinyal sayılmaz (reklamlar, "TP hit" mesajları, altın/hisse sinyalleri elenir).
3. Yön tersine çevrilir. TP ile SL yer değiştirir: bizim TP = fenomenin SL'si, bizim SL = fenomenin TP'si.
4. **Filtre**: sadece kapanmış 1 saatlik mumlarla hesaplanır.
   - biz LONG: RSI(14) < 70 **ve** MACD(12,26,9) histogramı > 0
   - biz SHORT: RSI(14) > 30 **ve** MACD histogramı < 0
5. Filtre onay verirse: 1x, isolated, küçük sabit tutarla market emri; TP ve SL borsaya **reduceOnly** emir olarak gider. TP/SL emri reddedilirse pozisyon korumasız bırakılmaz, hemen kapatılır.

Her turda en fazla bir işlem açılır. Aynı coin'de demo hesapta açık pozisyon varken ikinci işlem açılmaz (kanallar aynı sinyali paylaşabilir).

**Tekrar paylaşım:** kanallar aynı sinyali günlerce yeniden atar. Aynı coin + aynı yön + giriş fiyatı %0,5'ten yakın bir sinyal son 7 günde (`TEKRAR_GUN`) görüldüyse yeniden işlenmez; logda "tekrar paylaşım: atlandı" yazar.

**Bayat mesaj:** bot bir mesajı ilk kez gördüğünde mesaj 6 saatten (`MESAJ_YAS_SAAT`, eklentide "En fazla mesaj yaşı") eskiyse Gemini'ye göndermez. Yeni eklenen bir kanalın günlerce önceki sinyallerine işlem açılmaz.

**Gemini hatası:** aynı mesaj üst üste 3 kez hata verirse atlanır; kota dolunca (429) tur bırakılır, kalan mesajlar sonraki turda denenir.

Ek korumalar: sinyaldeki giriş fiyatı piyasadan %15'ten fazla uzaksa (kanalın eski sinyali tekrar paylaşması) işleme girilmez. Binance futures'ta olmayan coin'ler ve TradFi kontratları (XAU, hisse) atlanır.

## Chrome eklentisi

Botun canlı akışı tarayıcıda çalışır; Python gerekmez.

1. Bu repoyu indir (Code → Download ZIP) ve aç.
2. Chrome'da `chrome://extensions` adresine git, sağ üstten **Geliştirici modu**'nu aç.
3. **Paketlenmemiş öğe yükle** → `eklenti` klasörünü seç.
4. Eklentinin **Ayarlar** sayfasında şunları gir:
   - Telegram kanalları (Ayarlar'da **+ Kanal ekle**; Python botunda `.env`'de virgülle: `TELEGRAM_KANAL=kanal1,kanal2`)
   - [Gemini API anahtarı](https://aistudio.google.com/apikey)
   - [Binance demo](https://demo.binance.com) API anahtarı ve secret'ı
5. Açılır pencerede **Şimdi kontrol et** ile tek tur çalıştır, ya da **Otomatik çalış**'ı aç (varsayılan 5 dakikada bir).

- Eklenti **yalnızca Binance demo hesabında** işlem açar; gerçek hesap modu yoktur.
- Fiyatlar ve mumlar Binance'in gerçek piyasasından (anahtarsız) okunur, emirler her zaman demo hesaba gider.
- Anahtarlar sadece bu tarayıcıda (`chrome.storage.local`) saklanır.

## Python (bot, panel, backtest)

Tek komutla kurulum (Windows PowerShell, Python 3.10+):

```powershell
powershell -ExecutionPolicy Bypass -File .\kur.ps1
```

Betik sanal ortamı kurar, paketleri yükler ve `.env` yoksa anahtarları ve kanalı sorarak oluşturur. Bütün ayarlar için `.env.example` dosyasına bak.

| Komut | Ne yapar |
|---|---|
| `.\.venv\Scripts\python.exe -m streamlit run app.py` | Panel: işlem arşivi, filtre kararları, backtest skor tablosu |
| `.\.venv\Scripts\python.exe main.py` | Tek tur, terminalde |
| `.\.venv\Scripts\python.exe arsiv.py --gun 365` | Kanalların son 12 ayını indirir (`sonuclar/arsiv/`) |
| `.\.venv\Scripts\python.exe backtest.py` | Backtest: bütün kanallar, 365 gün, Gemini (Excel'ler, karne, elle kontrol paketi) |
| `.\.venv\Scripts\python.exe grafikler.py` | İki grafik (PNG); `--tablo` ile tek ekranlık skor tablosu |
| `.\.venv\Scripts\python.exe tarama_ozeti.py` | Kanal tarama özeti (34 kanal, kanal adı yok) |
| `.\.venv\Scripts\python.exe elle_kontrol.py` | `elle_kontrol.xlsx` doldurulduktan sonra ayrıştırıcının hata oranı |
| `.\.venv\Scripts\python.exe neden_batti.py --kaynak v2_excel --v2-klasor <V2>` | V2'nin kendi kaydını gerçek fiyatla yeniden oynatır |
| `.\.venv\Scripts\python.exe neden_batti.py --islemler trade_history.csv` | V2 analizi (Binance dışa aktarımından) |
| `.\.venv\Scripts\python.exe -m pytest tests` | Testler |

Python botu her zaman Binance **demo** hesabıyla çalışır.

## Backtest

Kanalların geçmiş mesajları (`arsiv.py`, `t.me/s` sayfa sayfa, 12 ay) Binance futures'ın **gerçek** fiyat geçmişiyle yeniden oynatılır. Stratejiler birebir aynı kurallarla karşılaştırılır:

| Strateji | Kural |
|---|---|
| FENOMEN | Fenomenin dediğini yap |
| TERS | V1: yönü çevir, TP ile SL yer değiştirir |
| TERS+&lt;strateji&gt; | TERS, ama `stratejiler/` klasöründeki strateji onay verirse (ilk strateji: `rsi_macd`) |

Hileye karşı kurallar:

- **Giriş:** mesaj saatinden sonraki ilk 5 dk mumun açılış fiyatı.
- **Göstergeler:** sadece mesajdan önce kapanmış mumlarla hesaplanır (lookahead yok).
- **Çıkış:**
  - Sinyaldeki TP/SL geçerliyse o, değilse varsayılan %2.
  - Ana sonuç en fazla **72 saat** (`--sure`); canlı bot süreyle kapatmadığı için buna daha yakın. 24 saat yan satırda.
  - TP ve SL aynı mumda vurulursa SL sayılır.
- **Komisyon:** giriş ve çıkışta %0,05 dahil. **Tutar:** işlem başına 100 USDT teminat, 1x.
- **10x sütunu:** aynı işlem 10x isolated olsaydı; likidasyon giriş fiyatından ~%9,5 ters harekette.
- **Tekrar paylaşım, eski sinyal, Binance'te olmayan coin, forex/altın** elenir ve raporda sayılır.
- Kazanma oranının yanında %95 güven aralığı; 30'dan az sinyalli kanalda "ÖRNEK KÜÇÜK".

Ayrıştırma: canlı botla aynı Gemini kuralları. Ücretsiz katman dakikada 15 istekle sınırlı olduğu için arşiv 25'erli paketlerle gönderilir; sonuçlar önbellekte, tekrar çalıştırmak ücretsiz ve aynı sonucu verir. Gemini anahtarı yoksa `--ayristirici kural`.

Çıktılar (`sonuclar/`, repoya girmez): `backtest.md`, `1_tum_mesajlar.xlsx`, `2_sinyaller.xlsx` (Sinyaller + Elenenler), `3_sonuclar.xlsx` (sonuçlar + Karne), `elle_kontrol.xlsx`, iki grafik. Kanal adı hiçbir çıktıda yok: K1, K2, ...

**Kanal karnesi:** backtest sonunda `kanal_karnesi.json` üretilir. En az 30 sinyal ve ters net > 0 olan kanalın sinyali ters çevrilir, diğerleri pas geçilir (`KARNE_MIN_SINYAL`). Ters kazanma oranının %95 güven aralığı %50'yi içine alıyorsa satır "SINIRDA (fark anlamsız)" der; bot demo'da işlem açmaya devam eder. Eklentide Ayarlar → Kanal karnesi'ne dosyanın içeriği yapıştırılır.

**Yeni algoritma:** `stratejiler/` klasörüne tek dosya: `ACIKLAMA` ve `karar(mumlar, yon) -> (onay, neden)`. `backtest.py --stratejiler hepsi` hepsini aynı veride yarıştırır.

## V1'den V3'e düzeltmeler

- API anahtarları koda sabit yazılmıyor, `.env`'den okunuyor.
- Kanal adı koddan çıkarıldı.
- Emirler spot yerine USDⓈ-M futures'a gidiyor (V1'de `BTC/USDT` spot piyasaya çözülüyordu).
- Kaldıraç her emirde açıkça 1x ve isolated ayarlanıyor.
- TP/SL demo hesapta borsaya emir olarak gidiyor (V1 sadece ekrana yazıyordu).
- Binance emri reddederse `[BORSA_HATA]` yazılıyor ve işlem "Açılmadı" olarak kaydediliyor.
- Mesaj kimliği ve saati okunuyor, aynı mesaj tekrar işlenmiyor.
- Reklam mesajları sinyal sayılmıyor, kripto olmayan pariteler atlanıyor.

## Güvenlik

- Bot ve eklenti **yalnızca Binance demo hesabında** işlem açar; gerçek parayla işlem açan bir mod yoktur.
- Binance API anahtarında **para çekme iznini kapalı** tut. Sadece futures işlem izni yeterli.
- `.env`, `islem_gecmisi.xlsx`, `seen_messages.json`, `sinyal_izleri.json`, `gemini_hatalari.json`, `filtre_kararlari.jsonl` ve `sonuclar/` klasörü repoya girmez.
- Daha önce paylaşılmış anahtarları iptal edip yenileriyle değiştir.

## Sorumluluk reddi

- Bu proje bir deneydir ve eğitim amaçlıdır. İçindeki hiçbir kod, çıktı, rapor ya da sonuç yatırım tavsiyesi değildir; herhangi bir kanalı takip etmeyi, tersini yapmayı ya da bir coin'i alıp satmayı önermez.
- Yazar lisanslı bir yatırım danışmanı değildir.
- Yazılım **olduğu gibi** verilir; doğru, eksiksiz ya da kesintisiz çalışacağına dair hiçbir garanti yoktur. Kullanımdan, değiştirilmesinden ya da başka bir hesapla çalıştırılmasından doğan her türlü kayıp ve zarar kullanıcının sorumluluğundadır.
- Kripto para ve kaldıraçlı futures işlemleri yüksek risk taşır; yatırılan paranın tamamı kısa sürede kaybedilebilir.
- Backtest sonuçları geçmiş fiyat verisiyle yapılan bir simülasyondur; komisyon dışındaki kayma, likidite ve borsa kesintileri gibi gerçek koşulları tam yansıtmaz.
- Telegram kanalları yalnızca herkese açık web sayfalarından okunur; hiçbir çıktıda kanal adı yer almaz.
