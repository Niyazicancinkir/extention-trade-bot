import streamlit as st
import pandas as pd
import os
from telegram import bugunun_mesajlarini_cek, islendi_olarak_kaydet
from gemini import sinyali_cozumle
from binance import emri_baslat, borsa
from excel_logger import excel_kar_zarar_guncelle
from ayarlar import TELEGRAM_KANALLAR, _kanallar
from piyasa import sembol_bul
from ayarlar import FILTRE_ACIK
from filtre import sinyali_suz, karar_gecmisi

# Sayfa Yapılandırması (Aydınlık & Minimal Konsept)
st.set_page_config(
    page_title="Tersine İşlem Botu | Kontrol Paneli",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Özel CSS ile Aydınlık ve Minimal Tasarım Dokunuşları
st.markdown("""
    <style>
    .main { background-color: #f8f9fa; }
    .stMetric { background-color: #ccccc; padding: 15px; border-radius: 10px; box-shadow: 0 2px 4px rgba(0,0,0,0.05); }
    </style>
""", unsafe_allow_html=True)

# --- PROGRAM INIT (Açılışta Otomatik Çalışan Kısım) ---
# Program ilk ayağa kalktığında (cache veya session state kullanarak) Excel PnL güncellemesini bir kez tetikler
if "init_guncelleme" not in st.session_state:
    if os.path.exists("islem_gecmisi.xlsx"):
        try:
            excel_kar_zarar_guncelle(borsa)
        except Exception:
            pass
    st.session_state["init_guncelleme"] = True

# Başlık Bölümü
st.title("⚡ Tersine İşlem Botu (Honeypot & Inverse Engine)")
st.caption("Yapay Zeka Destekli Otonom Sinyal Tersleme ve Borsa Yürütücü Paneli")

# Sidebar (Kontrol Paneli)
st.sidebar.header("🎛️ Kontrol Merkezi")
kanal_secimi = st.sidebar.text_input("Telegram kanalları (virgülle)", value=",".join(TELEGRAM_KANALLAR), type="password")
kanallar = _kanallar(kanal_secimi)
islem_miktari = st.sidebar.slider("İşlem Miktarı (Birim)", 0.01, 0.10, 0.05)

calistir_butonu = st.sidebar.button("🚀 Botu Manuel Tetikle")

# Ana Ekran Metrikleri
col1, col2, col3 = st.columns(3)
with col1:
    st.metric(label="Sistem Durumu", value="Aktif / Hazır", delta="Stabil")
with col2:
    st.metric(label="Mod Stratejisi", value="Ters + Filtre" if FILTRE_ACIK else "Inverse (Tersine)",
              delta="RSI + MACD onayı" if FILTRE_ACIK else "LONG -> SHORT")
with col3:
    st.metric(label="Borsa Ağı", value="Binance Demo", delta="USD-M Futures")

st.divider()

# --- EXCEL RAPORU VE GÜNCELLEME BÖLÜMÜ ---
st.subheader("📁 Geçmiş İşlem Arşivi ve Canlı PnL Raporu")

col_tablo_baslik, col_buton = st.columns([4, 1])
with col_buton:
    # Kullanıcının manuel olarak PnL ve fiyatları güncelleyebileceği buton
    guncelle_tiklandi = st.button("🔄 PnL Güncelle", use_container_width=True)

if guncelle_tiklandi:
    with st.spinner("Binance verileri çekiliyor ve PnL hesaplanıyor..."):
        try:
            excel_kar_zarar_guncelle(borsa)
            st.success("Tablo başarıyla güncellendi!")
        except Exception as e:
            st.error(f"Güncelleme sırasında hata oluştu: {e}")

# Excel Tablosunu Ekrana Basma
if os.path.exists("islem_gecmisi.xlsx"):
    df_gecmis = pd.read_excel("islem_gecmisi.xlsx")
    st.dataframe(df_gecmis, use_container_width=True)
else:
    st.info("Henüz kaydedilmiş bir işlem bulunmuyor. Bot sinyal yakaladığında buraya eklenecektir.")

st.divider()

# --- V3: Filtre kararları ve backtest ---
sekme_filtre, sekme_backtest = st.tabs(["🧭 Filtre Kararları", "📈 Backtest Skor Tablosu"])
with sekme_filtre:
    kararlar = karar_gecmisi()
    if kararlar:
        st.dataframe(pd.DataFrame(kararlar)[["zaman", "coin", "fenomen_yonu", "bizim_yon", "karar", "rsi", "macd_hist", "satir"]],
                     use_container_width=True, hide_index=True)
    else:
        st.info("Henüz filtre kararı yok. Bot bir sinyal yakaladığında ONAY/RED ve nedeni burada görünür.")
with sekme_backtest:
    if os.path.exists("sonuclar/backtest.md"):
        st.markdown(open("sonuclar/backtest.md", encoding="utf-8").read())
    else:
        st.info("Backtest sonucu yok. Terminalde çalıştır: `python backtest.py`")

st.divider()

# İşlem Akış Ekranı
st.subheader("📊 Canlı İşlem ve Sinyal Akışı")

if calistir_butonu:
    with st.spinner(f"{len(kanallar)} kanal taranıyor ve yapay zeka analiz yapıyor..."):
        mesajlar = []
        for i, kanal in enumerate(kanallar, 1):
            mesajlar += [dict(m, etiket=f"K{i}") for m in bugunun_mesajlarini_cek(kanal, etiket=f"K{i}")]
        mesajlar.sort(key=lambda m: m["zaman"])
        
        if not mesajlar:
            st.error("Kanalda okunabilecek mesaj bulunamadı.")
        else:
            gecerli_sinyal = None
            secilen_ham_mesaj = ""
            
            for kayit in reversed(mesajlar):
                mesaj = kayit["metin"]
                analiz = sinyali_cozumle(mesaj)
                if not analiz.get("hata"):
                    islendi_olarak_kaydet(kayit["id"])
                if analiz.get("is_signal"):
                    sembol, carpan = sembol_bul(analiz["coin_pair"])
                    if not sembol:
                        st.write(f"Pas geçildi: {carpan}")
                        continue
                    analiz["coin_pair"] = sembol
                    for alan in ("entry", "bizim_tp", "bizim_sl"):
                        if analiz.get(alan):
                            analiz[alan] = float(analiz[alan]) * carpan
                    analiz["mesaj_id"] = kayit["id"]
                    analiz["etiket"] = kayit["etiket"]
                    gecerli_sinyal = analiz
                    secilen_ham_mesaj = f"{kayit['zaman']:%d.%m.%Y %H:%M} UTC | {kayit['etiket']} #{kayit['id'].split('/')[-1]}\n\n{mesaj}"
                    break
            
            if gecerli_sinyal:
                st.success("🎯 Hedef Sinyal Başarıyla Yakalandı!")
                
                c_sol, c_sag = st.columns(2)
                with c_sol:
                    st.markdown("### 📥 Yakalanan Ham Mesaj")
                    st.info(secilen_ham_mesaj)
                    
                with c_sag:
                    st.markdown("### 🧠 AI & Strateji Çıktısı")
                    st.json(gecerli_sinyal)
                
                if FILTRE_ACIK:
                    st.markdown("### 🧭 Filtre (Ters + Filtre)")
                    filtre_satirlari = []
                    karar = sinyali_suz(gecerli_sinyal, yaz=filtre_satirlari.append)
                    st.code("\n".join(filtre_satirlari), language=None)
                    if not (karar and karar["onay"]):
                        st.warning("Filtre onay vermedi: işleme girilmedi.")
                        st.stop()
                
                st.markdown("### ⚙️ Borsa Yürütme Logları")
                with st.status("Emir Binance Demo sunucusuna iletiliyor...", expanded=True) as status:
                    st.write("Zaman senkronizasyonu kontrol ediliyor...")
                    st.write(f"Parite: {gecerli_sinyal['coin_pair']} | Yön: {gecerli_sinyal['bizim_yonumuz']}")
                    
                    sonuc = emri_baslat(
                        gecerli_sinyal['coin_pair'], 
                        gecerli_sinyal['bizim_yonumuz'],
                        gecerli_sinyal.get('bizim_tp'),
                        gecerli_sinyal.get('bizim_sl')
                    )
                    if not sonuc["acildi"]:
                        status.update(label="İşlem açılmadı: Binance emri reddetti", state="error", expanded=True)
                        st.error(f"[BORSA_HATA] {sonuc['hata']}")
                    else:
                        status.update(label="✅ İşlem Başarıyla Tamamlandı ve Excel'e Kaydedildi!", state="complete", expanded=False)
                        st.balloons()
                        # Tablo güncel görnsün diye sayfayı yenilemek için küçük bir tetikleyici
                        st.rerun()
            else:
                st.warning("Bugünkü mesajlar arasında geçerli bir işlem sinyali bulunamadı.")
else:
    st.info("Sol taraftaki **'Botu Manuel Tetikle'** butonuna basarak sistemi canlı olarak çalıştırabilirsin.")