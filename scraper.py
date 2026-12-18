import json
import ssl
import hashlib
from datetime import datetime, timedelta
import urllib.request
from bs4 import BeautifulSoup

# SSL sertifika hatalarini yoksay (Devlet siteleri icin gerekli)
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

def get_html(url):
    try:
        req = urllib.request.Request(
            url,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'tr-TR,tr;q=0.9'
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
    
    # İhale, satış, icra ve sadece profesör/doçent alımlarını ele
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
    
    # Personel veya işçi alımı olduğuna dair en az bir ipucu olmalı
    if not any(k in metin_kucuk for k in ["personel", "memur", "işçi", "kpss", "alım", "sınav", "kadro"]):
        return None

    return {
        "egitim": ", ".join(egitimler) if egitimler else "Tüm Düzeyler / Belirtilmemiş",
        "ozet": ", ".join(list(dict.fromkeys(bulunanlar))[:15]) if bulunanlar else "Kamu Personel / İşçi Alım İlanı"
    }

def resmi_gazete_son_gunler():
    ilanlar = []
    # Son 5 gunun Resmi Gazete ilanlarini tara
    for gun_farki in range(5):
        hedef_tarih = datetime.now() - timedelta(days=gun_farki)
        tarih_str = hedef_tarih.strftime("%d.%m.%Y")
        yil = hedef_tarih.strftime("%Y")
        ay = hedef_tarih.strftime("%m")
        gun_kod = hedef_tarih.strftime("%Y%m%d")
        
        url = f"https://resmigazete.gov.tr{yil}/{ay}/{gun_kod}-4.htm"
        html = get_html(url)
        if not html:
            continue

        soup = BeautifulSoup(html, 'html.parser')
        for a in soup.find_all('a', href=True):
            baslik = a.get_text(" ", strip=True)
            href = a['href']
            if len(baslik) < 10 or not href.lower().endswith('.htm'):
                continue
            
            tam_link = href if href.startswith('http') else f"https://resmigazete.gov.tr{yil}/{ay}/{href.lstrip('./')}"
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

def kamu_ilan_api_tara():
    # Basın İlan Kurumu / Kamu Personel Alımları RSS/Web
    ilanlar = []
    bugun = datetime.now().strftime("%d.%m.%Y")
    url = "https://ilan.gov.tr"
    html = get_html(url)
    if not html:
        return ilanlar

    soup = BeautifulSoup(html, 'html.parser')
    for a in soup.find_all('a', href=True):
        baslik = a.get_text(" ", strip=True)
        href = a['href']
        if "/ilan/" in href and len(baslik) > 15:
            tam_link = href if href.startswith('http') else f"https://ilan.gov.tr{href}"
            analiz = analiz_et(baslik)
            if analiz:
                ilan_id = hashlib.md5(tam_link.encode()).hexdigest()[:10]
                ilanlar.append({
                    "id": ilan_id,
                    "kaynak": "Kariyer Kapısı",
                    "kurum": "Kamu İlan Portalı",
                    "baslik": baslik[:120],
                    "tarih": bugun,
                    "egitim": analiz["egitim"],
                    "ozet": analiz["ozet"],
                    "link": tam_link
                })
    return ilanlar[:30]

def main():
    try:
        with open("ilanlar.json", "r", encoding="utf-8") as f:
            eski_veri = json.load(f)
            mevcut_ilanlar = [i for i in eski_veri.get("ilanlar", []) if i.get("id") != "ornek-1"]
    except Exception:
        mevcut_ilanlar = []

    yeni_ilanlar = resmi_gazete_son_gunler() + kamu_ilan_api_tara()
    mevcut_idler = {item["id"] for item in mevcut_ilanlar}
    
    for ilan in yeni_ilanlar:
        if ilan["id"] not in mevcut_idler:
            mevcut_ilanlar.insert(0, ilan)

    guncel_veri = {
        "guncelleme": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "ilanlar": mevcut_ilanlar[:400]
    }

    with open("ilanlar.json", "w", encoding="utf-8") as f:
        json.dump(guncel_veri, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
