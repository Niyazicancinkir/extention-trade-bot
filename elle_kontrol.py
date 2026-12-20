"""Ayrıştırıcının elle kontrolü.

Backtest sonunda: 2_sinyaller.xlsx'in iki sayfasından (Sinyaller + Elenenler) sabit tohumla rastgele 50 mesaj,
ayrıştırıcının kararıyla yan yana sonuclar/elle_kontrol.xlsx'e yazılır; "Doğru mu? (E/H)" sütunu boş.
Niyazi doldurduktan sonra:  python elle_kontrol.py   -> hata oranı, kaçırılan sinyal, sinyal sanılan mesaj.
"""
import os
import random
import sys

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

TOHUM = 42
ADET = 50
DOSYA = os.path.join("sonuclar", "elle_kontrol.xlsx")
SUTUNLAR = ["No", "Etiket", "Mesaj ID", "Tarih (TSİ)", "Sayfa", "Ayrıştırıcının kararı", "Metin",
            "Doğru mu? (E/H)", "Not"]


def _karar(x, sinyal):
    if sinyal:
        return (f"SİNYAL: {x.get('fenomen_yonu', '')} {x.get('coin') or x.get('coin_pair', '')} giriş "
                f"{x.get('sinyal_giris') or x.get('entry')}" + (f" ({x['eleme']})" if x.get("eleme") else ""))
    return f"sinyal değil: {x.get('eleme', '')}"


def eski_cevaplar(dosya=DOSYA):
    """Doldurulmuş paketin cevapları: (etiket, mesaj id, karar) -> (E/H, not). Karar değiştiyse cevap taşınmaz."""
    if not os.path.exists(dosya):
        return {}
    ws = load_workbook(dosya).active
    b = [h.value for h in ws[1]]
    i_e, i_id, i_k, i_d, i_n = (b.index(x) for x in ("Etiket", "Mesaj ID", "Ayrıştırıcının kararı",
                                                     "Doğru mu? (E/H)", "Not"))
    return {(r[i_e], int(r[i_id]), r[i_k]): (r[i_d], r[i_n]) for r in ws.iter_rows(min_row=2, values_only=True)
            if r[i_id] is not None and str(r[i_d] or "").strip()}


def paket_yaz(sonuc, kanallar, dosya=DOSYA):
    """Paketi yazar; aynı mesaj aynı kararla yine seçildiyse önceki E/H cevabı korunur.
    Doldurulmuş eski dosya silinmez: elle_kontrol_onceki.xlsx olarak saklanır."""
    import backtest
    import shutil
    eski = eski_cevaplar(dosya)
    if eski:
        shutil.copyfile(dosya, dosya.replace(".xlsx", "_onceki.xlsx"))
    havuz = [("Sinyaller", k, True) for k in sonuc["kayitlar"]] + \
            [("Elenenler", e, bool(e.get("is_signal"))) for e in sonuc["elenenler"]]
    havuz.sort(key=lambda h: (h[1]["etiket"], int(h[1]["mesaj_id"])))          # sıra sabit: tohum aynı sonucu verir
    secilen = random.Random(TOHUM).sample(havuz, min(ADET, len(havuz)))
    wb = Workbook()
    ws = wb.active
    ws.title = "Elle kontrol"
    ws.append(SUTUNLAR)
    for h in ws[1]:
        h.font, h.fill = Font(bold=True), PatternFill("solid", fgColor="DDDDDD")
    for i, (sayfa, x, sinyal) in enumerate(secilen, 1):
        karar = _karar(x, sinyal)
        cevap, notu = eski.get((x["etiket"], int(x["mesaj_id"]), karar), ("", ""))
        ws.append([i, x["etiket"], int(x["mesaj_id"]), backtest.yerel(x["zaman"]).strftime("%Y-%m-%d %H:%M"), sayfa,
                   karar, backtest.maskele(x["metin"], kanallar), cevap or "", notu or ""])
    for harf, g in zip("ABCDEFGHI", (5, 7, 10, 17, 11, 44, 100, 16, 30)):
        ws.column_dimensions[harf].width = g
    for (h,) in ws.iter_rows(min_row=2, min_col=7, max_col=7):
        h.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    os.makedirs(os.path.dirname(dosya), exist_ok=True)
    wb.save(dosya)
    return dosya


def hesapla(dosya=DOSYA):
    ws = load_workbook(dosya).active
    basliklar = [h.value for h in ws[1]]
    i_karar, i_dogru = basliklar.index("Ayrıştırıcının kararı"), basliklar.index("Doğru mu? (E/H)")
    dolu = kacirilan = yanlis_sinyal = 0
    for satir in ws.iter_rows(min_row=2, values_only=True):
        cevap = str(satir[i_dogru] or "").strip().upper()[:1]
        if cevap not in ("E", "H"):
            continue
        dolu += 1
        if cevap == "H":
            if str(satir[i_karar]).startswith("SİNYAL"):
                yanlis_sinyal += 1
            else:
                kacirilan += 1
    return {"dolu": dolu, "hata": kacirilan + yanlis_sinyal, "kacirilan": kacirilan, "yanlis_sinyal": yanlis_sinyal}


def main():
    dosya = sys.argv[1] if len(sys.argv) > 1 else DOSYA
    if not os.path.exists(dosya):
        sys.exit(f"{dosya} yok: önce python backtest.py")
    s = hesapla(dosya)
    if not s["dolu"]:
        sys.exit("Henüz doldurulmamış: 'Doğru mu? (E/H)' sütununa E ya da H yaz.")
    print(f"Kontrol edilen: {s['dolu']} mesaj")
    print(f"Hata oranı    : %{100 * s['hata'] / s['dolu']:.0f} ({s['hata']}/{s['dolu']})")
    print(f"  Kaçırılan sinyal (sinyal değil dedi, aslında sinyal) : {s['kacirilan']}")
    print(f"  Sinyal sanılan (sinyal dedi, aslında reklam/sohbet) : {s['yanlis_sinyal']}")


if __name__ == "__main__":
    main()
