"""Kanal tarama özeti (çekim için sade terminal çıktısı). Kanal adı yok.

Rakamlar, backtest'e kanal seçerken yapılan elle taramadan: her kanalın t.me/s sayfası açılıp
son mesajlarına bakıldı. Tarama tek seferlik olduğu için sayılar burada sabit.
  python tarama_ozeti.py
"""
TARAMA = [
    ("Forex / altın sinyali (kripto değil)", 8),
    ("VIP vitrini: açık sayfada sadece sonuç ilanı, sinyal VIP'te", 9),
    ("Ölü, sessiz ya da kapalı", 14),
    ("Uygun: açık sayfada kripto sinyali veriyor", 3),
]


def main():
    toplam = sum(n for _, n in TARAMA)
    print(f"\nKANAL TARAMASI  |  {toplam} kanal tarandı\n")
    for ad, n in TARAMA:
        print(f"  {n:>3}  {'█' * n:<15} {ad}")
    print(f"\n  {toplam} kanaldan {TARAMA[-1][1]}'ü test edilebilir çıktı: K1, K2, K3.\n")


if __name__ == "__main__":
    main()
