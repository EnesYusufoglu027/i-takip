import os
import json
import ssl
import hashlib
from datetime import datetime, timedelta
import urllib.request
import urllib.parse
from bs4 import BeautifulSoup

try:
    import requests
except ImportError:
    requests = None

try:
    from curl_cffi import requests as curl_requests
except ImportError:
    curl_requests = None

PROFIL_EGITIM = "lisans"
PROFIL_KELIMELERI = [
    "4001", "6225", "memur", "büro personeli", "veri hazırlama", "vhki", "bilgisayar işletmeni",
    "zabıt katibi", "icra katibi", "mübaşir", "infaz ve koruma", "yurt yönetim", "ambar", "ayniyat",
    "enformasyon", "destek personeli", "koruma ve güvenlik", "güvenlik", "veznedar", "tahsildar",
    "sürekli işçi", "kamu işçisi", "belediye", "gaziantep", "şehitkamil", "şahinbey",
    "kilis", "kahramanmaraş", "şanlıurfa", "adıyaman", "matematik", "öğretmen"
]

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

MESLEK_HAVUZU = [
    "4001", "6225", "3001", "2001", "büro personeli", "memur", "veri hazırlama", "vhki", "bilgisayar işletmeni",
    "ambar", "ayniyat", "muhasebe", "veznedar", "tahsildar", "enformasyon", "danışma", "hareket memuru", "apron",
    "zabıta", "itfaiye", "mühendis", "makine mühendis", "inşaat mühendis", "elektrik", "bilgisayar mühendis",
    "endüstri mühendis", "mimar", "tekniker", "teknisyen", "programcı", "çözümleyici",
    "aşçı", "aşçı yardımcısı", "hijyen", "mutfak", "garson", "temizlik", "hizmetli", "destek personeli",
    "güvenlik", "koruma ve güvenlik", "şoför", "operatör", "forklift", "bekçi", "kaloriferci",
    "kaynak", "tornacı", "marangoz", "bakım", "beden işçisi", "bahçıvan", "sürekli işçi", "kamu işçisi",
    "zabıt katibi", "icra katibi", "mübaşir", "infaz ve koruma", "yurt yönetim",
    "hemşire", "ebe", "sağlık", "tıbbi sekreter", "laborant", "paramedik", "att",
    "sosyal çalışmacı", "psikolog", "diyetisyen", "fizyoterapist", "avukat", "öğretmen", "matematik",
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
    """
    HTML çekme — önce curl_cffi (Cloudflare bypass), sonra requests, sonra urllib dener.
    """
    # 1. curl_cffi (Chrome taklidi — en güvenilir)
    if curl_requests is not None:
        try:
            r = curl_requests.get(url, impersonate="chrome124", timeout=20)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass

    # 2. requests
    if requests is not None:
        try:
            r = requests.get(
                url,
                headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
                    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                    'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7'
                },
                timeout=20
            )
            if r.status_code == 200:
                return r.text
        except Exception:
            pass

    # 3. urllib (fallback)
    try:
        req = urllib.request.Request(
            url,
            headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7'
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


def analiz_et(metin, zorunlu_kabul=False):
    metin_kucuk = metin.lower()
    if not zorunlu_kabul:
        if any(k in metin_kucuk for k in ["ihale ilanı", "taşınmaz satış", "icra müdürlüğünden", "mahkemesinden", "artırma ilanı"]):
            return None
        if any(k in metin_kucuk for k in ["profesör", "doçent", "doktor öğretim üyesi"]) and not any(k in metin_kucuk for k in ["sözleşmeli personel", "657 sayılı", "4/b", "işçi", "büro personeli", "memur"]):
            return None
        if not any(k in metin_kucuk for k in ["personel", "memur", "işçi", "kpss", "alım", "sınav", "kadro", "istihdam"]):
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

    return {
        "egitim": ", ".join(egitimler) if egitimler else "Tüm Düzeyler / Belirtilmemiş",
        "ozet": ", ".join(list(dict.fromkeys(bulunanlar))[:18]) if bulunanlar else "Kamu Personel / İşçi Alım İlanı"
    }


# ============================================================
# KAYNAK 1: ilan.gov.tr (REST API — curl_cffi ile Cloudflare bypass)
# ============================================================
def ilan_gov_tr_cek(ats=5, max_ilan=100):
    """
    ilan.gov.tr API'sinden personel alımı ilanlarını çeker.
    ats=5 → Personel Alımı kategorisi
    curl_cffi ile Chrome tarayıcı taklidi yaparak Cloudflare engelini aşar.
    """
    if curl_requests is None:
        print("[ilan.gov.tr] curl_cffi kütüphanesi yok, atlanıyor")
        return []

    url = "https://www.ilan.gov.tr/api/api/services/app/Ad/AdsByFilter"

    ilanlar = []
    skip = 0
    sayfa_boyutu = 12

    # Chrome tarayıcısını taklit eden oturum (TLS parmak izi dahil)
    session = curl_requests.Session(impersonate="chrome124")

    while len(ilanlar) < max_ilan:
        payload = {
            "keys": {"ats": [ats]},
            "skipCount": skip,
            "maxResultCount": sayfa_boyutu,
        }

        try:
            r = session.post(
                url,
                json=payload,
                headers={
                    "Accept": "application/json, text/plain, */*",
                    "Accept-Language": "tr-TR,tr;q=0.9,en;q=0.8",
                    "Content-Type": "application/json",
                    "Origin": "https://www.ilan.gov.tr",
                    "Referer": "https://www.ilan.gov.tr/",
                },
                timeout=20
            )
            if r.status_code != 200:
                print(f"[ilan.gov.tr] HTTP {r.status_code} — durduruldu")
                break

            data = r.json()
            ads = data.get("result", {}).get("ads", [])
            if not ads:
                break

            for ad in ads:
                try:
                    dt = datetime.fromisoformat(ad["publishStartDate"].replace("Z", "+00:00"))
                    tarih = dt.strftime("%d.%m.%Y")
                except Exception:
                    tarih = datetime.now().strftime("%d.%m.%Y")

                ozet_parcalari = []
                for v in (ad.get("values") or []):
                    if v.get("value"):
                        ozet_parcalari.append(v["value"])
                for f in (ad.get("adTypeFilters") or []):
                    if f.get("value"):
                        ozet_parcalari.append(f["value"])
                if ad.get("addressCityName"):
                    ozet_parcalari.append(ad["addressCityName"])

                ilan_id = hashlib.md5(f"ilangovtr-{ad['id']}".encode()).hexdigest()[:10]
                tam_link = f"https://www.ilan.gov.tr{ad['urlStr']}"

                ilanlar.append({
                    "id": ilan_id,
                    "kaynak": "ilan.gov.tr",
                    "kurum": (ad.get("advertiserName") or "Kamu Kurumu")[:65],
                    "baslik": ad.get("title", ""),
                    "tarih": tarih,
                    "egitim": "Tüm Düzeyler / Belirtilmemiş",
                    "ozet": ", ".join(dict.fromkeys(ozet_parcalari))[:200],
                    "link": tam_link,
                })

            skip += sayfa_boyutu

        except Exception as e:
            print(f"[ilan.gov.tr] Hata: {e}")
            break

    print(f"[ilan.gov.tr] Toplam {len(ilanlar)} ilan çekildi")
    return ilanlar


# ============================================================
# KAYNAK 2: Resmî Gazete (HTML/PDF — kısmen çalışıyor)
# ============================================================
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
    print(f"[Resmî Gazete] Toplam {len(ilanlar)} ilan çekildi")
    return ilanlar


# ============================================================
# KAYNAK 3: Kariyer Kapısı (SPA — sonra API endpoint'i bulacağız)
# ============================================================
def kariyer_kapisi_tara():
    ilanlar = []
    bugun = datetime.now().strftime("%d.%m.%Y")
    url = "https://kariyerkapisi.gov.tr/isealim"
    html = get_html(url)
    if not html:
        print("[Kariyer Kapısı] HTML alınamadı (JS ile yükleniyor olabilir)")
        return ilanlar

    soup = BeautifulSoup(html, 'html.parser')
    for tr in soup.find_all('tr'):
        cols = [td.get_text(" ", strip=True) for td in tr.find_all('td')]
        if len(cols) >= 2:
            kurum = cols[0]
            baslik = cols[1]
            if len(baslik) < 10:
                continue
            link_tag = tr.find('a', href=True)
            tam_link = url
            if link_tag:
                href = link_tag['href']
                tam_link = href if href.startswith('http') else f"https://kariyerkapisi.gov.tr{href}"

            analiz = analiz_et(kurum + " " + baslik, zorunlu_kabul=True)
            ilan_id = hashlib.md5((kurum + baslik).encode()).hexdigest()[:10]
            ilanlar.append({
                "id": ilan_id,
                "kaynak": "Kariyer Kapısı",
                "kurum": kurum[:65],
                "baslik": baslik,
                "tarih": cols[2] if len(cols) > 2 else bugun,
                "egitim": analiz["egitim"],
                "ozet": analiz["ozet"],
                "link": tam_link
            })
    print(f"[Kariyer Kapısı] Toplam {len(ilanlar)} ilan çekildi")
    return ilanlar


# ============================================================
# KAYNAK 4: İŞKUR (HTML — kısmen çalışıyor)
# ============================================================
def iskur_kurumdisi_tara():
    ilanlar = []
    bugun = datetime.now().strftime("%d.%m.%Y")
    urls = [
        ("https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/", "İŞKUR Belediye / Kurum Dışı"),
        ("https://www.iskur.gov.tr/ilanlar/kamu-is-ilanlari/", "İŞKUR Kamu İş İlanları")
    ]
    for url, kaynak_adi in urls:
        html = get_html(url)
        if not html:
            continue

        soup = BeautifulSoup(html, 'html.parser')
        for a in soup.find_all('a', href=True):
            baslik = a.get_text(" ", strip=True)
            href = a['href']
            if ('.pdf' in href.lower() or '/medya/' in href.lower() or '/ilan/' in href.lower()) and len(baslik) > 8:
                tam_link = href if href.startswith('http') else f"https://www.iskur.gov.tr{href}"
                analiz = analiz_et(baslik, zorunlu_kabul=True)
                ilan_id = hashlib.md5(tam_link.encode()).hexdigest()[:10]
                ilanlar.append({
                    "id": ilan_id,
                    "kaynak": kaynak_adi,
                    "kurum": "Kamu / Yerel Yönetim",
                    "baslik": baslik,
                    "tarih": bugun,
                    "egitim": analiz["egitim"],
                    "ozet": "KAMU İŞÇİ, BELEDİYE, " + analiz["ozet"],
                    "link": tam_link
                })
    print(f"[İŞKUR] Toplam {len(ilanlar)} ilan çekildi")
    return ilanlar[:80]


def main():
    try:
        with open("ilanlar.json", "r", encoding="utf-8") as f:
            eski_veri = json.load(f)
            mevcut_ilanlar = [i for i in eski_veri.get("ilanlar", []) if i.get("id") != "ornek-1"]
    except Exception:
        mevcut_ilanlar = []

    # Her kaynak hata toleranslı çağrılıyor
    yeni_ilanlar = []
    for kaynak_fn, ad in [
        (lambda: ilan_gov_tr_cek(ats=5, max_ilan=100), "ilan.gov.tr"),
        (kariyer_kapisi_tara, "Kariyer Kapısı"),
        (iskur_kurumdisi_tara, "İŞKUR"),
        (resmi_gazete_tara, "Resmî Gazete"),
    ]:
        try:
            yeni_ilanlar.extend(kaynak_fn())
        except Exception as e:
            print(f"[{ad}] Kaynak tamamen çöktü, atlanıyor: {e}")

    mevcut_idler = {item["id"] for item in mevcut_ilanlar}

    yeni_eklenen_sayisi = 0
    for ilan in yeni_ilanlar:
        if ilan["id"] not in mevcut_idler:
            mevcut_ilanlar.insert(0, ilan)
            mevcut_idler.add(ilan["id"])
            yeni_eklenen_sayisi += 1

            tam_metin = (ilan["baslik"] + " " + ilan["ozet"] + " " + ilan["egitim"]).lower()
            if (PROFIL_EGITIM in tam_metin or "tüm düzeyler" in tam_metin) and any(k in tam_metin for k in PROFIL_KELIMELERI):
                msj = f"🚨 <b>Profilinize Uygun Yeni Kamu/İş İlanı!</b>\n\n📌 <b>Kaynak:</b> {ilan['kaynak']}\n🏛 <b>Kurum:</b> {ilan['kurum']}\n📝 <b>İlan:</b> {ilan['baslik']}\n\n🔗 <a href='{ilan['link']}'>İlanı Aç</a>"
                telegram_gonder(msj)

    guncel_veri = {
        "guncelleme": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "ilanlar": mevcut_ilanlar[:500]
    }

    with open("ilanlar.json", "w", encoding="utf-8") as f:
        json.dump(guncel_veri, f, ensure_ascii=False, indent=2)

    print(f"✅ Tamamlandı: {yeni_eklenen_sayisi} yeni ilan eklendi, toplam {len(guncel_veri['ilanlar'])} ilan")


if __name__ == "__main__":
    main()
