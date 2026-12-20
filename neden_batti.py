"""V2 "neden battı?" analizi: Binance demo hesabının işlem geçmişinden rakamlı kısa özet.

V2'nin islem_gecmisi.xlsx dosyası güvenilir değil (20 işlemin 12'sinde PnL %0). Bu yüzden kaynak
Binance'in kendi kaydı: Futures > Order/Trade History > Export (CSV ya da XLSX).

Kontrol edilen hipotezler (doğrulanmadan videoda iddia edilmez):
  1. Kaldıraç ve pozisyon büyüklüğü: V2 varsayılan 10x, itibarlı kanalda 20x; .env'de teminat 100 USDT.
  2. TP/SL asimetrisi: TP = kanalın SL'si, SL sabit %1,5. Ortalama zarar ortalama kazancın ~2 katı mı?
  3. Stop emirleri borsada çalıştı mı? (Order History verilirse: kapanışların türü)

Kullanım:
  python neden_batti.py --islemler trade_history.csv [--emirler order_history.csv] [--teminat 100]
  python neden_batti.py --kaynak v2_excel --v2-klasor <V2 klasörü>     (borsa dışa aktarımı yoksa)
"""
import argparse
import os
import re
import sys

import pandas as pd

SONUC = os.path.join("sonuclar", "neden_batti.md")

# Binance dışa aktarımlarında sütun adları dile ve sürüme göre değişiyor: esnek eşleme
ALANLAR = {
    "zaman": ["time(utc)", "date(utc)", "time", "date", "zaman", "tarih"],
    "sembol": ["symbol", "sembol", "contract", "pair"],
    "yon": ["side", "yön", "direction"],
    "fiyat": ["price", "fiyat", "avg price", "average"],
    "miktar": ["quantity", "qty", "executed", "miktar", "filled"],
    "tutar": ["amount", "quote qty", "tutar", "total"],
    "komisyon": ["fee", "commission", "komisyon", "ücret"],
    "kar": ["realized profit", "realized pnl", "realizedprofit", "gerçekleşen kâr", "pnl"],
    "tur": ["type", "order type", "tür", "emir türü"],
    "durum": ["status", "durum"],
}


def oku(yol):
    df = pd.read_excel(yol) if yol.lower().endswith((".xlsx", ".xls")) else pd.read_csv(yol, sep=None, engine="python")
    eslesme = {}
    for alan, adaylar in ALANLAR.items():
        for sutun in df.columns:
            if str(sutun).strip().lower() in adaylar:
                eslesme[alan] = sutun
                break
    print(f"[OKUNDU] {os.path.basename(yol)}: {len(df)} satır, sütunlar: "
          + ", ".join(f"{a}={s}" for a, s in eslesme.items()))
    return df.rename(columns={s: a for a, s in eslesme.items()})


def sayi(seri):
    """'-12.5 USDT', '1,234.5' gibi değerleri sayıya çevirir."""
    return pd.to_numeric(seri.astype(str).str.replace(",", "").str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce").fillna(0)


def pozisyonlar(df):
    """Fill'leri pozisyonlara toplar: aynı sembolde gerçekleşen kâr sıfırdan farklı fill'ler kapanış sayılır."""
    df = df.copy()
    df["zaman"] = pd.to_datetime(df["zaman"])
    for alan in ("fiyat", "miktar", "komisyon", "kar"):
        df[alan] = sayi(df[alan]) if alan in df else 0.0
    df["komisyon"] = df["komisyon"].abs()
    df["tutar"] = sayi(df["tutar"]) if "tutar" in df else df["fiyat"] * df["miktar"]
    df = df.sort_values("zaman")
    acilislar = df[df["kar"] == 0]
    kapanislar = df[df["kar"] != 0].groupby(["sembol", df["zaman"].dt.floor("min")]).agg(
        kar=("kar", "sum"), tutar=("tutar", "sum"), zaman=("zaman", "first")).reset_index(drop=False, level=0)
    return acilislar, kapanislar, df


def _tr(x, b=1):
    return f"{x:,.{b}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def analiz(islemler, emirler, teminat):
    acilis, kapanis, tum = pozisyonlar(islemler)
    net_kar = tum["kar"].sum()
    komisyon = tum["komisyon"].sum()
    net = net_kar - komisyon
    kazanan, kaybeden = kapanis[kapanis["kar"] > 0], kapanis[kapanis["kar"] <= 0]
    ort_k = kazanan["kar"].mean() if len(kazanan) else 0
    ort_z = kaybeden["kar"].mean() if len(kaybeden) else 0

    # Pozisyon büyüklüğü: açılış fill'lerinin dakika bazında toplam tutarı
    acilis_tutar = acilis.groupby(["sembol", acilis["zaman"].dt.floor("min")])["tutar"].sum()
    ort_poz = acilis_tutar.mean() if len(acilis_tutar) else 0
    maks_poz = acilis_tutar.max() if len(acilis_tutar) else 0

    maddeler = [
        f"**Sonuç:** {len(kapanis)} kapanış, gerçekleşen kâr/zarar {_tr(net_kar)} $, komisyon {_tr(komisyon)} $, "
        f"**net {_tr(net)} $**.",
        f"**Pozisyon büyüklüğü:** ortalama {_tr(ort_poz, 0)} $, en büyük {_tr(maks_poz, 0)} $. "
        f"{_tr(teminat, 0)} $ teminatla bu ortalama ~{_tr(ort_poz / teminat if teminat else 0)}x kaldıraç demek. "
        f"Fiyattaki %1'lik ters hareket işlem başına ~{_tr(ort_poz * 0.01)} $ kaybettirir.",
        f"**Asimetri:** {len(kazanan)} kazanç (ortalama +{_tr(ort_k)} $) / {len(kaybeden)} kayıp "
        f"(ortalama {_tr(ort_z)} $). Ortalama kayıp ortalama kazancın "
        f"**{_tr(abs(ort_z) / ort_k if ort_k else 0)} katı**.",
        f"**Komisyonun payı:** {_tr(komisyon)} $ (komisyon / net sonuç: %{_tr(100 * komisyon / abs(net) if net else 0, 0)}).",
    ]
    if emirler is not None:
        e = emirler.copy()
        e["tur"] = e["tur"].astype(str).str.upper()
        dolan = e[e["durum"].astype(str).str.upper().str.contains("FILLED")] if "durum" in e else e
        sayim = dolan["tur"].value_counts()
        stop = int(sum(n for t, n in sayim.items() if re.search(r"STOP|TAKE_PROFIT", t)))
        iptal = e[e["tur"].str.contains("STOP|TAKE_PROFIT") & ~e.index.isin(dolan.index)]
        maddeler.append(
            f"**Stop emirleri:** dolan emirlerin türleri: {', '.join(f'{t} {n}' for t, n in sayim.items())}. "
            f"TP/SL ile kapanan: {stop}; dolmadan kalan/iptal TP/SL emri: {len(iptal)}. "
            + ("Hiç TP/SL emri yok: pozisyonlar korumasız açıldı." if not e["tur"].str.contains("STOP|TAKE_PROFIT").any() else ""))
    tablo = pd.DataFrame({
        "": ["Kapanış", "Kazanan / kaybeden", "Ort. kazanç / kayıp", "Ort. pozisyon", "Komisyon", "Net"],
        "V2": [str(len(kapanis)), f"{len(kazanan)} / {len(kaybeden)}", f"+{_tr(ort_k)} / {_tr(ort_z)} $",
                        f"{_tr(ort_poz, 0)} $", f"{_tr(komisyon)} $", f"{_tr(net)} $"],
    })
    return maddeler, tablo


# --- Kaynak 2: V2'nin kendi işlem kaydı (islem_gecmisi.xlsx + eski-islem_gecmisi.xlsx) --------------------------
# Binance demo hesabı sıfırlandı, dışa aktarım yok. V2'nin Excel'indeki PnL sütununa güvenilmez (20 işlemin 12'sinde
# %0); her işlem kayıttaki giriş, TP, SL ve miktarla gerçek fiyat geçmişinde (5 dk mumlar) yeniden oynatılır.

V2_SAAT_FARKI = 3            # V2 kaydı yerel saat (TSİ) yazıyordu
V2_KALDIRAC = 10
KOMISYON_YUZDE = 0.05        # taker, giriş ve çıkışta
LIKIDASYON_YUZDE = 100 / V2_KALDIRAC - 0.5     # backtest.py ile aynı yaklaşım
EN_FAZLA_GUN = 30            # V2 süre sınırı koymuyordu: TP/SL vurana kadar, en fazla 30 gün
VIDEODAKI_ZARAR = -924.0
VIDEODAKI_ISLEM = 29


def _ilk(satir, *adlar):
    for ad in adlar:
        if ad in satir and pd.notna(satir[ad]) and str(satir[ad]).strip() != "":
            return satir[ad]
    return None


def v2_kayitlari(klasor):
    """İki Excel'i tek listeye çevirir. Kanal adı okunmaz (raporda yok)."""
    kayitlar = []
    for dosya in ("eski-islem_gecmisi.xlsx", "islem_gecmisi.xlsx"):
        yol = os.path.join(klasor, dosya)
        if not os.path.exists(yol):
            print(f"[UYARI] {yol} yok")
            continue
        df = pd.read_excel(yol)
        for i, r in df.iterrows():
            tarih = pd.to_datetime(_ilk(r, "Tarih"))
            saat_var = not (tarih.hour == 0 and tarih.minute == 0 and tarih.second == 0 and len(str(r["Tarih"])) <= 10)
            kayitlar.append({
                "kaynak": f"{dosya} satır {i + 2}", "tarih": tarih, "saat_var": saat_var,
                "parite": str(_ilk(r, "Parite")), "yon": str(_ilk(r, "Yön", "İşlem Yönü") or "").upper() or None,
                "kaldirac": _ilk(r, "Kaldıraç"), "miktar": float(_ilk(r, "Miktar") or 0),
                "giris": float(_ilk(r, "Giriş Fiyatı") or 0),
                "tp": _ilk(r, "Hedef (TP)", "Hedef TP"), "sl": _ilk(r, "Stop (SL)", "Zarar Kes SL"),
                "excel_pnl_yuzde": _ilk(r, "PnL (%)"), "excel_kar_dolar": _ilk(r, "Kâr/Zarar ($)"),
            })
    return kayitlar


def _oynat(k, mumlar_getir, kaldirac):
    """Dönüş: (net $, çıkış nedeni, çıkış zamanı) ya da (None, neden, None)."""
    from datetime import timezone, timedelta
    yon, giris, tp, sl = k["yon"], k["giris"], float(k["tp"]), float(k["sl"])
    nominal = k["miktar"] * giris                 # kayıttaki pozisyon (V2: teminat x 10)
    teminat = nominal / V2_KALDIRAC
    adet = teminat * kaldirac / giris             # aynı teminat, verilen kaldıraç
    lik = None
    if kaldirac > 1:
        lik = giris * (1 - LIKIDASYON_YUZDE / 100) if yon == "LONG" else giris * (1 + LIKIDASYON_YUZDE / 100)
    bas = k["tarih"].tz_localize(timezone(timedelta(hours=V2_SAAT_FARKI))).tz_convert("UTC")
    bas_ms = int(bas.timestamp() * 1000)
    for parca in mumlar_getir(k["sembol"], bas_ms):
        for z, _, yuksek, dusuk, kapanis, _ in parca.itertuples(index=False):
            if z + 300_000 <= bas_ms:
                continue
            sl_vurdu = dusuk <= sl if yon == "LONG" else yuksek >= sl
            tp_vurdu = yuksek >= tp if yon == "LONG" else dusuk <= tp
            lik_vurdu = lik is not None and (dusuk <= lik if yon == "LONG" else yuksek >= lik)
            sl_once = lik is None or (sl >= lik if yon == "LONG" else sl <= lik)
            cikis = neden = None
            if sl_vurdu and sl_once:
                cikis, neden = sl, "SL"
            elif lik_vurdu:
                return -teminat - nominal / V2_KALDIRAC * kaldirac * KOMISYON_YUZDE / 100, "LİKİDASYON", z
            elif sl_vurdu:
                cikis, neden = sl, "SL"
            elif tp_vurdu:
                cikis, neden = tp, "TP"
            if neden:
                brut = (cikis - giris) * adet * (1 if yon == "LONG" else -1)
                return brut - (giris + cikis) * adet * KOMISYON_YUZDE / 100, neden, z
            son = (kapanis, z)
        if z - bas_ms > EN_FAZLA_GUN * 86_400_000:
            brut = (son[0] - giris) * adet * (1 if yon == "LONG" else -1)
            return brut - (giris + son[0]) * adet * KOMISYON_YUZDE / 100, f"{EN_FAZLA_GUN} GÜN", son[1]
    return None, "fiyat verisi yetmedi", None


def v2_yeniden_oynat(klasor):
    import piyasa
    def mumlar_getir(sembol, bas_ms):
        an = bas_ms - 300_000
        for _ in range(EN_FAZLA_GUN // 5 + 2):
            df = piyasa.mumlar(sembol, "5m", baslangic_ms=an, adet=1500)
            if df.empty:
                return
            yield df
            an = int(df["zaman"].iloc[-1]) + 300_000
            if len(df) < 1500:
                return
    kayitlar = v2_kayitlari(klasor)
    satirlar, oynatilamayan = [], []
    for k in kayitlar:
        eksik = [ad for ad in ("yon", "tp", "sl") if k[ad] in (None, "", "NAN")]
        if eksik or not k["giris"] or not k["miktar"]:
            oynatilamayan.append((k, f"eksik alan: {', '.join(eksik) or 'giriş/miktar'}"))
            continue
        if not k["saat_var"]:
            oynatilamayan.append((k, "kayıtta saat yok (sadece tarih): giriş anı bilinmiyor"))
            continue
        sembol, neden = piyasa.sembol_bul(k["parite"], sadece_aktif=False)
        if not sembol:
            oynatilamayan.append((k, neden))
            continue
        k["sembol"] = sembol
        n10, c10, _ = _oynat(k, mumlar_getir, 10)
        n1, c1, _ = _oynat(k, mumlar_getir, 1)
        if n10 is None:
            oynatilamayan.append((k, c10))
            continue
        satirlar.append({**k, "nominal": k["miktar"] * k["giris"], "net_10x": n10, "cikis_10x": c10,
                         "net_1x": n1, "cikis_1x": c1})
        print(f"  {k['tarih']:%Y-%m-%d %H:%M} {k['parite']:<12} {k['yon']:<5} pozisyon {k['miktar'] * k['giris']:>7.0f}$  "
              f"10x: {n10:+8.2f}$ ({c10})  1x: {n1:+7.2f}$ ({c1})")
    return kayitlar, satirlar, oynatilamayan


def v2_rapor(kayitlar, satirlar, oynatilamayan):
    n = len(satirlar)
    kaz = [s["net_10x"] for s in satirlar if s["net_10x"] > 0]
    kay = [s["net_10x"] for s in satirlar if s["net_10x"] <= 0]
    toplam10, toplam1 = sum(s["net_10x"] for s in satirlar), sum(s["net_1x"] for s in satirlar)
    nominal = [s["nominal"] for s in satirlar]
    tablo = [
        ("Kayıttaki işlem", f"{len(kayitlar)} (videoda {VIDEODAKI_ISLEM} denmişti)"),
        ("Yeniden oynatılan", str(n)),
        ("10x net (komisyon dahil)", f"{toplam10:+.2f}$"),
        ("1x net, aynı teminat", f"{toplam1:+.2f}$"),
        ("10x likidasyon", str(sum(1 for s in satirlar if s["cikis_10x"] == "LİKİDASYON"))),
        ("TP ile kapanan (10x)", str(sum(1 for s in satirlar if s["cikis_10x"] == "TP"))),
        ("SL ile kapanan (10x)", str(sum(1 for s in satirlar if s["cikis_10x"] == "SL"))),
        ("Ortalama kazanç / kayıp (10x)", f"{(sum(kaz) / len(kaz) if kaz else 0):+.2f}$ / {(sum(kay) / len(kay) if kay else 0):+.2f}$"),
        ("Pozisyon büyüklüğü (miktar x giriş)", f"{min(nominal):.0f}–{max(nominal):.0f}$" if nominal else "-"),
    ]
    gen = max(len(a) for a, _ in tablo)
    metin = "\n".join(f"{a:<{gen}}  {b}" for a, b in tablo)
    md = ["# V2 neden battı? (V2'nin kendi kaydından yeniden oynatma)", "",
          "Kaynak: V2'nin `islem_gecmisi.xlsx` (20 işlem) ve `eski-islem_gecmisi.xlsx` (8 işlem) dosyaları, yerel V2 "
          "klasöründen. Binance demo hesabı sıfırlandığı için borsa dışa aktarımı yok. Excel'deki PnL sütunu kullanılmadı "
          "(20 işlemin 12'sinde %0): her işlem kayıttaki giriş, TP, SL ve miktarla Binance futures gerçek piyasasının 5 dk "
          "mumlarında yeniden oynatıldı; komisyon giriş ve çıkışta %0,05.", "", "```", metin, "```", "",
          f"- **Pozisyon büyüklüğü kaybı açıklıyor:** son 20 işlem ~5.000$ pozisyon (500$ teminat x 10x), eski 8 işlem "
          f"~1.000$ (100$ x 10x). 10x'te fiyatın %{LIKIDASYON_YUZDE:.1f} ters gitmesi teminatın tamamını götürür; "
          f"aynı işlemler 1x olsaydı toplam {toplam1:+.2f}$.",
          f"- **Videodaki −924$ ile karşılaştırma:** yeniden oynatmanın toplamı {toplam10:+.2f}$ (10x). " +
          (f"Tutuyor (fark {toplam10 - VIDEODAKI_ZARAR:+.0f}$)." if abs(toplam10 - VIDEODAKI_ZARAR) <= 0.15 * abs(VIDEODAKI_ZARAR)
           else f"**Tutmuyor** (fark {toplam10 - VIDEODAKI_ZARAR:+.0f}$). Rakam zorlanmadı. Olası nedenler: testnet "
                f"dolum fiyatları (aşağıda), oynatılamayan {len(oynatilamayan)} işlem (Excel'de yazan kârları toplamı "
                f"{sum(float(str(k['excel_kar_dolar']).replace('$', '')) for k, _ in oynatilamayan if k['excel_kar_dolar'] is not None):+.2f}$), "
                f"kaydı olmayan {VIDEODAKI_ISLEM - len(kayitlar)} işlem."),
          f"- **Kazanma oranı düşük:** {len(kaz)}/{n} işlem kârla kapandı (%{100 * len(kaz) / n if n else 0:.0f}). "
          f"Ortalama kazanç ortalama kayıptan büyük, ama kazanan işlem az.",
          f"- **İşlem sayısı:** kayıtta {len(kayitlar)} işlem var, videoda {VIDEODAKI_ISLEM} denmişti; "
          f"{VIDEODAKI_ISLEM - len(kayitlar)} işlemin kaydı yok.",
          "- **V2 testnet'te çalışıyordu** (`trader.py`: `testnet=True`). Testnet fiyatları gerçek piyasadan sapabilir; "
          "yeniden oynatma gerçek piyasa fiyatıyla yapıldı, borsanın o gün verdiği dolumlar bilinmiyor.",
          f"- V2 işlemleri süreyle kapatmıyordu: TP ya da SL vurana kadar, en fazla {EN_FAZLA_GUN} gün oynatıldı.",
          "", "## Oynatılamayan işlemler", ""]
    md += [f"- {k['kaynak']}: {k['tarih']:%Y-%m-%d} {k['parite']}: {neden}" for k, neden in oynatilamayan] or ["- yok"]
    md += ["", "## İşlem işlem", "", "| Tarih (TSİ) | Parite | Yön | Pozisyon $ | Giriş | TP | SL | 10x net $ | 10x çıkış | 1x net $ | 1x çıkış | Excel PnL % |",
           "|---|---|---|---:|---:|---:|---:|---:|---|---:|---|---:|"]
    for s in satirlar:
        md.append(f"| {s['tarih']:%Y-%m-%d %H:%M} | {s['parite']} | {s['yon']} | {s['nominal']:.0f} | {s['giris']:.6g} | "
                  f"{float(s['tp']):.6g} | {float(s['sl']):.6g} | {s['net_10x']:+.2f} | {s['cikis_10x']} | {s['net_1x']:+.2f} | "
                  f"{s['cikis_1x']} | {s['excel_pnl_yuzde'] if s['excel_pnl_yuzde'] is not None else '-'} |")
    return metin, "\n".join(md) + "\n"


def main():
    p = argparse.ArgumentParser(description="V2 neden battı? Binance işlem geçmişi analizi")
    p.add_argument("--kaynak", choices=["binance", "v2_excel"], default="binance",
                   help="binance: borsa dışa aktarımı; v2_excel: V2'nin kendi Excel kaydından yeniden oynatma")
    p.add_argument("--v2-klasor", help="V2 klasörü (islem_gecmisi.xlsx ve eski-islem_gecmisi.xlsx burada)")
    p.add_argument("--islemler", help="Futures Trade History dışa aktarımı (CSV/XLSX)")
    p.add_argument("--emirler", help="Futures Order History dışa aktarımı (isteğe bağlı)")
    p.add_argument("--teminat", type=float, default=100.0, help="V2 .env FIXED_MARGIN_USDT (varsayılan 100)")
    a = p.parse_args()
    if a.kaynak == "v2_excel":
        if not a.v2_klasor or not os.path.isdir(a.v2_klasor):
            sys.exit("--v2-klasor ile V2 klasörünü ver.")
        print("[V2] Kayıttaki işlemler gerçek fiyat geçmişinde yeniden oynatılıyor...")
        metin, md = v2_rapor(*v2_yeniden_oynat(a.v2_klasor))
        print("\n" + metin)
        os.makedirs("sonuclar", exist_ok=True)
        with open(SONUC, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"\nKaydedildi: {SONUC}")
        return
    if not a.islemler or not os.path.exists(a.islemler):
        sys.exit(f"Dosya yok: {a.islemler}")
    islemler = oku(a.islemler)
    eksik = [x for x in ("zaman", "sembol", "kar") if x not in islemler]
    if eksik:
        sys.exit(f"Bu sütunlar bulunamadı: {eksik}. Dosyanın Trade History dışa aktarımı olduğundan emin ol.")
    emirler = oku(a.emirler) if a.emirler else None
    maddeler, tablo = analiz(islemler, emirler, a.teminat)

    metin = tablo.to_string(index=False)
    print("\n" + metin + "\n")
    for m in maddeler:
        print("- " + m.replace("**", ""))
    os.makedirs("sonuclar", exist_ok=True)
    with open(SONUC, "w", encoding="utf-8") as f:
        f.write("# V2 neden battı?\n\nKaynak: Binance demo hesabı işlem geçmişi (islem_gecmisi.xlsx değil).\n\n")
        f.write("```\n" + metin + "\n```\n\n" + "\n".join(f"- {m}" for m in maddeler) + "\n")
    print(f"\nKaydedildi: {SONUC}")


if __name__ == "__main__":
    main()
