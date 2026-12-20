import json
import os
from datetime import datetime
import requests
from bs4 import BeautifulSoup

ISLENEN_DOSYA = "seen_messages.json"

def sayiya_cevir(metin):
    """Telegram görüntülenme sayısı: "1.86M" -> 1860000, "12.4K" -> 12400, "873" -> 873."""
    metin = metin.strip().upper().replace(",", "")
    carpan = {"K": 1_000, "M": 1_000_000}.get(metin[-1:], 1)
    try:
        return int(float(metin.rstrip("KM")) * carpan)
    except ValueError:
        return None

def mesajlari_ayikla(html):
    """t.me/s sayfasındaki mesajlar: [{"id": "kanal/123", "zaman": datetime (UTC), "metin": str}]"""
    soup = BeautifulSoup(html, 'html.parser')
    mesajlar = []
    for kutu in soup.find_all('div', class_='tgme_widget_message'):
        metin_divi = kutu.find('div', class_='tgme_widget_message_text')
        zaman = kutu.find('time')
        if not metin_divi or not zaman or not zaman.get('datetime'):
            continue
        goruntulenme = kutu.find('span', class_='tgme_widget_message_views')
        meta = kutu.find('span', class_='tgme_widget_message_meta')
        mesajlar.append({
            "id": kutu.get('data-post', ''),
            "zaman": datetime.fromisoformat(zaman['datetime']),
            "metin": metin_divi.get_text(separator=" ", strip=True),
            "goruntulenme": sayiya_cevir(goruntulenme.get_text(strip=True)) if goruntulenme else None,
            "duzenlendi": bool(meta and "edited" in meta.get_text(" ", strip=True).lower()),
        })
    return mesajlar

def islenenleri_oku():
    if not os.path.exists(ISLENEN_DOSYA):
        return set()
    with open(ISLENEN_DOSYA, encoding="utf-8") as f:
        return set(json.load(f))

def islendi_olarak_kaydet(mesaj_id):
    islenen = islenenleri_oku()
    islenen.add(mesaj_id)
    with open(ISLENEN_DOSYA, "w", encoding="utf-8") as f:
        json.dump(sorted(islenen), f, ensure_ascii=False, indent=0)

def bugunun_mesajlarini_cek(kanal_adi, etiket="KANAL"):
    """Son 5 mesaj, her biri {"id", "zaman", "metin"}. Aynı mesaj id'siyle iki kez işlenmesin diye.
    Ekrana kanal adı değil `etiket` (K1, K2...) yazılır."""
  
    url = f"https://t.me/s/{kanal_adi}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    
    try:
        response = requests.get(url, headers=headers, timeout=20)
        if response.status_code != 200:
            print(f"[TELEGRAM_HATA] {etiket}: sayfaya ulaşılamadı. Kod: {response.status_code}")
            return []
            
        tum_metinler = mesajlari_ayikla(response.text)
                
        if not tum_metinler:
            print(f"[BILGI] {etiket}: kanaldan hiç mesaj çekilemedi.")
            return []
            
        en_taze_mesajlar = tum_metinler[-5:]
        print(f"[TELEGRAM] {etiket}: en taze {len(en_taze_mesajlar)} mesaj alındı.")
        return en_taze_mesajlar
        
    except Exception as e:
        print(f"[TELEGRAM_HATA] {etiket}: okunamadı: {str(e).replace(kanal_adi, '*****')}")
        return []