"""Video için iki grafik (PNG, beyaz zemin, kanal adı yok) ve tek ekranlık skor tablosu.

Backtest'in kaydettiği sonuclar/backtest_sonuc.pkl'den okur (yeniden hesaplamaz):
  python grafikler.py            -> sonuclar/grafik_iddia_gercek.png, sonuclar/grafik_fenomen_ters.png
  python grafikler.py --tablo    -> sadece terminal skor tablosu (çekim için)
"""
import argparse
import os
import pickle

import backtest
import iddia
import karne

KLASOR = backtest.SONUC_KLASORU
MAVI, TURUNCU = "#257de0", "#f47230"          # sıralı kategorik renkler (açık zemin)
YAZI, YAZI2, IZGARA = "#191919", "#666666", "#e6e6e6"


def oku():
    with open(os.path.join(KLASOR, "backtest_sonuc.pkl"), "rb") as f:
        return pickle.load(f)


def _cubuklar(baslik, alt, etiketler, seriler, dosya, birim=""):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
    fig, ax = plt.subplots(figsize=(12, 6.75), dpi=160)
    fig.patch.set_facecolor("white")
    n, g = len(seriler), 0.36
    for i, (ad, degerler, renk) in enumerate(seriler):
        xs = [x + (i - (n - 1) / 2) * (g + 0.02) for x in range(len(etiketler))]
        cub = ax.bar(xs, degerler, g, color=renk, label=ad, zorder=3)
        for c, d in zip(cub, degerler):
            ax.annotate(f"{d:+.0f}{birim}" if birim == "$" else f"{d:.0f}{birim}",
                        (c.get_x() + c.get_width() / 2, d), xytext=(0, 6 if d >= 0 else -18),
                        textcoords="offset points", ha="center", color=YAZI, fontsize=13)
    ax.set_xticks(range(len(etiketler)), etiketler, color=YAZI, fontsize=15)
    ax.axhline(0, color=YAZI2, linewidth=1, zorder=2)
    ax.grid(axis="y", color=IZGARA, zorder=0)
    for k in ("top", "right", "left"):
        ax.spines[k].set_visible(False)
    ax.spines["bottom"].set_color(IZGARA)
    ax.tick_params(axis="y", colors=YAZI2, length=0)
    ax.tick_params(axis="x", length=0)
    alt_s, ust_s = min(0, min(min(d) for _, d, _ in seriler)), max(0, max(max(d) for _, d, _ in seriler))
    pay = (ust_s - alt_s) * 0.12
    ax.set_ylim(alt_s - (pay if alt_s < 0 else 0), ust_s + pay)
    fig.suptitle(baslik, x=0.06, y=0.97, ha="left", fontsize=20, color=YAZI, fontweight="bold")
    fig.legend(*ax.get_legend_handles_labels(), frameon=False, loc="upper left", bbox_to_anchor=(0.055, 0.915),
               ncol=n, fontsize=13, labelcolor=YAZI)
    import textwrap
    fig.text(0.06, 0.015, "\n".join(textwrap.wrap(alt, 150)), fontsize=11, color=YAZI2, va="bottom")
    fig.tight_layout(rect=(0.03, 0.08, 1, 0.84))
    yol = os.path.join(KLASOR, dosya)
    fig.savefig(yol, facecolor="white")
    plt.close(fig)
    return yol


def grafikler(s):
    ana = s["sureler"][0]
    kayitlar = s["kayitlar"]
    gruplar = [(ad, g) for ad, g in backtest.gruplar(kayitlar) if ad != "HAVUZ"]
    etiketler = [ad for ad, _ in gruplar]
    sonuc, _ = iddia.hesapla(kayitlar, s["elenenler"], ana)
    y1 = _cubuklar(
        "Kanalın ilan ettiği kâr ile gerçekte TP'ye ulaşan",
        f"{s['donem']}. TP duyurusu: kanalın \"hedefe ulaştı\" mesajları; metninde VIP/premium geçen: "
        + ", ".join(f"{e} {sonuc[e]['vip_duyuru']}" for e in etiketler if e in sonuc)
        + f" (bu sinyaller açık kanalda yok, doğrulanamaz). TP ile kapanan: herkese açık sinyallerden, {ana:g} saat içinde.",
        etiketler,
        [("TP duyurusu (adet)", [sonuc.get(e, {}).get("duyuru", 0) for e in etiketler], MAVI),
         ("Herkese açık sinyalden TP ile kapanan (adet)", [sonuc.get(e, {}).get("tp_gercek", 0) for e in etiketler],
          TURUNCU)],
        "grafik_iddia_gercek.png")
    y2 = _cubuklar(
        f"Dediklerini yapmak ile tersini yapmak ({ana:g} saat, komisyon dahil)",
        f"{s['donem']}. İşlem başı 100$ teminat, 1x. Geçmiş sonuçtur; yatırım tavsiyesi değildir.",
        etiketler,
        [("Dediklerini yap (FENOMEN)", [backtest.ozet(g, "FENOMEN", ana)["net"] for _, g in gruplar], MAVI),
         ("Tersini yap (TERS)", [backtest.ozet(g, "TERS", ana)["net"] for _, g in gruplar], TURUNCU)],
        "grafik_fenomen_ters.png", birim="$")
    return y1, y2


def tablo(s):
    ana = s["sureler"][0]
    ust = (f"BACKTEST  {s['donem']}  |  {ana:g} saat  |  işlem başı {backtest.ayarlar.BACKTEST_TUTAR_USDT:g}$, 1x, "
           f"komisyon dahil  |  hücre: net $ ve kazanma oranı")
    print("\n" + backtest.skor_tablosu(s["kayitlar"], ana, ust))
    print(f"\nKazandığında / kaybettiğinde ortalama ({ana:g} saat, işlem başı, komisyon dahil):")
    print(f"{'':6}{'Dediklerini yap (FENOMEN)':>42}{'Tersini yap (TERS)':>42}")
    for ad, g in backtest.gruplar(s["kayitlar"]):
        hucre = []
        for strateji in ("FENOMEN", "TERS"):
            o = backtest.ozet(g, strateji, ana)
            hucre.append(f"%{o['oran']:.0f} kazanır  +{o['ort_kazanc']:.2f}$ / {o['ort_kayip']:.2f}$".replace(".", ","))
        print(f"{ad:6}{hucre[0]:>42}{hucre[1]:>42}")
    for yan in s["sureler"][1:]:
        print(f"\n{yan:g} saat (yan satır):")
        print(backtest.skor_tablosu(s["kayitlar"], yan))
    kart = karne.oku()
    if kart:
        print()
        for k in kart["kanallar"]:
            print(karne.karar(kart, k["etiket"])[1])
    print()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--tablo", action="store_true", help="sadece terminal skor tablosu")
    a = p.parse_args()
    s = oku()
    if a.tablo:
        tablo(s)
    else:
        for y in grafikler(s):
            print("Kaydedildi:", y)
