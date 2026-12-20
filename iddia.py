"""İddia ile gerçek: kanalın "TP hit" duyuruları ile backtest'te gerçekten TP ile kapanan sinyaller.

Her TP duyurusu aynı kanalın, aynı coin'li, duyurudan önceki 7 gün içindeki en yakın sinyaliyle eşleştirilir.
  iddia  = TP duyurusu yapılan sinyal / sinyal sayısı
  gerçek = backtest'te (FENOMEN, ana süre) TP ile kapanan sinyal / sinyal sayısı
Eşleşme zayıfsa (duyuruların yarısından azı bir sinyale bağlanıyor ya da 5'ten az eşleşme) ya da kanal hiç
duyuru yapmıyorsa kanal bu bulgudan çıkarılır; zorla eşleştirme yapılmaz.
"""
import re

ESLESME_GUN = 7
MIN_ESLESME = 5


def _coin(metin):
    """"SOL/USDT", "#SOLUSDT", "1000PEPE" -> "SOL", "PEPE"."""
    c = re.sub(r"[^A-Z0-9]", "", str(metin or "").upper().split("/")[0].split(":")[0])
    c = re.sub(r"USDT?$", "", c)
    return re.sub(r"^1000+", "", c)


def eslestir(kayitlar, elenenler):
    """Dönüş: {etiket: {...}} ve eşleşme listesi."""
    duyurular = [e for e in elenenler if e["eleme"] == "TP duyurusu"]
    sonuc, eslesmeler = {}, []
    for etiket in sorted({k["etiket"] for k in kayitlar} | {d["etiket"] for d in duyurular}, key=lambda e: int(e[1:])):
        sinyaller = [k for k in kayitlar if k["etiket"] == etiket]
        d_kanal = [d for d in duyurular if d["etiket"] == etiket]
        bagli, coinsiz = set(), 0
        for d in d_kanal:
            coin = _coin(d.get("coin_pair"))
            if not coin:
                coinsiz += 1
                continue
            adaylar = [k for k in sinyaller if _coin(k["coin"]) == coin
                       and 0 <= (d["zaman"] - k["zaman"]).total_seconds() <= ESLESME_GUN * 86400]
            if adaylar:
                k = max(adaylar, key=lambda k: k["zaman"])
                bagli.add(k["mesaj_id"])
                eslesmeler.append((etiket, d["mesaj_id"], k["mesaj_id"]))
        eslesen_duyuru = sum(1 for e in eslesmeler if e[0] == etiket)
        n = len(sinyaller)
        vip = sum(1 for d in d_kanal if re.search(r"\b(vip|premium)\b", d["metin"], re.IGNORECASE))
        sonuc[etiket] = {"sinyal": n, "duyuru": len(d_kanal), "coinsiz_duyuru": coinsiz, "vip_duyuru": vip,
                         "eslesen_duyuru": eslesen_duyuru, "duyurulu_sinyal": len(bagli)}
        if not d_kanal:
            sonuc[etiket]["durum"] = "kanal TP duyurusu yapmıyor: bulgudan çıkarıldı"
        elif eslesen_duyuru < MIN_ESLESME or eslesen_duyuru < len(d_kanal) / 2:
            sonuc[etiket]["durum"] = (f"eşleşme zayıf ({eslesen_duyuru}/{len(d_kanal)} duyuru bir sinyale bağlandı): "
                                      "bulgudan çıkarıldı")
        else:
            sonuc[etiket]["durum"] = "geçerli"
        sonuc[etiket]["iddia"] = 100 * len(bagli) / n if n else 0
        sonuc[etiket]["_sinyaller"] = sinyaller
    return sonuc, eslesmeler


def hesapla(kayitlar, elenenler, saat):
    sonuc, eslesmeler = eslestir(kayitlar, elenenler)
    for etiket, s in sonuc.items():
        sinyaller = s.pop("_sinyaller")
        tp = sum(1 for k in sinyaller if k["islemler"][("FENOMEN", saat)]["cikis_nedeni"] == "TP")
        s["tp_gercek"] = tp
        s["gercek"] = 100 * tp / len(sinyaller) if sinyaller else 0
    return sonuc, eslesmeler


def md(sonuc, saat):
    satirlar = [f"## İddia ile gerçek ({saat:g} saat)", "",
                "İddia: kanalın TP duyurusu yaptığı sinyal oranı. Gerçek: aynı sinyallerin backtest'te (dediklerini "
                "yapan taraf) TP ile kapanma oranı.", "",
                "| Kanal | Sinyal | TP duyurusu | Metninde VIP/premium geçen | Bağlanan duyuru | İddia | Gerçek | Durum |",
                "|---|---:|---:|---:|---:|---:|---:|---|"]
    for e, s in sonuc.items():
        gecerli = s["durum"] == "geçerli"
        satirlar.append(f"| {e} | {s['sinyal']} | {s['duyuru']} | {s['vip_duyuru']} | {s['eslesen_duyuru']} | "
                        f"{'%' + format(s['iddia'], '.0f') if gecerli else '-'} | %{s['gercek']:.0f} | {s['durum']} |")
    satirlar += ["", "Bağlanamayan duyurular, kanalın herkese açık sayfada paylaşmadığı sinyallere ait olabilir "
                 "(metninde VIP/premium geçenler). Bunların sonucu dışarıdan doğrulanamaz; bu yüzden sayılmadı."]
    return "\n".join(satirlar)
