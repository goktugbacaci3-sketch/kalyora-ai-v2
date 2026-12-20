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
st.markdown('<meta name="google-site-verification" content="zwOcLi3VoDDYIuWTgh5hBt83U2AFjHdd1ysZgXWpqTw" />', unsafe_allow_html=True)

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
            "5. Ruh Hali / Enerji Modu & Günlük Mini Bulmaca / Bilmaca: Plus planında aktif.",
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
    st.session_state.okuma_modu_aktif = True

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
            "reading_mode": bool(st.session_state.get("okuma_modu_aktif", True)),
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
    return temiz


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
        satirlar.append(f"- {baslik}: {ozet} ({kaynak})")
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
                    st.session_state.secilen_odeme_plan_id = plan["id"]
                    st.session_state.odeme_adimi = 1
                    st.rerun()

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


aktif_sohbet = aktif_sohbeti_al()
aktif_sohbet_id = aktif_sohbet["id"] if aktif_sohbet else "temiz_baslangic"

if mola_suresi_doldu_mu():
    st.session_state.mola_uyari_acik = True

if st.session_state.odak_aktif:
    kalan_sn = st.session_state.odak_bitis_ts - time.monotonic()
    if kalan_sn <= 0:
        st.session_state.odak_aktif = False
        st.session_state.odak_tamamlandi = True

adim_aktif_mi = bool(st.session_state.get("odeme_adimi", 0) in (1, 2, 3))
step_center_css = ""
if adim_aktif_mi:
    step_center_css = """
    div[class*="st-key-kuantum_adim_kutu_"] {
        position: fixed !important;
        top: 50% !important;
        left: 50% !important;
        transform: translate(-50%, -50%) !important;
        width: min(36rem, 90vw) !important;
        max-width: 36rem !important;
        z-index: 99999 !important;
        background: rgba(15, 23, 42, 0.36) !important;
        backdrop-filter: blur(10px) saturate(145%) !important;
        -webkit-backdrop-filter: blur(10px) saturate(145%) !important;
        border: 1px solid rgba(148, 163, 184, 0.42) !important;
        border-radius: 18px !important;
        box-shadow: 0 22px 55px rgba(0, 0, 0, 0.48) !important;
        padding: 1.1rem 1.25rem !important;
    }
    """

st.markdown(f"""
    <style>
    [data-testid="stAppDeployButton"] {{display: none !important;}}
    #MainMenu {{visibility: hidden !important;}}
    footer {{visibility: hidden !important;}}

    html, body, [data-testid="stAppViewContainer"], .main {{
        overscroll-behavior: none !important;
        overscroll-behavior-y: none !important;
    }}

    *, *::before, *::after {{
        box-sizing: border-box !important;
        min-width: 0 !important;
    }}

    .main .block-container {{
        padding-top: 0.25rem !important;
        padding-bottom: 1.2rem !important;
        max-width: 50rem !important;
        width: 100% !important;
        margin-left: auto !important;
        margin-right: auto !important;
    }}

    /* Genel metin sarma */
    .stMarkdown, .stMarkdown p, .stMarkdown div, .stMarkdown span,
    .stButton > button, .stButton > button div, .stButton > button p,
    .stFormSubmitButton > button, .stFormSubmitButton > button div, .stFormSubmitButton > button p,
    .stDownloadButton > button, .stDownloadButton > button div, .stDownloadButton > button p,
    div[data-testid="stPopover"] > button, div[data-testid="stPopover"] > button div, div[data-testid="stPopover"] > button p {{
        white-space: normal !important;
        text-overflow: clip !important;
        overflow: visible !important;
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
    }}

    /* Ruh Hali + Okuma Modu */
    div[class*="st-key-kuantum_mod_satiri"] {{
        width: 100% !important;
        max-width: 34rem !important;
        margin: 0.35rem auto 0.45rem auto !important;
    }}
    div[class*="st-key-kuantum_mod_satiri"] [data-testid="stHorizontalBlock"] {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: wrap !important;
        justify-content: center !important;
        align-items: stretch !important;
        gap: 0.75rem !important;
        width: 100% !important;
    }}
    div[class*="st-key-kuantum_mod_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
        flex: 1 1 11rem !important;
        max-width: 100% !important;
        padding: 0 !important;
    }}
    div[class*="st-key-kuantum_mod_satiri"] .stButton,
    div[class*="st-key-kuantum_mod_satiri"] .stSelectbox,
    div[class*="st-key-kuantum_mod_satiri"] .stButton > button,
    div[class*="st-key-kuantum_mod_satiri"] .stSelectbox > div,
    div[class*="st-key-kuantum_mod_satiri"] .stSelectbox > div > div {{
        min-height: 3.1rem !important;
        height: auto !important;
        width: 100% !important;
        font-size: 0.94rem !important;
        font-weight: 700 !important;
        line-height: 1.25 !important;
        padding: 0.45rem 0.75rem !important;
        border-radius: 12px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        text-align: center !important;
    }}

    /* Hızlı komutlar */
    div[class*="st-key-kuantum_hizli_komutlar"] {{
        width: 100% !important;
        max-width: 50rem !important;
        margin: 0.35rem auto 0.55rem auto !important;
    }}
    div[class*="st-key-kuantum_hizli_komutlar"] [data-testid="stHorizontalBlock"] {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: wrap !important;
        justify-content: center !important;
        align-items: stretch !important;
        gap: 0.4rem !important;
        width: 100% !important;
    }}
    div[class*="st-key-kuantum_hizli_komutlar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
        flex: 1 1 7.5rem !important;
        max-width: 100% !important;
        padding: 0 !important;
    }}
    div[class*="st-key-kuantum_hizli_komutlar"] .stButton > button {{
        width: 100% !important;
        min-height: 2.3rem !important;
        height: auto !important;
        padding: 0.35rem 0.55rem !important;
        font-size: 0.8rem !important;
        font-weight: 700 !important;
        line-height: 1.25 !important;
        border-radius: 10px !important;
    }}

    /* + Araçlar butonu */
    div[class*="st-key-kuantum_arti_satiri"] {{
        width: 100% !important;
        max-width: 50rem !important;
        margin: 0.35rem auto 0.15rem auto !important;
    }}
    div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] {{
        display: flex !important;
        flex-direction: row !important;
        flex-wrap: wrap !important;
        justify-content: flex-start !important;
        align-items: center !important;
    }}
    div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child {{
        flex: 0 1 8.5rem !important;
        max-width: 100% !important;
    }}
    div[class*="st-key-kuantum_arti_satiri"] .stButton > button,
    div[class*="st-key-kuantum_arti_satiri"] div[data-testid="stPopover"] > button {{
        width: auto !important;
        min-width: 6.5rem !important;
        max-width: 100% !important;
        min-height: 2.1rem !important;
        height: auto !important;
        padding: 0.25rem 0.65rem !important;
        font-size: 0.78rem !important;
        font-weight: 700 !important;
        border-radius: 9px !important;
    }}

    @media (max-width: 640px) {{
        html, body, [data-testid="stAppViewContainer"], .main {{
            max-width: 100vw !important;
            overflow-x: hidden !important;
            overflow-y: auto !important;
            -webkit-overflow-scrolling: touch !important;
            overscroll-behavior: none !important;
            overscroll-behavior-y: none !important;
        }}
        .main .block-container {{
            padding-top: 5.1rem !important;
            padding-bottom: 1.25rem !important;
            padding-left: 0.45rem !important;
            padding-right: 0.45rem !important;
            max-width: 100% !important;
            min-height: auto !important;
            display: block !important;
        }}
        /* Üstte sadece Paylaş ve Planlar & Pro butonları — sağdan taşmayacak şekilde hizalı */
        div[class*="st-key-kuantum_ust_bar"] {{
            position: fixed !important;
            top: 4.5rem !important;
            right: 0.35rem !important;
            left: auto !important;
            z-index: 100000 !important;
            width: auto !important;
            max-width: calc(100vw - 0.7rem) !important;
            margin: 0 !important;
            padding: 0 !important;
            background: transparent !important;
            border: none !important;
            box-shadow: none !important;
            backdrop-filter: none !important;
            overflow: visible !important;
        }}
        div[class*="st-key-kuantum_ust_bar"] > div,
        div[class*="st-key-kuantum_ust_bar"] > div > div {{
            width: auto !important;
            max-width: calc(100vw - 0.7rem) !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        div[class*="st-key-kuantum_ust_bar"] [data-testid="stHorizontalBlock"] {{
            display: inline-flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            justify-content: flex-end !important;
            gap: 0.25rem !important;
            width: auto !important;
            max-width: calc(100vw - 0.7rem) !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: visible !important;
        }}
        div[class*="st-key-kuantum_ust_bar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(1) {{
            display: none !important;
            width: 0 !important;
            flex: 0 0 0 !important;
            padding: 0 !important;
            margin: 0 !important;
        }}
        div[class*="st-key-kuantum_ust_bar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(2),
        div[class*="st-key-kuantum_ust_bar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(3) {{
            flex: 0 1 auto !important;
            width: auto !important;
            min-width: 0 !important;
            max-width: none !important;
            padding: 0 !important;
            margin: 0 !important;
            overflow: visible !important;
        }}
        div[class*="st-key-kuantum_ust_bar"] .stButton,
        div[class*="st-key-kuantum_ust_bar"] .stButton > button,
        div[class*="st-key-kuantum_ust_bar"] button,
        div[class*="st-key-kuantum_ust_bar"] button * {{
            white-space: nowrap !important;
            text-overflow: clip !important;
            overflow: visible !important;
            max-width: none !important;
            width: auto !important;
            min-width: 0 !important;
            overflow-wrap: normal !important;
            word-break: normal !important;
        }}
        div[class*="st-key-kuantum_ust_bar"] button {{
            min-height: 1.8rem !important;
            height: auto !important;
            padding: 0.18rem 0.36rem !important;
            font-size: 0.62rem !important;
            line-height: 1.15 !important;
            border-radius: 7px !important;
        }}
        .main .block-container h1 {{
            margin-top: 0.1rem !important;
            font-size: 1.85rem !important;
        }}
        div[class*="st-key-kuantum_mod_satiri"] {{
            width: 100% !important;
            max-width: 100% !important;
            margin: 0.3rem auto 0.4rem auto !important;
        }}
        div[class*="st-key-kuantum_mod_satiri"] [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            gap: 0.5rem !important;
        }}
        div[class*="st-key-kuantum_mod_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
            flex: 1 1 8.5rem !important;
            max-width: 100% !important;
        }}
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(n+2),
        div[class*="st-key-mobil_gizli_sablon"],
        div[class*="st-key-mobil_gizli_favori"],
        div[class*="st-key-mobil_gizli_bulmaca"],
        div[class*="st-key-mobil_gizli_istatistik"],
        div[class*="st-key-mobil_gizli_disa_aktar"] {{
            display: none !important;
            visibility: hidden !important;
            height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: hidden !important;
        }}

        div[class*="st-key-kuantum_arac_satiri"],
        div[class*="st-key-kuantum_arac_satiri"] > div,
        div[class*="st-key-kuantum_arac_satiri"] > div > div,
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"],
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child,
        div[class*="st-key-kuantum_arac_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child > div,
        div[class*="st-key-kuantum_arac_satiri"] .stTextInput,
        div[class*="st-key-kuantum_arac_satiri"] .stTextInput > div,
        div[class*="st-key-kuantum_arac_satiri"] .stTextInput > div > div {{
            display: block !important;
            flex: 1 1 100% !important;
            width: 100% !important;
            min-width: 100% !important;
            max-width: 100% !important;
            margin-left: 0 !important;
            margin-right: 0 !important;
            overflow: visible !important;
        }}
        div[class*="st-key-kuantum_arac_satiri"] .stTextInput > div > div > input {{
            display: block !important;
            min-height: 2.85rem !important;
            height: 2.85rem !important;
            width: 100% !important;
            min-width: 12rem !important;
            max-width: 100% !important;
            font-size: 0.94rem !important;
            line-height: 1.35 !important;
            padding: 0.45rem 0.8rem !important;
            white-space: nowrap !important;
            text-overflow: clip !important;
            overflow: visible !important;
        }}

        div[class*="st-key-kuantum_hizli_komutlar"] {{
            width: 100% !important;
            max-width: 100% !important;
            margin: 0.25rem auto 0.45rem auto !important;
        }}
        div[class*="st-key-kuantum_hizli_komutlar"] [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            gap: 0.35rem !important;
        }}
        div[class*="st-key-kuantum_hizli_komutlar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
            flex: 1 1 6.5rem !important;
            max-width: 100% !important;
        }}
        div[class*="st-key-kuantum_hizli_komutlar"] .stButton > button {{
            min-height: 2.25rem !important;
            height: auto !important;
            padding: 0.3rem 0.45rem !important;
            font-size: 0.76rem !important;
        }}

        div[class*="st-key-kuantum_arti_satiri"] {{
            width: 100% !important;
            max-width: 100% !important;
            margin: 0.22rem auto 0.08rem auto !important;
        }}
        div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            justify-content: flex-start !important;
            gap: 0.35rem !important;
            width: 100% !important;
        }}
        div[class*="st-key-kuantum_arti_satiri"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child {{
            flex: 0 1 8rem !important;
            max-width: 100% !important;
        }}
        div[class*="st-key-kuantum_arti_satiri"] .stButton > button,
        div[class*="st-key-kuantum_arti_satiri"] div[data-testid="stPopover"] > button {{
            min-height: 2rem !important;
            height: auto !important;
            padding: 0.25rem 0.55rem !important;
            font-size: 0.74rem !important;
        }}

        div[class*="st-key-kuantum_tek_kutu"] {{
            position: static !important;
            width: 100% !important;
            max-width: 100% !important;
            margin: 0.1rem auto 0.2rem auto !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] > div > div[data-testid="stHorizontalBlock"] {{
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 0.35rem !important;
            width: 100% !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] > div > div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(1) {{
            flex: 1 1 auto !important;
            max-width: 100% !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] > div > div[data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(2) {{
            flex: 0 0 2.5rem !important;
            width: 2.5rem !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] {{
            padding: 0.25rem 0.3rem !important;
            border-radius: 12px !important;
            width: 100% !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] [data-testid="stHorizontalBlock"] {{
            display: flex !important;
            flex-direction: row !important;
            flex-wrap: nowrap !important;
            align-items: center !important;
            gap: 0.3rem !important;
            width: 100% !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(1) {{
            flex: 1 1 auto !important;
            max-width: 100% !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] div[data-testid="stForm"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(2) {{
            flex: 0 0 2.25rem !important;
            width: 2.25rem !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] .stTextInput > div > div > input {{
            min-height: 2.2rem !important;
            height: auto !important;
            font-size: 0.86rem !important;
            padding: 0.2rem 0.5rem !important;
        }}
        div[class*="st-key-kuantum_tek_kutu"] .stFormSubmitButton > button,
        div[class*="st-key-kuantum_tek_kutu"] .stButton > button {{
            position: static !important;
            min-height: 2.2rem !important;
            height: 2.2rem !important;
            min-width: 2.2rem !important;
            width: 2.2rem !important;
            padding: 0 !important;
            font-size: 0.9rem !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            opacity: 1 !important;
            visibility: visible !important;
        }}
    }}

    @media (min-width: 641px) {{
        .mobil-arac-ayirici,
        .mobil-arac-ayirici ~ div,
        .mobil-arac-ayirici ~ .stButton,
        .mobil-arac-ayirici ~ .stDownloadButton,
        .mobil-arac-ayirici ~ div[data-testid="stMarkdown"],
        div[data-testid="stPopoverBody"] .mobil-arac-ayirici,
        div[data-testid="stPopoverBody"] .mobil-arac-ayirici ~ div,
        div[data-testid="stPopoverBody"] .mobil-arac-ayirici ~ .stButton,
        div[data-testid="stPopoverBody"] .mobil-arac-ayirici ~ .stDownloadButton,
        div[data-testid="stPopoverBody"] > div > div[data-testid="stVerticalBlock"] > div:has(.mobil-arac-ayirici),
        div[data-testid="stPopoverBody"] > div > div[data-testid="stVerticalBlock"] > div:has(.mobil-arac-ayirici) ~ div {{
            display: none !important;
        }}
    }}

    @media (max-width: 640px) and (hover: none), (max-width: 640px) and (pointer: coarse) {{
        section[data-testid="stSidebar"] {{
            max-width: 85vw !important;
            min-width: 0 !important;
        }}
        section[data-testid="stSidebar"] .block-container {{
            padding-left: 0.5rem !important;
            padding-right: 0.5rem !important;
            max-width: 100% !important;
            width: 100% !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            align-items: center !important;
            gap: 0.3rem !important;
            width: 100% !important;
            max-width: 100% !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:first-child {{
            flex: 1 1 10rem !important;
            max-width: 100% !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stHorizontalBlock"] > div[data-testid="column"]:last-child {{
            flex: 0 0 2.5rem !important;
            width: 2.5rem !important;
        }}
        section[data-testid="stSidebar"] .stButton > button {{
            max-width: 100% !important;
        }}
        section[data-testid="stSidebar"] div[data-testid="stPopover"] > button {{
            width: 2.5rem !important;
            min-height: 2.25rem !important;
            height: 2.25rem !important;
            padding: 0 !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
        }}

        section[data-testid="stSidebar"] .stSelectbox,
        section[data-testid="stSidebar"] .stSelectbox > div,
        section[data-testid="stSidebar"] .stSelectbox > div > div {{
            min-height: 2.45rem !important;
            max-width: 100% !important;
            touch-action: manipulation !important;
        }}

        .kuantum-pro-card {{
            margin-bottom: 0.4rem !important;
        }}

        .kuantum-action-bar [data-testid="stHorizontalBlock"] {{
            flex-wrap: wrap !important;
            gap: 0.25rem !important;
        }}
        .kuantum-action-bar [data-testid="stHorizontalBlock"] > div[data-testid="column"] {{
            flex: 0 0 2.5rem !important;
            width: 2.5rem !important;
        }}
        .kuantum-action-bar [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(9) {{
            flex: 0 0 3.2rem !important;
            width: 3.2rem !important;
        }}
        .kuantum-action-bar [data-testid="stHorizontalBlock"] > div[data-testid="column"]:nth-child(10) {{
            display: none !important;
        }}
        div[data-testid="stPopoverBody"] {{
            max-width: 90vw !important;
            max-height: 75vh !important;
            overflow-y: auto !important;
        }}
    }}

    div[data-testid="stChatMessage"] img {{
        border-radius: 14px !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
        max-width: 100% !important;
    }}

    div[data-testid="stPopover"] button svg,
    div[data-testid="stPopover"] button [data-testid="stIconMaterial"],
    button[data-testid="stPopoverButton"] svg,
    button[data-testid="stPopoverButton"] [data-testid="stIconMaterial"] {{
        display: none !important;
        visibility: hidden !important;
        width: 0 !important;
        height: 0 !important;
    }}

    @keyframes kuantumSpin {{
        0% {{ transform: rotate(0deg); }}
        100% {{ transform: rotate(360deg); }}
    }}
    .kuantum-spin-overlay {{
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        padding: 1.15rem 1rem;
        margin-top: 0.5rem;
        border-radius: 14px;
        background: rgba(15, 23, 42, 0.45);
        backdrop-filter: blur(8px);
        border: 1px solid rgba(148, 163, 184, 0.32);
    }}
    .kuantum-spinner {{
        width: 40px;
        height: 40px;
        border: 4px solid rgba(148, 163, 184, 0.25);
        border-top: 4px solid #60a5fa;
        border-radius: 50%;
        animation: kuantumSpin 0.8s linear infinite;
        margin-bottom: 0.55rem;
    }}
    .kuantum-spin-text {{
        font-size: 0.88rem;
        font-weight: 600;
        opacity: 0.92;
    }}
    {step_center_css}

    div.st-key-kuantum_tek_kutu,
    div.st-key-kuantum_arti_satiri {{
        margin-left: auto !important;
        margin-right: auto !important;
        width: 100% !important;
        max-width: 50rem !important;
    }}
    div.st-key-kuantum_tek_kutu {{
        margin-top: 0.35rem !important;
        border: none !important;
        box-shadow: none !important;
        background: transparent !important;
    }}
    div.st-key-kuantum_tek_kutu div[data-testid="stForm"] {{
        border-radius: 16px !important;
        padding: 0.42rem 0.55rem !important;
        background: rgba(15, 23, 42, 0.55) !important;
        border: 1px solid rgba(45, 212, 191, 0.25) !important;
        box-shadow: 0 8px 24px rgba(0, 0, 0, 0.3) !important;
    }}
    div.st-key-kuantum_tek_kutu [data-testid="stHorizontalBlock"],
    div.st-key-kuantum_arti_satiri [data-testid="stHorizontalBlock"] {{
        align-items: center !important;
        gap: 0.4rem !important;
    }}
    div.st-key-kuantum_tek_kutu .stTextInput,
    div.st-key-kuantum_tek_kutu .stTextInput > div,
    div.st-key-kuantum_tek_kutu .stTextInput > div > div {{
        width: 100% !important;
    }}
    div.st-key-kuantum_tek_kutu .stTextInput > div > div > input {{
        border-radius: 10px !important;
        min-height: 2.5rem !important;
        height: auto !important;
        width: 100% !important;
        font-size: 0.96rem !important;
    }}
    div.st-key-kuantum_tek_kutu .stButton > button,
    div.st-key-kuantum_tek_kutu .stFormSubmitButton > button,
    div.st-key-kuantum_arti_satiri .stButton > button,
    div.st-key-kuantum_arti_satiri div[data-testid="stPopover"] > button {{
        min-height: 2.35rem !important;
        height: auto !important;
        padding: 0.3rem 0.55rem !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        border-radius: 10px !important;
    }}

    section[data-testid="stSidebar"] {{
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
    section[data-testid="stSidebar"] .stButton > button {{
        border-radius: 8px !important;
        padding: 0.35rem 0.6rem !important;
        min-height: 2.25rem !important;
        height: auto !important;
        font-size: 0.9rem !important;
        font-weight: 600 !important;
        font-family: "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif !important;
    }}
    section[data-testid="stSidebar"] div[data-testid="column"]:first-child .stButton > button {{
        justify-content: flex-start !important;
        text-align: left !important;
    }}
    section[data-testid="stSidebar"] div[data-testid="stPopover"] > button {{
        width: 100% !important;
        min-height: 2.25rem !important;
        height: auto !important;
        padding: 0.25rem 0.45rem !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        border-radius: 8px !important;
    }}
    div.st-key-kuantum_ad_soyad_btn .stButton > button {{
        min-height: 2.75rem !important;
        height: auto !important;
        padding: 0.45rem 0.75rem !important;
        justify-content: flex-start !important;
        text-align: left !important;
        border-radius: 12px !important;
        font-size: 0.94rem !important;
        font-weight: 700 !important;
    }}
    .kuantum-account-panel-header {{
        display: flex;
        align-items: center;
        gap: 0.65rem;
        padding: 0.55rem 0.65rem;
        border-radius: 12px;
        background: rgba(15, 23, 42, 0.72);
        border: 1px solid rgba(148, 163, 184, 0.25);
        margin-top: 0.25rem;
    }}
    .kuantum-account-avatar {{
        width: 36px;
        height: 36px;
        border-radius: 999px;
        background: linear-gradient(135deg, #14b8a6, #2563eb);
        color: #ffffff !important;
        font-weight: 800;
        font-size: 0.95rem;
        display: flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
    }}
    .kuantum-account-meta {{
        display: flex;
        flex-direction: column;
        min-width: 0;
    }}
    .kuantum-account-name {{
        font-size: 0.92rem;
        font-weight: 700;
        line-height: 1.25;
        overflow-wrap: anywhere;
        word-break: break-word;
    }}
    .kuantum-account-sub {{
        font-size: 0.78rem;
        opacity: 0.82;
        line-height: 1.25;
        overflow-wrap: anywhere;
        word-break: break-word;
    }}
    .kuantum-google-manage-link {{
        display: flex;
        align-items: center;
        gap: 0.55rem;
        padding: 0.5rem 0.7rem;
        border-radius: 12px;
        background: rgba(30, 41, 59, 0.85);
        border: 1px solid rgba(148, 163, 184, 0.28);
        color: #f8fafc !important;
        text-decoration: none !important;
        font-size: 0.86rem;
        font-weight: 600;
        margin: 0.25rem 0 0.4rem 0;
    }}
    .kuantum-google-manage-link:hover {{
        border-color: rgba(56, 189, 248, 0.65);
        background: rgba(30, 58, 138, 0.45);
    }}
    .kuantum-google-g {{
        font-weight: 800;
        font-size: 0.95rem;
        color: #60a5fa !important;
        flex-shrink: 0;
    }}
    .kuantum-backup-box {{
        padding: 0.55rem 0.65rem;
        border-radius: 10px;
        background: rgba(15, 23, 42, 0.6);
        border: 1px solid rgba(148, 163, 184, 0.22);
        margin-top: 0.35rem;
    }}
    .kuantum-backup-title {{
        font-size: 0.8rem;
        font-weight: 700;
        opacity: 0.88;
        margin-bottom: 0.35rem;
    }}
    .kuantum-backup-item {{
        font-size: 0.82rem;
        padding: 0.22rem 0;
        border-bottom: 1px solid rgba(148, 163, 184, 0.14);
        word-break: break-all;
    }}
    .kuantum-backup-item:last-child {{
        border-bottom: none;
    }}
    .kuantum-share-box {{
        background: rgba(15, 23, 42, 0.88);
        border: 1px solid rgba(45, 212, 191, 0.34);
        border-radius: 16px;
        padding: 1rem 1.1rem;
        margin-bottom: 0.85rem;
        box-shadow: 0 12px 30px rgba(0, 0, 0, 0.35);
    }}
    .kuantum-share-title {{
        font-size: 1.02rem;
        font-weight: 800;
        margin-bottom: 0.45rem;
    }}
    .kuantum-share-link-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.6rem;
        padding: 0.55rem 0.75rem;
        border-radius: 10px;
        background: rgba(30, 41, 59, 0.92);
        border: 1px solid rgba(148, 163, 184, 0.28);
        font-size: 0.88rem;
        word-break: break-all;
        margin-bottom: 0.75rem;
    }}
    .kuantum-social-grid {{
        display: grid;
        grid-template-columns: repeat(6, minmax(0, 1fr));
        gap: 0.45rem;
        margin-bottom: 0.7rem;
    }}
    @media (max-width: 640px) {{
        .kuantum-social-grid {{
            grid-template-columns: repeat(3, minmax(0, 1fr));
        }}
    }}
    .kuantum-social-btn {{
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 0.25rem;
        padding: 0.55rem 0.35rem;
        border-radius: 12px;
        background: rgba(30, 41, 59, 0.88);
        border: 1px solid rgba(148, 163, 184, 0.26);
        color: #f8fafc !important;
        text-decoration: none !important;
        font-size: 0.76rem;
        font-weight: 700;
        transition: all 0.15s ease;
    }}
    .kuantum-social-btn:hover {{
        border-color: rgba(45, 212, 191, 0.75);
        background: rgba(19, 78, 74, 0.65);
    }}
    .kuantum-social-icon {{
        font-size: 1rem;
        font-weight: 800;
        line-height: 1.1;
    }}
    .kuantum-share-note {{
        font-size: 0.78rem;
        opacity: 0.78;
        line-height: 1.4;
    }}

    .kuantum-pro-card {{
        background: rgba(15, 23, 42, 0.82);
        border: 1px solid rgba(45, 212, 191, 0.28);
        border-radius: 16px;
        padding: 1.15rem 1.05rem;
        height: 100%;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
        box-shadow: 0 10px 28px rgba(0, 0, 0, 0.28);
        overflow-wrap: break-word !important;
        word-break: break-word !important;
    }}
    .kuantum-pro-card.active-plan {{
        border: 1.5px solid #2dd4bf;
        box-shadow: 0 0 20px rgba(45, 212, 191, 0.25);
    }}
    .kuantum-plan-badge {{
        display: inline-block;
        font-size: 0.74rem;
        font-weight: 700;
        padding: 0.2rem 0.55rem;
        border-radius: 999px;
        background: rgba(45, 212, 191, 0.16);
        color: #5eead4 !important;
        margin-bottom: 0.5rem;
    }}
    .kuantum-plan-storage {{
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        font-size: 0.82rem;
        font-weight: 600;
        padding: 0.28rem 0.6rem;
        border-radius: 8px;
        background: rgba(30, 58, 138, 0.45);
        border: 1px solid rgba(96, 165, 250, 0.3);
        color: #bae6fd !important;
        margin-bottom: 0.65rem;
    }}
    .kuantum-plan-title {{
        font-size: 1.18rem;
        font-weight: 700;
        margin-bottom: 0.35rem;
    }}
    .kuantum-plan-price {{
        font-size: 1.65rem;
        font-weight: 800;
        line-height: 1.1;
        margin-bottom: 0.85rem;
    }}
    .kuantum-plan-price span {{
        font-size: 0.88rem;
        font-weight: 500;
        opacity: 0.78;
    }}
    .kuantum-plan-features {{
        list-style: none;
        padding: 0;
        margin: 0 0 0.9rem 0;
    }}
    .kuantum-plan-features li {{
        font-size: 0.88rem;
        line-height: 1.45;
        margin-bottom: 0.55rem;
        display: flex;
        align-items: flex-start;
        gap: 0.45rem;
    }}
    .kuantum-plan-ideal {{
        font-size: 0.8rem;
        opacity: 0.78;
        border-top: 1px solid rgba(148, 163, 184, 0.2);
        padding-top: 0.6rem;
        margin-bottom: 0.75rem;
    }}

    .kuantum-action-bar .stButton > button {{
        padding: 0.25rem 0.45rem !important;
        min-height: 2.25rem !important;
        height: 2.25rem !important;
        min-width: 2.4rem !important;
        width: 2.4rem !important;
        font-size: 1.05rem !important;
        line-height: 1 !important;
        border-radius: 8px !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        font-family: "Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif !important;
    }}
    .kuantum-action-bar div[data-testid="stPopover"] {{
        width: 3.4rem !important;
        min-width: 3.4rem !important;
        display: inline-flex !important;
        align-items: center !important;
    }}
    .kuantum-action-bar div[data-testid="stPopover"] > button {{
        width: 3.4rem !important;
        min-width: 3.4rem !important;
        min-height: 2.25rem !important;
        height: 2.25rem !important;
        padding: 0 0.35rem !important;
        margin: 0 !important;
        display: inline-flex !important;
        align-items: center !important;
        justify-content: center !important;
        border-radius: 8px !important;
    }}
    .kuantum-disclaimer {{
        font-size: 0.78rem !important;
        opacity: 0.72 !important;
        margin-top: 0.35rem !important;
        margin-bottom: 0.4rem !important;
        line-height: 1.35 !important;
    }}
    div[data-testid="stAudioInput"] label {{
        display: none !important;
    }}
    </style>
""", unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### ⚡ Kalyora.ai")
    bilgisayar_modu_aktif = True

    if st.button("✏️ Yeni sohbet", key="yeni_sohbet_btn", use_container_width=True):
        yeni = yeni_sohbet_olustur("Yeni Sohbet")
        st.session_state.chats.insert(0, yeni)
        st.session_state.active_chat_id = yeni["id"]
        st.session_state.ses_panel_acik = False
        st.session_state.voice_draft_text = ""
        st.session_state.pro_uyari = False
        st.session_state.ayarlar_kullanim_sinirlari_acik = False
        st.session_state.renaming_chat_id = None
        st.session_state.tagging_chat_id = None
        verileri_kaydet()
        st.rerun()

    sabitli_adet = sum(1 for c in st.session_state.chats if c.get("pinned"))
    plan_aktif = ucretli_plan_aktif_mi()
    plus_acik = plus_aktif_mi()
    pro_acik = pro_aktif_mi()
    ultra_acik = ultra_aktif_mi()
    aktif_plan_etiketi = {
        "plus": "Plus",
        "pro": "Pro",
        "ultra": "Ultra"
    }.get(st.session_state.get("active_plan"), "Pro" if plan_aktif else None)
    plan_rozet = aktif_plan_etiketi if aktif_plan_etiketi else f"{sabitli_adet}/{MAX_UCRETSIZ_SABITLEME}"

    st.markdown(f"**Tümü** &nbsp; <span style='opacity:0.8;font-size:0.84rem;'>({plan_rozet})</span>", unsafe_allow_html=True)

    etiket_secenekleri = ["Tümü"] + tum_etiketleri_topla()
    if st.session_state.etiket_filtre not in etiket_secenekleri:
        st.session_state.etiket_filtre = "Tümü"
    secilen_etiket_filtre = st.selectbox(
        "Etiket filtresi",
        etiket_secenekleri,
        index=etiket_secenekleri.index(st.session_state.etiket_filtre),
        label_visibility="collapsed",
        key="sidebar_tag_filter"
    )
    st.session_state.etiket_filtre = secilen_etiket_filtre

    filtrelenmis_sohbetler = [
        c for c in st.session_state.chats
        if secilen_etiket_filtre == "Tümü" or secilen_etiket_filtre in (c.get("tags") or [])
    ]

    sirali_sohbetler = sorted(
        filtrelenmis_sohbetler,
        key=lambda x: (0 if x.get("pinned") else 1)
    )

    if not sirali_sohbetler:
        st.caption(f"'{secilen_etiket_filtre}' etiketinde sohbet yok.")

    for sohbet in sirali_sohbetler:
        cid = sohbet["id"]
        aktif_mi = (cid == st.session_state.active_chat_id)
        sabitli_mi = bool(sohbet.get("pinned"))
        okunmadi_mi = bool(sohbet.get("unread"))
        sohbet_etiketleri = sohbet.get("tags") or []

        col_baslik, col_menu = st.columns([8.5, 1.5], gap="small")

        with col_baslik:
            on_ek = ("📌 " if sabitli_mi else "") + ("• " if okunmadi_mi else "")
            etiket_ek = f" [{', '.join(sohbet_etiketleri[:2])}]" if sohbet_etiketleri else ""
            baslik_metni = f"{on_ek}{sohbet.get('title') or 'Yeni Sohbet'}{etiket_ek}"
            if st.button(
                baslik_metni,
                key=f"open_{cid}",
                use_container_width=True,
                type="primary" if aktif_mi else "secondary"
            ):
                sohbet["unread"] = False
                st.session_state.active_chat_id = cid
                st.session_state.pro_uyari = False
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                verileri_kaydet()
                st.rerun()

        with col_menu:
            with st.popover("⋮", use_container_width=True):
                if st.button("🏷️ Etiket düzenle", key=f"m_tag_{cid}", use_container_width=True):
                    st.session_state.tagging_chat_id = None if st.session_state.tagging_chat_id == cid else cid
                    st.rerun()

                if st.button("🔗 Sohbeti paylaşın", key=f"m_share_{cid}", use_container_width=True):
                    if pro_acik:
                        st.session_state.share_chat_id = cid
                        st.rerun()
                    else:
                        ucretli_ozellik_uyarisi("Sohbeti Paylaşma & Dışa Aktarma", "Pro")
                        st.rerun()

                pin_label = "📌 Sabitlemeyi kaldır" if sabitli_mi else "📌 Sabitle"
                if st.button(pin_label, key=f"m_pin_{cid}", use_container_width=True):
                    if sabitli_mi:
                        sohbet["pinned"] = False
                        st.session_state.pro_uyari = False
                        verileri_kaydet()
                        st.rerun()
                    else:
                        if not plus_acik and sabitli_adet >= MAX_UCRETSIZ_SABITLEME:
                            st.session_state.pro_uyari = True
                            st.rerun()
                        else:
                            sohbet["pinned"] = True
                            st.session_state.pro_uyari = False
                            verileri_kaydet()
                            st.rerun()

                if st.button("✏️ Yeniden adlandır", key=f"m_rename_{cid}", use_container_width=True):
                    st.session_state.renaming_chat_id = cid
                    st.rerun()

                unread_label = "✉️ Okundu olarak işaretle" if okunmadi_mi else "📩 Okunmadı olarak işaretle"
                if st.button(unread_label, key=f"m_unread_{cid}", use_container_width=True):
                    sohbet["unread"] = not okunmadi_mi
                    verileri_kaydet()
                    st.rerun()

                if st.button("🗑️ Sil", key=f"m_del_{cid}", use_container_width=True):
                    st.session_state.chats = [x for x in st.session_state.chats if x["id"] != cid]
                    if st.session_state.renaming_chat_id == cid:
                        st.session_state.renaming_chat_id = None
                    if st.session_state.tagging_chat_id == cid:
                        st.session_state.tagging_chat_id = None
                    if st.session_state.share_chat_id == cid:
                        st.session_state.share_chat_id = None
                    if not st.session_state.chats:
                        yeni = yeni_sohbet_olustur("Yeni Sohbet")
                        st.session_state.chats.append(yeni)
                        st.session_state.active_chat_id = None
                    elif st.session_state.active_chat_id == cid:
                        st.session_state.active_chat_id = None
                    verileri_kaydet()
                    st.rerun()

        if st.session_state.tagging_chat_id == cid:
            mevcut_etiketler = sohbet.get("tags") or []
            secilen_hazir = st.multiselect(
                "Etiketler",
                options=tum_etiketleri_topla(),
                default=[t for t in mevcut_etiketler if t in tum_etiketleri_topla()],
                key=f"tag_ms_{cid}"
            )
            ozel_etiket = st.text_input(
                "Yeni etiket (opsiyonel)",
                placeholder="Örn: Proje, Not",
                key=f"tag_custom_{cid}"
            )
            tc1, tc2 = st.columns(2)
            with tc1:
                if st.button("Kaydet", key=f"tag_save_{cid}", use_container_width=True):
                    birlesik = list(secilen_hazir)
                    if ozel_etiket.strip():
                        ek_t = ozel_etiket.strip()[:20]
                        if ek_t not in birlesik:
                            birlesik.append(ek_t)
                    sohbet["tags"] = birlesik
                    st.session_state.tagging_chat_id = None
                    verileri_kaydet()
                    st.rerun()
            with tc2:
                if st.button("Kapat", key=f"tag_close_{cid}", use_container_width=True):
                    st.session_state.tagging_chat_id = None
                    st.rerun()

        if st.session_state.renaming_chat_id == cid:
            yeni_ad = st.text_input("Yeni başlık", value=sohbet["title"], key=f"rename_input_{cid}")
            c_kaydet, c_iptal = st.columns(2)
            with c_kaydet:
                if st.button("Kaydet", key=f"rename_save_{cid}", use_container_width=True):
                    if yeni_ad.strip():
                        sohbet["title"] = yeni_ad.strip()
                        verileri_kaydet()
                    st.session_state.renaming_chat_id = None
                    st.rerun()
            with c_iptal:
                if st.button("İptal", key=f"rename_cancel_{cid}", use_container_width=True):
                    st.session_state.renaming_chat_id = None
                    st.rerun()

        if st.session_state.share_chat_id == cid:
            paylasim_metni = sohbeti_metne_cevir(sohbet)
            md_icerik = sohbeti_markdown_cevir(sohbet)
            json_icerik = sohbeti_json_cevir(sohbet)
            st.text_area("Paylaşılacak Sohbet Metni", value=paylasim_metni, height=105, key=f"share_area_{cid}")
            st.download_button(
                "📥 Metin İndir (.txt)",
                data=paylasim_metni,
                file_name=f"Kalyora_{sohbet['title'][:20]}.txt",
                mime="text/plain",
                key=f"share_dl_txt_{cid}",
                use_container_width=True
            )
            st.download_button(
                "📝 Markdown İndir (.md)",
                data=md_icerik,
                file_name=f"Kalyora_{sohbet['title'][:20]}.md",
                mime="text/markdown",
                key=f"share_dl_md_{cid}",
                use_container_width=True
            )
            st.download_button(
                "📦 JSON İndir (.json)",
                data=json_icerik,
                file_name=f"Kalyora_{sohbet['title'][:20]}.json",
                mime="application/json",
                key=f"share_dl_json_{cid}",
                use_container_width=True
            )
            if st.button("Kapat", key=f"share_close_{cid}", use_container_width=True):
                st.session_state.share_chat_id = None
                st.rerun()

    if st.session_state.pro_uyari and not plus_acik:
        st.warning(f"En fazla {MAX_UCRETSIZ_SABITLEME} sohbet ücretsiz sabitlenebilir. 10 üzeri sabitleme için Plus ve üzeri plan gerekir.")
        if st.button("👑 Planları İncele", use_container_width=True):
            st.session_state.pro_modal_acik = True
            st.session_state.odeme_adimi = 0
            st.session_state.odeme_gecis_bekliyor = False
            st.session_state.pro_uyari = False
            st.rerun()

    st.markdown("---")

    with st.expander("🎨 Tema, Karakter & API", expanded=False):
        temalar = ["Neon Siber (Mat & Göz Dostu ⚡)", "GTA 6 Vice (Wanted ⭐)", "Kalyora Moru", "Karanlık (Dark)"]
        if ultra_acik:
            temalar.extend([
                "💎 Kalyora Ultra Altın & Siber (Ultra)",
                "🌌 Kalyora Ultra Aurora (Ultra)",
                "🔥 Kalyora Ultra Kızıl Siber (Ultra)"
            ])
        secilen_tema = st.selectbox("Arayüz Teması", temalar)
        if not ultra_acik:
            st.caption("🔒 Ekstra **Ultra Temalar** (Altın & Siber, Aurora, Kızıl Siber) Kalyora Ultra planına özeldir.")

        secilen_mod = st.selectbox(
            "Asistan Karakteri",
            [
                "Dengeli & Net (Varsayılan)",
                "Kodlama Uzmanı (Developer)",
                "Yaratıcı Yazar & Fikir Üretici",
                "Hızlı & Kısa Cevaplar"
            ]
        )
        if plus_acik and secilen_mod in ("Kodlama Uzmanı (Developer)", "Yaratıcı Yazar & Fikir Üretici"):
            st.caption("✨ Plus Gelişmiş Mod aktif: daha detaylı ve yapılandırılmış yanıt üretilir.")

        if pro_acik:
            secilen_tarz = st.selectbox(
                "Yanıt Tarzı & Sıcaklık (Pro+)",
                list(TARZ_AYARLARI.keys()),
                index=0
            )
            baglam_notu = "son 40 mesaj (Ultra Sınırsız Bağlam)" if ultra_acik else "son 24 mesaj (Pro)"
            st.caption(f"🎛️ Bağlam & Hafıza Aktif: {baglam_notu} ve uzun oturum desteği açık.")
        else:
            secilen_tarz = "Dengeli"
            st.caption("🔒 Yanıt Tarzı & Sıcaklık (Dengeli / Yaratıcı / Kesin) Pro ve üzeri planlara özeldir.")

        st.markdown("**🔊 Sesli Okuma Hızı**")
        hiz_secenek = st.radio(
            "Sesli Okuma Hızı",
            options=[0.8, 1.0, 1.25],
            index=[0.8, 1.0, 1.25].index(st.session_state.speak_rate) if st.session_state.speak_rate in (0.8, 1.0, 1.25) else 1,
            format_func=lambda x: f"{x}x",
            horizontal=True,
            label_visibility="collapsed",
            key="tts_rate_radio"
        )
        st.session_state.speak_rate = float(hiz_secenek)

        sistem_api_key = sistem_groq_anahtari_al()
        if sistem_api_key:
            api_key = sistem_api_key
            st.success("✅ Sistem API Bağlantısı Aktif")
        else:
            api_key = st.text_input("Groq API Anahtarı", value="", type="password", placeholder="gsk_...")
            st.caption("Ücretsiz anahtar: console.groq.com")

    st.markdown("---")

    with st.popover("⚙️ Ayarlar", use_container_width=True):
        if st.button("⏱️ Kullanım sınırları", key="settings_usage_limits_btn", use_container_width=True):
            st.session_state.ayarlar_kullanim_sinirlari_acik = not st.session_state.ayarlar_kullanim_sinirlari_acik
            st.session_state.geri_bildirim_panel_acik = False
            st.session_state.yardim_panel_acik = False
            st.session_state.pro_modal_acik = False
            st.rerun()

        if st.button("💬 Geri bildirim gönder", key="sidebar_feedback_btn", use_container_width=True):
            st.session_state.geri_bildirim_panel_acik = not st.session_state.geri_bildirim_panel_acik
            if st.session_state.geri_bildirim_panel_acik:
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                st.session_state.yardim_panel_acik = False
            st.rerun()

        with st.popover("❓ Yardım", use_container_width=True):
            if st.button("❓ Yardım Merkezi", key="help_center_btn", use_container_width=True):
                st.session_state.yardim_panel_acik = True
                st.session_state.yardim_alt_gorunum = "merkez"
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                st.session_state.geri_bildirim_panel_acik = False
                st.rerun()
            if st.button("🛡️ Gizlilik", key="help_privacy_btn", use_container_width=True):
                st.session_state.yardim_panel_acik = True
                st.session_state.yardim_alt_gorunum = "gizlilik"
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                st.session_state.geri_bildirim_panel_acik = False
                st.rerun()

    st.caption(f"⚡ KalyoraAI • v6.61 ({aktif_plan_etiketi or 'Ücretsiz'})")

    hesap_bilgi = st.session_state.account_profile
    ad_soyad_buton_etiket = f"👤 {hesap_bilgi['full_name']}" if hesap_bilgi.get("full_name") else "👤 Ad Soyad"
    with st.container(key="kuantum_ad_soyad_btn"):
        if st.button(ad_soyad_buton_etiket, key="toggle_account_panel_btn", use_container_width=True):
            st.session_state.hesap_panel_acik = not st.session_state.hesap_panel_acik
            st.rerun()

    if st.session_state.hesap_panel_acik:
        goster_ad = hesap_bilgi.get("full_name") or "Ad Soyad"
        goster_eposta = hesap_bilgi.get("email") or ((hesap_bilgi.get("backup_emails") or [""])[0]) or "E-posta eklenmedi"
        bas_harf = (
            "".join(p[0].upper() for p in goster_ad.split()[:2] if p)
            if hesap_bilgi.get("full_name")
            else (goster_eposta[0].upper() if goster_eposta and "@" in goster_eposta else "👤")
        )
        google_yonetim_url = html.escape(hesap_bilgi.get("google_manage_url") or "https://myaccount.google.com/", quote=True)

        st.markdown(
            f"""
            <div class="kuantum-account-panel-header">
                <div class="kuantum-account-avatar">{html.escape(bas_harf)}</div>
                <div class="kuantum-account-meta">
                    <div class="kuantum-account-name">{html.escape(goster_ad)}</div>
                    <div class="kuantum-account-sub">{html.escape(goster_eposta)}</div>
                </div>
            </div>
            <a class="kuantum-google-manage-link" href="{google_yonetim_url}" target="_blank" rel="noopener noreferrer">
                <span class="kuantum-google-g">G</span>
                <span>Google Hesabınızı Yönetin</span>
            </a>
            """,
            unsafe_allow_html=True
        )

        yedek_epostalar = hesap_bilgi.get("backup_emails") or []
        if yedek_epostalar:
            st.markdown('<div class="kuantum-backup-box"><div class="kuantum-backup-title">✉️ Yedek E-postalar</div>', unsafe_allow_html=True)
            for b_mail in yedek_epostalar:
                st.markdown(f"<div class='kuantum-backup-item'>{html.escape(b_mail)}</div>", unsafe_allow_html=True)
            st.markdown("</div>", unsafe_allow_html=True)

if secilen_tema == "Kalyora Moru":
    st.markdown("""<style>.stApp { background-color: #130f26; color: #e0d9ff; }</style>""", unsafe_allow_html=True)
elif secilen_tema == "💎 Kalyora Ultra Altın & Siber (Ultra)":
    st.markdown("""
        <style>
        .stApp { background: linear-gradient(135deg, #09080f 0%, #161124 50%, #24190a 100%); color: #fde68a; }
        .stTextInput>div>div>input { color: #fef3c7; background-color: rgba(24, 18, 10, 0.88); border: 1px solid rgba(251, 191, 36, 0.45); }
        .stMarkdown, h1, h2, h3, h4, h5, h6, p { color: #fde68a !important; text-shadow: 0 0 10px rgba(251, 191, 36, 0.22); }
        .stButton>button, .stFormSubmitButton>button, div[data-testid="stPopover"]>button, div[data-testid="stPopoverBody"] .stButton>button {
            background: linear-gradient(90deg, #78350f, #1e1b4b) !important;
            color: #fef3c7 !important;
            font-weight: 600 !important;
            border: 1px solid rgba(251, 191, 36, 0.5) !important;
            box-shadow: 0 0 14px rgba(245, 158, 11, 0.25) !important;
        }
        .stButton>button:hover, .stFormSubmitButton>button:hover, div[data-testid="stPopover"]>button:hover, div[data-testid="stPopoverBody"] .stButton>button:hover {
            background: linear-gradient(90deg, #92400e, #312e81) !important;
            color: #ffffff !important;
        }
        </style>
    """, unsafe_allow_html=True)
elif secilen_tema == "🌌 Kalyora Ultra Aurora (Ultra)":
    st.markdown("""
        <style>
        .stApp { background: linear-gradient(135deg, #050b18 0%, #0d2238 50%, #1e1035 100%); color: #a5f3fc; }
        .stTextInput>div>div>input { color: #cffafe; background-color: rgba(8, 22, 40, 0.88); border: 1px solid rgba(34, 211, 238, 0.45); }
        .stMarkdown, h1, h2, h3, h4, h5, h6, p { color: #a5f3fc !important; text-shadow: 0 0 10px rgba(34, 211, 238, 0.24); }
        .stButton>button, .stFormSubmitButton>button, div[data-testid="stPopover"]>button, div[data-testid="stPopoverBody"] .stButton>button {
            background: linear-gradient(90deg, #0e7490, #4c1d95) !important;
            color: #ecfeff !important;
            font-weight: 600 !important;
            border: 1px solid rgba(34, 211, 238, 0.5) !important;
            box-shadow: 0 0 14px rgba(34, 211, 238, 0.24) !important;
        }
        .stButton>button:hover, .stFormSubmitButton>button:hover, div[data-testid="stPopover"]>button:hover, div[data-testid="stPopoverBody"] .stButton>button:hover {
            background: linear-gradient(90deg, #155e75, #5b21b6) !important;
            color: #ffffff !important;
        }
        </style>
    """, unsafe_allow_html=True)
elif secilen_tema == "🔥 Kalyora Ultra Kızıl Siber (Ultra)":
    st.markdown("""
        <style>
        .stApp { background: linear-gradient(135deg, #0b0709 0%, #1f0c14 50%, #2d0f18 100%); color: #fecdd3; }
        .stTextInput>div>div>input { color: #ffe4e6; background-color: rgba(28, 10, 16, 0.88); border: 1px solid rgba(251, 113, 133, 0.45); }
        .stMarkdown, h1, h2, h3, h4, h5, h6, p { color: #fecdd3 !important; text-shadow: 0 0 10px rgba(244, 63, 94, 0.24); }
        .stButton>button, .stFormSubmitButton>button, div[data-testid="stPopover"]>button, div[data-testid="stPopoverBody"] .stButton>button {
            background: linear-gradient(90deg, #881337, #4c0519) !important;
            color: #ffe4e6 !important;
            font-weight: 600 !important;
            border: 1px solid rgba(251, 113, 133, 0.5) !important;
            box-shadow: 0 0 14px rgba(244, 63, 94, 0.25) !important;
        }
        .stButton>button:hover, .stFormSubmitButton>button:hover, div[data-testid="stPopover"]>button:hover, div[data-testid="stPopoverBody"] .stButton>button:hover {
            background: linear-gradient(90deg, #9f1239, #881337) !important;
            color: #ffffff !important;
        }
        </style>
    """, unsafe_allow_html=True)
elif secilen_tema == "Neon Siber (Mat & Göz Dostu ⚡)":
    st.markdown("""
        <style>
        .stApp { background: linear-gradient(135deg, #07090d 0%, #0d131f 50%, #161426 100%); color: #8ce8d5; }
        .stTextInput>div>div>input { color: #a3f0e0; background-color: rgba(13, 19, 31, 0.85); border: 1px solid rgba(0, 255, 204, 0.25); }
        .stMarkdown, h1, h2, h3, h4, h5, h6, p { color: #9ae6d6 !important; text-shadow: 0 0 8px rgba(0, 255, 204, 0.24); }
        .stButton>button, .stFormSubmitButton>button, div[data-testid="stPopover"]>button, div[data-testid="stPopoverBody"] .stButton>button {
            background: linear-gradient(90deg, #134e4a, #1e3a8a) !important;
            color: #ccfbf1 !important;
            font-weight: 600 !important;
            border: 1px solid rgba(45, 212, 191, 0.35) !important;
            box-shadow: 0 0 12px rgba(20, 184, 166, 0.22) !important;
        }
        .stButton>button:hover, .stFormSubmitButton>button:hover, div[data-testid="stPopover"]>button:hover, div[data-testid="stPopoverBody"] .stButton>button:hover {
            background: linear-gradient(90deg, #115e59, #312e81) !important;
            color: #ffffff !important;
            box-shadow: 0 0 16px rgba(45, 212, 191, 0.36) !important;
        }
        </style>
    """, unsafe_allow_html=True)
elif secilen_tema == "GTA 6 Vice (Wanted ⭐)":
    st.markdown("""
        <style>
        .stApp {
            background: linear-gradient(135deg, rgba(27, 0, 58, 0.9) 0%, rgba(74, 0, 51, 0.8) 50%, rgba(255, 65, 108, 0.7) 100%),
                url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='100' height='100' viewBox='0 0 100 100'%3E%3Ctext y='.9em' font-size='90' opacity='0.05' fill='%23FFEB3B'%3E⭐%3C/text%3E%3C/svg%3E");
            background-size: cover, 80px 80px; background-blend-mode: overlay; color: #ffffff;
        }
        .stTextInput>div>div>input { color: #000000; background-color: rgba(255, 255, 255, 0.9); }
        .stMarkdown, h1, h2, h3, h4, h5, h6, p { color: #ffffff !important; text-shadow: 2px 2px 4px #000000; }
        .stButton>button, .stFormSubmitButton>button, div[data-testid="stPopover"]>button, div[data-testid="stPopoverBody"] .stButton>button {
            background-color: #ff416c !important;
            color: white !important;
            border: none !important;
        }
        </style>
    """, unsafe_allow_html=True)

aktif_ruh_hali_adi = st.session_state.get("ruh_hali_modu", "Normal") if plus_aktif_mi() else "Normal"
if aktif_ruh_hali_adi not in RUH_HALI_AYARLARI:
    aktif_ruh_hali_adi = "Normal"
aktif_ruh_bilgi = RUH_HALI_AYARLARI[aktif_ruh_hali_adi]

if aktif_ruh_hali_adi != "Normal":
    st.markdown(f"""
        <style>
        .stButton>button, .stFormSubmitButton>button, div[data-testid="stPopover"]>button, div[data-testid="stPopoverBody"] .stButton>button {{
            background: {aktif_ruh_bilgi['btn_bg']} !important;
            color: {aktif_ruh_bilgi['text_color']} !important;
            border: 1px solid {aktif_ruh_bilgi['accent']} !important;
            box-shadow: 0 0 14px {aktif_ruh_bilgi['glow']} !important;
        }}
        </style>
    """, unsafe_allow_html=True)

if st.session_state.get("okuma_modu_aktif", True):
    plus_tipografi_css = """
        div[data-testid="stChatMessage"] p,
        div[data-testid="stChatMessage"] li {
            font-size: 1.06rem !important;
            line-height: 1.82 !important;
        }
    """ if plus_aktif_mi() else ""
    st.markdown(f"""
        <style>
        div[data-testid="stChatMessage"] {{
            background-color: rgba(24, 32, 44, 0.78) !important;
            border: 1px solid rgba(148, 163, 184, 0.24) !important;
            border-radius: 14px !important;
            padding: 0.75rem 0.95rem !important;
        }}
        {plus_tipografi_css}
        </style>
    """, unsafe_allow_html=True)

with st.container(key="kuantum_ust_bar"):
    top_left_spacer, top_share_col, top_right_pro = st.columns([4.4, 2.2, 3.4], gap="small")
    with top_share_col:
        if st.button("🔗 Paylaş", key="top_right_share_btn", use_container_width=True):
            st.session_state.ust_paylas_panel_acik = not st.session_state.ust_paylas_panel_acik
            st.session_state.ust_paylas_kopyalandi = False
            st.rerun()

    with top_right_pro:
        ust_buton_yazi = f"👑 Kalyora {aktif_plan_etiketi} Aktif" if plan_aktif else "👑 Planlar & Pro"
        if st.button(ust_buton_yazi, key="top_right_pro_btn", use_container_width=True):
            st.session_state.pro_modal_acik = True
            st.session_state.odeme_adimi = 1
            st.session_state.odeme_gecis_bekliyor = False
            st.session_state.secilen_odeme_plan_id = None
            st.session_state.ayarlar_kullanim_sinirlari_acik = False
            st.rerun()

components.html("""
<script>
(function() {
    function fixTopBar() {
        const doc = window.parent ? window.parent.document : document;
        if (!doc || window.parent.innerWidth > 640) return;
        const bar = doc.querySelector('[class*="st-key-kuantum_ust_bar"]');
        if (!bar) return;

        bar.style.setProperty("position", "fixed", "important");
        bar.style.setProperty("top", "4.5rem", "important");
        bar.style.setProperty("right", "0.35rem", "important");
        bar.style.setProperty("left", "auto", "important");
        bar.style.setProperty("width", "auto", "important");
        bar.style.setProperty("max-width", "calc(100vw - 0.7rem)", "important");
        bar.style.setProperty("overflow", "visible", "important");
        bar.style.setProperty("z-index", "100000", "important");

        const buttons = bar.querySelectorAll("button");
        buttons.forEach(function(btn) {
            btn.style.setProperty("width", "auto", "important");
            btn.style.setProperty("min-width", "0", "important");
            btn.style.setProperty("max-width", "none", "important");
            btn.style.setProperty("white-space", "nowrap", "important");
            btn.style.setProperty("overflow", "visible", "important");
            btn.style.setProperty("text-overflow", "clip", "important");
            btn.style.setProperty("padding", "0.18rem 0.36rem", "important");
            btn.style.setProperty("font-size", "0.62rem", "important");

            btn.querySelectorAll("*").forEach(function(el) {
                el.style.setProperty("width", "auto", "important");
                el.style.setProperty("min-width", "0", "important");
                el.style.setProperty("max-width", "none", "important");
                el.style.setProperty("white-space", "nowrap", "important");
                el.style.setProperty("overflow", "visible", "important");
                el.style.setProperty("text-overflow", "clip", "important");
            });
        });

        let totalBtnWidth = 4;
        buttons.forEach(function(btn) {
            totalBtnWidth += btn.getBoundingClientRect().width;
        });
        const maxAllowed = window.parent.innerWidth - 12;
        if (totalBtnWidth > maxAllowed) {
            buttons.forEach(function(btn) {
                btn.style.setProperty("font-size", "0.56rem", "important");
                btn.style.setProperty("padding", "0.16rem 0.28rem", "important");
            });
        }
    }

    fixTopBar();
    setTimeout(fixTopBar, 120);
    setTimeout(fixTopBar, 400);
    if (window.parent) {
        window.parent.addEventListener("resize", fixTopBar);
    }
})();
</script>
""", height=0, width=0)

if st.session_state.ust_paylas_panel_acik:
    paylasim_hedef = aktif_sohbet or (st.session_state.chats[0] if st.session_state.chats else yeni_sohbet_olustur("Kalyora.ai"))
    paylasim_url = sohbet_paylasim_baglantisi_uret(paylasim_hedef)
    sosyal_linkler = sosyal_paylasim_linkleri_uret(paylasim_hedef, paylasim_url)
    with st.container(border=True):
        p_ust_sol, p_ust_sag = st.columns([8.2, 1.8])
        with p_ust_sol:
            st.markdown('<div class="kuantum-share-title">🔗 Paylaşılabilir herkese açık bağlantı</div>', unsafe_allow_html=True)
        with p_ust_sag:
            if st.button("✖", key="close_top_share_panel", use_container_width=True):
                st.session_state.ust_paylas_panel_acik = False
                st.session_state.ust_paylas_kopyalandi = False
                st.rerun()

        b_link_col, b_copy_col = st.columns([7.6, 2.4], gap="small")
        with b_link_col:
            st.markdown(
                f'<div class="kuantum-share-link-bar"><span>{html.escape(paylasim_url)}</span></div>',
                unsafe_allow_html=True
            )
        with b_copy_col:
            if st.button("📋 Bağlantıyı Kopyala", key="copy_top_share_link_btn", use_container_width=True):
                st.session_state.ust_paylas_kopyalandi = True
                st.rerun()

        if st.session_state.ust_paylas_kopyalandi:
            st.success("Bağlantı kopyalandı ✅")
            guvenli_paylas_url = json.dumps(paylasim_url)
            components.html(f"""
                <script>
                (function() {{
                    const txt = {guvenli_paylas_url};
                    if (window.parent && window.parent.navigator && window.parent.navigator.clipboard) {{
                        window.parent.navigator.clipboard.writeText(txt).catch(() => {{}});
                    }} else if (navigator.clipboard) {{
                        navigator.clipboard.writeText(txt).catch(() => {{}});
                    }}
                }})();
                </script>
            """, height=0, width=0)

        sosyal_kart_meta = [
            ("LinkedIn", "in", sosyal_linkler["LinkedIn"]),
            ("Facebook", "f", sosyal_linkler["Facebook"]),
            ("X", "𝕏", sosyal_linkler["X"]),
            ("Threads", "@", sosyal_linkler["Threads"]),
            ("Google", "G", sosyal_linkler["Google"]),
            ("Reddit", "🤖", sosyal_linkler["Reddit"])
        ]
        kartlar_html = "".join(
            f'<a class="kuantum-social-btn" href="{html.escape(href, quote=True)}" target="_blank" rel="noopener noreferrer">'
            f'<span class="kuantum-social-icon">{html.escape(ikon)}</span>'
            f'<span>{html.escape(ad)}</span>'
            f'</a>'
            for ad, ikon, href in sosyal_kart_meta
        )
        st.markdown(f'<div class="kuantum-social-grid">{kartlar_html}</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="kuantum-share-note">ⓘ Herkese açık bağlantılar yeniden paylaşılabilir. Sorumlu bir şekilde paylaşın, istediğiniz zaman silin. Üçüncü taraflarca yapılan paylaşımlar onların politikalarına tabidir.</div>',
            unsafe_allow_html=True
        )

if st.session_state.ayarlar_kullanim_sinirlari_acik and bilgisayar_modu_aktif:
    now_tr = datetime.datetime.now(TR_TZ)
    yarin_tr = (now_tr + datetime.timedelta(days=1)).replace(hour=2, minute=35, second=0, microsecond=0)
    if now_tr.hour < 2 or (now_tr.hour == 2 and now_tr.minute < 35):
        yarin_tr = now_tr.replace(hour=2, minute=35, second=0, microsecond=0)
    haftalik_bitis = now_tr + datetime.timedelta(days=5)
    k_kul = int(st.session_state.get("daily_quota_used", 0))
    k_lim = gunluk_kota_limiti()

    with st.container(border=True):
        ks_geri, ks_bas, ks_kapat = st.columns([2.2, 5.8, 2.0])
        with ks_geri:
            if st.button("← Sohbete Dön", key="back_to_chat_from_limits_btn", use_container_width=True):
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                st.rerun()
        with ks_bas:
            st.markdown("### Kullanım sınırları")
            st.caption("Kalyora.ai kullanım sınırları planınıza bağlıdır. Gelişmiş modeller ve özellikler kullanım hakkınızı daha fazla tüketebilir.")
            st.caption("Az önce güncellendi")
        with ks_kapat:
            if st.button("Kapat", key="close_usage_limits_btn", use_container_width=True):
                st.session_state.ayarlar_kullanim_sinirlari_acik = False
                st.rerun()

        if k_lim is None:
            st.info("♾️ **Kalyora Ultra Aktif:** Günlük mesaj sınırınız sınırsızdır.")
            mevcut_yuzde = 0.15
            mevcut_etiket = "%15 kullanıldı"
        else:
            mevcut_yuzde = min(1.0, max(0.0, k_kul / k_lim))
            mevcut_etiket = f"%{int(round(mevcut_yuzde * 100))} kullanıldı ({k_kul}/{k_lim})"
            if mevcut_yuzde >= 1.0:
                st.error("🚫 **Kullanım sınırınıza ulaştınız.** Sınırınız sıfırlanana kadar bazı özellikler kullanılamaz. Hemen devam etmek için yükseltin.")

        if st.button("Yükselt", key="usage_limits_upgrade_btn", use_container_width=True, type="primary"):
            st.session_state.pro_modal_acik = True
            st.session_state.ayarlar_kullanim_sinirlari_acik = False
            st.session_state.odeme_adimi = 0
            st.session_state.odeme_gecis_bekliyor = False
            st.rerun()

        st.markdown(f"**Mevcut kullanım** &nbsp; <span style='opacity:0.8;'>Saat {yarin_tr.strftime('%H:%M')} itibarıyla yenilenir</span>", unsafe_allow_html=True)
        m_bar_col, m_pct_col = st.columns([7.5, 2.5])
        with m_bar_col:
            st.progress(mevcut_yuzde)
        with m_pct_col:
            st.caption(mevcut_etiket)

        haftalik_oran = 0.11 if not ultra_acik else 0.05
        st.markdown(f"**Haftalık sınır** &nbsp; <span style='opacity:0.8;'>{haftalik_bitis.strftime('%d %b')} saat 22:35 itibarıyla yenilenir</span>", unsafe_allow_html=True)
        h_bar_col, h_pct_col = st.columns([7.5, 2.5])
        with h_bar_col:
            st.progress(haftalik_oran)
        with h_pct_col:
            st.caption(f"%{int(round(haftalik_oran * 100))} kullanıldı")


if st.session_state.geri_bildirim_panel_acik:
    _, gb_sag = st.columns([3.2, 6.8], gap="medium")
    with gb_sag:
        with st.container(border=True):
            gb_bas, gb_kapat = st.columns([8.2, 1.8])
            with gb_bas:
                st.markdown("### 💬 Geri bildirim gönder")
                st.caption("Deneyiminizi iyileştirmek için görüş, hata raporu veya önerilerinizi paylaşın.")
            with gb_kapat:
                if st.button("Kapat", key="close_feedback_panel_btn", use_container_width=True):
                    st.session_state.geri_bildirim_panel_acik = False
                    st.rerun()

            gb_tur = st.selectbox(
                "Geri bildirim türü",
                ["Öneri", "Hata Bildirimi", "Arayüz / Tasarım", "Diğer"],
                key="feedback_type_select"
            )
            gb_metin = st.text_area(
                "Açıklama",
                placeholder="Ne yaşadığınızı veya hangi özelliği görmek istediğinizi yazın...",
                height=90,
                key="feedback_text_area"
            )
            if st.button("Gönder", key="submit_feedback_btn", use_container_width=True, type="primary"):
                if gb_metin.strip():
                    json_ok, mail_ok, mail_not = geri_bildirim_isle(
                        gb_tur,
                        gb_metin.strip(),
                        (aktif_sohbet or {}).get("title") or "Yeni Sohbet"
                    )
                    if json_ok and mail_ok:
                        st.success(f"✅ Geri bildiriminiz `{GERI_BILDIRIM_DOSYASI}` dosyasına kaydedildi ve e-postanıza gönderildi!")
                    elif json_ok:
                        st.success(f"✅ Geri bildiriminiz `{GERI_BILDIRIM_DOSYASI}` dosyasına kaydedildi.")
                        st.info(f"ℹ️ {mail_not}")
                    else:
                        st.error("⚠️ Geri bildirim kaydedilirken bir sorun oluştu.")
                    st.rerun()
                else:
                    st.warning("Lütfen önce geri bildirim metni girin.")

            if st.session_state.geri_bildirim_gecmisi:
                st.caption("Son gönderilen geri bildirimler:")
                for kayit in st.session_state.geri_bildirim_gecmisi[:3]:
                    st.caption(f"• [{kayit['at']}] **{kayit['type']}**: {kayit['text']}")

if st.session_state.yardim_panel_acik:
    with st.container(border=True):
        yd_bas, yd_kapat = st.columns([8.2, 1.8])
        with yd_bas:
            if st.session_state.yardim_alt_gorunum == "gizlilik":
                st.markdown("### 🛡️ Gizlilik")
            else:
                st.markdown("### ❓ Yardım Merkezi")
        with yd_kapat:
            if st.button("Kapat", key="close_help_panel_btn", use_container_width=True):
                st.session_state.yardim_panel_acik = False
                st.rerun()

        if st.session_state.yardim_alt_gorunum == "gizlilik":
            st.markdown(
                "- **Yerel Sohbet Kaydı:** Sohbetleriniz yerel JSON dosyasında saklanır.\n"
                "- **API Anahtarı:** Groq API anahtarınız oturum ve sistem yapılandırması kapsamında işlenir.\n"
                "- **Yanıt Doğrulama:** Kalyora.ai yapay zeka asistanıdır; kritik bilgileri resmi kaynaklardan doğrulayın."
            )
        else:
            st.markdown(
                "- **Kullanım Sınırları:** Sol menüdeki **⚙️ Ayarlar > ⏱️ Kullanım sınırları** üzerinden güncel kotayı ve yenilenme saatini görebilirsin.\n"
                "- **Görsel & Kamera:** `+ Araçlar` menüsünden **🖼️ Fotoğraflar** veya **📷 Kamera** seçerek fotoğraf analiz ettirebilirsin.\n"
                "- **Klavye Kısayolları:** `Enter` mesaj gönderir, `Shift + Enter` yeni satır ekler, `Esc` açık menü/panel işlemlerinde iptal kolaylığı sağlar."
            )

if st.session_state.mola_uyari_acik:
    with st.container(border=True):
        m_sol, m_sag = st.columns([7.8, 2.2], gap="small")
        with m_sol:
            st.markdown("### ⏳ Kısa bir ara verin")
            st.markdown(
                f"Bir süredir ({MOLA_ARALIGI_DAKIKA:g} dakikadır) **Kalyora.ai** ile sohbet ediyorsunuz. "
                "İnsan olmayan bir yapay zeka asistanıyla konuşurken ara vermeniz faydalı olabilir."
            )
        with m_sag:
            st.write("")
            if st.button("Anladım", key="mola_anladim_btn", use_container_width=True, type="primary"):
                st.session_state.mola_uyari_acik = False
                st.session_state.mola_baslangic_ts = time.monotonic()
                st.rerun()

if st.session_state.odak_tamamlandi:
    with st.container(border=True):
        ot_sol, ot_sag = st.columns([7.8, 2.2], gap="small")
        with ot_sol:
            st.success("🎯 **25 Dakikalık Odak Seansı Tamamlandı!** Kısa bir nefes alıp istersen yeni bir odak başlatabilirsin.")
        with ot_sag:
            if st.button("Tamam", key="odak_tamamlandi_kapat_btn", use_container_width=True):
                st.session_state.odak_tamamlandi = False
                st.rerun()

if st.session_state.pro_modal_acik:
    if not adim_aktif_mi:
        with st.container(border=True):
            baslik_col, kapat_col = st.columns([8.2, 1.8])
            with baslik_col:
                st.markdown("### Bu Araçlara daha fazla erişim Sağlanabilir: Kalyora.ai")
                st.caption("Dilediğiniz zaman iptal edebilirsiniz. Plan seçerek Kalyora.ai avantajlarını aktifleştirebilirsiniz.")
            with kapat_col:
                if st.button("✖ Kapat", key="close_pro_modal", use_container_width=True):
                    st.session_state.pro_modal_acik = False
                    st.session_state.odeme_adimi = 0
                    st.session_state.odeme_gecis_bekliyor = False
                    st.session_state.secilen_odeme_plan_id = None
                    st.rerun()

            odeme_akisi_bileseni_ciz("main", plan_aktif)
    else:
        odeme_akisi_bileseni_ciz("main", plan_aktif)


if not api_key:
    st.markdown("<h1 style='text-align: center; font-size: 2.8rem;'>⚡ Kalyora.ai</h1>", unsafe_allow_html=True)
    st.markdown("<h4 style='text-align: center;'>KalyoraAI | Akıllı Asistan Platformu</h4>", unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.info("👈 Başlamak için sol menüdeki **Tema, Karakter & API** bölümünden **Groq API Anahtarını** gir.")
else:
    client = Groq(api_key=api_key)

    st.markdown("<h1 style='text-align: center; margin-bottom: 0;'>⚡ Kalyora.ai</h1>", unsafe_allow_html=True)

    if aktif_sohbet is None:
        st.markdown(
            "<p style='text-align: center; opacity: 0.85; margin-bottom: 0.02rem; margin-top: 0;'>Yeni bir soru yaz veya sol menüden geçmiş sohbetlerini seç.</p>",
            unsafe_allow_html=True
        )
    else:
        aktif_etiket_metni = f" &nbsp; `🏷️ {', '.join(aktif_sohbet.get('tags') or [])}`" if aktif_sohbet.get("tags") else ""
        st.markdown(
            f"<p style='text-align: center; opacity: 0.85; margin-bottom: 0.02rem; margin-top: 0;'>{aktif_sohbet['title']}{aktif_etiket_metni}</p>",
            unsafe_allow_html=True
        )

    if aktif_sohbet is not None:
        hedef_not_metni = str(aktif_sohbet.get("goal_note") or "").strip()
        odak_u1, odak_u2, odak_u3 = st.columns([5.2, 2.4, 2.4], gap="small")
        with odak_u1:
            if hedef_not_metni:
                st.caption(f"🎯 **Sohbet Hedefi:** {hedef_not_metni}")
            else:
                st.caption("🎯 Sohbet hedef notu eklenmemiş")
        with odak_u2:
            if st.button("✏️ Hedef Notu", key="toggle_goal_note_btn", use_container_width=True):
                st.session_state.hedef_not_duzenle = not st.session_state.hedef_not_duzenle
                st.rerun()
        with odak_u3:
            if st.session_state.odak_aktif:
                kalan_sn = max(0, int(st.session_state.odak_bitis_ts - time.monotonic()))
                dk, sn = divmod(kalan_sn, 60)
                if st.button(f"⏱️ {dk:02d}:{sn:02d} (Durdur)", key="stop_focus_timer_btn", use_container_width=True):
                    st.session_state.odak_aktif = False
                    st.rerun()
            else:
                if st.button("🎯 25dk Odak", key="start_focus_timer_btn", use_container_width=True):
                    st.session_state.odak_aktif = True
                    st.session_state.odak_tamamlandi = False
                    st.session_state.odak_bitis_ts = time.monotonic() + ODAK_SURESI_SANIYE
                    st.rerun()

        if st.session_state.hedef_not_duzenle:
            with st.container(border=True):
                yeni_hedef = st.text_input(
                    "Bu sohbetteki kısa hedef veya karar notu",
                    value=hedef_not_metni,
                    placeholder="Örn: Login hatasını çöz ve kodları sadeleştir",
                    max_chars=180,
                    key="chat_goal_note_input"
                )
                hn1, hn2 = st.columns(2)
                with hn1:
                    if st.button("Kaydet", key="save_goal_note_btn", use_container_width=True, type="primary"):
                        aktif_sohbet["goal_note"] = yeni_hedef.strip()[:180]
                        st.session_state.hedef_not_duzenle = False
                        verileri_kaydet()
                        st.rerun()
                with hn2:
                    if st.button("Kapat", key="close_goal_note_btn", use_container_width=True):
                        st.session_state.hedef_not_duzenle = False
                        st.rerun()

    kota_kullanilan = int(st.session_state.get("daily_quota_used", 0))
    kota_limit = gunluk_kota_limiti()
    if kota_limit is None:
        st.caption(f"📊 Günlük Kullanım: **{kota_kullanilan} mesaj** • ♾️ Kalyora Ultra Sınırsız Kota")
    else:
        oran = min(1.0, max(0.0, kota_kullanilan / kota_limit))
        k_col1, k_col2 = st.columns([6.5, 3.5], gap="small")
        with k_col1:
            st.progress(oran)
        with k_col2:
            st.caption(f"📊 Günlük Kullanım: **{kota_kullanilan} / {kota_limit}** ({aktif_plan_etiketi or 'Ücretsiz'})")

        kalan_mesaj = kota_limit - kota_kullanilan
        if kalan_mesaj <= 0:
            st.error("🚫 Günlük mesaj kotan doldu! Bugünlük yeni mesaj gönderemezsin; plan yükseltebilir veya yarın devam edebilirsin.")
        elif oran >= 0.8:
            st.warning(f"⚠️ Günlük kotanın sonuna yaklaşıyorsun! Kalan mesaj hakkın: **{kalan_mesaj}**. Kota dolunca bugünlük yeni mesaj gönderemezsin.")

    okuma_aktif = bool(st.session_state.get("okuma_modu_aktif", True))
    with st.container(key="kuantum_mod_satiri"):
        k_alt2, k_alt3 = st.columns([5.0, 5.0], gap="small")
        with k_alt2:
            if plus_aktif_mi():
                ruh_secenekleri = list(RUH_HALI_AYARLARI.keys())
                secilen_ruh_hali = st.selectbox(
                    "Ruh Hali Modu",
                    ruh_secenekleri,
                    index=ruh_secenekleri.index(aktif_ruh_hali_adi),
                    label_visibility="collapsed",
                    help="Ruh Hali / Enerji Modu (Plus+)",
                    key="ruh_hali_secici"
                )
                if secilen_ruh_hali != aktif_ruh_hali_adi:
                    st.session_state.ruh_hali_modu = secilen_ruh_hali
                    st.rerun()
            else:
                if st.button("✨ Ruh Hali Modu", key="locked_mood_btn", help="Ruh Hali Modu Açık", use_container_width=True):
                    st.session_state.ruh_hali_modu = "Normal" if st.session_state.get("ruh_hali_modu") == "Gaza geldim" else "Gaza geldim"
                    st.rerun()
        with k_alt3:
            okuma_btn_yazi = "🌙 Okuma: Açık" if okuma_aktif else "🌙 Okuma Modu"
            okuma_yardim = (
                "Göz Dostu / Okuma Modu: Arka plan yumuşatma açık + Plus satır aralığı & yazı boyutu aktif"
                if plus_aktif_mi() else
                "Göz Dostu / Okuma Modu: Arka plan yumuşatma açık"
            )
            if st.button(okuma_btn_yazi, key="toggle_reading_mode_btn", help=okuma_yardim, use_container_width=True):
                st.session_state.okuma_modu_aktif = not okuma_aktif
                verileri_kaydet()
                st.rerun()

    st.markdown("<hr style='margin: 0.02rem 0 0.03rem 0;'>", unsafe_allow_html=True)

    if st.session_state.get("active_plan") == "plus":
        r_col1, r_col2 = st.columns([7.0, 3.0], gap="small")
        with r_col1:
            st.caption("✨ **Kalyora Plus Aktif:** 100 günlük mesaj, ruh hali modu, okuma modu tipografisi, mini bulmaca, şablonlar ve hızlı özet açık.")
        with r_col2:
            rehber_btn_yazi = "📖 Plus Rehberi Kapat" if st.session_state.plus_rehber_acik else "📖 Plus Rehberi"
            if st.button(rehber_btn_yazi, key="toggle_plus_guide_btn", use_container_width=True):
                st.session_state.plus_rehber_acik = not st.session_state.plus_rehber_acik
                st.rerun()

        if st.session_state.plus_rehber_acik:
            with st.container(border=True):
                st.markdown("**⚡ Kalyora Plus ile Neler Açıldı?**")
                st.markdown(
                    "- **100 Günlük Mesaj Kotası & Sınırsız Sabitleme:** Günlük 100 mesaj hakkı ve sınırsız sohbet sabitleme açık.\n"
                    "- **Ruh Hali / Enerji Modu:** *Yorgunum*, *Gaza geldim* ve *Kafam karışık* modlarıyla arayüz tonu ve asistan üslubu değişir.\n"
                    "- **Göz Dostu / Okuma Modu (Satır Aralığı & Yazı Boyutu):** Arka plan yumuşatmaya ek olarak Plus planında satır aralığı ve yazı boyutu rahatlatılır.\n"
                    "- **Günlük Mini Bulmaca / Bilmaca:** Araç çubuğundaki **🧩 Bulmaca** butonuyla tek tıkla bilmece, şifre çözme ve kelime oyunu açabilirsin.\n"
                    "- **Gelişmiş Kodlama & Fikir Modları:** Sol alttan *Kodlama Uzmanı* veya *Yaratıcı Yazar & Fikir Üretici* seçtiğinde derinleştirilmiş mod çalışır.\n"
                    "- **Kesintisiz Sesli Kullanım:** Mikrofon (`🎤`) panelinde kesintisiz mod aktif kalır.\n"
                    "- **Hızlı Dosya & Not Özeti:** `+ Araçlar` içindeki *Dosya Yükleyin* ve *Not Defteri* panellerinde **⚡ Tek Seferde Özetle** butonu açılır.\n"
                    "- **Hazır Şablon Seçici:** Üstteki şablon kutusundan *Kod Hata Ayıkla*, *Kısa Özet Çıkar*, *İngilizce Çeviri* veya *Beyin Fırtınası* seçebilirsin."
                )

    elif st.session_state.get("active_plan") == "pro":
        p_col1, p_col2 = st.columns([7.0, 3.0], gap="small")
        with p_col1:
            st.caption("👑 **Kalyora Pro Aktif:** Geniş bağlam (24 mesaj), mesaj favorileri (🔖), web kaynak sentezi, dışa aktarma ve yanıt tarzı açık.")
        with p_col2:
            pro_rehber_yazi = "📖 Pro Rehberi Kapat" if st.session_state.pro_rehber_acik else "📖 Pro Rehberi"
            if st.button(pro_rehber_yazi, key="toggle_pro_guide_btn", use_container_width=True):
                st.session_state.pro_rehber_acik = not st.session_state.pro_rehber_acik
                st.rerun()

        if st.session_state.pro_rehber_acik:
            with st.container(border=True):
                st.markdown("**👑 Kalyora Pro ile Neler Açıldı?**")
                st.markdown(
                    "- **Mesaj Yer İmi (Favoriler):** Yanıtların altındaki **🔖** butonuyla önemli bulduğun yanıtları yıldızlayıp **🔖 Favoriler** listesinde tek yerde görebilirsin.\n"
                    "- **Daha Geniş Bağlam & Uzun Oturum Desteği:** Sohbet geçmişinden son **24 mesaj** bağlama taşınır ve uzun sohbetlerde konu bütünlüğü korunur.\n"
                    "- **Detaylı Web Kaynak Sentezi:** Güncel aramalarda daha fazla kaynak toplanıp birlikte sentezlenir ve *Kaynakları Göster* menüsünden incelenir.\n"
                    "- **Sohbeti Dışa Aktarma & Paylaşma:** Sağ üstteki `📤` menüsünden **.md**, **.json** ve **.txt** olarak indirebilir veya sol menüden paylaşabilirsin.\n"
                    "- **Yanıt Tarzı & Sıcaklık Ayarı:** Sol alttaki *Tema, Karakter & API* menüsünden **Dengeli / Yaratıcı / Kesin** tarzını seçebilirsin.\n"
                    "- **Tüm Plus Avantajları:** Ruh hali modu, okuma modu tipografisi, günlük mini bulmaca, şablon seçici, hızlı dosya/not özeti, sınırsız sabitleme ve gelişmiş modlar da dahildir."
                )

    elif ultra_acik:
        st.caption("💎 **Kalyora Ultra Aktif:** Hızlı model yönlendirme, 40 mesaj bağlam, PDF/DOCX belge desteği, 3 özel tema ve yedekleme açık.")
        u_btn1, u_btn2 = st.columns([5.0, 5.0], gap="small")
        with u_btn1:
            yedek_btn_yazi = "💾 Yedeklemeyi Kapat" if st.session_state.ultra_yedek_panel_acik else "💾 Yedek & Geri Yükle"
            if st.button(yedek_btn_yazi, key="toggle_ultra_backup_btn", use_container_width=True):
                st.session_state.ultra_yedek_panel_acik = not st.session_state.ultra_yedek_panel_acik
                st.rerun()
        with u_btn2:
            ultra_rehber_yazi = "📖 Ultra Rehberi Kapat" if st.session_state.ultra_rehber_acik else "📖 Ultra Rehberi"
            if st.button(ultra_rehber_yazi, key="toggle_ultra_guide_btn", use_container_width=True):
                st.session_state.ultra_rehber_acik = not st.session_state.ultra_rehber_acik
                st.rerun()

        if st.session_state.ultra_yedek_panel_acik:
            with st.container(border=True):
                st.markdown("**💾 Kalyora Ultra — Yedekleme & Geri Yükleme (.json)**")
                st.caption("Tüm sohbetlerini ve ayarlarını tek seferde JSON veya Markdown yedek dosyası olarak indirebilir veya JSON yedeğini geri yükleyebilirsin.")
                yd_c1, yd_c2 = st.columns(2)
                with yd_c1:
                    st.download_button(
                        "📦 Tüm Sohbet & Ayar Yedeği (.json)",
                        data=tum_sohbetleri_yedek_json_olustur(secili_tema, secilen_mod, secilen_tarz),
                        file_name="Kalyora_Ultra_Tam_Yedek.json",
                        mime="application/json",
                        key="ultra_dl_all_json",
                        use_container_width=True
                    )
                with yd_c2:
                    st.download_button(
                        "📝 Tüm Sohbetler Arşivi (.md)",
                        data=tum_sohbetleri_yedek_md_olustur(),
                        file_name="Kalyora_Ultra_Tum_Sohbetler.md",
                        mime="text/markdown",
                        key="ultra_dl_all_md",
                        use_container_width=True
                    )

                st.markdown("---")
                geri_yukle_dosya = st.file_uploader(
                    "Yedek dosyasını seç (.json)",
                    type=["json"],
                    key="ultra_restore_json_uploader"
                )
                birlestir_secili = st.checkbox("Mevcut sohbetlerle birleştir (işaretlenmezse üzerine yazar)", value=False, key="ultra_restore_merge")
                if st.button("♻️ Yedekten Geri Yükle", key="ultra_restore_btn", use_container_width=True):
                    if geri_yukle_dosya is None:
                        st.warning("Lütfen önce bir `.json` yedek dosyası seçin.")
                    else:
                        try:
                            ham_json = geri_yukle_dosya.getvalue().decode("utf-8")
                            basarili, durum_mesaji = yedekten_geri_yukle(ham_json, birlestir=birlestir_secili)
                            if basarili:
                                st.success(durum_mesaji)
                                st.rerun()
                            else:
                                st.error(durum_mesaji)
                        except Exception:
                            st.error("Yedek dosyası okunamadı.")

        if st.session_state.ultra_rehber_acik:
            with st.container(border=True):
                st.markdown("**💎 Kalyora Ultra ile Neler Açıldı?**")
                st.markdown(
                    "- **En Yüksek Kullanım Sınırları & Hızlı Model Yönlendirme:** Hızlı/yüksek kapasiteli modeller önceliklendirilir ve yanıt token sınırı 2048'e çıkarılır.\n"
                    "- **Karmaşık Yazılım, Analiz & Çok Adımlı İş Akışları:** Çok adımlı çözüm, mimari ve risk analizi yönergeleri aktif çalışır.\n"
                    "- **PDF / DOCX Belge Okuma & Özetleme:** `+ Araçlar > Dosya Yükleyin` içinden `.pdf` ve `.docx` belgelerini okuyup tek seferde özetleyebilirsin.\n"
                    "- **Yeni Tema Kilidi (3 Özel Tema):** Sol menüdeki *Arayüz Teması* listesinde **💎 Kalyora Ultra Altın & Siber**, **🌌 Kalyora Ultra Aurora** ve **🔥 Kalyora Ultra Kızıl Siber** temaları açılır.\n"
                    "- **Sınırsız Bağlam & Uzun Oturum:** Son **40 mesaj** bağlama taşınır.\n"
                    "- **Gelişmiş Dışa Aktarma, Yedekleme & Geri Yükleme:** Üstteki **💾 Yedek & Geri Yükle** panelinden tüm sohbet ve ayarları yedekleyip `.json` dosyasından geri yükleyebilirsin."
                )

    favori_kayitlari = favori_yanitlari_topla(aktif_sohbet) if aktif_sohbet else []

    with st.container(key="kuantum_arac_satiri"):
        arac_c1, arac_c2, arac_c3, arac_c4, arac_c5, arac_c6 = st.columns([2.5, 2.2, 1.4, 1.4, 1.2, 1.3], gap="small")
        with arac_c1:
            arama_girdisi = st.text_input(
                "Sohbet içi arama",
                value=st.session_state.sohbet_arama_metni,
                placeholder="🔍 Sohbette kelime ara...",
                label_visibility="collapsed",
                key="sohbet_ici_arama_input"
            )
            st.session_state.sohbet_arama_metni = arama_girdisi
        with arac_c2:
            with st.container(key="mobil_gizli_sablon"):
                sablon_listesi = list(PROMPT_SABLONLARI.keys())
                if plus_acik:
                    mevcut_sablon = st.session_state.secili_sablon if st.session_state.secili_sablon in sablon_listesi else "Standart (Şablon Yok)"
                    secilen_sablon = st.selectbox(
                        "Hazır Şablon",
                        sablon_listesi,
                        index=sablon_listesi.index(mevcut_sablon),
                        label_visibility="collapsed",
                        key="aktif_sablon_secici_pro"
                    )
                    st.session_state.secili_sablon = secilen_sablon
                else:
                    st.session_state.secili_sablon = "Standart (Şablon Yok)"
                    if st.button("🔒 Şablon", key="locked_template_btn", help="Hazır Şablon Seçici (Plus+)", use_container_width=True):
                        ucretli_ozellik_uyarisi("Hazır Şablon Seçici", "Plus")
                        st.rerun()
        with arac_c3:
            with st.container(key="mobil_gizli_favori"):
                fav_etiket = f"🔖 ({len(favori_kayitlari)})" if pro_acik else "🔒🔖"
                fav_yardim = f"Mesaj Yer İmleri / Favoriler ({len(favori_kayitlari)}) — Pro+" if pro_acik else "Mesaj Yer İmleri (Favoriler) — Kalyora Pro planına özel (Kilitli)"
                if st.button(fav_etiket, key="toggle_bookmarks_btn", help=fav_yardim, use_container_width=True):
                    if pro_acik:
                        st.session_state.favoriler_panel_acik = not st.session_state.favoriler_panel_acik
                    else:
                        ucretli_ozellik_uyarisi("Mesaj Yer İmi (Favoriler)", "Pro")
                    st.rerun()
        with arac_c4:
            with st.container(key="mobil_gizli_bulmaca"):
                bulmaca_etiket = "🧩" if plus_acik else "🔒🧩"
                bulmaca_yardim = "Günlük Mini Bulmaca / Bilmaca (Plus+)" if plus_acik else "Günlük Mini Bulmaca / Bilmaca — Plus planına özel (Kilitli)"
                if st.button(bulmaca_etiket, key="toggle_puzzle_btn", help=bulmaca_yardim, use_container_width=True):
                    if plus_acik:
                        st.session_state.bulmaca_panel_acik = not st.session_state.bulmaca_panel_acik
                        st.session_state.bulmaca_sonuc = None
                        st.session_state.bulmaca_ipucu_acik = False
                    else:
                        ucretli_ozellik_uyarisi("Günlük Mini Bulmaca / Bilmaca", "Plus")
                    st.rerun()
        with arac_c5:
            with st.container(key="mobil_gizli_istatistik"):
                if st.button("📊", key="toggle_stats_btn", help="Sohbet İstatistikleri", use_container_width=True):
                    st.session_state.istatistik_panel_acik = not st.session_state.istatistik_panel_acik
                    st.rerun()
        with arac_c6:
            with st.container(key="mobil_gizli_disa_aktar"):
                if pro_acik:
                    with st.popover("📤", help="Sohbeti Dışa Aktar (.md / .json / .txt)", use_container_width=True):
                        if aktif_sohbet is not None:
                            st.caption("Sohbeti Dışa Aktar (Pro+)")
                            st.download_button(
                                "📝 Markdown (.md)",
                                data=sohbeti_markdown_cevir(aktif_sohbet),
                                file_name=f"Kalyora_{aktif_sohbet['title'][:20]}.md",
                                mime="text/markdown",
                                key="main_dl_md",
                                use_container_width=True
                            )
                            st.download_button(
                                "📦 JSON (.json)",
                                data=sohbeti_json_cevir(aktif_sohbet),
                                file_name=f"Kalyora_{aktif_sohbet['title'][:20]}.json",
                                mime="application/json",
                                key="main_dl_json",
                                use_container_width=True
                            )
                            st.download_button(
                                "📄 Metin (.txt)",
                                data=sohbeti_metne_cevir(aktif_sohbet),
                                file_name=f"Kalyora_{aktif_sohbet['title'][:20]}.txt",
                                mime="text/plain",
                                key="main_dl_txt",
                                use_container_width=True
                            )
                        else:
                            st.caption("Dışa aktarmak için sol menüden bir sohbet seç.")
                else:
                    if st.button("🔒📤", key="locked_export_btn", help="Sohbeti Dışa Aktar (Pro+ — Kilitli)", use_container_width=True):
                        ucretli_ozellik_uyarisi("Sohbeti Dışa Aktar (.md / .json / .txt)", "Pro")
                        st.rerun()

    secilen_hizli_komut = ""
    with st.container(key="kuantum_hizli_komutlar"):
        if aktif_sohbet is None or not aktif_sohbet["messages"]:
            col1, col2, col3 = st.columns(3, gap="small")
            with col1:
                if st.button("👋 Kendini Tanıt", use_container_width=True):
                    secilen_hizli_komut = "Merhaba, kendini kısaca tanıtır mısın?"
            with col2:
                if st.button("💻 Kod Yazdır", use_container_width=True):
                    secilen_hizli_komut = "Bana Python ile basit ve faydalı bir otomasyon fikri ve kodu yaz."
            with col3:
                if st.button("💡 Fikir Üret", use_container_width=True):
                    secilen_hizli_komut = "Bana günlük hayatı kolaylaştıracak 3 yaratıcı teknoloji fikri ver."
        else:
            hk_cols = st.columns(len(HIZLI_KOMUTLAR), gap="small")
            for idx_hk, (hk_etiket, hk_metin) in enumerate(HIZLI_KOMUTLAR):
                with hk_cols[idx_hk]:
                    if st.button(hk_etiket, key=f"quick_cmd_{idx_hk}", use_container_width=True):
                        secilen_hizli_komut = hk_metin

    if st.session_state.favoriler_panel_acik and pro_acik:
        with st.container(border=True):
            fv_bas, fv_kapat = st.columns([8.2, 1.8], gap="small")
            with fv_bas:
                st.markdown(f"### 🔖 Favori Yanıtlar ({len(favori_kayitlari)})")
                st.caption("Bu sohbette yer imine eklediğin (🔖) yanıtların tek listesi.")
            with fv_kapat:
                if st.button("✖ Kapat", key="close_bookmarks_panel_btn", use_container_width=True):
                    st.session_state.favoriler_panel_acik = False
                    st.rerun()

            if aktif_sohbet is None:
                st.info("Favori yanıtları görmek için sol menüden bir sohbet seç.")
            elif not favori_kayitlari:
                st.info("Henüz favori yanıt eklenmedi. Beğendiğin veya önemli bulduğun asistan yanıtının altındaki **🔖** butonuna basarak buraya ekleyebilirsin.")
            else:
                for f_item in favori_kayitlari:
                    f_idx = f_item["index"]
                    f_msg = f_item["message"]
                    f_icerik = str(f_msg.get("content") or "")
                    st.markdown(f"**#{f_idx + 1} Yanıt:**")
                    st.markdown(f_icerik)
                    fc1, fc2, fc3 = st.columns([3.4, 3.4, 3.2], gap="small")
                    with fc1:
                        if st.button("💬 Yeni Sohbete Aktar", key=f"fav_transfer_{f_idx}", use_container_width=True):
                            yeni_sohbete_aktar(f_msg)
                            st.rerun()
                    with fc2:
                        if st.button("📋 Kopyala", key=f"fav_copy_{f_idx}", use_container_width=True):
                            st.session_state.copied_msg_id = f_msg.get("id") or f"m_{f_idx}"
                            st.session_state.msg_action_state[f_msg.get("id") or f"m_{f_idx}"] = "copy"
                            st.rerun()
                    with fc3:
                        if st.button("🔖 Kaldır", key=f"fav_remove_{f_idx}", use_container_width=True):
                            f_msg["bookmarked"] = False
                            verileri_kaydet()
                            st.rerun()
                    st.markdown("---")

    if st.session_state.bulmaca_panel_acik and plus_acik:
        b_idx = st.session_state.bulmaca_index % len(MINI_BULMACALAR)
        aktif_bulmaca = MINI_BULMACALAR[b_idx]
        cozulen_adet = len(set(st.session_state.bulmaca_cozulen_idler))

        with st.container(border=True):
            b_ust1, b_ust2, b_ust3 = st.columns([6.0, 2.2, 1.8], gap="small")
            with b_ust1:
                st.markdown(f"### 🧩 Günlük Mini Bulmaca / Bilmaca &nbsp; <span style='font-size:0.85rem;opacity:0.8;'>({aktif_bulmaca['tur']} • Çözülen: {cozulen_adet}/{len(MINI_BULMACALAR)})</span>", unsafe_allow_html=True)
            with b_ust2:
                if st.button("🎲 Yeni Bulmaca", key="next_puzzle_btn", use_container_width=True):
                    st.session_state.bulmaca_index = (b_idx + 1) % len(MINI_BULMACALAR)
                    st.session_state.bulmaca_sonuc = None
                    st.session_state.bulmaca_ipucu_acik = False
                    st.rerun()
            with b_ust3:
                if st.button("✖ Kapat", key="close_puzzle_panel_btn", use_container_width=True):
                    st.session_state.bulmaca_panel_acik = False
                    st.rerun()

            st.markdown(f"**Soru:** {aktif_bulmaca['soru']}")
            if st.session_state.bulmaca_ipucu_acik:
                st.info(f"💡 **İpucu:** {aktif_bulmaca['ipucu']}")

            with st.form(key=f"bulmaca_form_{aktif_bulmaca['id']}"):
                tahmin_girdisi = st.text_input(
                    "Cevabın",
                    placeholder="Cevabını buraya yaz...",
                    key=f"bulmaca_input_{aktif_bulmaca['id']}"
                )
                f_b1, f_b2 = st.columns([5.0, 5.0], gap="small")
                with f_b1:
                    kontrol_basildi = st.form_submit_button("✅ Cevabı Kontrol Et", use_container_width=True)
                with f_b2:
                    ipucu_basildi = st.form_submit_button("💡 İpucu Göster", use_container_width=True)

            if ipucu_basildi:
                st.session_state.bulmaca_ipucu_acik = True
                st.rerun()

            if kontrol_basildi:
                temiz_tahmin = re.sub(r"[^a-z0-9çğıöşü\s]", "", (tahmin_girdisi or "").lower().strip())
                temiz_tahmin = re.sub(r"\s+", " ", temiz_tahmin)
                dogru_mu = any(
                    temiz_tahmin == c_item or (len(c_item) >= 4 and c_item in temiz_tahmin.split())
                    for c_item in aktif_bulmaca["cevaplar"]
                )
                if dogru_mu:
                    if aktif_bulmaca["id"] not in st.session_state.bulmaca_cozulen_idler:
                        st.session_state.bulmaca_cozulen_idler.append(aktif_bulmaca["id"])
                    st.session_state.bulmaca_sonuc = ("success", f"🎉 Doğru bildin! {aktif_bulmaca['aciklama']}")
                else:
                    st.session_state.bulmaca_sonuc = ("warning", "🤔 Tam tutmadı gibi; istersen **İpucu Göster**'e bas veya **Yeni Bulmaca** ile başka bir tane dene.")
                st.rerun()

            if st.session_state.bulmaca_sonuc:
                tur_s, metin_s = st.session_state.bulmaca_sonuc
                if tur_s == "success":
                    st.success(metin_s)
                else:
                    st.warning(metin_s)

    if pro_acik:
        st.session_state.ucretli_uyari_metni = None
    elif st.session_state.ucretli_uyari_metni:
        u_col, k_col = st.columns([8.5, 1.5], gap="small")
        with u_col:
            st.warning(st.session_state.ucretli_uyari_metni)
        with k_col:
            if st.button("✖", key="close_paid_warning_btn", help="Uyarıyı kapat", use_container_width=True):
                st.session_state.ucretli_uyari_metni = None
                st.rerun()

    if st.session_state.istatistik_panel_acik:
        stats = sohbet_istatistikleri_al(aktif_sohbet) if aktif_sohbet else {
            "toplam_mesaj": 0, "kullanici_mesaj": 0, "asistan_mesaj": 0, "kelime_sayisi": 0, "karakter_sayisi": 0
        }
        with st.container(border=True):
            st.markdown("**📊 Sohbet İstatistikleri**")
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Toplam Mesaj", stats["toplam_mesaj"])
            s2.metric("Sen / Kalyora.ai", f"{stats['kullanici_mesaj']} / {stats['asistan_mesaj']}")
            s3.metric("Kelime", stats["kelime_sayisi"])
            s4.metric("Karakter", stats["karakter_sayisi"])

    yeniden_uret_sorusu = None
    duzenlenen_mesaj_guncelle = None
    silinecek_mesaj_idx = None
    filtre_kelime = st.session_state.sohbet_arama_metni.strip().lower()
    eslesen_mesaj_sayisi = 0

    if aktif_sohbet is not None:
        son_kullanici_idx = None
        for i_m, m_item in enumerate(aktif_sohbet["messages"]):
            if m_item.get("role") == "user":
                son_kullanici_idx = i_m

        for idx, message in enumerate(aktif_sohbet["messages"]):
            message.setdefault("id", f"m_{idx}")
            message.setdefault("image_b64", None)
            message.setdefault("image_mime", None)
            message.setdefault("image_caption", None)
            message.setdefault("feedback", None)
            message.setdefault("bookmarked", False)
            message.setdefault("sources", [])
            message.setdefault("legal_reported", False)

            if filtre_kelime and filtre_kelime not in str(message.get("content") or "").lower():
                continue
            eslesen_mesaj_sayisi += 1

            with st.chat_message(message["role"]):
                if message.get("image_b64"):
                    try:
                        gorsel_ham = base64.b64decode(message["image_b64"])
                        st.image(gorsel_ham, width=240)
                    except Exception:
                        pass
                if message.get("content"):
                    st.write(message["content"])
                mid = message["id"]

                if message["role"] == "user":
                    if st.session_state.editing_msg_id == mid and idx == son_kullanici_idx:
                        yeni_soru = st.text_area(
                            "Mesajı Düzenle",
                            value=message["content"],
                            height=85,
                            key=f"edit_area_{mid}"
                        )
                        ec1, ec2 = st.columns([3.0, 2.0])
                        with ec1:
                            if st.button("💾 Kaydet & Yenile", key=f"edit_save_{mid}", use_container_width=True, type="primary"):
                                if yeni_soru.strip():
                                    duzenlenen_mesaj_guncelle = (idx, yeni_soru.strip())
                                else:
                                    st.warning("Mesaj boş bırakılamaz.")
                        with ec2:
                            if st.button("İptal", key=f"edit_cancel_{mid}", use_container_width=True):
                                st.session_state.editing_msg_id = None
                                st.rerun()

                elif message["role"] == "assistant":
                    onceki_kullanici_idx = None
                    onceki_kullanici_metin = ""
                    for p_idx in range(idx - 1, -1, -1):
                        p_msg = aktif_sohbet["messages"][p_idx]
                        if p_msg.get("role") == "user":
                            onceki_kullanici_idx = p_idx
                            onceki_kullanici_metin = p_msg.get("content") or ""
                            break

                    st.markdown('<div class="kuantum-action-bar">', unsafe_allow_html=True)
                    b1, b2, b3, b4, b5, b6, b7, b8, b9, _ = st.columns(
                        [0.8, 0.8, 0.8, 0.8, 0.8, 0.8, 0.8, 0.85, 1.25, 2.1],
                        gap="small"
                    )

                    like_aktif = message.get("feedback") == "like"
                    dislike_aktif = message.get("feedback") == "dislike"
                    yer_imi_aktif = bool(message.get("bookmarked"))

                    with b1:
                        if st.button("👍" if not like_aktif else "✅", key=f"like_{mid}", help="Beğen"):
                            message["feedback"] = None if like_aktif else "like"
                            verileri_kaydet()
                            st.rerun()
                    with b2:
                        if st.button("👎" if not dislike_aktif else "❌", key=f"dislike_{mid}", help="Beğenme"):
                            message["feedback"] = None if dislike_aktif else "dislike"
                            verileri_kaydet()
                            st.rerun()
                    with b3:
                        if st.button("🔄", key=f"regen_{mid}", help="Yeniden oluştur"):
                            if onceki_kullanici_metin:
                                yeniden_uret_sorusu = (idx, onceki_kullanici_metin)
                    with b4:
                        if st.button("🔗", key=f"share_m_{mid}", help="Paylaş"):
                            mevcut = st.session_state.msg_action_state.get(mid)
                            st.session_state.msg_action_state[mid] = None if mevcut == "share" else "share"
                            st.rerun()
                    with b5:
                        if st.button("📋", key=f"copy_m_{mid}", help="Tek tıkla kopyala"):
                            st.session_state.copied_msg_id = mid
                            st.session_state.msg_action_state[mid] = "copy"
                            st.rerun()
                    with b6:
                        if st.button("🔊", key=f"tts_m_{mid}", help=f"Sesli oku ({st.session_state.speak_rate}x)"):
                            st.session_state.speak_text = re.sub(r"[*_`#>-]", " ", message["content"])
                            st.session_state.speak_nonce += 1
                            st.rerun()
                    with b7:
                        if st.button("⏹️", key=f"tts_stop_{mid}", help="Sesli okumayı durdur"):
                            st.session_state.speak_text = None
                            st.session_state.speak_nonce += 100000
                            st.rerun()
                    with b8:
                        fav_icon = ("🔖" if yer_imi_aktif else "📑") if pro_acik else "🔒🔖"
                        fav_help = (
                            ("Favorilerden çıkar" if yer_imi_aktif else "Favorilere ekle (Pro+)")
                            if pro_acik else
                            "Mesaj Yer İmi (Favoriler) — Kalyora Pro planına özel (Kilitli)"
                        )
                        if st.button(fav_icon, key=f"fav_m_{mid}", help=fav_help):
                            if pro_acik:
                                message["bookmarked"] = not yer_imi_aktif
                                verileri_kaydet()
                            else:
                                ucretli_ozellik_uyarisi("Mesaj Yer İmi (Favoriler)", "Pro")
                            st.rerun()
                    with b9:
                        with st.popover("⋯"):
                            if st.button("💬 Yeni Sohbete Aktar", key=f"transfer_m_{mid}", use_container_width=True):
                                yeni_sohbete_aktar(message)
                                st.rerun()
                            if onceki_kullanici_idx is not None and onceki_kullanici_idx == son_kullanici_idx:
                                u_mid = aktif_sohbet["messages"][onceki_kullanici_idx].get("id") or f"m_{onceki_kullanici_idx}"
                                if st.button("✏️ Düzenle & Yenile", key=f"edit_from_a_{mid}", use_container_width=True):
                                    st.session_state.editing_msg_id = None if st.session_state.editing_msg_id == u_mid else u_mid
                                    st.rerun()
                            if st.button("🗑️ Mesajı Sil", key=f"del_a_{mid}", use_container_width=True):
                                silinecek_mesaj_idx = idx
                            if st.button("⚖️ Yasal Sorunu Bildir", key=f"legal_m_{mid}", use_container_width=True):
                                message["legal_reported"] = True
                                st.session_state.msg_action_state[mid] = "legal"
                                verileri_kaydet()
                                st.rerun()
                            if st.button("📚 Kaynakları Göster", key=f"sources_m_{mid}", use_container_width=True):
                                mevcut = st.session_state.msg_action_state.get(mid)
                                st.session_state.msg_action_state[mid] = None if mevcut == "sources" else "sources"
                                st.rerun()
                    st.markdown("</div>", unsafe_allow_html=True)

                    if st.session_state.copied_msg_id == mid:
                        st.success("Kopyalandı ✅")
                        st.session_state.copied_msg_id = None

                    if yer_imi_aktif and pro_acik:
                        st.caption("🔖 Favorilerde kayıtlı")

                    if like_aktif or dislike_aktif:
                        st.caption("Geri bildirimin kaydedildi ✅" if like_aktif else "Geri bildirimin kaydedildi 📝")

                    durum = st.session_state.msg_action_state.get(mid)
                    if durum == "copy":
                        st.code(message["content"], language=None)
                    elif durum == "share":
                        st.text_input("Yanıtı Paylaş", value=message["content"], key=f"share_in_{mid}")
                    elif durum == "legal":
                        st.info("⚖️ Yasal sorun bildirimi bu yanıt için kaydedildi. Yanıtlardaki bilgileri resmi veya güvenilir kaynaklardan doğrulayabilirsin.")
                    elif durum == "sources":
                        kaynaklar = message.get("sources") or []
                        if kaynaklar:
                            for s in kaynaklar:
                                baslik = s.get("title") or "Kaynak"
                                url = s.get("url") or ""
                                if url:
                                    st.markdown(f"📚 [{baslik}]({url})")
                                else:
                                    st.markdown(f"📚 {baslik}")
                        else:
                            st.caption("📚 Bu yanıt için özel bir web kaynağı listelenmedi.")

                    st.markdown(
                        '<div class="kuantum-disclaimer">Kalyora.ai insan değildir. Hata yapabildiğinden verdiği yanıtları doğrulayın.</div>',
                        unsafe_allow_html=True
                    )

        if silinecek_mesaj_idx is not None:
            if 0 <= silinecek_mesaj_idx < len(aktif_sohbet["messages"]):
                aktif_sohbet["messages"].pop(silinecek_mesaj_idx)
                aktif_sohbet["updated_at"] = datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
                st.session_state.editing_msg_id = None
                verileri_kaydet()
                st.rerun()

        if duzenlenen_mesaj_guncelle is not None:
            hedef_u_idx, guncel_soru = duzenlenen_mesaj_guncelle
            if kota_doldu_mu():
                st.warning(f"⏳ Günlük mesaj kotana ({gunluk_kota_limiti()}) ulaştın. Daha fazla mesaj için plan yükseltebilir veya yarın tekrar deneyebilirsin.")
            else:
                aktif_sohbet["messages"][hedef_u_idx]["content"] = guncel_soru
                aktif_sohbet["updated_at"] = datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
                st.session_state.editing_msg_id = None

                sonraki_idx = hedef_u_idx + 1
                gecmis_kopya = {"messages": aktif_sohbet["messages"][:hedef_u_idx]}
                yeni_cevap, yeni_kaynaklar = kuantum_yaniti_uret(
                    client, gecmis_kopya, guncel_soru, secilen_mod, secilen_tarz, st.session_state.secili_sablon,
                    ruh_hali_adi=aktif_ruh_hali_adi
                )
                if sonraki_idx < len(aktif_sohbet["messages"]) and aktif_sohbet["messages"][sonraki_idx].get("role") == "assistant":
                    aktif_sohbet["messages"][sonraki_idx]["content"] = yeni_cevap
                    aktif_sohbet["messages"][sonraki_idx]["sources"] = yeni_kaynaklar
                    aktif_sohbet["messages"][sonraki_idx]["feedback"] = None
                else:
                    aktif_sohbet["messages"].insert(sonraki_idx, {
                        "id": str(uuid.uuid4())[:8],
                        "role": "assistant",
                        "content": yeni_cevap,
                        "image_b64": None,
                        "image_mime": None,
                        "image_caption": None,
                        "feedback": None,
                        "bookmarked": False,
                        "sources": yeni_kaynaklar,
                        "legal_reported": False
                    })
                kota_sayacini_artir()
                verileri_kaydet()
                st.rerun()

        if filtre_kelime:
            st.caption(f"🔍 '{st.session_state.sohbet_arama_metni}' için {eslesen_mesaj_sayisi} eşleşen mesaj gösteriliyor.")

        if yeniden_uret_sorusu is not None:
            hedef_idx, soru_metni = yeniden_uret_sorusu
            if kota_doldu_mu():
                st.warning(f"⏳ Günlük mesaj kotana ({gunluk_kota_limiti()}) ulaştın. Daha fazla mesaj için plan yükseltebilir veya yarın tekrar deneyebilirsin.")
            else:
                gecmis_kopya = {"messages": aktif_sohbet["messages"][:hedef_idx]}
                yeni_cevap, yeni_kaynaklar = kuantum_yaniti_uret(
                    client, gecmis_kopya, soru_metni, secilen_mod, secilen_tarz, st.session_state.secili_sablon,
                    ruh_hali_adi=aktif_ruh_hali_adi
                )
                aktif_sohbet["messages"][hedef_idx]["content"] = yeni_cevap
                aktif_sohbet["messages"][hedef_idx]["sources"] = yeni_kaynaklar
                aktif_sohbet["messages"][hedef_idx]["feedback"] = None
                aktif_sohbet["updated_at"] = datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
                kota_sayacini_artir()
                verileri_kaydet()
                st.rerun()

    kopyalanacak_metin = None
    if aktif_sohbet is not None and st.session_state.msg_action_state:
        for k_mid, k_durum in st.session_state.msg_action_state.items():
            if k_durum == "copy":
                for m_bul in aktif_sohbet["messages"]:
                    if m_bul.get("id") == k_mid:
                        kopyalanacak_metin = str(m_bul.get("content") or "")
                        break

    if kopyalanacak_metin is not None:
        guvenli_kopya = json.dumps(kopyalanacak_metin)
        components.html(f"""
            <script>
            (function() {{
                const txt = {guvenli_kopya};
                if (window.parent && window.parent.navigator && window.parent.navigator.clipboard) {{
                    window.parent.navigator.clipboard.writeText(txt).catch(() => {{}});
                }} else if (navigator.clipboard) {{
                    navigator.clipboard.writeText(txt).catch(() => {{}});
                }}
            }})();
            </script>
        """, height=0, width=0)

    if st.session_state.speak_text:
        guvenli_metin = json.dumps(st.session_state.speak_text[:1200])
        nonce = st.session_state.speak_nonce
        rate_val = float(st.session_state.speak_rate)
        components.html(f"""
            <script>
            (function() {{
                const nonce = {nonce};
                if (window.parent.__kuantumLastSpeak === nonce) return;
                window.parent.__kuantumLastSpeak = nonce;
                const synth = window.parent.speechSynthesis;
                if (synth) {{
                    synth.cancel();
                    const utter = new SpeechSynthesisUtterance({guvenli_metin});
                    utter.lang = "tr-TR";
                    utter.rate = {rate_val};
                    synth.speak(utter);
                }}
            }})();
            </script>
        """, height=0, width=0)
    else:
        stop_nonce = st.session_state.speak_nonce
        components.html(f"""
            <script>
            (function() {{
                const nonce = {stop_nonce};
                if (window.parent.__kuantumLastStop === nonce) return;
                window.parent.__kuantumLastStop = nonce;
                const synth = window.parent.speechSynthesis;
                if (synth) {{
                    synth.cancel();
                }}
            }})();
            </script>
        """, height=0, width=0)

    if st.session_state.arti_araci == "dosya":
        with st.container(border=True):
            st.markdown("**📎 Dosya Yükleyin**")
            if ultra_acik:
                st.caption("💎 Ultra Aktif: `.pdf`, `.docx` ve büyük metin/veri dosyaları destekleniyor.")
            else:
                st.caption("📄 Temel metin/veri dosyaları açık • `.pdf` ve `.docx` okuma **Kalyora Ultra** planına özeldir.")
            yuklenen_dosya = st.file_uploader(
                "Bir dosya seçin",
                type=["txt", "md", "py", "json", "csv", "log", "html", "pdf", "docx"],
                key="arti_dosya_input"
            )
            ek_not = st.text_input("Dosya hakkında not/soru (opsiyonel)", key="arti_dosya_not")
            c_gonder, c_ozet, c_kapat = st.columns([4.6, 3.4, 2.0])

            def _dosya_belge_mi(dosya) -> bool:
                ad = (getattr(dosya, "name", "") or "").lower()
                return ad.endswith(".pdf") or ad.endswith(".docx")

            with c_gonder:
                if st.button("📎 Sohbete Gönder", key="gonder_dosya_btn", use_container_width=True):
                    if yuklenen_dosya is not None:
                        if _dosya_belge_mi(yuklenen_dosya) and not ultra_acik:
                            ucretli_ozellik_uyarisi("PDF / DOCX Belge Okuma", "Ultra")
                            st.rerun()
                        else:
                            limit_kr = 3200 if ultra_acik else 1800
                            ham = dosya_metni_cikar(yuklenen_dosya, max_karakter=limit_kr)
                            ek_satir = f"\n\nNot: {ek_not.strip()}" if ek_not.strip() else ""
                            secilen_hizli_komut = f"📎 Dosya ({yuklenen_dosya.name}):\n```\n{ham}\n```{ek_satir}"
                            st.session_state.arti_araci = None
                    else:
                        st.warning("Lütfen önce bir dosya seçin.")
            with c_ozet:
                ozet_buton_yazi = "⚡ Tek Seferde Özetle" if plus_acik else "Özetle (Plus+)"
                if st.button(ozet_buton_yazi, key="ozet_dosya_btn", help="Hızlı Dosya Özeti (Plus+)", use_container_width=True):
                    if not plus_acik:
                        ucretli_ozellik_uyarisi("Hızlı Dosya & Not Özeti", "Plus")
                        st.rerun()
                    elif yuklenen_dosya is not None:
                        if _dosya_belge_mi(yuklenen_dosya) and not ultra_acik:
                            ucretli_ozellik_uyarisi("PDF / DOCX Belge Okuma & Özetleme", "Ultra")
                            st.rerun()
                        else:
                            limit_kr = 3600 if ultra_acik else 2200
                            ham = dosya_metni_cikar(yuklenen_dosya, max_karakter=limit_kr)
                            secilen_hizli_komut = hizli_ozet_mesaji_olustur(yuklenen_dosya.name, ham, ek_not)
                            st.session_state.arti_araci = None
                    else:
                        st.warning("Özetlemek için önce bir dosya seçin.")
            with c_kapat:
                if st.button("Kapat", key="kapat_dosya_btn", use_container_width=True):
                    st.session_state.arti_araci = None
                    st.rerun()

    elif st.session_state.arti_araci == "drive":
        with st.container(border=True):
            st.markdown("**☁️ Drive'dan ekleyin**")
            drive_link = st.text_input("Google Drive dosya adı veya bağlantısı", placeholder="https://drive.google.com/...", key="arti_drive_input")
            drive_not = st.text_input("Açıklama veya istek", key="arti_drive_not")
            c_gonder, c_kapat = st.columns([7.5, 2.5])
            with c_gonder:
                if st.button("☁️ Drive Öğesini Ekle", key="gonder_drive_btn", use_container_width=True):
                    if drive_link.strip() or drive_not.strip():
                        secilen_hizli_komut = f"☁️ Drive Öğesi: {drive_link.strip()} {drive_not.strip()}".strip()
                        st.session_state.arti_araci = None
                    else:
                        st.warning("Lütfen bir Drive bağlantısı veya açıklama girin.")
            with c_kapat:
                if st.button("Kapat", key="kapat_drive_btn", use_container_width=True):
                    st.session_state.arti_araci = None
                    st.rerun()

    elif st.session_state.arti_araci == "foto":
        with st.container(border=True):
            st.markdown("**🖼️ Fotoğraflar — Görsel Yükleme ve Analiz**")
            if ultra_acik:
                st.caption("💎 Ultra Aktif: Daha fazla fotoğraf ve ses atma + yüksek çözünürlüklü analiz önceliği açık.")
            else:
                st.caption("📱 Telefon veya cihazındaki galeriden fotoğraf seçip analiz ettirebilirsin.")
            yuklenen_gorsel = st.file_uploader(
                "Bir görsel dosyası seçin (PNG, JPG, JPEG, WEBP)",
                type=["png", "jpg", "jpeg", "webp"],
                key="arti_gorsel_dosya"
            )
            if yuklenen_gorsel is not None:
                st.image(yuklenen_gorsel, caption=f"Önizleme: {yuklenen_gorsel.name}", width=240)
            gorsel_sorusu = st.text_input(
                "Görselle ilgili ne yapayım?",
                placeholder="Örn: Bu görseldeki kişiyi tanımla veya içindeki metni oku...",
                key="arti_foto_input"
            )
            c_gonder, c_kapat = st.columns([7.5, 2.5])
            with c_gonder:
                if st.button("🖼️ Görseli Analiz Et ve Gönder", key="gonder_foto_btn", use_container_width=True):
                    if yuklenen_gorsel is not None:
                        g_bytes = yuklenen_gorsel.getvalue()
                        b64_veri = base64.b64encode(g_bytes).decode("utf-8")
                        mime_turu = yuklenen_gorsel.type or "image/png"
                        soru_metni = gorsel_sorusu.strip() or "Bu görseldeki kişiyi ve sahneyi net ve kısa bir şekilde tanımla."
                        st.session_state.pending_image_payload = {
                            "name": yuklenen_gorsel.name,
                            "mime": mime_turu,
                            "size_kb": round(len(g_bytes) / 1024, 1),
                            "b64": b64_veri,
                            "question": soru_metni
                        }
                        secilen_hizli_komut = soru_metni
                        st.session_state.arti_araci = None
                    elif gorsel_sorusu.strip():
                        secilen_hizli_komut = gorsel_sorusu.strip()
                        st.session_state.arti_araci = None
                    else:
                        st.warning("Lütfen bir görsel dosyası seçin veya bir açıklama yazın.")
            with c_kapat:
                if st.button("Kapat", key="kapat_foto_btn", use_container_width=True):
                    st.session_state.arti_araci = None
                    st.rerun()

    elif st.session_state.arti_araci == "kamera":
        with st.container(border=True):
            st.markdown("**📷 Kamera — Canlı Fotoğraf Çek ve Analiz Et**")
            if ultra_acik:
                st.caption("💎 Ultra Aktif: Yüksek çözünürlüklü kamera çekimi ve öncelikli analiz açık.")
            else:
                st.caption("📱 Telefon veya bilgisayar kamerasıyla anlık fotoğraf çekip Kalyora.ai'a gönderebilirsin.")
            cekilen_kamera = st.camera_input("Fotoğraf çek", key="arti_kamera_input")
            kamera_sorusu = st.text_input(
                "Çekilen fotoğrafla ilgili ne yapayım?",
                placeholder="Örn: Bu fotoğraftaki kişiyi veya nesneyi tanımla...",
                key="arti_kamera_soru"
            )
            c_gonder, c_kapat = st.columns([7.5, 2.5])
            with c_gonder:
                if st.button("📷 Fotoğrafı Analiz Et ve Gönder", key="gonder_kamera_btn", use_container_width=True):
                    if cekilen_kamera is not None:
                        k_bytes = cekilen_kamera.getvalue()
                        b64_veri = base64.b64encode(k_bytes).decode("utf-8")
                        mime_turu = cekilen_kamera.type or "image/jpeg"
                        soru_metni = kamera_sorusu.strip() or "Kameradan çekilen bu fotoğraftaki kişiyi ve sahneyi net ve kısa bir şekilde tanımla."
                        st.session_state.pending_image_payload = {
                            "name": cekilen_kamera.name or "kamera_cekimi.jpg",
                            "mime": mime_turu,
                            "size_kb": round(len(k_bytes) / 1024, 1),
                            "b64": b64_veri,
                            "question": soru_metni
                        }
                        secilen_hizli_komut = soru_metni
                        st.session_state.arti_araci = None
                    else:
                        st.warning("Lütfen önce kamerayla bir fotoğraf çekin.")
            with c_kapat:
                if st.button("Kapat", key="kapat_kamera_btn", use_container_width=True):
                    st.session_state.arti_araci = None
                    st.rerun()

    elif st.session_state.arti_araci == "not":
        with st.container(border=True):
            st.markdown("**📝 Not Defteri**")
            not_metni = st.text_area("Notunu buraya yaz veya yapıştır", height=110, key="arti_not_input")
            c_gonder, c_ozet, c_kapat = st.columns([4.6, 3.4, 2.0])
            with c_gonder:
                if st.button("📝 Not Defteri'nden Gönder", key="gonder_not_btn", use_container_width=True):
                    if not_metni.strip():
                        secilen_hizli_komut = f"📝 Not Defteri:\n{not_metni.strip()}"
                        st.session_state.arti_araci = None
                    else:
                        st.warning("Lütfen önce bir not yazın.")
            with c_ozet:
                not_ozet_yazi = "⚡ Tek Seferde Özetle" if plus_acik else "Özetle (Plus+)"
                if st.button(not_ozet_yazi, key="ozet_not_btn", help="Hızlı Not Özeti (Plus+)", use_container_width=True):
                    if not plus_acik:
                        ucretli_ozellik_uyarisi("Hızlı Dosya & Not Özeti", "Plus")
                        st.rerun()
                    elif not_metni.strip():
                        secilen_hizli_komut = hizli_ozet_mesaji_olustur("Not Defteri", not_metni.strip()[:2200])
                        st.session_state.arti_araci = None
                    else:
                        st.warning("Özetlemek için önce bir not yazın.")
            with c_kapat:
                if st.button("Kapat", key="kapat_not_btn", use_container_width=True):
                    st.session_state.arti_araci = None
                    st.rerun()

    ses_kaydi = None
    if st.session_state.ses_panel_acik:
        ses_kaydi = st.audio_input("Ses kaydı", key="kuantum_ses_kaydi")

    if ses_kaydi is not None:
        audio_id = hashlib.md5(ses_kaydi.getvalue()).hexdigest()
        if audio_id != st.session_state.last_audio_id:
            st.session_state.last_audio_id = audio_id
            with st.spinner("Sesin algılanıyor..."):
                cozulen_metin = sesi_metne_cevir(ses_kaydi)
            if cozulen_metin:
                st.session_state.voice_draft_text = cozulen_metin
                if not plus_acik:
                    st.session_state.ses_panel_acik = False
            else:
                st.warning("🎙️ Ses net anlaşılamadı, lütfen tekrar konuş veya yazarak sor.")

    with st.container(key="kuantum_arti_satiri"):
        a_plus, a_durum = st.columns([10.0, 0.01], gap="small")
        with a_plus:
            with st.popover("＋ Araçlar", help="Daha fazla yükleme ve araç", use_container_width=True):
                if st.button("📎 Dosya Yükleyin", key="menu_dosya_yukle", use_container_width=True):
                    st.session_state.arti_araci = "dosya"
                    st.rerun()
                if st.button("☁️ Drive'dan ekleyin", key="menu_drive_ekle", use_container_width=True):
                    st.session_state.arti_araci = "drive"
                    st.rerun()
                if st.button("🖼️ Fotoğraflar", key="menu_fotograflar_direkt", use_container_width=True):
                    st.session_state.arti_araci = "foto"
                    st.rerun()
                if st.button("📷 Kamera", key="menu_kamera_direkt", use_container_width=True):
                    st.session_state.arti_araci = "kamera"
                    st.rerun()
                if st.button("📝 Not Defteri", key="menu_not_defteri", use_container_width=True):
                    st.session_state.arti_araci = "not"
                    st.rerun()

                st.markdown('<div class="mobil-arac-ayirici"></div>', unsafe_allow_html=True)
                if plus_acik:
                    sablon_secenek_mobil = [s for s in PROMPT_SABLONLARI.keys() if s != "Standart (Şablon Yok)"]
                    for idx_ms, s_adi in enumerate(sablon_secenek_mobil):
                        aktif_s_isareti = "✅ " if st.session_state.secili_sablon == s_adi else ""
                        if st.button(f"{aktif_s_isareti}{s_adi}", key=f"mobil_menu_sablon_{idx_ms}", use_container_width=True):
                            st.session_state.secili_sablon = (
                                "Standart (Şablon Yok)" if st.session_state.secili_sablon == s_adi else s_adi
                            )
                            st.rerun()
                else:
                    if st.button("🔒 Şablon Seçici", key="mobil_menu_locked_tpl", use_container_width=True):
                        ucretli_ozellik_uyarisi("Hazır Şablon Seçici", "Plus")
                        st.rerun()

                fav_menu_etiket = f"🔖 Favoriler ({len(favori_kayitlari)})" if pro_acik else "🔒🔖 Favoriler"
                if st.button(fav_menu_etiket, key="mobil_menu_fav", use_container_width=True):
                    if pro_acik:
                        st.session_state.favoriler_panel_acik = not st.session_state.favoriler_panel_acik
                    else:
                        ucretli_ozellik_uyarisi("Mesaj Yer İmi (Favoriler)", "Pro")
                    st.rerun()

                bulmaca_menu_etiket = "🧩 Mini Bulmaca" if plus_acik else "🔒🧩 Mini Bulmaca"
                if st.button(bulmaca_menu_etiket, key="mobil_menu_puzzle", use_container_width=True):
                    if plus_acik:
                        st.session_state.bulmaca_panel_acik = not st.session_state.bulmaca_panel_acik
                        st.session_state.bulmaca_sonuc = None
                        st.session_state.bulmaca_ipucu_acik = False
                    else:
                        ucretli_ozellik_uyarisi("Günlük Mini Bulmaca / Bilmaca", "Plus")
                    st.rerun()

                if st.button("📊 Sohbet İstatistikleri", key="mobil_menu_stats", use_container_width=True):
                    st.session_state.istatistik_panel_acik = not st.session_state.istatistik_panel_acik
                    st.rerun()

                if aktif_sohbet is not None:
                    if pro_acik:
                        st.download_button(
                            "📤 Dışa Aktar (.txt)",
                            data=sohbeti_metne_cevir(aktif_sohbet),
                            file_name=f"Kalyora_{aktif_sohbet['title'][:20]}.txt",
                            mime="text/plain",
                            key="mobil_menu_export_txt",
                            use_container_width=True
                        )
                        st.download_button(
                            "📝 Dışa Aktar (.md)",
                            data=sohbeti_markdown_cevir(aktif_sohbet),
                            file_name=f"Kalyora_{aktif_sohbet['title'][:20]}.md",
                            mime="text/markdown",
                            key="mobil_menu_export_md",
                            use_container_width=True
                        )
                        st.download_button(
                            "📦 Dışa Aktar (.json)",
                            data=sohbeti_json_cevir(aktif_sohbet),
                            file_name=f"Kalyora_{aktif_sohbet['title'][:20]}.json",
                            mime="application/json",
                            key="mobil_menu_export_json",
                            use_container_width=True
                        )
                    else:
                        if st.button("🔒📤 Dışa Aktar", key="mobil_menu_locked_export", use_container_width=True):
                            ucretli_ozellik_uyarisi("Sohbeti Dışa Aktar (.md / .json / .txt)", "Pro")
                            st.rerun()
        with a_durum:
            pass

    if st.session_state.voice_draft_text:
        st.caption(f"🎙️ Algılanan ses kutuda hazır: **{st.session_state.voice_draft_text}** — göndermek için ↑ tuşuna bas.")
    elif st.session_state.arti_araci:
        aktif_arac_etiket = {
            "dosya": "📎 Dosya yükleme paneli açık",
            "drive": "☁️ Drive ekleme paneli açık",
            "foto": "🖼️ Fotoğraflar paneli açık",
            "kamera": "📷 Kamera paneli açık",
            "not": "📝 Not Defteri paneli açık"
        }.get(st.session_state.arti_araci, "")
        if aktif_arac_etiket:
            st.caption(aktif_arac_etiket)

    prompt = None
    with st.container(key="kuantum_tek_kutu"):
        k_form, k_mic = st.columns([8.2, 1.8], gap="small")

        with k_form:
            form_input_key = f"kuantum_yazi_input_{aktif_sohbet_id}"
            with st.form(key=f"kuantum_mesaj_formu_{aktif_sohbet_id}", clear_on_submit=True):
                f_yazi, f_gonder = st.columns([8.2, 1.8], gap="small")
                with f_yazi:
                    girilen_yazi = st.text_input(
                        "Mesaj",
                        value=st.session_state.voice_draft_text,
                        placeholder="Kalyora.ai'a bir şeyler sor...",
                        label_visibility="collapsed",
                        key=form_input_key
                    )
                with f_gonder:
                    gonder_basildi = st.form_submit_button("↑", help="Gönder", use_container_width=True)

                if gonder_basildi and girilen_yazi and girilen_yazi.strip():
                    prompt = girilen_yazi.strip()
                    st.session_state.voice_draft_text = ""

        with k_mic:
            if st.button("🎤", key="kuantum_mikrofon_btn", help="Sesli Mesaj", use_container_width=True):
                st.session_state.ses_panel_acik = not st.session_state.ses_panel_acik
                st.rerun()

    if secilen_hizli_komut:
        prompt = secilen_hizli_komut

    if prompt:
        if kota_doldu_mu():
            st.warning(f"⏳ Günlük mesaj kotana ({gunluk_kota_limiti()}) ulaştın. Daha fazla mesaj için plan yükseltebilir veya yarın tekrar deneyebilirsin.")
        else:
            if aktif_sohbet is None:
                yeni_sohbet = yeni_sohbet_olustur("Yeni Sohbet")
                st.session_state.chats.insert(0, yeni_sohbet)
                st.session_state.active_chat_id = yeni_sohbet["id"]
                aktif_sohbet = yeni_sohbet

            gorsel_is_tek = st.session_state.pending_image_payload
            st.session_state.pending_image_payload = None

            baslik_kaynagi = prompt or (gorsel_is_tek.get("name") if gorsel_is_tek else "Yeni Sohbet")
            if not aktif_sohbet["messages"] and aktif_sohbet["title"] == "Yeni Sohbet":
                aktif_sohbet["title"] = baslik_uret(baslik_kaynagi)
            aktif_sohbet["updated_at"] = datetime.datetime.now(TR_TZ).strftime("%d.%m %H:%M")
            aktif_sohbet["messages"].append({
                "id": str(uuid.uuid4())[:8],
                "role": "user",
                "content": prompt,
                "image_b64": gorsel_is_tek.get("b64") if gorsel_is_tek else None,
                "image_mime": gorsel_is_tek.get("mime") if gorsel_is_tek else None,
                "image_caption": gorsel_is_tek.get("name") if gorsel_is_tek else None,
                "feedback": None,
                "bookmarked": False,
                "sources": [],
                "legal_reported": False
            })
            kota_sayacini_artir()
            verileri_kaydet()

            cevap, bulunan_kaynaklar = kuantum_yaniti_uret(
                client,
                aktif_sohbet,
                prompt,
                secilen_mod,
                secilen_tarz,
                st.session_state.secili_sablon,
                gorsel_payload=gorsel_is_tek,
                ruh_hali_adi=aktif_ruh_hali_adi
            )

            aktif_sohbet["messages"].append({
                "id": str(uuid.uuid4())[:8],
                "role": "assistant",
                "content": cevap,
                "image_b64": None,
                "image_mime": None,
                "image_caption": None,
                "feedback": None,
                "bookmarked": False,
                "sources": bulunan_kaynaklar,
                "legal_reported": False
            })
            verileri_kaydet()
            st.rerun()
