import streamlit as st
import streamlit.components.v1 as components
from groq import Groq
from ddgs import DDGS
import speech_recognition as sr
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import base64
import datetime
import hashlib
import html
import io
import json
import os
import re
import smtplib
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
import xml.etree.ElementTree as ET
from email.mime.text import MIMEText

st.set_page_config(
    page_title="KalyoraAI",
    page_icon="⚡",
    layout="centered",
    initial_sidebar_state="expanded"
)

VERI_DOSYASI = "kalyora_sohbetler.json"
GERI_BILDIRIM_DOSYASI = "geri_bildirimler.json"

FORMSPREE_URL = ""
GMAIL_GONDEREN = ""
GMAIL_UYGULAMA_SIFRESI = ""
GMAIL_ALICI = ""

MAX_UCRETSIZ_SABITLEME = 10
MOLA_ARALIGI_DAKIKA = 50
MOLA_ARALIGI_SANIYE = MOLA_ARALIGI_DAKIKA * 60
ODAK_SURESI_SANIYE = 25 * 60
TR_TZ = datetime.timezone(datetime.timedelta(hours=3))

HAZIR_ETIKETLER = ["İş", "Okul", "Kod", "Fikir"]

HIZLI_KOMUTLAR = [
    ("🧠 Hata Bul", "Bu konudaki veya koddaki olası hataları, tuzakları ve eksik noktaları madde madde bul."),
    ("✂️ Kısa Özet", "Son konuşulan konuyu 3 kısa maddede ve sade bir dille özetle."),
    ("🚀 Adım Planı", "Bu hedefe ulaşmak için 4 adımlı net ve uygulanabilir bir yol haritası çıkar."),
    ("✨ Geliştir", "Az önceki fikri veya metni daha güçlü, net ve profesyonel hale getir.")
]

KOTA_LIMITLERI = {
    None: 60,
    "plus": 100,
    "pro": 300,
    "ultra": None
}

PLAN_DERECESİ = {
    None: 0,
    "plus": 1,
    "pro": 2,
    "ultra": 3
}

PROMPT_SABLONLARI = {
    "Standart (Şablon Yok)": "",
    "🛠️ Kod Hata Ayıkla": (
        "Kullanıcının paylaştığı kod veya hatadaki kök nedeni bul, hatayı adım adım açıkla "
        "ve çalışan temiz düzeltilmiş kodu ver."
    ),
    "📝 Kısa Özet Çıkar": (
        "Verilen metni veya konuyu en önemli noktalarına indirgeyerek kısa, net ve maddeler halinde özetle."
    ),
    "🌐 İngilizce Çeviri & Düzelt": (
        "Metni doğal, akıcı ve hatasız İngilizceye çevir (veya İngilizce metindeki dilbilgisi/akıcılık hatalarını düzeltip kısa açıklama ekle)."
    ),
    "💡 Beyin Fırtınası": (
        "Konu hakkında uygulanabilir, yaratıcı ve farklı açılardan yaklaşan somut fikirler ve kısa aksiyon adımları üret."
    )
}

TARZ_AYARLARI = {
    "Dengeli": {"temperature": 0.35, "max_tokens": 1024, "style_note": "Net, dengeli ve anlaşılır yanıtlar ver."},
    "Yaratıcı": {"temperature": 0.75, "max_tokens": 1400, "style_note": "Daha yaratıcı, zengin ve çeşitli ifadeler kullan."},
    "Kesin": {"temperature": 0.1, "max_tokens": 768, "style_note": "Kesin, doğrudan ve kısa yanıtlar ver."}
}

RUH_HALI_AYARLARI = {
    "Normal": {
        "badge": "⚖️ Normal Enerji",
        "tone_note": "Doğal, dengeli ve yardımcı bir üslup kullan.",
        "accent": "#2dd4bf",
        "glow": "rgba(45, 212, 191, 0.25)",
        "btn_bg": "linear-gradient(90deg, #134e4a, #1e3a8a)",
        "text_color": "#ccfbf1"
    },
    "Yorgunum": {
        "badge": "🔋 Yorgunum Modu",
        "tone_note": (
            "Kullanıcı yorgun. Cevapları kısa, sakin, yumuşak ve yormayan şekilde tut; "
            "gereksiz uzun paragraflardan kaçın, özet ve net adımlar ver."
        ),
        "accent": "#60a5fa",
        "glow": "rgba(96, 165, 250, 0.28)",
        "btn_bg": "linear-gradient(90deg, #1e3a8a, #312e81)",
        "text_color": "#dbeafe"
    },
    "Gaza geldim": {
        "badge": "🚀 Gaza Geldim Modu",
        "tone_note": (
            "Kullanıcı yüksek enerjili ve motive. Dinamik, cesaretlendirici, hızlı ve aksiyon odaklı bir üslup kullan; "
            "hemen uygulanabilir adımlar ve güçlü bir tempo sun."
        ),
        "accent": "#f59e0b",
        "glow": "rgba(245, 158, 11, 0.32)",
        "btn_bg": "linear-gradient(90deg, #b45309, #991b1b)",
        "text_color": "#fef3c7"
    },
    "Kafam karışık": {
        "badge": "🧭 Kafam Karışık Modu",
        "tone_note": (
            "Kullanıcının kafası karışık. Konuyu adım adım sadeleştir, dağınık fikirleri net başlıklar/maddelerle toparla "
            "ve tek bir net sonraki adım öner."
        ),
        "accent": "#c084fc",
        "glow": "rgba(192, 132, 252, 0.28)",
        "btn_bg": "linear-gradient(90deg, #581c87, #1e1b4b)",
        "text_color": "#f3e8ff"
    }
}

MINI_BULMACALAR = [
    {
        "id": "bilmece_1",
        "tur": "🧩 Bilmece",
        "soru": "Konuştukça var olurum, sustuğun an yok olurum. Ben neyim?",
        "ipucu": "Sesle ilgili ama bir nesne değil.",
        "cevaplar": ["sessizlik", "sır", "sessiz"],
        "aciklama": "Sır veya sessizlik ikilisi bu bilmecenin klasik ve nokta atışı cevabıdır."
    },
    {
        "id": "sifre_1",
        "tur": "🔐 Şifre Çözme",
        "soru": "Sezar kaydırması (+2 ileri): 'K W D P W O' şifreli kelimesinin açılımı nedir?",
        "ipucu": "Her harfi alfabede 2 harf geri al (Örn: C -> A).",
        "cevaplar": ["kalyora"],
        "aciklama": "Kalyora şifre bulmacası çözüldü."
    },
    {
        "id": "kelime_1",
        "tur": "🔤 Kelime Oyunu",
        "soru": "Karışık harfler: 'G L R O I M T A' — Kodlamada sık kullanılan temel bir kavramı bul.",
        "ipucu": "Adım adım problem çözme tarifi.",
        "cevaplar": ["algoritma"],
        "aciklama": "Harfler bir araya geldiğinde ALGORİTMA kelimesini oluşturur."
    },
    {
        "id": "bilmece_2",
        "tur": "🧩 Bilmece",
        "soru": "Dişleri vardır ama ısırmaz; kilitleri açar ama el ile tutulmaz. Nedir?",
        "ipucu": "Bazıları donanım veya sistemle de ilişkilendirir.",
        "cevaplar": ["anahtar"],
        "aciklama": "Cevap: ANAHTAR."
    },
    {
        "id": "sifre_2",
        "tur": "🔐 Şifre Çözme",
        "soru": "Sayı dizisi kuralı: 2, 6, 12, 20, 30, ? — Soru işareti yerine hangi sayı gelmeli?",
        "ipucu": "Aradaki farklar +4, +6, +8, +10 diye artıyor.",
        "cevaplar": ["42"],
        "aciklama": "30 + 12 = 42 (veya n*(n+1) dizisinde 6*7 = 42)."
    }
]

PLANLAR_AYARI = [
    {
        "id": "plus",
        "name": "Kalyora Plus",
        "storage": "450 GB depolama alanı",
        "price": "₺49,99",
        "period": "/ay",
        "badge": "Popüler Başlangıç",
        "features": [
            "1. Günlük 100 mesaj kotası, sınırsız sabitleme ve öncelikli yanıt hızı",
            "2. Gelişmiş kodlama ve fikir üretimi modlarına tam erişim",
            "3. Sesli mesaj ve sesli okuma özelliklerinde kesintisiz kullanım",
            "4. Hızlı Dosya & Not Özeti: Yüklediğin not veya dosyayı tek seferde özetleme ve ana maddelere ayırma.",
            "5. Ruh Hali / Enerji Modu & Günlük Mini Bulmaca / Bilmece: Plus planında aktif.",
            "6. Göz Dostu / Okuma Modu (Plus Tipografi): Satır aralığını ve yazı boyutunu rahatlatan mod Plus'ta aktif (arka plan yumuşatma ücretsiz başlar)."
        ],
        "ideal_for": "Günlük işler ve hızlı projeler için ideal"
    },
    {
        "id": "pro",
        "name": "Kalyora Pro",
        "storage": "10 TB depolama alanı",
        "price": "₺149,99",
        "period": "/ay",
        "badge": "En Çok Tercih Edilen",
        "features": [
            "1. Plus planındaki tüm özelliklere ek olarak daha geniş bağlam hafızası",
            "2. Güncel web aramalı yanıtlarda daha detaylı kaynak sentezi",
            "3. Sohbeti Dışa Aktarma (.md / .json / .txt) ve paylaşma araçları (Ücretli planlarda aktif)",
            "4. Sınırsız Bağlam & Uzun Oturum Desteği: Çok uzun sohbetlerde konuyu unutmadan devam edebilme.",
            "5. Özel Asistan Modları & Yanıt Tarzı / Sıcaklık Ayarı (Dengeli / Yaratıcı / Kesin): Sol menüde ücretli kontrol.",
            "6. Mesaj Yer İmi (Favoriler): Sohbet içindeki en beğendiğin veya önemli bulduğun yanıtları yıldızlayıp tek listede görme özelliği."
        ],
        "ideal_for": "İçerik üreticiler ve üretkenlik odaklı kullanıcılar"
    },
    {
        "id": "ultra",
        "name": "Kalyora Ultra",
        "storage": "45 TB depolama alanı",
        "price": "₺349,99",
        "period": "/ay",
        "badge": "Maksimum Performans",
        "features": [
            "1. En yüksek kullanım sınırları ve en hızlı model yönlendirmesi",
            "2. Karmaşık yazılım, analiz ve çok adımlı iş akışları için tam güç",
            "3. Yeni çıkan Kalyora.ai Labs özelliklerine erken erişim",
            "4. Daha fazla fotoğraf ve ses atma + PDF/DOCX belge okuma & özetleme",
            "5. Yeni Temalar ve Yeni Özellikler Kilidi",
            "6. Sınırsız Bağlam & Uzun Oturum Desteği: Çok uzun sohbetlerde konuyu unutmadan devam edebilme.",
            "7. Gelişmiş Dışa Aktarma & Yedekleme: Tüm sohbetleri ve ayarları düzenli şekilde yedekleme ve dışa aktarma."
        ],
        "ideal_for": "Geliştiriciler ve yoğun üretim yapanlar için ideal"
    }
]

PARA_BIRIMI_SEMBOL = {
    "TRY": "₺",
    "USD": "$",
    "EUR": "€",
}
def sistem_groq_anahtari_al() -> str:
    try:
        secret_key = str(st.secrets.get("GROQ_API_KEY", "") or "").strip()
        if secret_key:
            return secret_key
    except Exception:
        pass
    return os.getenv("GROQ_API_KEY", "").strip()


def plan_fiyat_metni(plan_id: str, para_birimi: str = "TRY") -> str:
    plan_fiyat_haritasi = {
        "plus": "49,99",
        "pro": "149,99",
        "ultra": "349,99",
    }
    sembol = PARA_BIRIMI_SEMBOL.get(para_birimi, "₺")
    tutar = plan_fiyat_haritasi.get(plan_id, "0,00")
    return f"{sembol}{tutar}"


def geri_bildirim_json_kaydet(kayit: dict) -> bool:
    mevcut = []
    if os.path.exists(GERI_BILDIRIM_DOSYASI):
        try:
            with open(GERI_BILDIRIM_DOSYASI, "r", encoding="utf-8") as f:
                okunan = json.load(f)
                if isinstance(okunan, list):
                    mevcut = okunan
        except Exception:
            mevcut = []
    mevcut.insert(0, kayit)
    try:
        with open(GERI_BILDIRIM_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(mevcut, f, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def geri_bildirim_eposta_gonder(kayit: dict) -> tuple[bool, str]:
    formspree_url = FORMSPREE_URL.strip()
    try:
        secret_fp = st.secrets.get("FORMSPREE_URL", "")
        if secret_fp and not formspree_url:
            formspree_url = str(secret_fp).strip()
    except Exception:
        pass

    if formspree_url:
        try:
            payload = urllib.parse.urlencode({
                "tarih": kayit["at"],
                "tur": kayit["type"],
                "sohbet": kayit["chat_title"],
                "aciklama": kayit["text"]
            }).encode("utf-8")
            req = urllib.request.Request(
                formspree_url,
                data=payload,
                headers={"Accept": "application/json", "Content-Type": "application/x-www-form-urlencoded"}
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                if 200 <= resp.status < 300:
                    return True, "E-posta iletildi ✅"
        except Exception:
            return False, "E-posta gönderilemedi (bağlantı veya adres kontrolü gerekebilir)."

    gonderen = GMAIL_GONDEREN.strip()
    sifre = GMAIL_UYGULAMA_SIFRESI.strip()
    alici = (GMAIL_ALICI or GMAIL_GONDEREN).strip()
    try:
        gonderen = gonderen or str(st.secrets.get("GMAIL_GONDEREN", "")).strip()
        sifre = sifre or str(st.secrets.get("GMAIL_UYGULAMA_SIFRESI", "")).strip()
        alici = alici or str(st.secrets.get("GMAIL_ALICI", gonderen)).strip()
    except Exception:
        pass

    if gonderen and sifre and alici:
        try:
            govde = (
                f"Tarih: {kayit['at']}\n"
                f"Tür: {kayit['type']}\n"
                f"Sohbet: {kayit['chat_title']}\n\n"
                f"Açıklama:\n{kayit['text']}"
            )
            msg = MIMEText(govde, "plain", "utf-8")
            msg["Subject"] = f"[Kalyora.ai Geri Bildirim] {kayit['type']}"
            msg["From"] = gonderen
            msg["To"] = alici
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=8) as server:
                server.login(gonderen, sifre)
                server.send_message(msg)
            return True, "E-posta iletildi ✅"
        except Exception:
            return False, "Gmail ile gönderilemedi (uygulama şifresi veya bağlantı kontrolü gerekebilir)."

    return False, "E-posta ayarı henüz girilmedi (yerel JSON dosyasına kaydedildi)."


def geri_bildirim_isle(tur: str, metin: str, sohbet_basligi: str) -> tuple[bool, bool, str]:
    kayit = {
        "id": str(uuid.uuid4())[:8],
        "type": tur,
        "text": metin.strip(),
        "chat_title": sohbet_basligi,
        "at": datetime.datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M:%S")
    }
    json_ok = geri_bildirim_json_kaydet(kayit)
    mail_ok, mail_not = geri_bildirim_eposta_gonder(kayit)
    st.session_state.geri_bildirim_gecmisi.insert(0, kayit)
    return json_ok, mail_ok, mail_not


def hesap_verisini_temizle(ham_hesap) -> dict:
    hesap_veri = ham_hesap if isinstance(ham_hesap, dict) else {}
    yedek_liste = hesap_veri.get("backup_emails")
    if not isinstance(yedek_liste, list):
        yedek_liste = []

    temiz_yedekler = []
    for item in yedek_liste:
        adres = str(item or "").strip()
        if adres and adres not in temiz_yedekler:
            temiz_yedekler.append(adres[:80])

    ad_soyad = str(hesap_veri.get("full_name") or "").strip()[:50]
    eposta = str(hesap_veri.get("email") or "").strip()[:80]
    if not eposta and temiz_yedekler:
        eposta = temiz_yedekler[0]

    google_url = str(hesap_veri.get("google_manage_url") or "https://myaccount.google.com/").strip()
    if not (google_url.startswith("https://") or google_url.startswith("http://")):
        google_url = "https://myaccount.google.com/"

    return {
        "full_name": ad_soyad,
        "email": eposta,
        "google_manage_url": google_url,
        "backup_emails": temiz_yedekler,
        "signed_in": bool(hesap_veri.get("signed_in", False) or ad_soyad or eposta)
    }


def bugun_tarih_anahtari() -> str:
    return datetime.datetime.now(TR_TZ).strftime("%Y-%m-%d")


def sohbet_listesini_temizle(ham_sohbetler: list) -> list:
    temiz_sohbetler = []
    for c in ham_sohbetler:
        if not isinstance(c, dict):
            continue
        kopya = dict(c)
        kopya["id"] = str(kopya.get("id") or uuid.uuid4())[:8]
        kopya.setdefault("pinned", False)
        kopya.setdefault("unread", False)
        kopya.setdefault("title", "Yeni Sohbet")
        kopya.setdefault("goal_note", "")
        kopya["goal_note"] = str(kopya.get("goal_note") or "")[:180]
        kopya.setdefault("tags", [])
        if not isinstance(kopya["tags"], list):
            kopya["tags"] = []
        kopya["tags"] = [str(t).strip() for t in kopya["tags"] if str(t).strip()]
        kopya.setdefault("updated_at", datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M"))
        mesajlar = kopya.get("messages")
        if not isinstance(mesajlar, list):
            mesajlar = []
        temiz_mesajlar = []
        for m in mesajlar:
            if not isinstance(m, dict):
                continue
            mk = dict(m)
            mk.setdefault("id", str(uuid.uuid4())[:8])
            mk.setdefault("role", "user")
            mk.setdefault("content", "")
            mk.setdefault("image_b64", None)
            mk.setdefault("image_mime", None)
            mk.setdefault("image_caption", None)
            mk.setdefault("feedback", None)
            mk.setdefault("bookmarked", False)
            mk.setdefault("sources", [])
            mk.setdefault("legal_reported", False)
            temiz_mesajlar.append(mk)
        kopya["messages"] = temiz_mesajlar
        temiz_sohbetler.append(kopya)
    return temiz_sohbetler


def yeni_sohbet_olustur(baslik="Yeni Sohbet"):
    return {
        "id": str(uuid.uuid4())[:8],
        "title": baslik,
        "goal_note": "",
        "pinned": False,
        "unread": False,
        "tags": [],
        "updated_at": datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M"),
        "messages": []
    }
def yeni_sohbete_aktar(message: dict):
    icerik = str(message.get("content") or "").strip()
    yeni = yeni_sohbet_olustur(baslik_uret(icerik or "Aktarılan Yanıt"))
    yeni["messages"].append({
        "id": str(uuid.uuid4())[:8],
        "role": "assistant",
        "content": icerik,
        "image_b64": message.get("image_b64"),
        "image_mime": message.get("image_mime"),
        "image_caption": message.get("image_caption"),
        "feedback": message.get("feedback"),
        "bookmarked": bool(message.get("bookmarked", False)),
        "sources": list(message.get("sources") or []),
        "legal_reported": False
    })
    st.session_state.chats.insert(0, yeni)
    st.session_state.active_chat_id = yeni["id"]
    verileri_kaydet()


def verileri_yukle():
    bugun = bugun_tarih_anahtari()
    if os.path.exists(VERI_DOSYASI):
        try:
            with open(VERI_DOSYASI, "r", encoding="utf-8") as f:
                veri = json.load(f)
            if isinstance(veri, dict) and isinstance(veri.get("chats"), list) and veri["chats"]:
                temiz_sohbetler = sohbet_listesini_temizle(veri["chats"])
                if temiz_sohbetler:
                    plan_degeri = veri.get("active_plan")
                    if plan_degeri not in ("plus", "pro", "ultra"):
                        plan_degeri = "pro" if veri.get("is_pro") else None
                    kota_gun = veri.get("daily_quota_date")
                    kota_adet = int(veri.get("daily_quota_used") or 0) if kota_gun == bugun else 10
                    return {
                        "chats": temiz_sohbetler,
                        "active_id": None,
                        "is_pro": bool(veri.get("is_pro", False) or plan_degeri is not None),
                        "active_plan": plan_degeri,
                        "daily_quota_date": bugun,
                        "daily_quota_used": kota_adet,
                        "account": hesap_verisini_temizle(veri.get("account"))
                    }
        except Exception:
            pass
    ilk = yeni_sohbet_olustur("Yeni Sohbet")
    return {
        "chats": [ilk],
        "active_id": None,
        "is_pro": False,
        "active_plan": None,
        "daily_quota_date": bugun,
        "daily_quota_used": 10,
        "account": hesap_verisini_temizle({})
    }


def verileri_kaydet():
    try:
        paket = {
            "chats": st.session_state.chats,
            "active_id": st.session_state.active_chat_id,
            "is_pro": bool(st.session_state.is_pro or st.session_state.active_plan in ("plus", "pro", "ultra")),
            "active_plan": st.session_state.active_plan,
            "daily_quota_date": st.session_state.get("daily_quota_date", bugun_tarih_anahtari()),
            "daily_quota_used": int(st.session_state.get("daily_quota_used", 10)),
            "account": hesap_verisini_temizle(st.session_state.get("account_profile"))
        }
        with open(VERI_DOSYASI, "w", encoding="utf-8") as f:
            json.dump(paket, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


if "chats" not in st.session_state:
    yuklenen = verileri_yukle()
    st.session_state.chats = yuklenen["chats"]
    st.session_state.active_chat_id = yuklenen["active_id"]
    st.session_state.is_pro = yuklenen["is_pro"]
    st.session_state.active_plan = yuklenen.get("active_plan")
    st.session_state.daily_quota_date = yuklenen.get("daily_quota_date", bugun_tarih_anahtari())
    st.session_state.daily_quota_used = yuklenen.get("daily_quota_used", 10)
    st.session_state.account_profile = yuklenen.get("account", hesap_verisini_temizle({}))

st.session_state.account_profile = hesap_verisini_temizle(st.session_state.get("account_profile"))

if "hesap_panel_acik" not in st.session_state:
    st.session_state.hesap_panel_acik = False

bugun_aktif = bugun_tarih_anahtari()
if st.session_state.get("daily_quota_date") != bugun_aktif:
    st.session_state.daily_quota_date = bugun_aktif
    st.session_state.daily_quota_used = 10

if "active_plan" not in st.session_state:
    st.session_state.active_plan = "pro" if st.session_state.get("is_pro") else None

if "pro_modal_acik" not in st.session_state:
    st.session_state.pro_modal_acik = False

if "odeme_adimi" not in st.session_state:
    st.session_state.odeme_adimi = 0

if "secilen_odeme_plan_id" not in st.session_state:
    st.session_state.secilen_odeme_plan_id = None

if "secilen_odeme_yontemi" not in st.session_state:
    st.session_state.secilen_odeme_yontemi = "Kart ekle"

if "odeme_gecis_bekliyor" not in st.session_state:
    st.session_state.odeme_gecis_bekliyor = False

if "ust_paylas_panel_acik" not in st.session_state:
    st.session_state.ust_paylas_panel_acik = False

if "ust_paylas_kopyalandi" not in st.session_state:
    st.session_state.ust_paylas_kopyalandi = False

if "ruh_hali_modu" not in st.session_state:
    st.session_state.ruh_hali_modu = "Normal"

if "okuma_modu_aktif" not in st.session_state:
    st.session_state.okuma_modu_aktif = False

if "favoriler_panel_acik" not in st.session_state:
    st.session_state.favoriler_panel_acik = False

if "bulmaca_panel_acik" not in st.session_state:
    st.session_state.bulmaca_panel_acik = False

if "bulmaca_index" not in st.session_state:
    st.session_state.bulmaca_index = 0

if "bulmaca_ipucu_acik" not in st.session_state:
    st.session_state.bulmaca_ipucu_acik = False

if "bulmaca_sonuc" not in st.session_state:
    st.session_state.bulmaca_sonuc = None

if "bulmaca_cozulen_idler" not in st.session_state:
    st.session_state.bulmaca_cozulen_idler = []

if "arti_araci" not in st.session_state:
    st.session_state.arti_araci = None

if "diger_yuklemeler_acik" not in st.session_state:
    st.session_state.diger_yuklemeler_acik = False

if "last_audio_id" not in st.session_state:
    st.session_state.last_audio_id = None

if "ses_panel_acik" not in st.session_state:
    st.session_state.ses_panel_acik = False

if "voice_draft_text" not in st.session_state:
    st.session_state.voice_draft_text = ""

if "pro_uyari" not in st.session_state:
    st.session_state.pro_uyari = False

if "renaming_chat_id" not in st.session_state:
    st.session_state.renaming_chat_id = None

if "tagging_chat_id" not in st.session_state:
    st.session_state.tagging_chat_id = None

if "etiket_filtre" not in st.session_state:
    st.session_state.etiket_filtre = "Tümü"

if "share_chat_id" not in st.session_state:
    st.session_state.share_chat_id = None

if "web_cache" not in st.session_state:
    st.session_state.web_cache = {}

if "cached_models" not in st.session_state:
    st.session_state.cached_models = None

if "msg_action_state" not in st.session_state:
    st.session_state.msg_action_state = {}

if "speak_text" not in st.session_state:
    st.session_state.speak_text = None

if "speak_nonce" not in st.session_state:
    st.session_state.speak_nonce = 0

if "speak_rate" not in st.session_state:
    st.session_state.speak_rate = 1.0

if "copied_msg_id" not in st.session_state:
    st.session_state.copied_msg_id = None

if "editing_msg_id" not in st.session_state:
    st.session_state.editing_msg_id = None

if "sohbet_arama_metni" not in st.session_state:
    st.session_state.sohbet_arama_metni = ""

if "secili_sablon" not in st.session_state:
    st.session_state.secili_sablon = "Standart (Şablon Yok)"

if "pending_image_payload" not in st.session_state:
    st.session_state.pending_image_payload = None

if "istatistik_panel_acik" not in st.session_state:
    st.session_state.istatistik_panel_acik = False

if "ucretli_uyari_metni" not in st.session_state:
    st.session_state.ucretli_uyari_metni = None

if "plus_rehber_acik" not in st.session_state:
    st.session_state.plus_rehber_acik = False

if "pro_rehber_acik" not in st.session_state:
    st.session_state.pro_rehber_acik = False

if "ultra_rehber_acik" not in st.session_state:
    st.session_state.ultra_rehber_acik = False

if "ultra_yedek_panel_acik" not in st.session_state:
    st.session_state.ultra_yedek_panel_acik = False

if "mola_baslangic_ts" not in st.session_state:
    st.session_state.mola_baslangic_ts = time.monotonic()

if "mola_uyari_acik" not in st.session_state:
    st.session_state.mola_uyari_acik = False

if "ayarlar_kullanim_sinirlari_acik" not in st.session_state:
    st.session_state.ayarlar_kullanim_sinirlari_acik = False

if "geri_bildirim_panel_acik" not in st.session_state:
    st.session_state.geri_bildirim_panel_acik = False

if "yardim_panel_acik" not in st.session_state:
    st.session_state.yardim_panel_acik = False

if "yardim_alt_gorunum" not in st.session_state:
    st.session_state.yardim_alt_gorunum = None

if "geri_bildirim_gecmisi" not in st.session_state:
    st.session_state.geri_bildirim_gecmisi = []

if "odak_aktif" not in st.session_state:
    st.session_state.odak_aktif = False

if "odak_bitis_ts" not in st.session_state:
    st.session_state.odak_bitis_ts = 0.0

if "odak_tamamlandi" not in st.session_state:
    st.session_state.odak_tamamlandi = False

if "hedef_not_duzenle" not in st.session_state:
    st.session_state.hedef_not_duzenle = False
def aktif_plan_derecesi() -> int:
    if st.session_state.get("active_plan") in PLAN_DERECESİ:
        return PLAN_DERECESİ[st.session_state.get("active_plan")]
    if st.session_state.get("is_pro"):
        return PLAN_DERECESİ["pro"]
    return 0


def plan_seviyesi_aktif_mi(gerekli_plan: str) -> bool:
    return aktif_plan_derecesi() >= PLAN_DERECESİ.get(gerekli_plan, 1)


def plus_aktif_mi() -> bool:
    return plan_seviyesi_aktif_mi("plus")


def pro_aktif_mi() -> bool:
    return plan_seviyesi_aktif_mi("pro")


def ultra_aktif_mi() -> bool:
    return plan_seviyesi_aktif_mi("ultra")


def ucretli_plan_aktif_mi() -> bool:
    return plus_aktif_mi()


def gunluk_kota_limiti() -> int | None:
    return KOTA_LIMITLERI.get(st.session_state.get("active_plan"))


def kota_doldu_mu() -> bool:
    limit = gunluk_kota_limiti()
    if limit is None:
        return False
    return int(st.session_state.get("daily_quota_used", 0)) >= limit


def kota_sayacini_artir():
    st.session_state.daily_quota_date = bugun_tarih_anahtari()
    st.session_state.daily_quota_used = int(st.session_state.get("daily_quota_used", 0)) + 1


def mola_suresi_doldu_mu() -> bool:
    baslangic = float(st.session_state.get("mola_baslangic_ts", time.monotonic()))
    return (time.monotonic() - baslangic) >= MOLA_ARALIGI_SANIYE


def tum_etiketleri_topla() -> list:
    bulunan = list(HAZIR_ETIKETLER)
    for c in st.session_state.chats:
        for t in (c.get("tags") or []):
            if t not in bulunan:
                bulunan.append(t)
    return bulunan


def favori_yanitlari_topla(sohbet) -> list:
    favoriler = []
    for idx_m, m in enumerate(sohbet.get("messages") or []):
        if m.get("role") == "assistant" and m.get("bookmarked"):
            favoriler.append({
                "index": idx_m,
                "message": m
            })
    return favoriler


def sohbet_paylasim_baglantisi_uret(sohbet) -> str:
    ham = f"{sohbet.get('id', '')}:{sohbet.get('title', '')}:{len(sohbet.get('messages') or [])}"
    kod = hashlib.sha256(ham.encode("utf-8")).hexdigest()[:12]
    return f"https://kalyora.ai/share/{kod}"


def sosyal_paylasim_linkleri_uret(sohbet, paylasim_url: str) -> dict:
    baslik = sohbet.get("title") or "Kalyora.ai Sohbeti"
    metin = f"{baslik} — KalyoraAI sohbeti"
    enc_url = urllib.parse.quote(paylasim_url, safe="")
    enc_text = urllib.parse.quote(metin, safe="")
    return {
        "LinkedIn": f"https://www.linkedin.com/sharing/share-offsite/?url={enc_url}",
        "Facebook": f"https://www.facebook.com/sharer/sharer.php?u={enc_url}",
        "X": f"https://twitter.com/intent/tweet?text={enc_text}&url={enc_url}",
        "Threads": f"https://www.threads.net/intent/post?text={urllib.parse.quote(f'{metin} {paylasim_url}', safe='')}",
        "Google": f"https://www.google.com/search?q={urllib.parse.quote(baslik, safe='')}",
        "Reddit": f"https://www.reddit.com/submit?url={enc_url}&title={enc_text}"
    }


def plan_aktifleştir(plan_id: str):
    st.session_state.is_pro = True
    st.session_state.active_plan = plan_id
    st.session_state.pro_uyari = False
    st.session_state.ucretli_uyari_metni = None
    verileri_kaydet()


def ucretsiz_plana_don():
    st.session_state.is_pro = False
    st.session_state.active_plan = None
    st.session_state.odeme_adimi = 0
    st.session_state.odeme_gecis_bekliyor = False
    st.session_state.secilen_odeme_plan_id = None
    st.session_state.secili_sablon = "Standart (Şablon Yok)"
    st.session_state.pop("aktif_sablon_secici_pro", None)
    st.session_state.share_chat_id = None
    st.session_state.plus_rehber_acik = False
    st.session_state.pro_rehber_acik = False
    st.session_state.ultra_rehber_acik = False
    st.session_state.ultra_yedek_panel_acik = False
    st.session_state.bulmaca_panel_acik = False
    st.session_state.favoriler_panel_acik = False
    st.session_state.ruh_hali_modu = "Normal"
    verileri_kaydet()


def ucretli_ozellik_uyarisi(ozellik_adi: str, plan_adi: str = "Plus"):
    st.session_state.ucretli_uyari_metni = (
        f"🔒 **{ozellik_adi}** {plan_adi} ve üzeri planlara özeldir. "
        "Plan seçmek için sağ üstteki **Planlar & Pro** butonunu kullanabilirsin."
    )


def dosya_metni_cikar(yuklenen_dosya, max_karakter: int = 3500) -> str:
    ad = (yuklenen_dosya.name or "").lower()
    ham_bytes = yuklenen_dosya.getvalue()

    if ad.endswith(".docx"):
        try:
            with zipfile.ZipFile(io.BytesIO(ham_bytes)) as zf:
                xml_veri = zf.read("word/document.xml")
            agac = ET.fromstring(xml_veri)
            ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
            paragraflar = []
            for p in agac.findall(".//w:p", ns):
                kelimeler = [t.text for t in p.findall(".//w:t", ns) if t.text]
                if kelimeler:
                    paragraflar.append("".join(kelimeler))
            metin = "\n".join(paragraflar).strip()
            return metin[:max_karakter] if metin else "(DOCX belgesinde okunabilir metin bulunamadı.)"
        except Exception:
            return "(DOCX belgesi okunurken bir hata oluştu.)"

    if ad.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(ham_bytes))
            sayfa_metinleri = []
            for sayfa in reader.pages:
                t = sayfa.extract_text() or ""
                if t.strip():
                    sayfa_metinleri.append(t.strip())
            metin = "\n\n".join(sayfa_metinleri).strip()
            return metin[:max_karakter] if metin else "(PDF dosyasında metin katmanı bulunamadı.)"
        except Exception:
            ham_decode = ham_bytes.decode("latin-1", errors="ignore")
            parcalar = re.findall(r"\(([^()]{4,200})\)", ham_decode)
            temiz = " ".join(p for p in parcalar if any(ch.isalpha() for ch in p))
            temiz = re.sub(r"\s+", " ", temiz).strip()
            return temiz[:max_karakter] if temiz else "(PDF metni çıkarılamadı; metin kopyalayarak yapıştırabilirsin.)"

    try:
        return ham_bytes.decode("utf-8", errors="replace")[:max_karakter]
    except Exception:
        return "(İçerik okunamadı)"


def hizli_ozet_mesaji_olustur(kaynak_adi: str, ham_icerik: str, ek_not: str = "") -> str:
    not_bolumu = f"\nEk İstek: {ek_not.strip()}" if ek_not.strip() else ""
    return (
        f"⚡ **Hızlı Özet İsteği ({kaynak_adi})**: Aşağıdaki içeriği tek seferde analiz et; "
        f"önce **Kısa Özet** (2-3 cümle), ardından **Ana Maddeler** halinde net şekilde çıkar.{not_bolumu}\n\n"
        f"```\n{ham_icerik}\n```"
    )


def tum_sohbetleri_yedek_json_olustur(secili_tema: str, secilen_mod: str, secilen_tarz: str) -> str:
    paket = {
        "platform": "KalyoraAI",
        "exported_at": datetime.datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M"),
        "active_plan": st.session_state.get("active_plan"),
        "settings": {
            "theme": secili_tema,
            "assistant_mode": secilen_mod,
            "response_style": secilen_tarz,
            "mood_mode": st.session_state.get("ruh_hali_modu", "Normal"),
            "reading_mode": bool(st.session_state.get("okuma_modu_aktif", False)),
            "template": st.session_state.secili_sablon
        },
        "total_chats": len(st.session_state.chats),
        "chats": st.session_state.chats
    }
    return json.dumps(paket, ensure_ascii=False, indent=2)


def yedekten_geri_yukle(json_metni: str, birlestir: bool = False) -> tuple[bool, str]:
    try:
        veri = json.loads(json_metni)
    except Exception:
        return False, "Geçersiz JSON dosyası. Lütfen Kalyora.ai yedeği seç."

    if isinstance(veri, dict) and isinstance(veri.get("chats"), list):
        ham_sohbetler = veri["chats"]
        ayarlar = veri.get("settings") if isinstance(veri.get("settings"), dict) else {}
    elif isinstance(veri, list):
        ham_sohbetler = veri
        ayarlar = {}
    else:
        return False, "Yedek dosyasında geçerli bir 'chats' listesi bulunamadı."

    temiz_gelenler = sohbet_listesini_temizle(ham_sohbetler)
    if not temiz_gelenler:
        return False, "Yedek dosyasında geri yüklenecek sohbet bulunamadı."

    if birlestir:
        mevcut_idler = {c["id"] for c in st.session_state.chats}
        eklenen = 0
        for item in temiz_gelenler:
            if item["id"] in mevcut_idler:
                item["id"] = str(uuid.uuid4())[:8]
            st.session_state.chats.append(item)
            eklenen += 1
        st.session_state.active_chat_id = temiz_gelenler[0]["id"]
        mesaj = f"✅ {eklenen} sohbet mevcut sohbetlerle birleştirildi."
    else:
        st.session_state.chats = temiz_gelenler
        st.session_state.active_chat_id = temiz_gelenler[0]["id"]
        mesaj = f"✅ {len(temiz_gelenler)} sohbet yedekten geri yüklendi."

    if ayarlar.get("template") in PROMPT_SABLONLARI:
        st.session_state.secili_sablon = ayarlar["template"]
    if ayarlar.get("mood_mode") in RUH_HALI_AYARLARI:
        st.session_state.ruh_hali_modu = ayarlar["mood_mode"]
    if "reading_mode" in ayarlar:
        st.session_state.okuma_modu_aktif = bool(ayarlar["reading_mode"])

    st.session_state.renaming_chat_id = None
    st.session_state.tagging_chat_id = None
    st.session_state.share_chat_id = None
    verileri_kaydet()
    return True, mesaj


def tum_sohbetleri_yedek_md_olustur() -> str:
    tarih_str = datetime.datetime.now(TR_TZ).strftime("%d.%m.%Y %H:%M")
    satirlar = ["# KalyoraAI — Tüm Sohbet Yedeği", f"*Yedekleme zamanı: {tarih_str}*", ""]
    for c in st.session_state.chats:
        etiket_ek = f" — Etiketler: {', '.join(c.get('tags') or [])}" if c.get("tags") else ""
        satirlar.append(f"## {c.get('title', 'Yeni Sohbet')} ({len(c.get('messages') or [])} mesaj){etiket_ek}")
        for m in c.get("messages") or []:
            rol = "**Sen:**" if m.get("role") == "user" else "**⚡ Kalyora.ai:**"
            satirlar.append(f"{rol} {m.get('content', '')}")
        satirlar.append("\n---\n")
    return "\n".join(satirlar)
def aktif_sohbeti_al():
    aktif_id = st.session_state.get("active_chat_id")
    if not aktif_id:
        return None
    for c in st.session_state.chats:
        if c["id"] == aktif_id:
            return c
    return None


def baslik_uret(metin: str) -> str:
    temiz = " ".join(metin.strip().split())
    if not temiz:
        return "Yeni Sohbet"
    return temiz[:44] + ("..." if len(temiz) > 44 else "")


def sohbeti_metne_cevir(sohbet) -> str:
    if not sohbet["messages"]:
        return f"Kalyora.ai Sohbet: {sohbet['title']}\n(Henüz mesaj yok)"
    satirlar = [f"Kalyora.ai Sohbet: {sohbet['title']}", "=" * 32]
    for m in sohbet["messages"]:
        rol = "Kullanıcı" if m["role"] == "user" else "Kalyora.ai"
        satirlar.append(f"{rol}: {m['content']}")
    return "\n\n".join(satirlar)


def sohbeti_markdown_cevir(sohbet) -> str:
    tarih_str = sohbet.get("updated_at") or datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
    satirlar = [f"# {sohbet['title']}", f"*Son güncelleme: {tarih_str}*", ""]
    if not sohbet["messages"]:
        satirlar.append("_Henüz mesaj yok._")
        return "\n".join(satirlar)
    for m in sohbet["messages"]:
        rol_etiket = "**Sen:**" if m["role"] == "user" else "**⚡ Kalyora.ai:**"
        satirlar.append(f"{rol_etiket}\n\n{m['content']}\n\n---")
    return "\n".join(satirlar)


def sohbeti_json_cevir(sohbet) -> str:
    paket = {
        "id": sohbet.get("id"),
        "title": sohbet.get("title"),
        "tags": sohbet.get("tags") or [],
        "updated_at": sohbet.get("updated_at"),
        "message_count": len(sohbet.get("messages") or []),
        "messages": sohbet.get("messages") or []
    }
    return json.dumps(paket, ensure_ascii=False, indent=2)


def sohbet_istatistikleri_al(sohbet) -> dict:
    mesajlar = sohbet.get("messages") or []
    kullanici_adet = sum(1 for m in mesajlar if m.get("role") == "user")
    asistan_adet = sum(1 for m in mesajlar if m.get("role") == "assistant")
    tum_metin = " ".join(str(m.get("content") or "") for m in mesajlar)
    kelime_sayisi = len(tum_metin.split()) if tum_metin.strip() else 0
    karakter_sayisi = len(tum_metin)
    return {
        "toplam_mesaj": len(mesajlar),
        "kullanici_mesaj": kullanici_adet,
        "asistan_mesaj": asistan_adet,
        "kelime_sayisi": kelime_sayisi,
        "karakter_sayisi": karakter_sayisi
    }


def tekrar_temizle(metin: str) -> str:
    if not metin:
        return metin
    temiz = re.sub(r'\b(\w+)(\s+\1){1,}\b', r'\1', metin, flags=re.IGNORECASE)
    temiz_satirlar = []
    gorulen_govdeler = set()
    for satir in temiz.splitlines():
        s = satir.strip()
        if not s:
            if temiz_satirlar and temiz_satirlar[-1] != "":
                temiz_satirlar.append("")
            continue
        govde = re.sub(r"^(\d+[\.\)]\s*|[-*•]\s*)", "", s).strip().lower()
        normalize_govde = re.sub(r"\([^)]*\)", "", govde).strip()
        if normalize_govde and normalize_govde in gorulen_govdeler:
            continue
        if normalize_govde:
            gorulen_govdeler.add(normalize_govde)
        temiz_satirlar.append(s)
    temiz = "\n".join(temiz_satirlar).strip()
    if len(temiz) > 2500:
        temiz = temiz[:2500].rstrip() + "..."
    return temiz


GUNCEL_KELIMELER = [
    "bugün", "güncel", "son dakika", "şimdi", "şu an",
    "hangi tarih", "tarih ne", "hangi gün",
    "fiyat", "dolar", "euro", "altın", "borsa",
    "maç", "puan durumu", "hava durumu", "haber", "seçim",
    "2026", "vali", "bakan", "cumhurbaşkanı", "2027", "tatil",
    "karısı", "eşi", "evli", "evlendi", "boşandı", "sevgilisi", "nişanlısı"
]

SPAM_KELIMELER = ["forex", "bahis", "kumar", "slot", "casino", "bonus", "iddaa"]


def arama_gerekli_mi(mesaj: str) -> bool:
    mesaj_kucuk = mesaj.lower().strip()
    if len(mesaj_kucuk) < 5:
        return False
    return any(kelime in mesaj_kucuk for kelime in GUNCEL_KELIMELER)


def _ddgs_sorgu_calistir(sorgu: str, max_sonuc: int = 3):
    with DDGS(timeout=3.5) as ddgs:
        sonuclar = list(ddgs.text(sorgu, region="tr-tr", max_results=max_sonuc + 2))
    if not sonuclar:
        return "", []
    satirlar = []
    kaynak_listesi = []
    for item in sonuclar:
        baslik = item.get("title", "").strip()
        ozet = item.get("body", "").strip()
        kaynak = item.get("href", "").strip()
        birlesik = f"{baslik} {ozet}".lower()
        if any(k in birlesik for k in SPAM_KELIMELER):
            continue
        ozet_kisa = ozet[:180] + ("..." if len(ozet) > 180 else "")
        satirlar.append(f"- {baslik}: {ozet_kisa} ({kaynak})")
        kaynak_listesi.append({"title": baslik or "Kaynak", "url": kaynak})
        if len(satirlar) >= max_sonuc:
            break
    return "\n".join(satirlar), kaynak_listesi


def web_ara(sorgu: str, max_sonuc: int = 3):
    anahtar = " ".join(sorgu.lower().split())
    if anahtar in st.session_state.web_cache:
        cached = st.session_state.web_cache[anahtar]
        return cached.get("ozet", ""), cached.get("sources", [])
    try:
        with ThreadPoolExecutor(max_workers=1) as havuz:
            gelecek = havuz.submit(_ddgs_sorgu_calistir, sorgu, max_sonuc)
            sonuc_metin, kaynak_listesi = gelecek.result(timeout=4.5)
        if sonuc_metin:
            st.session_state.web_cache[anahtar] = {"ozet": sonuc_metin, "sources": kaynak_listesi}
        return sonuc_metin or "", kaynak_listesi or []
    except (FuturesTimeoutError, Exception):
        return "", []


def sesi_metne_cevir(audio_file) -> str:
    try:
        audio_bytes = audio_file.getvalue()
        recognizer = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio_data = recognizer.record(source)
        return recognizer.recognize_google(audio_data, language="tr-TR")
    except sr.UnknownValueError:
        return ""
    except Exception:
        return ""


def aktif_modelleri_al(client):
    if st.session_state.cached_models:
        modeller_liste = list(st.session_state.cached_models)
    else:
        haric_kelimeler = ("whisper", "guard", "tts", "embed")
        bulunan = []
        try:
            with ThreadPoolExecutor(max_workers=1) as havuz:
                gelecek = havuz.submit(client.models.list)
                modeller = gelecek.result(timeout=3.0)
            for m in getattr(modeller, "data", []):
                mid = getattr(m, "id", "")
                if mid and not any(k in mid.lower() for k in haric_kelimeler):
                    bulunan.append(mid)
        except Exception:
            pass

        modeller_liste = bulunan or ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
        st.session_state.cached_models = modeller_liste

    if ultra_aktif_mi():
        hizli_adaylar = [m for m in modeller_liste if any(k in m.lower() for k in ("instant", "8b", "flash", "mini"))]
        diger_adaylar = [m for m in modeller_liste if m not in hizli_adaylar]
        return hizli_adaylar + diger_adaylar

    return modeller_liste
def hatayi_turkcelestir(hata_metni):
    h = str(hata_metni).lower()
    if "invalid_api_key" in h or "401" in h:
        return "⚠️ Girilen Groq API anahtarı geçersiz görünüyor. Sol menüdeki **Tema, Karakter & API** bölümünden anahtarını kontrol et."
    if "403" in h or "access denied" in h:
        return "🌐 Groq API erişimi reddedildi (403). VPN, proxy veya ağ ayarını kontrol et."
    if "rate_limit" in h or "429" in h:
        return "⏳ Çok hızlı veya çok fazla istek gönderildi. Lütfen birkaç saniye bekleyip tekrar dene."
    if "connection" in h or "timeout" in h or "getaddrinfo" in h:
        return "🌐 Groq sunucusuna bağlanırken ağ/bağlantı sorunu yaşandı. İnternet bağlantını kontrol et."
    if not hata_metni or hata_metni == "None":
        return "⚠️ API anahtarı eksik veya bağlantı kurulamadı. Sol menüdeki **Tema, Karakter & API** bölümünden Groq API anahtarını gir."
    return f"⚠️ Yanıt oluşturulurken hata oluştu: {hata_metni}"


def kuantum_yaniti_uret(
    client,
    sohbet,
    kullanıcı_sorusu: str,
    secilen_mod: str,
    secilen_tarz: str = "Dengeli",
    sablon_adi: str = "Standart (Şablon Yok)",
    gorsel_payload: dict | None = None,
    ruh_hali_adi: str = "Normal"
):
    temiz_soru = kullanıcı_sorusu.lower().replace(",", "").replace("?", "").replace("!", "").strip()
    tanitim_kelimeleri = ["kendini tanıt", "kendini kısaca tanıt", "kimsin", "sen kimsin", "ne yaparsın"]

    if not gorsel_payload and any(k in temiz_soru for k in tanitim_kelimeleri) and len(temiz_soru) < 40:
        return (
            "Merhaba! Ben **Kalyora.ai**, KalyoraAI tarafından geliştirilen yapay zeka asistanıyım. Sorularını yanıtlamak, kod yazmak ve fikir üretmek için buradayım. Sana nasıl yardımcı olabilirim? ⚡",
            []
        )

    now = datetime.datetime.now(TR_TZ)
    gunler = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
    gun_adi = gunler[now.weekday()]
    tarih_saat = f"{now.strftime('%d.%m.%Y')} ({gun_adi}) - {now.strftime('%H:%M')}"

    plus_acik = plus_aktif_mi()
    pro_acik = pro_aktif_mi()
    ultra_acik = ultra_aktif_mi()

    if secilen_mod == "Kodlama Uzmanı (Developer)":
        if plus_acik:
            mod_talimati = (
                "Sen kıdemli bir yazılım mühendisisin (Plus Gelişmiş Kodlama Modu). "
                "Kök nedeni netleştir, mimari/edge-case notu ekle, hatasız ve açıklamalı temiz kod ver."
            )
        else:
            mod_talimati = "Sen kıdemli bir yazılım mühendisisin. Temiz, hatasız ve açıklamalı kod örnekleri ver."
    elif secilen_mod == "Yaratıcı Yazar & Fikir Üretici":
        if plus_acik:
            mod_talimati = (
                "Sen yaratıcı bir stratejist ve yazarsın (Plus Gelişmiş Fikir Modu). "
                "Özgün, akıcı, farklı açılardan zenginleştirilmiş fikirler ve uygulanabilir adımlar üret."
            )
        else:
            mod_talimati = "Sen yaratıcı bir stratejist ve yazarsın. Özgün, akıcı ve ilham verici içerikler üret."
    elif secilen_mod == "Hızlı & Kısa Cevaplar":
        mod_talimati = "Lafı hiç uzatma; doğrudan, kısa ve maddeler halinde net cevap ver."
    else:
        mod_talimati = "Sorulara gerektiğinde detaylı, gerektiğinde kısa, net ve anlaşılır yanıtlar ver."

    tarz_bilgisi = dict(TARZ_AYARLARI.get(secilen_tarz, TARZ_AYARLARI["Dengeli"]) if pro_acik else TARZ_AYARLARI["Dengeli"])
    if ultra_acik:
        tarz_bilgisi["max_tokens"] = max(tarz_bilgisi["max_tokens"], 2048)

    efektif_ruh_hali = ruh_hali_adi if plus_acik else "Normal"
    ruh_bilgisi = RUH_HALI_AYARLARI.get(efektif_ruh_hali, RUH_HALI_AYARLARI["Normal"])
    if efektif_ruh_hali == "Yorgunum":
        tarz_bilgisi["max_tokens"] = min(tarz_bilgisi["max_tokens"], 650)
    elif efektif_ruh_hali == "Gaza geldim":
        tarz_bilgisi["temperature"] = min(1.0, tarz_bilgisi["temperature"] + 0.15)
    elif efektif_ruh_hali == "Kafam karışık":
        tarz_bilgisi["temperature"] = min(tarz_bilgisi["temperature"], 0.3)

    ruh_hali_satiri = f" Ruh Hali / Enerji Modu ({efektif_ruh_hali}): {ruh_bilgisi['tone_note']}" if plus_acik else ""
    sablon_talimati = PROMPT_SABLONLARI.get(sablon_adi, "") if plus_acik else ""
    sablon_satiri = f" Aktif Şablon Kuralı: {sablon_talimati}" if sablon_talimati else ""
    uzun_oturum_satiri = (
        " Uzun Oturum & Geniş Bağlam Kuralı (Pro): Sohbet geçmişindeki önceki kararları, bağlamı ve konuları tutarlı şekilde koru."
        if pro_acik else ""
    )
    ultra_guc_satiri = (
        " Ultra Tam Güç Kuralı: Karmaşık yazılım, analiz ve çok adımlı iş akışlarında adımları net sırayla kurgula, olası riskleri belirt ve en kapsamlı çözümü üret."
        if ultra_acik else ""
    )

    sistem_talimati = (
        f"Senin adın Kalyora.ai ve KalyoraAI tarafından geliştirilen bir yapay zeka asistanısın. "
        f"{mod_talimati} {tarz_bilgisi['style_note']}{ruh_hali_satiri}{sablon_satiri}{uzun_oturum_satiri}{ultra_guc_satiri} "
        f"KESİN TARİH VE SAAT BİLGİSİ: Bugün {tarih_saat}. Tarih veya gün sorulduğunda bu değeri esas al, kendi tahmin ettiğin tarihi verme. "
        f"KESİN KURALLAR: "
        f"1. Güncel web sonuçları verilmişse doğrudan onlara dayanarak net ve doğru cevap ver. "
        f"2. Emin olmadığın güncel detayları uydurma; sonuna 'doğrulanmış kaynaklara dayanmaktadır / erişemiyorum' gibi robotik veya yapay notlar ekleme, bilgiyi doğal ve akıcı şekilde sun. "
        f"3. Görsel geldiğinde görseldeki kişiyi, nesneyi, kupayı/dergiyi/yazıyı ve sahneyi doğrudan, öz ve doğal bir dille (fazla uzatmadan, net şekilde) tanımla. "
        f"4. Kullanıcı aksini istemedikçe doğal, akıcı ve düzgün bir Türkçe kullan. "
        f"5. Aynı kelimeyi, ekleri, liste maddesini veya cümleyi asla tekrarlama. "
        f"6. Yanıtlarda asla <br> veya benzeri HTML etiketleri kullanma."
    )

    sistem_mesaji = {"role": "system", "content": sistem_talimati}

    gonderilecek_icerik = kullanıcı_sorusu
    bulunan_kaynaklar = []
    if not gorsel_payload and arama_gerekli_mi(kullanıcı_sorusu):
        arama_adeti = 6 if ultra_acik else (5 if pro_acik else 3)
        with st.spinner("Hızlı web araması yapılıyor..." if not pro_acik else "Kaynak sentezi için web araması yapılıyor..."):
            web_ozeti, bulunan_kaynaklar = web_ara(kullanıcı_sorusu, max_sonuc=arama_adeti)
        if web_ozeti:
            sentez_notu = (
                "Birden fazla kaynağı bir araya getirip çelişen veya tamamlayıcı noktaları sentezleyerek detaylı ve net bir yanıt ver. "
                if pro_acik else
                "Bu sonuçlara dayanarak net, doğal ve doğrudan bir yanıt ver. "
            )
            gonderilecek_icerik = (
                f"Kullanıcı sorusu: {kullanıcı_sorusu}\n\n"
                f"Güncel Web Sonuçları:\n{web_ozeti}\n\n"
                f"Hatırlatma: Sistem tarihi {tarih_saat} olarak ayarlıdır. "
                f"{sentez_notu}HTML etiketi kullanma."
            )

    mevcut_mesajlar = (sohbet or {}).get("messages") or []
    gecmis_limit = -40 if ultra_acik else (-24 if pro_acik else -11)
    gecmis_mesajlar = []
    for m in mevcut_mesajlar[gecmis_limit:]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            gecmis_mesajlar.append({"role": m["role"], "content": m["content"]})

    denenecek_modeller = aktif_modelleri_al(client)

    cevap = None
    son_hata = None
    with st.spinner("Kalyora Ultra yanıtlıyor..." if ultra_acik else "Kalyora.ai yanıtlıyor..."):
        if gorsel_payload:
            oncelikli_vision = [
                "qwen/qwen3.8-27b",
                "meta-llama/llama-4-maverick-17b-128e-instruct",
                "meta-llama/llama-4-scout-17b-16e-instruct"
            ]
            bulunan_vision = [
                mid for mid in denenecek_modeller
                if any(k in mid.lower() for k in ("vision", "maverick", "scout", "qwen3.8", "vl"))
            ]
            vision_adaylari = []
            for m_id in oncelikli_vision + bulunan_vision:
                if m_id and m_id not in vision_adaylari:
                    vision_adaylari.append(m_id)

            soru_metni_gorsel = (
                gorsel_payload.get("question")
                or kullanıcı_sorusu
                or "Bu görseldeki kişiyi ve sahneyi net, kısa ve doğal bir cümleyle tanımla."
            )
            multimodal_user_msg = {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"İstek: {soru_metni_gorsel}\n"
                            f"Görseldeki kişiyi (adını) ve önemli detayı/kupayı kısa, net ve akıcı şekilde söyle."
                        )
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{gorsel_payload.get('mime', 'image/jpeg')};base64,{gorsel_payload.get('b64', '')}"
                        }
                    }
                ]
            }
            for vm in vision_adaylari:
                try:
                    response = client.chat.completions.create(
                        model=vm,
                        messages=[sistem_mesaji] + gecmis_mesajlar + [multimodal_user_msg],
                        temperature=tarz_bilgisi["temperature"],
                        max_tokens=min(tarz_bilgisi["max_tokens"], 512)
                    )
                    cevap = response.choices[0].message.content
                    if cevap:
                        cevap = cevap.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
                        cevap = tekrar_temizle(cevap)
                        break
                except Exception as e:
                    son_hata = e

            if not cevap:
                cevap = (
                    "Görsel dosyası sohbete eklendi ancak şu an aktif olan modellerde doğrudan görüntü analizi çalıştırılamadı; "
                    "bu yüzden görselin içeriğini uydurmuyorum. İstersen görselde ne olduğunu veya içindeki yazıyı buraya yazabilirsin, hemen yardımcı olayım!"
                )
        else:
            gecmis_mesajlar.append({"role": "user", "content": gonderilecek_icerik})
            for m in denenecek_modeller:
                try:
                    response = client.chat.completions.create(
                        model=m,
                        messages=[sistem_mesaji] + gecmis_mesajlar,
                        temperature=tarz_bilgisi["temperature"],
                        max_tokens=tarz_bilgisi["max_tokens"]
                    )
                    cevap = response.choices[0].message.content
                    if cevap:
                        cevap = cevap.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
                        cevap = tekrar_temizle(cevap)
                        break
                except Exception as e:
                    son_hata = e

    if not cevap:
        return hatayi_turkcelestir(son_hata), []
    return cevap, bulunan_kaynaklar


def odeme_akisi_bileseni_ciz(key_prefix: str, plan_aktif: bool):
    if st.session_state.get("odeme_adimi", 0) == 0:
        st.session_state.odeme_gecis_bekliyor = False
        if "secili_para_birimi" not in st.session_state:
            st.session_state.secili_para_birimi = "TRY"

        secili_para_birimi = st.selectbox(
            "Para Birimi",
            options=["TRY", "USD", "EUR"],
            index=["TRY", "USD", "EUR"].index(st.session_state.secili_para_birimi),
            format_func=lambda pb: f"{pb} {PARA_BIRIMI_SEMBOL.get(pb, '')}",
            key=f"para_birimi_secici_{key_prefix}",
        )
        st.session_state.secili_para_birimi = secili_para_birimi
        plan_cols = st.columns(len(PLANLAR_AYARI), gap="medium")
        for idx_p, plan in enumerate(PLANLAR_AYARI):
            secili_mi = (plan_aktif and st.session_state.active_plan == plan["id"])
            with plan_cols[idx_p]:
                ozellik_html = "".join(
                    f"<li><span>✓</span><span>{html.escape(feat)}</span></li>"
                    for feat in plan["features"]
                )
                fiyat_metni = plan_fiyat_metni(plan["id"], secili_para_birimi)
                card_cls = "kuantum-pro-card active-plan" if secili_mi else "kuantum-pro-card"
                st.markdown(
                    f"""
                    <div class="{card_cls}">
                        <div>
                            <div class="kuantum-plan-badge">{html.escape(plan['badge'])}</div>
                            <div class="kuantum-plan-title">⚡ {html.escape(plan['name'])}</div>
                            <div class="kuantum-plan-storage">☁️ {html.escape(plan['storage'])}</div>
                            <div class="kuantum-plan-price">{html.escape(fiyat_metni)}<span>{html.escape(plan['period'])}</span></div>
                            <ul class="kuantum-plan-features">{ozellik_html}</ul>
                        </div>
                        <div class="kuantum-plan-ideal">{html.escape(plan['ideal_for'])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                btn_label = "✅ Aktif Plan" if secili_mi else f"{plan['name']} Seç"
                if st.button(btn_label, key=f"select_plan_{key_prefix}_{plan['id']}", use_container_width=True):
                    pass

        if plan_aktif:
            if st.button("Ücretsiz Plana Dön", key=f"downgrade_free_plan_{key_prefix}"):
                ucretsiz_plana_don()
                st.rerun()

    elif st.session_state.get("odeme_adimi") == 1:
        with st.container(key=f"kuantum_adim_kutu_1_{key_prefix}"):
            st.markdown("### Bu Yer Yakında Aktif Edilecektir.")
            st.markdown(
                "Plan ve abonelik sistemi yakında aktif edilecektir."
            )
            if st.button("Tamam", key=f"step1_accept_{key_prefix}", use_container_width=True, type="primary"):
                st.session_state.pro_modal_acik = False
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                st.session_state.odeme_adimi = 0
                st.session_state.odeme_gecis_bekliyor = False
                st.session_state.secilen_odeme_plan_id = None
                st.rerun()

    else:
        st.session_state.odeme_adimi = 0
        st.session_state.odeme_gecis_bekliyor = False
        st.session_state.secilen_odeme_plan_id = None
with st.sidebar:
    st.markdown("## ⚡ Kalyora.ai")

    if st.button("➕ Yeni Sohbet", key="new_chat_btn", use_container_width=True, type="primary"):
        yeni = yeni_sohbet_olustur("Yeni Sohbet")
        st.session_state.chats.insert(0, yeni)
        st.session_state.active_chat_id = yeni["id"]
        st.session_state.renaming_chat_id = None
        st.session_state.tagging_chat_id = None
        st.session_state.share_chat_id = None
        st.session_state.arti_araci = None
        st.session_state.diger_yuklemeler_acik = False
        st.session_state.pending_image_payload = None
        st.session_state.voice_draft_text = ""
        verileri_kaydet()
        st.rerun()

    st.text_input(
        "Sohbet ara",
        placeholder="🔍 Sohbetlerde ara...",
        key="sohbet_arama_metni",
        label_visibility="collapsed"
    )

    with st.expander("🎨 Tema, Karakter & API", expanded=False):
        tema_secenekleri = ["Koyu Lacivert", "Zümrüt Gece", "Mor Nebula"]
        if plus_aktif_mi():
            tema_secenekleri.extend(["Gün Batımı", "Kuzey Işığı"])
        if ultra_aktif_mi():
            tema_secenekleri.extend(["Altın İmparatorluk", "Kuantum Kristal"])

        tema = st.selectbox("Tema", tema_secenekleri, key="secili_tema")

        mod_secenekleri = [
            "Genel Asistan",
            "Kodlama Uzmanı (Developer)",
            "Yaratıcı Yazar & Fikir Üretici",
            "Hızlı & Kısa Cevaplar"
        ]
        if plus_aktif_mi():
            mod_secenekleri.append("⚡ Plus Odak & Analiz Modu")
        if pro_aktif_mi():
            mod_secenekleri.append("👑 Pro Strateji & Derin Mimari")
        if ultra_aktif_mi():
            mod_secenekleri.append("💎 Ultra Tam Güç & Ar-Ge")

        mod = st.selectbox("Asistan Karakteri", mod_secenekleri, key="secilen_mod")

        if pro_aktif_mi():
            tarz = st.selectbox(
                "Yanıt Tarzı",
                ["Dengeli", "Yaratıcı", "Kesin"],
                key="secilen_tarz"
            )
        else:
            tarz = "Dengeli"
            st.caption("🔒 Yanıt Tarzı (Dengeli / Yaratıcı / Kesin) Pro plan ve üzerindedir.")

        groq_key_input = st.text_input(
            "Groq API Anahtarı (İsteğe Bağlı)",
            value=st.session_state.get("custom_groq_key", ""),
            type="password",
            placeholder="gsk_...",
            help="Boş bırakılırsa sistem/ortam değişkenindeki anahtar kullanılır."
        )
        st.session_state.custom_groq_key = groq_key_input.strip()
        st.divider()

    etiket_secenekleri = ["Tümü"] + tum_etiketleri_topla()
    secili_etiket_filtre = st.selectbox(
        "Etiket Filtresi",
        etiket_secenekleri,
        index=etiket_secenekleri.index(st.session_state.etiket_filtre)
        if st.session_state.etiket_filtre in etiket_secenekleri else 0,
        key="etiket_filtre_secici",
        label_visibility="collapsed"
    )
    st.session_state.etiket_filtre = secili_etiket_filtre

    arama_q = (st.session_state.get("sohbet_arama_metni") or "").strip().lower()
    filtrelenmis_sohbetler = []
    for c in st.session_state.chats:
        if secili_etiket_filtre != "Tümü" and secili_etiket_filtre not in (c.get("tags") or []):
            continue
        if arama_q:
            baslik_eslesme = arama_q in str(c.get("title") or "").lower()
            mesaj_eslesme = any(
                arama_q in str(m.get("content") or "").lower()
                for m in (c.get("messages") or [])
            )
            if not (baslik_eslesme or mesaj_eslesme):
                continue
        filtrelenmis_sohbetler.append(c)

    sabitli_sohbetler = [c for c in filtrelenmis_sohbetler if c.get("pinned")]
    normal_sohbetler = [c for c in filtrelenmis_sohbetler if not c.get("pinned")]
    sirali_sohbetler = sabitli_sohbetler + normal_sohbetler

    if not sirali_sohbetler:
        st.caption("Eşleşen sohbet bulunamadı.")
    else:
        for sohbet in sirali_sohbetler:
            sid = sohbet["id"]
            aktif_mi = (sid == st.session_state.active_chat_id)
            pin_ikon = "📌 " if sohbet.get("pinned") else ""
            okunmadi_ikon = "🔵 " if sohbet.get("unread") else ""
            etiket_on_ek = f"[{sohbet['tags'][0]}] " if sohbet.get("tags") else ""
            baslik_metni = f"{pin_ikon}{okunmadi_ikon}{etiket_on_ek}{sohbet['title']}"

            col_chat, col_menu = st.columns([8.3, 1.7], gap="small")
            with col_chat:
                if st.button(
                    baslik_metni,
                    key=f"open_chat_{sid}",
                    use_container_width=True,
                    type="primary" if aktif_mi else "secondary"
                ):
                    st.session_state.active_chat_id = sid
                    sohbet["unread"] = False
                    st.session_state.renaming_chat_id = None
                    st.session_state.tagging_chat_id = None
                    verileri_kaydet()
                    st.rerun()

            with col_menu:
                with st.popover("⋮", use_container_width=True):
                    if st.button("✏️ Yeniden Adlandır", key=f"rename_btn_{sid}", use_container_width=True):
                        st.session_state.renaming_chat_id = sid
                        st.rerun()

                    pin_etiketi = "📌 Sabitlemeyi Kaldır" if sohbet.get("pinned") else "📌 Sabitle"
                    if st.button(pin_etiketi, key=f"pin_btn_{sid}", use_container_width=True):
                        if not sohbet.get("pinned"):
                            sabitli_sayisi = sum(1 for x in st.session_state.chats if x.get("pinned"))
                            if not ucretli_plan_aktif_mi() and sabitli_sayisi >= MAX_UCRETSIZ_SABITLEME:
                                ucretli_ozellik_uyarisi("Sınırsız Sohbet Sabitleme", "Plus")
                                st.rerun()
                        sohbet["pinned"] = not sohbet.get("pinned", False)
                        verileri_kaydet()
                        st.rerun()

                    okundu_etiketi = "✓ Okundu İşaretle" if sohbet.get("unread") else "🔵 Okunmadı İşaretle"
                    if st.button(okundu_etiketi, key=f"unread_btn_{sid}", use_container_width=True):
                        sohbet["unread"] = not sohbet.get("unread", False)
                        verileri_kaydet()
                        st.rerun()

                    if st.button("🏷️ Etiketle", key=f"tag_btn_{sid}", use_container_width=True):
                        st.session_state.tagging_chat_id = None if st.session_state.tagging_chat_id == sid else sid
                        st.rerun()

                    if st.button("🔗 Paylaş", key=f"share_btn_{sid}", use_container_width=True):
                        if not pro_aktif_mi():
                            ucretli_ozellik_uyarisi("Sohbet Paylaşımı", "Pro")
                        else:
                            st.session_state.share_chat_id = sid
                        st.rerun()

                    if st.button("🗑️ Sil", key=f"del_btn_{sid}", use_container_width=True):
                        st.session_state.chats = [x for x in st.session_state.chats if x["id"] != sid]
                        if st.session_state.active_chat_id == sid:
                            st.session_state.active_chat_id = (
                                st.session_state.chats[0]["id"] if st.session_state.chats else None
                            )
                        verileri_kaydet()
                        st.rerun()

            if st.session_state.renaming_chat_id == sid:
                yeni_ad = st.text_input(
                    "Yeni sohbet adı",
                    value=sohbet["title"],
                    key=f"rename_input_{sid}",
                    label_visibility="collapsed"
                )
                r_col1, r_col2 = st.columns(2)
                with r_col1:
                    if st.button("Kaydet", key=f"rename_save_{sid}", use_container_width=True):
                        sohbet["title"] = baslik_uret(yeni_ad or "Yeni Sohbet")
                        st.session_state.renaming_chat_id = None
                        verileri_kaydet()
                        st.rerun()
                with r_col2:
                    if st.button("İptal", key=f"rename_cancel_{sid}", use_container_width=True):
                        st.session_state.renaming_chat_id = None
                        st.rerun()

            if st.session_state.tagging_chat_id == sid:
                mevcut_etiketler = sohbet.get("tags") or []
                secilen_etiketler = st.multiselect(
                    "Sohbet etiketleri",
                    options=tum_etiketleri_topla(),
                    default=mevcut_etiketler,
                    key=f"tag_ms_{sid}",
                    label_visibility="collapsed"
                )
                ozel_etiket = st.text_input(
                    "Yeni etiket ekle",
                    placeholder="Örn: Proje",
                    key=f"tag_custom_{sid}",
                    label_visibility="collapsed"
                )
                t_col1, t_col2 = st.columns(2)
                with t_col1:
                    if st.button("Uygula", key=f"tag_save_{sid}", use_container_width=True):
                        guncel = list(secilen_etiketler)
                        if ozel_etiket and ozel_etiket.strip():
                            temiz_e = ozel_etiket.strip()[:20]
                            if temiz_e not in guncel:
                                guncel.append(temiz_e)
                        sohbet["tags"] = guncel
                        st.session_state.tagging_chat_id = None
                        verileri_kaydet()
                        st.rerun()
                with t_col2:
                    if st.button("Kapat", key=f"tag_close_{sid}", use_container_width=True):
                        st.session_state.tagging_chat_id = None
                        st.rerun()
                        st.divider()

    hesap_veri = hesap_verisini_temizle(st.session_state.get("account_profile"))
    hesap_etiketi = hesap_veri["full_name"] or hesap_veri["email"] or "Hesabım"
    if st.button(f"👤 {hesap_etiketi}", key="sidebar_account_btn", use_container_width=True):
        st.session_state.hesap_panel_acik = not st.session_state.hesap_panel_acik
        st.rerun()

    if st.button("⚙️ Ayarlar", key="sidebar_settings_btn", use_container_width=True):
        st.session_state.ayarlar_kullanim_sinirlari_acik = not st.session_state.ayarlar_kullanim_sinirlari_acik
        st.rerun()

    if st.button("❓ Yardım", key="sidebar_help_btn", use_container_width=True):
        st.session_state.yardim_panel_acik = not st.session_state.yardim_panel_acik
        st.session_state.yardim_alt_gorunum = None
        st.rerun()

    if st.button("🚪 Çıkış Yap", key="sidebar_logout_btn", use_container_width=True):
        st.session_state.account_profile = hesap_verisini_temizle({
            "full_name": "",
            "email": "",
            "google_manage_url": hesap_veri.get("google_manage_url", "https://myaccount.google.com/"),
            "backup_emails": hesap_veri.get("backup_emails", []),
            "signed_in": False
        })
        st.session_state.hesap_panel_acik = False
        verileri_kaydet()
        st.rerun()
aktif_plan_durumu = ucretli_plan_aktif_mi()
aktif_plan_adi = st.session_state.get("active_plan")
aktif_ruh_hali = st.session_state.get("ruh_hali_modu", "Normal") if plus_aktif_mi() else "Normal"
ruh_ayari = RUH_HALI_AYARLARI.get(aktif_ruh_hali, RUH_HALI_AYARLARI["Normal"])
okuma_modu = bool(st.session_state.get("okuma_modu_aktif", False))

tema_paletleri = {
    "Koyu Lacivert": {
        "bg_grad": "radial-gradient(circle at 15% 15%, #132238 0%, #090d16 55%, #05070c 100%)",
        "sidebar_grad": "linear-gradient(180deg, #0c1322 0%, #080c14 100%)",
        "accent": "#2dd4bf",
        "accent_soft": "rgba(45, 212, 191, 0.14)",
        "border": "rgba(148, 163, 184, 0.16)",
        "card_bg": "rgba(15, 23, 42, 0.72)",
        "text_main": "#f1f5f9",
        "text_muted": "#94a3b8",
        "btn_grad": "linear-gradient(90deg, #0d9488, #2563eb)",
        "user_bubble": "linear-gradient(135deg, rgba(20, 184, 166, 0.22), rgba(37, 99, 235, 0.20))",
        "ai_bubble": "rgba(15, 23, 42, 0.78)"
    },
    "Zümrüt Gece": {
        "bg_grad": "radial-gradient(circle at 20% 10%, #0f2922 0%, #071310 58%, #040908 100%)",
        "sidebar_grad": "linear-gradient(180deg, #091a15 0%, #050e0b 100%)",
        "accent": "#34d399",
        "accent_soft": "rgba(52, 211, 153, 0.14)",
        "border": "rgba(110, 231, 183, 0.16)",
        "card_bg": "rgba(6, 24, 19, 0.74)",
        "text_main": "#ecfdf5",
        "text_muted": "#86efac",
        "btn_grad": "linear-gradient(90deg, #059669, #0d9488)",
        "user_bubble": "linear-gradient(135deg, rgba(16, 185, 129, 0.24), rgba(13, 148, 136, 0.20))",
        "ai_bubble": "rgba(6, 24, 19, 0.80)"
    },
    "Mor Nebula": {
        "bg_grad": "radial-gradient(circle at 18% 12%, #24143b 0%, #10091c 56%, #08040f 100%)",
        "sidebar_grad": "linear-gradient(180deg, #160c26 0%, #0c0614 100%)",
        "accent": "#c084fc",
        "accent_soft": "rgba(192, 132, 252, 0.15)",
        "border": "rgba(216, 180, 254, 0.18)",
        "card_bg": "rgba(24, 13, 43, 0.74)",
        "text_main": "#faf5ff",
        "text_muted": "#d8b4fe",
        "btn_grad": "linear-gradient(90deg, #9333ea, #db2777)",
        "user_bubble": "linear-gradient(135deg, rgba(147, 51, 234, 0.25), rgba(219, 39, 119, 0.20))",
        "ai_bubble": "rgba(24, 13, 43, 0.80)"
    },
    "Gün Batımı": {
        "bg_grad": "radial-gradient(circle at 18% 14%, #3b1912 0%, #1c0c0b 58%, #0c0505 100%)",
        "sidebar_grad": "linear-gradient(180deg, #24100d 0%, #120706 100%)",
        "accent": "#fb923c",
        "accent_soft": "rgba(251, 146, 60, 0.16)",
        "border": "rgba(253, 186, 116, 0.2)",
        "card_bg": "rgba(38, 17, 13, 0.76)",
        "text_main": "#fff7ed",
        "text_muted": "#fdba74",
        "btn_grad": "linear-gradient(90deg, #ea580c, #e11d48)",
        "user_bubble": "linear-gradient(135deg, rgba(234, 88, 12, 0.25), rgba(225, 29, 72, 0.20))",
        "ai_bubble": "rgba(38, 17, 13, 0.82)"
    },
    "Kuzey Işığı": {
        "bg_grad": "radial-gradient(circle at 18% 12%, #0e2a38 0%, #081524 58%, #040912 100%)",
        "sidebar_grad": "linear-gradient(180deg, #091a29 0%, #050d17 100%)",
        "accent": "#38bdf8",
        "accent_soft": "rgba(56, 189, 248, 0.16)",
        "border": "rgba(125, 211, 252, 0.2)",
        "card_bg": "rgba(9, 25, 42, 0.76)",
        "text_main": "#f0f9ff",
        "text_muted": "#7dd3fc",
        "btn_grad": "linear-gradient(90deg, #0284c7, #10b981)",
        "user_bubble": "linear-gradient(135deg, rgba(2, 132, 199, 0.25), rgba(16, 185, 129, 0.20))",
        "ai_bubble": "rgba(9, 25, 42, 0.82)"
    },
    "Altın İmparatorluk": {
        "bg_grad": "radial-gradient(circle at 18% 12%, #332409 0%, #171105 58%, #0a0702 100%)",
        "sidebar_grad": "linear-gradient(180deg, #1f1606 0%, #0f0b03 100%)",
        "accent": "#facc15",
        "accent_soft": "rgba(250, 204, 21, 0.16)",
        "border": "rgba(253, 224, 71, 0.24)",
        "card_bg": "rgba(33, 24, 8, 0.78)",
        "text_main": "#fefce8",
        "text_muted": "#fde047",
        "btn_grad": "linear-gradient(90deg, #ca8a04, #ea580c)",
        "user_bubble": "linear-gradient(135deg, rgba(202, 138, 4, 0.26), rgba(234, 88, 12, 0.20))",
        "ai_bubble": "rgba(33, 24, 8, 0.84)"
    },
    "Kuantum Kristal": {
        "bg_grad": "radial-gradient(circle at 18% 12%, #112a36 0%, #091322 58%, #040811 100%)",
        "sidebar_grad": "linear-gradient(180deg, #0b1829 0%, #060c17 100%)",
        "accent": "#22d3ee",
        "accent_soft": "rgba(34, 211, 238, 0.16)",
        "border": "rgba(103, 232, 249, 0.22)",
        "card_bg": "rgba(10, 24, 40, 0.78)",
        "text_main": "#ecfeff",
        "text_muted": "#67e8f9",
        "btn_grad": "linear-gradient(90deg, #06b6d4, #8b5cf6)",
        "user_bubble": "linear-gradient(135deg, rgba(6, 182, 212, 0.25), rgba(139, 92, 246, 0.22))",
        "ai_bubble": "rgba(10, 24, 40, 0.84)"
    }
}

palet = dict(tema_paletleri.get(tema, tema_paletleri["Koyu Lacivert"]))
if aktif_ruh_hali != "Normal":
    palet["accent"] = ruh_ayari["accent"]
    palet["accent_soft"] = ruh_ayari["glow"]
    palet["btn_grad"] = ruh_ayari["btn_bg"]

okuma_font_size = "1.05rem" if okuma_modu else "0.96rem"
okuma_line_height = "1.82" if okuma_modu else "1.58"
okuma_max_width = "54rem" if okuma_modu else "50rem"
okuma_chat_bg = "rgba(20, 27, 41, 0.86)" if okuma_modu else palet["ai_bubble"]
st.markdown(
    f"""
    <style>
    [data-testid="stAppDeployButton"], #MainMenu, footer {{display: none !important;}}

    html, body, [data-testid="stAppViewContainer"], .main, section[data-testid="stMain"] {{
        background: {palet["bg_grad"]} !important;
        color: {palet["text_main"]} !important;
        max-width: 100vw !important;
        overflow-x: hidden !important;
        box-sizing: border-box !important;
    }}

    section[data-testid="stSidebar"] {{
        background: {palet["sidebar_grad"]} !important;
        border-right: 1px solid {palet["border"]} !important;
        width: 22rem !important;
        max-width: 85vw !important;
        min-width: 0 !important;
    }}

    section[data-testid="stSidebar"] .block-container {{
        padding-top: 0.9rem !important;
        padding-bottom: 1rem !important;
        padding-left: 0.85rem !important;
        padding-right: 0.85rem !important;
    }}

    section[data-testid="stSidebar"] div[data-testid="stVerticalBlock"] {{
        gap: 0.35rem !important;
    }}

    .main .block-container {{
        max-width: {okuma_max_width} !important;
        padding: 0.9rem 1rem 2.5rem 1rem !important;
        margin: 0 auto !important;
        box-sizing: border-box !important;
    }}

    @media (max-width: 768px) {{
        .main .block-container {{
            max-width: 100% !important;
            padding: 0.5rem 0.55rem 1.6rem 0.55rem !important;
        }}
        h1 {{font-size: 1.85rem !important; word-wrap: break-word !important;}}

        /* Sol menü: sohbet başlığı ve ⋮ yan yana, ⋮ sağa taşmasın */
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] {{
            display: flex !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 0.3rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child {{
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:last-child {{
            flex: 0 0 2.6rem !important;
            width: 2.6rem !important;
            min-width: 2.6rem !important;
            max-width: 2.6rem !important;
        }}

        /* Ana ekran araç satırı tek sırada kalsın */
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] {{
            display: flex !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 0.22rem !important;
        }}
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
            flex: 1 1 0 !important;
            min-width: 0 !important;
        }}
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(1) {{
            flex: 1.7 1 0 !important;
        }}
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(2) {{
            flex: 1.4 1 0 !important;
        }}
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(n+3) {{
            flex: 0 0 2.35rem !important;
            width: 2.35rem !important;
            min-width: 2.35rem !important;
            max-width: 2.35rem !important;
        }}

        /* Giriş ve + Araçlar satırları yan yana */
        div[class*="st-key-kuantum_tek_kutu"] [data-testid="stHorizontalBlock"],
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] [data-testid="stHorizontalBlock"],
        div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] {{
            display: flex !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 0.35rem !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child,
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child {{
            flex: 1 1 auto !important;
            min-width: 0 !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:last-child,
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:last-child {{
            flex: 0 0 3.1rem !important;
            width: 3.1rem !important;
        }}
        div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child {{
            flex: 0 0 7.5rem !important;
            width: 7.5rem !important;
        }}
        div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:last-child {{
            flex: 1 1 0 !important;
            min-width: 0 !important;
        }}
    }}

    div[data-testid="stPopover"] button svg,
    div[data-testid="stPopover"] button [data-testid="stIconMaterial"] {{
        display: none !important;
    }}

    div[data-testid="stChatMessage"] {{
        background: {okuma_chat_bg} !important;
        border: 1px solid {palet["border"]} !important;
        border-radius: 14px !important;
        padding: 0.65rem 0.85rem !important;
        font-size: {okuma_font_size} !important;
        line-height: {okuma_line_height} !important;
    }}

    .stButton > button[kind="primary"] {{
        background: {palet["btn_grad"]} !important;
        color: #ffffff !important;
        border: none !important;
        font-weight: 600 !important;
    }}
    </style>
    """,
    unsafe_allow_html=True,
 )

if mola_suresi_doldu_mu() and not st.session_state.get("mola_uyari_acik"):
    st.session_state.mola_uyari_acik = True

if st.session_state.get("mola_uyari_acik"):
    with st.container(key="kuantum_mola_uyarisi"):
        st.warning(
            f"☕ **{MOLA_ARALIGI_DAKIKA} dakika oldu!** Kısa bir göz dinlendirme ve su molası vermeye ne dersin?"
        )
        m_col1, m_col2 = st.columns([1, 1], gap="small")
        with m_col1:
            if st.button("Mola Verdim (Sayacı Sıfırla)", key="mola_sifirla_btn", use_container_width=True, type="primary"):
                st.session_state.mola_baslangic_ts = time.monotonic()
                st.session_state.mola_uyari_acik = False
                st.rerun()
        with m_col2:
            if st.button("Şimdi Değil", key="mola_ertele_btn", use_container_width=True):
                st.session_state.mola_baslangic_ts = time.monotonic()
                st.session_state.mola_uyari_acik = False
                st.rerun()

if st.session_state.get("ucretli_uyari_metni"):
    st.warning(st.session_state.ucretli_uyari_metni)
    if st.button("Uyarıyı Kapat", key="ucretli_uyari_kapat_btn"):
        st.session_state.ucretli_uyari_metni = None
        st.rerun()

ust_sol, ust_sag = st.columns([6.2, 3.8], gap="small")
with ust_sol:
    st.markdown("# ⚡ Kalyora.ai")
    st.caption(
        f"Aktif Mod: **{mod}** • Tarz: **{tarz}** • Enerji: **{ruh_ayari['badge']}**"
        + (" • 📖 Okuma Modu" if okuma_modu else "")
    )

with ust_sag:
    ust_btn1, ust_btn2 = st.columns(2, gap="small")
    with ust_btn1:
        plan_btn_etiket = (
            "💎 Ultra Aktif" if ultra_aktif_mi()
            else ("👑 Pro Aktif" if pro_aktif_mi() else ("⚡ Plus Aktif" if plus_aktif_mi() else "✨ Planlar & Pro"))
        )
        if st.button(plan_btn_etiket, key="top_pro_btn", use_container_width=True, type="primary"):
            st.session_state.pro_modal_acik = not st.session_state.pro_modal_acik
            st.session_state.odeme_adimi = 0
            st.session_state.odeme_gecis_bekliyor = False
            st.rerun()

    with ust_btn2:
        if st.button("📤 Paylaş", key="top_share_btn", use_container_width=True):
            st.session_state.ust_paylas_panel_acik = not st.session_state.ust_paylas_panel_acik
            st.session_state.ust_paylas_kopyalandi = False
            st.rerun()
aktif_sohbet = aktif_sohbeti_al()

if st.session_state.get("pro_modal_acik"):
    with st.container(key="kuantum_pro_modal"):
        st.markdown("### ✨ Kalyora Planlar & Pro")
        odeme_akisi_bileseni_ciz("modal", aktif_plan_durumu)
        if st.button("Kapat", key="close_pro_modal_btn"):
            st.session_state.pro_modal_acik = False
            st.session_state.odeme_adimi = 0
            st.session_state.odeme_gecis_bekliyor = False
            st.rerun()

if st.session_state.get("ust_paylas_panel_acik"):
    with st.container(key="kuantum_ust_paylas_panel"):
        st.markdown("### 📤 Sohbeti Paylaş & Dışa Aktar")
        if aktif_sohbet:
            paylas_url = sohbet_paylasim_baglantisi_uret(aktif_sohbet)
            st.code(paylas_url, language=None)
            p_col1, p_col2, p_col3 = st.columns(3, gap="small")
            with p_col1:
                st.download_button(
                    "📄 .TXT İndir",
                    data=sohbeti_metne_cevir(aktif_sohbet).encode("utf-8"),
                    file_name=f"{aktif_sohbet['title'][:30] or 'sohbet'}.txt",
                    mime="text/plain",
                    key="top_dl_txt",
                    use_container_width=True
                )
            with p_col2:
                st.download_button(
                    "📝 .MD İndir",
                    data=sohbeti_markdown_cevir(aktif_sohbet).encode("utf-8"),
                    file_name=f"{aktif_sohbet['title'][:30] or 'sohbet'}.md",
                    mime="text/markdown",
                    key="top_dl_md",
                    use_container_width=True
                )
            with p_col3:
                st.download_button(
                    "🗂️ .JSON İndir",
                    data=sohbeti_json_cevir(aktif_sohbet).encode("utf-8"),
                    file_name=f"{aktif_sohbet['title'][:30] or 'sohbet'}.json",
                    mime="application/json",
                    key="top_dl_json",
                    use_container_width=True
                )
        else:
            st.info("Önce açık bir sohbet seç veya yeni bir sohbet başlat.")
        if st.button("Paylaşım Panelini Kapat", key="close_top_share_btn"):
            st.session_state.ust_paylas_panel_acik = False
            st.rerun()

if st.session_state.get("hesap_panel_acik"):
    with st.container(key="kuantum_hesap_panel"):
        st.markdown("### 👤 Hesap Bilgileri")
        hesap_guncel = hesap_verisini_temizle(st.session_state.get("account_profile"))
        yeni_ad = st.text_input("Ad Soyad", value=hesap_guncel["full_name"], key="acc_name_input")
        yeni_eposta = st.text_input("E-posta", value=hesap_guncel["email"], key="acc_email_input")
        if st.button("Hesabı Kaydet", key="save_account_btn", type="primary"):
            st.session_state.account_profile = hesap_verisini_temizle({
                "full_name": yeni_ad,
                "email": yeni_eposta,
                "google_manage_url": hesap_guncel["google_manage_url"],
                "backup_emails": hesap_guncel["backup_emails"],
                "signed_in": bool(yeni_ad.strip() or yeni_eposta.strip())
            })
            verileri_kaydet()
            st.rerun()
        if st.button("Hesap Panelini Kapat", key="close_acc_panel_btn"):
            st.session_state.hesap_panel_acik = False
            st.rerun()

if st.session_state.get("ayarlar_kullanim_sinirlari_acik"):
    with st.container(key="kuantum_ayarlar_panel"):
        st.markdown("### ⚙️ Ayarlar & Kullanım Durumu")
        limit = gunluk_kota_limiti()
        kullanilan = int(st.session_state.get("daily_quota_used", 0))
        if limit is None:
            st.write(f"Bugün gönderilen mesaj: **{kullanilan}** (Sınırsız)")
        else:
            st.write(f"Bugün kullanılan kota: **{kullanilan} / {limit}**")
        if st.button("Ayarlar Panelini Kapat", key="close_settings_panel_btn"):
            st.session_state.ayarlar_kullanim_sinirlari_acik = False
            st.rerun()

if st.session_state.get("yardim_panel_acik"):
    with st.container(key="kuantum_yardim_panel"):
        st.markdown("### ❓ Yardım & Geri Bildirim")
        gb_tur = st.selectbox("Konu", ["Öneri", "Hata Bildirimi", "Soru"], key="fb_type_select")
        gb_metin = st.text_area("Mesajın", placeholder="Görüş veya hata detayını yaz...", key="fb_text_area")
        if st.button("Gönder", key="fb_submit_btn", type="primary"):
            if gb_metin and gb_metin.strip():
                baslik_ref = aktif_sohbet["title"] if aktif_sohbet else "Genel"
                geri_bildirim_isle(gb_tur, gb_metin, baslik_ref)
                st.success("Geri bildirimin kaydedildi ✅")
        if st.button("Yardım Panelini Kapat", key="close_help_panel_btn"):
            st.session_state.yardim_panel_acik = False
            st.rerun()
if not aktif_sohbet:
    aktif_sohbet = yeni_sohbet_olustur("Yeni Sohbet")
    st.session_state.chats.insert(0, aktif_sohbet)
    st.session_state.active_chat_id = aktif_sohbet["id"]
    verileri_kaydet()

for idx_m, m in enumerate(aktif_sohbet.get("messages") or []):
    rol = m.get("role", "user")
    with st.chat_message("user" if rol == "user" else "assistant"):
        if m.get("image_b64"):
            st.image(
                f"data:{m.get('image_mime') or 'image/jpeg'};base64,{m['image_b64']}",
                caption=m.get("image_caption") or "Yüklenen Görsel"
            )
        if m.get("content"):
            st.markdown(m["content"])
        if m.get("sources"):
            with st.expander("🔗 Kaynaklar", expanded=False):
                for s in m["sources"]:
                    st.markdown(f"- [{html.escape(str(s.get('title') or 'Kaynak'))}]({html.escape(str(s.get('url') or '#'))})")

with st.container(key="kuantum_arac_satiri"):
    arac_c1, arac_c2, arac_c3, arac_c4 = st.columns([4.2, 3.2, 1.3, 1.3], gap="small")
    with arac_c1:
        sablon_listesi = list(PROMPT_SABLONLARI.keys())
        secili_sablon_ui = st.selectbox(
            "Şablon",
            options=sablon_listesi,
            index=sablon_listesi.index(st.session_state.secili_sablon)
            if st.session_state.secili_sablon in sablon_listesi else 0,
            key="sablon_secici_ui",
            label_visibility="collapsed"
        )
        if secili_sablon_ui != "Standart (Şablon Yok)" and not plus_aktif_mi():
            ucretli_ozellik_uyarisi("Hazır Prompt Şablonları", "Plus")
            st.session_state.secili_sablon = "Standart (Şablon Yok)"
            st.rerun()
        st.session_state.secili_sablon = secili_sablon_ui

    with arac_c2:
        ruh_listesi = list(RUH_HALI_AYARLARI.keys())
        secili_ruh_ui = st.selectbox(
            "Ruh Hali",
            options=ruh_listesi,
            index=ruh_listesi.index(st.session_state.ruh_hali_modu)
            if st.session_state.ruh_hali_modu in ruh_listesi else 0,
            key="ruh_hali_secici_ui",
            label_visibility="collapsed"
        )
        if secili_ruh_ui != "Normal" and not plus_aktif_mi():
            ucretli_ozellik_uyarisi("Ruh Hali / Enerji Modu", "Plus")
            st.session_state.ruh_hali_modu = "Normal"
            st.rerun()
        st.session_state.ruh_hali_modu = secili_ruh_ui

    with arac_c3:
        if st.button("📖", key="okuma_modu_toggle_btn", help="Göz Dostu Okuma Modu", use_container_width=True):
            st.session_state.okuma_modu_aktif = not st.session_state.okuma_modu_aktif
            st.rerun()

    with arac_c4:
        if st.button("🧩", key="bulmaca_toggle_btn", help="Mini Bulmaca", use_container_width=True):
            if not plus_aktif_mi():
                ucretli_ozellik_uyarisi("Günlük Mini Bulmaca", "Plus")
            else:
                st.session_state.bulmaca_panel_acik = not st.session_state.bulmaca_panel_acik
            st.rerun()

if st.session_state.get("bulmaca_panel_acik") and plus_aktif_mi():
    with st.container(key="kuantum_bulmaca_panel"):
        bulmaca = MINI_BULMACALAR[st.session_state.bulmaca_index % len(MINI_BULMACALAR)]
        st.markdown(f"### {bulmaca['tur']} — {bulmaca['soru']}")
        if st.session_state.bulmaca_ipucu_acik:
            st.info(f"💡 İpucu: {bulmaca['ipucu']}")
        tahmin = st.text_input("Cevabın", key="bulmaca_tahmin_input", placeholder="Cevabı yaz...")
        b_c1, b_c2, b_c3 = st.columns(3, gap="small")
        with b_c1:
            if st.button("Kontrol Et", key="bulmaca_kontrol_btn", use_container_width=True, type="primary"):
                temiz_t = (tahmin or "").strip().lower()
                if any(c in temiz_t for c in bulmaca["cevaplar"]):
                    st.success(f"🎉 Doğru! {bulmaca['aciklama']}")
                else:
                    st.error("Henüz değil, bir daha dene veya ipucuna bak.")
        with b_c2:
            if st.button("💡 İpucu", key="bulmaca_ipucu_btn", use_container_width=True):
                st.session_state.bulmaca_ipucu_acik = not st.session_state.bulmaca_ipucu_acik
                st.rerun()
        with b_c3:
            if st.button("➡️ Sonraki", key="bulmaca_sonraki_btn", use_container_width=True):
                st.session_state.bulmaca_index = (st.session_state.bulmaca_index + 1) % len(MINI_BULMACALAR)
                st.session_state.bulmaca_ipucu_acik = False
                st.rerun()
with st.container(key="kuantum_arti_satiri"):
    arti_c1, arti_c2 = st.columns([2.2, 7.8], gap="small")
    with arti_c1:
        if st.button("➕ Araçlar", key="arti_araclari_toggle_btn", use_container_width=True):
            st.session_state.arti_araci = None if st.session_state.arti_araci == "acik" else "acik"
            st.rerun()
    with arti_c2:
        st.caption(
            f"Şablon: **{st.session_state.secili_sablon}**"
            + (" • 📎 Görsel hazır" if st.session_state.get("pending_image_payload") else "")
        )

if st.session_state.get("arti_araci") == "acik":
    with st.container(key="kuantum_arti_panel"):
        ek_col1, ek_col2, ek_col3 = st.columns(3, gap="small")
        with ek_col1:
            yuklenen_gorsel = st.file_uploader(
                "Görsel Yükle",
                type=["png", "jpg", "jpeg", "webp"],
                key="chat_img_uploader"
            )
            if yuklenen_gorsel is not None:
                ham_img = yuklenen_gorsel.getvalue()
                b64_img = base64.b64encode(ham_img).decode("utf-8")
                mime_img = yuklenen_gorsel.type or "image/jpeg"
                st.session_state.pending_image_payload = {
                    "b64": b64_img,
                    "mime": mime_img,
                    "caption": yuklenen_gorsel.name,
                    "question": ""
                }
                st.success(f"Görsel eklendi: {yuklenen_gorsel.name}")

        with ek_col2:
            yuklenen_belge = st.file_uploader(
                "Belge / Not Özeti",
                type=["txt", "md", "csv", "json", "docx", "pdf"],
                key="chat_doc_uploader"
            )
            if yuklenen_belge is not None:
                if not plus_aktif_mi():
                    ucretli_ozellik_uyarisi("Hızlı Dosya & Not Özeti", "Plus")
                else:
                    cikartilan_metin = dosya_metni_cikar(yuklenen_belge)
                    st.session_state.voice_draft_text = hizli_ozet_mesaji_olustur(
                        yuklenen_belge.name, cikartilan_metin
                    )
                    st.session_state.arti_araci = None
                    st.rerun()

        with ek_col3:
            ses_kaydi = st.audio_input("Sesli Mesaj", key="chat_audio_input")
            if ses_kaydi is not None:
                ses_id = f"{ses_kaydi.name}_{ses_kaydi.size}"
                if st.session_state.get("last_audio_id") != ses_id:
                    st.session_state.last_audio_id = ses_id
                    cozulen_metin = sesi_metne_cevir(ses_kaydi)
                    if cozulen_metin:
                        st.session_state.voice_draft_text = cozulen_metin
                        st.session_state.arti_araci = None
                        st.rerun()
                    else:
                        st.warning("Ses anlaşılamadı, tekrar deneyebilirsin.")

with st.container(key="kuantum_tek_kutu"):
    with st.form(key="kuantum_mesaj_formu", clear_on_submit=True):
        f_col1, f_col2 = st.columns([8.5, 1.5], gap="small")
        with f_col1:
            kullanici_girdisi = st.text_input(
                "Mesajını yaz",
                value=st.session_state.get("voice_draft_text", ""),
                placeholder="Kalyora.ai'a bir şey sor...",
                label_visibility="collapsed"
            )
        with f_col2:
            gonder_basildi = st.form_submit_button("➤", use_container_width=True, type="primary")

if gonder_basildi:
    st.session_state.voice_draft_text = ""
    soru_metni = (kullanici_girdisi or "").strip()
    aktif_gorsel = st.session_state.get("pending_image_payload")

    if not soru_metni and aktif_gorsel:
        soru_metni = "Bu görseli analiz et ve ne gördüğünü açıkla."

    if soru_metni or aktif_gorsel:
        if kota_doldu_mu():
            limit_deger = gunluk_kota_limiti()
            st.warning(
                f"⏳ Bugünkü **{limit_deger}** mesaj kotan doldu. "
                "Daha yüksek kota için **Planlar & Pro** bölümünü inceleyebilirsin."
            )
        else:
            kota_sayacini_artir()
            if aktif_gorsel:
                aktif_gorsel["question"] = soru_metni

            yeni_kullanici_mesaji = {
                "id": str(uuid.uuid4())[:8],
                "role": "user",
                "content": soru_metni,
                "image_b64": aktif_gorsel.get("b64") if aktif_gorsel else None,
                "image_mime": aktif_gorsel.get("mime") if aktif_gorsel else None,
                "image_caption": aktif_gorsel.get("caption") if aktif_gorsel else None,
                "feedback": None,
                "bookmarked": False,
                "sources": [],
                "legal_reported": False
            }
            aktif_sohbet["messages"].append(yeni_kullanici_mesaji)

            if aktif_sohbet["title"] == "Yeni Sohbet":
                aktif_sohbet["title"] = baslik_uret(
                    soru_metni or (aktif_gorsel.get("caption") if aktif_gorsel else "Görsel Sohbet")
                )

            aktif_sohbet["updated_at"] = datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
            aktif_sohbet["unread"] = False

            # Aktif sohbeti listenin başına taşı
            st.session_state.chats = [aktif_sohbet] + [
                c for c in st.session_state.chats if c["id"] != aktif_sohbet["id"]
            ]

            aktif_api_key = (
                st.session_state.get("custom_groq_key")
                or sistem_groq_anahtari_al()
            )
            groq_client = Groq(api_key=aktif_api_key) if aktif_api_key else None

            if not groq_client:
                yanit_metni = hatayi_turkcelestir(None)
                kaynaklar = []
            else:
                yanit_metni, kaynaklar = kuantum_yaniti_uret(
                    client=groq_client,
                    sohbet=aktif_sohbet,
                    kullanıcı_sorusu=soru_metni,
                    secilen_mod=mod,
                    secilen_tarz=tarz,
                    sablon_adi=st.session_state.secili_sablon,
                    gorsel_payload=aktif_gorsel,
                    ruh_hali_adi=aktif_ruh_hali
                )

            aktif_sohbet["messages"].append({
                "id": str(uuid.uuid4())[:8],
                "role": "assistant",
                "content": yanit_metni,
                "image_b64": None,
                "image_mime": None,
                "image_caption": None,
                "feedback": None,
                "bookmarked": False,
                "sources": kaynaklar,
                "legal_reported": False
            })
            aktif_sohbet["updated_at"] = datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
            st.session_state.pending_image_payload = None
            verileri_kaydet()
            st.rerun()
