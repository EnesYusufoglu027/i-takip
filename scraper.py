import os
import json
import ssl
import hashlib
from datetime import datetime, timedelta
import urllib.request
import urllib.parse
from bs4 import BeautifulSoup

PROFIL_EGITIM = "lisans"
PROFIL_KELIMELERI = ["4001", "büro personeli", "memur", "gaziantep", "zabıt katibi", "yurt yönetim", "veri hazırlama", "vhki"]

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

MESLEK_HAVUZU = [
    "4001", "6225", "büro personeli", "memur", "veri hazırlama", "vhki", "bilgisayar işletmeni",
    "makine mühendis", "inşaat mühendis", "elektrik", "bilgisayar mühendis", "endüstri mühendis",
    "aşçı", "aşçı yardımcısı", "hijyen", "mutfak", "garson", "temizlik", "destek personeli",
    "güvenlik", "koruma ve güvenlik", "şoför", "bekçi", "tekniker", "teknisyen",
    "zabıt katibi", "icra katibi", "mübaşir", "infaz ve koruma", "yurt yönetim",
    "hemşire", "sağlık", "tıbbi sekreter", "sosyal çalışmacı", "psikolog", "öğretmen", "matematik",
    "belediye", "işçi", "sözleşmeli personel", "kpss"
]

def telegram_gonder(mesaj):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        return
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        data = urllib.parse.urlencode({"chat_id": chat_id, "text": mesaj, "parse_mode": "HTML"}).encode("utf-8")
        req = urllib.request.Request(url, data=data)
        urllib.request.urlopen(req, context=ctx, timeout=15)
    except Exception:
        pass

def get_html(url):
    try:
        req = urllib.request.Request(
            url,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
            }
        )
        with urllib.request.urlopen(req, context=ctx, timeout=20) as response:
            raw = response.read()
            try:
                return raw.decode('utf-8')
            except UnicodeDecodeError:
                return raw.decode('windows-1254', errors='ignore')
    except Exception:
        return ""

def analiz_et(metin):
    metin_kucuk = metin.lower()
    if any(k in metin_kucuk for k in ["ihale ilanı", "taşınmaz satış", "icra müdürlüğünden", "mahkemesinden", "artırma ilanı"]):
        return None
    if any(k in metin_kucuk for k in ["profesör", "doçent", "doktor öğretim üyesi"]) and not any(k in metin_kucuk for k in ["sözleşmeli personel", "657 sayılı", "4/b", "işçi", "büro personeli", "memur"]):
        return None

    egitimler = []
    if any(k in metin_kucuk for k in ["lisans", "4001", "fakülte", "kpssp3"]):
        egitimler.append("Lisans")
    if any(k in metin_kucuk for k in ["ön lisans", "önlisans", "3001", "meslek yüksekokulu", "kpssp93"]):
        egitimler.append("Ön Lisans")
    if any(k in metin_kucuk for k in ["ortaöğretim", "lise", "2001", "kpssp94"]):
        egitimler.append("Ortaöğretim")
    if any(k in metin_kucuk for k in ["ilköğretim", "kura", "en az ilkokul"]):
        egitimler.append("İlköğretim")

    bulunanlar = [m.upper() for m in MESLEK_HAVUZU if m in metin_kucuk]
    if not any(k in metin_kucuk for k in ["personel", "memur", "işçi", "kpss", "alım", "sınav", "kadro"]):
        return None

    return {
        "egitim": ", ".join(egitimler) if egitimler else "Tüm Düzeyler / Belirtilmemiş",
        "ozet": ", ".join(list(dict.fromkeys(bulunanlar))[:15]) if bulunanlar else "Kamu Personel / İşçi Alım İlanı"
    }

def resmi_gazete_tara():
    ilanlar = []
    for gun_farki in range(5):
        hedef_tarih = datetime.now() - timedelta(days=gun_farki)
        tarih_str = hedef_tarih.strftime("%d.%m.%Y")
        yil, ay, gun_kod = hedef_tarih.strftime("%Y"), hedef_tarih.strftime("%m"), hedef_tarih.strftime("%Y%m%d")
        url = f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{gun_kod}-4.htm"
        html = get_html(url)
        if not html:
            continue

        soup = BeautifulSoup(html, 'html.parser')
        for a in soup.find_all('a', href=True):
            baslik = a.get_text(" ", strip=True)
            href = a['href']
            if len(baslik) < 10 or not href.lower().endswith('.htm'):
                continue
            
            tam_link = href if href.startswith('http') else f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{href.lstrip('./')}"
            detay_html = get_html(tam_link)
            detay_metin = BeautifulSoup(detay_html, 'html.parser').get_text(" ", strip=True)
            
            analiz = analiz_et(baslik + " " + detay_metin)
            if analiz:
                ilan_id = hashlib.md5(tam_link.encode()).hexdigest()[:10]
                ilanlar.append({
                    "id": ilan_id,
                    "kaynak": "Resmî Gazete",
                    "kurum": baslik[:65],
                    "baslik": baslik,
                    "tarih": tarih_str,
                    "egitim": analiz["egitim"],
                    "ozet": analiz["ozet"],
                    "link": tam_link
                })
    return ilanlar

def main():
    try:
        with open("ilanlar.json", "r", encoding="utf-8") as f:
            eski_veri = json.load(f)
            mevcut_ilanlar = [i for i in eski_veri.get("ilanlar", []) if i.get("id") != "ornek-1"]
    except Exception:
        mevcut_ilanlar = []

    yeni_ilanlar = resmi_gazete_tara()
    mevcut_idler = {item["id"] for item in mevcut_ilanlar}
    
    for ilan in yeni_ilanlar:
        if ilan["id"] not in mevcut_idler:
            mevcut_ilanlar.insert(0, ilan)
            tam_metin = (ilan["baslik"] + " " + ilan["ozet"] + " " + ilan["egitim"]).lower()
            if PROFIL_EGITIM in tam_metin and any(k in tam_metin for k in PROFIL_KELIMELERI):
                msj = f"🚨 <b>Profilinize Uygun Yeni Kamu İlanı!</b>\n\n🏛 <b>Kurum:</b> {ilan['kurum']}\n🎓 <b>Eğitim:</b> {ilan['egitim']}\n🔍 <b>Detay:</b> {ilan['ozet']}\n\n🔗 <a href='{ilan['link']}'>İlan Metnini Aç</a>"
                telegram_gonder(msj)

    guncel_veri = {
        "guncelleme": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "ilanlar": mevcut_ilanlar[:400]
    }

    with open("ilanlar.json", "w", encoding="utf-8") as f:
        json.dump(guncel_veri, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
