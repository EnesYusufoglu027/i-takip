import json
import hashlib
from datetime import datetime
import urllib.request
from bs4 import BeautifulSoup

MESLEK_HAVUZU = [
    "4001", "6225", "büro personeli", "memur", "veri hazırlama", "vhki", "bilgisayar işletmeni",
    "makine mühendis", "inşaat mühendis", "elektrik", "bilgisayar mühendis", "endüstri mühendis",
    "aşçı", "aşçı yardımcısı", "hijyen", "mutfak", "garson", "temizlik", "destek personeli",
    "güvenlik", "koruma ve güvenlik", "şoför", "bekçi", "tekniker", "teknisyen",
    "zabıt katibi", "icra katibi", "mübaşir", "infaz ve koruma", "yurt yönetim",
    "hemşire", "sağlık", "tıbbi sekreter", "sosyal çalışmacı", "psikolog", "öğretmen", "matematik",
    "belediye", "işçi", "personel"
]

def get_html(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
        with urllib.request.urlopen(req, timeout=20) as response:
            return response.read().decode('utf-8', errors='ignore')
    except Exception:
        return ""

def analiz_et(metin):
    metin_kucuk = metin.lower()
    
    if any(k in metin_kucuk for k in ["ihale ilanı", "taşınmaz satış", "icra müdürlüğünden", "mahkemesinden"]):
        return None
    if "profesör" in metin_kucuk and not any(k in metin_kucuk for k in ["sözleşmeli personel", "657 sayılı", "4/b", "işçi"]):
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
    
    if not egitimler and not bulunanlar:
        return None

    return {
        "egitim": ", ".join(egitimler) if egitimler else "Tüm Düzeyler / Belirtilmemiş",
        "ozet": ", ".join(list(dict.fromkeys(bulunanlar))[:15]) if bulunanlar else "Kamu Personel / İşçi Alımı"
    }

def resmi_gazete_tara():
    ilanlar = []
    bugun = datetime.now().strftime("%d.%m.%Y")
    url = f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{datetime.now().strftime('%Y/%m/%Y%m%d')}-4.htm"
    html = get_html(url)
    if not html:
        return ilanlar

    soup = BeautifulSoup(html, 'html.parser')
    for a in soup.find_all('a', href=True):
        baslik = a.get_text(strip=True)
        href = a['href']
        if len(baslik) < 10 or not href.endswith('.htm'):
            continue
        
        tam_link = href if href.startswith('http') else f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{datetime.now().strftime('%Y/%m/')}{href.lstrip('./')}"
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
                "tarih": bugun,
                "egitim": analiz["egitim"],
                "ozet": analiz["ozet"],
                "link": tam_link
            })
    return ilanlar

def iskur_kamu_tara():
    ilanlar = []
    bugun = datetime.now().strftime("%d.%m.%Y")
    url = "https://www.iskur.gov.tr/baglantilar/kurum-disi-kamu-isci-alimi-ilani/"
    html = get_html(url)
    if not html:
        return ilanlar

    soup = BeautifulSoup(html, 'html.parser')
    for tr in soup.find_all('tr'):
        cols = [td.get_text(" ", strip=True) for td in tr.find_all('td')]
        link_tag = tr.find('a', href=True)
        if len(cols) >= 2 and link_tag:
            kurum_adi = cols[0]
            baslik = " - ".join(cols[:3])
            href = link_tag['href']
            tam_link = href if href.startswith('http') else f"https://www.iskur.gov.tr{href}"
            
            analiz = analiz_et(baslik) or {"egitim": "Belediye / Kamu İşçi Alımı", "ozet": "BELEDİYE, YEREL YÖNETİM, İŞKUR KURUM DIŞI"}
            ilan_id = hashlib.md5((kurum_adi + tam_link).encode()).hexdigest()[:10]
            ilanlar.append({
                "id": ilan_id,
                "kaynak": "İŞKUR Kamu",
                "kurum": kurum_adi[:65],
                "baslik": baslik,
                "tarih": bugun,
                "egitim": analiz["egitim"],
                "ozet": analiz["ozet"],
                "link": tam_link
            })
    return ilanlar[:40]

def main():
    try:
        with open("ilanlar.json", "r", encoding="utf-8") as f:
            eski_veri = json.load(f)
            mevcut_ilanlar = [i for i in eski_veri.get("ilanlar", []) if i.get("id") != "ornek-1"]
    except Exception:
        mevcut_ilanlar = []

    yeni_ilanlar = resmi_gazete_tara() + iskur_kamu_tara()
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
