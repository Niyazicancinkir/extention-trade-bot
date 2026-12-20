"""Backtest çıktısından üç Excel (sonuclar/): tüm mesajlar, sinyaller + elenenler, sonuçlar + karne.

Kanal adı hiçbir hücrede geçmez: sayfalar ve satırlar K1, K2, ...; mesaj metnindeki kanal adı *****.
"""
import os

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import backtest
import filtre

BASLIK = Font(bold=True)
BASLIK_ZEMIN = PatternFill("solid", fgColor="DDDDDD")
KIRMIZI, YESIL = Font(color="B00000"), Font(color="006100")


def _tarih(z):
    return backtest.yerel(z).strftime("%Y-%m-%d %H:%M")


def _sayfa(wb, ad, basliklar, satirlar, genislik=None, para=(), metin_sutunu=None):
    ws = wb.create_sheet(ad)
    ws.append(basliklar)
    for h in ws[1]:
        h.font, h.fill = BASLIK, BASLIK_ZEMIN
    for s in satirlar:
        ws.append(list(s))
    ws.freeze_panes = "A2"
    if satirlar:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(basliklar))}{len(satirlar) + 1}"
    for i, b in enumerate(basliklar, 1):
        ws.column_dimensions[get_column_letter(i)].width = (genislik or {}).get(b, max(10, min(len(b) + 2, 22)))
    for i, b in enumerate(basliklar, 1):
        if b in para:
            for (h,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                if isinstance(h.value, (int, float)):
                    h.number_format = "+0.00;-0.00;0.00"
                    if h.value:
                        h.font = YESIL if h.value > 0 else KIRMIZI
        if b == metin_sutunu:
            for (h,) in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                h.alignment = Alignment(wrap_text=False, vertical="top")
    return ws


def _kaydet(wb, yol):
    wb.remove(wb["Sheet"])
    wb.save(yol)


def tum_mesajlar(sonuc, kanallar, klasor):
    wb = Workbook()
    for etiket in sorted({m["etiket"] for m in sonuc["mesajlar"]}, key=lambda e: int(e[1:])):
        ms = [m for m in sonuc["mesajlar"] if m["etiket"] == etiket]
        _sayfa(wb, etiket, ["Etiket", "Mesaj ID", "Tarih (TSİ)", "Metin", "Görüntülenme", "Düzenlendi mi"],
               [(etiket, int(backtest.kisa_id(m["id"])), _tarih(m["zaman"]),
                 backtest.maskele(m["metin"], kanallar), m.get("goruntulenme"),
                 "Evet" if m.get("duzenlendi") else "Hayır") for m in ms],
               genislik={"Metin": 110, "Tarih (TSİ)": 17}, metin_sutunu="Metin")
    yol = os.path.join(klasor, "1_tum_mesajlar.xlsx")
    _kaydet(wb, yol)
    return yol


def sinyaller(sonuc, kanallar, klasor):
    wb = Workbook()
    _sayfa(wb, "Sinyaller",
           ["Etiket", "Mesaj ID", "Tarih (TSİ)", "Coin", "Yön (fenomen)", "Giriş", "TP", "SL", "Kaynak mesaj"],
           [(k["etiket"], int(k["mesaj_id"]), k["mesaj_zamani"], k["coin"], k["fenomen_yonu"], k["sinyal_giris"],
             k["sinyal_tp"] or None, k["sinyal_sl"] or None, f"{k['etiket']} #{k['mesaj_id']}")
            for k in sonuc["kayitlar"]])
    elenen = sorted(sonuc["elenenler"], key=lambda e: e["zaman"])
    _sayfa(wb, "Elenenler", ["Etiket", "Mesaj ID", "Tarih (TSİ)", "Tür", "Ayrıntı", "Metin"],
           [(e["etiket"], int(e["mesaj_id"]), _tarih(e["zaman"]), e["eleme"],
             e.get("neden") or (f"{e.get('fenomen_yonu', '')} {e.get('coin_pair', '')} giriş {e.get('entry')}"
                                if e.get("is_signal") else (e.get("coin_pair") or "")),
             backtest.maskele(e["metin"], kanallar)) for e in elenen],
           genislik={"Metin": 100, "Ayrıntı": 34, "Tür": 16, "Tarih (TSİ)": 17}, metin_sutunu="Metin")
    yol = os.path.join(klasor, "2_sinyaller.xlsx")
    _kaydet(wb, yol)
    return yol


def sonuclar(sonuc, klasor):
    kayitlar, sureler = sonuc["kayitlar"], sonuc["sureler"]
    ana = sureler[0]
    adlar = backtest.strateji_adlari(kayitlar)
    ekler = [a for a in adlar if a.startswith("TERS+")]
    basliklar = ["Etiket", "Mesaj ID", "Tarih (TSİ)", "Coin", "Fenomen yönü", "Bizim yön", "Giriş (piyasa)",
                 f"FENOMEN $ ({ana:g}s)", f"TERS $ ({ana:g}s)"] + [f"{a} $ ({ana:g}s)" for a in ekler] + \
                ["Çıkış nedeni (TERS)", "Çıkış nedeni (FENOMEN)", "Komisyon $", f"TERS 10x $", "TERS 10x likidasyon",
                 f"FENOMEN 10x $", "FENOMEN 10x likidasyon"]
    for yan in sureler[1:]:
        basliklar += [f"FENOMEN $ ({yan:g}s)", f"TERS $ ({yan:g}s)"] + [f"{a} $ ({yan:g}s)" for a in ekler]
    basliklar += [f"Karar: {a[5:]}" for a in ekler]
    satirlar = []
    for k in kayitlar:
        f, t = k["islemler"][("FENOMEN", ana)], k["islemler"][("TERS", ana)]
        s = [k["etiket"], int(k["mesaj_id"]), k["mesaj_zamani"], k["coin"], k["fenomen_yonu"], k["ters_yon"], k["giris"],
             round(f["net"], 2), round(t["net"], 2)]
        s += [round(k["islemler"][(a, ana)]["net"], 2) if k["islemler"].get((a, ana)) else "PAS" for a in ekler]
        s += [t["cikis_nedeni"], f["cikis_nedeni"], round(t["komisyon"], 2), round(t["net_10x"], 2),
              "EVET" if t["likidasyon_10x"] else "", round(f["net_10x"], 2), "EVET" if f["likidasyon_10x"] else ""]
        for yan in sureler[1:]:
            s += [round(k["islemler"][("FENOMEN", yan)]["net"], 2), round(k["islemler"][("TERS", yan)]["net"], 2)]
            s += [round(k["islemler"][(a, yan)]["net"], 2) if k["islemler"].get((a, yan)) else "PAS" for a in ekler]
        s += [("ONAY " if k["kararlar"][a[5:]][0] else "RED ") + k["kararlar"][a[5:]][1] for a in ekler]
        satirlar.append(s)
    para = {b for b in basliklar if "$" in b}
    wb = Workbook()
    _sayfa(wb, "Sonuçlar", basliklar, satirlar, para=para,
           genislik={"Tarih (TSİ)": 17, **{b: 30 for b in basliklar if b.startswith("Karar")}})
    # Karne: kanal başına özet
    kb = ["Kanal", "Süre (saat)", "Sinyal"] + [f"{a} net $" for a in adlar] + \
         ["TERS net %", "TERS kazanma %", "TERS %95 GA", "FENOMEN kazanma %", "TERS 10x likidasyon",
          "FENOMEN 10x likidasyon", "Not"]
    ks = []
    for saat in sureler:
        for ad, grup in backtest.gruplar(kayitlar):
            o = {a: backtest.ozet(grup, a, saat) for a in adlar}
            t = o["TERS"]
            ks.append([ad, saat, len(grup)] + [round(o[a]["net"], 2) for a in adlar] +
                      [round(t["net_yuzde"], 2), round(t["oran"], 1), f"%{t['ga_alt']:.0f}–{t['ga_ust']:.0f}",
                       round(o["FENOMEN"]["oran"], 1), t["likidasyon_10x"], o["FENOMEN"]["likidasyon_10x"],
                       "ÖRNEK KÜÇÜK" if len(grup) < backtest.ORNEK_SINIRI and ad != "HAVUZ" else ""])
    _sayfa(wb, "Karne", kb, ks, para={b for b in kb if "net" in b}, genislik={"Not": 16})
    yol = os.path.join(klasor, "3_sonuclar.xlsx")
    _kaydet(wb, yol)
    return yol


def hepsini_yaz(sonuc, kanallar, klasor=backtest.SONUC_KLASORU):
    os.makedirs(klasor, exist_ok=True)
    return [tum_mesajlar(sonuc, kanallar, klasor), sinyaller(sonuc, kanallar, klasor), sonuclar(sonuc, klasor)]
