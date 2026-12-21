import os
import json
import ssl
import hashlib
import tempfile
import re
from datetime import datetime, timedelta
import urllib.request
import urllib.parse
from bs4 import BeautifulSoup

try:
    import requests
except ImportError:
    requests = None

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

PROFIL_EGITIM = "lisans"
PROFIL_KELIMELERI = [
    "4001", "6225", "memur", "büro personeli", "veri hazırlama", "vhki", "bilgisayar işletmeni",
    "zabıt katibi", "icra katibi", "mübaşir", "infaz ve koruma", "yurt yönetim", "ambar", "ayniyat",
    "enformasyon", "destek personeli", "koruma ve güvenlik", "güvenlik", "veznedar", "tahsildar",
    "sürekli işçi", "kamu işçisi", "belediye", "gaziantep", "şehitkamil", "şahinbey",
    "kilis", "kahramanmaraş", "şanlıurfa", "adıyaman", "matematik", "öğretmen"
]

TR_CITIES = {"Adana","Adıyaman","Afyonkarahisar","Ağrı","Aksaray","Amasya","Ankara","Antalya","Ardahan","Artvin","Aydın","Balıkesir","Bartın","Batman","Bayburt","Bilecik","Bingöl","Bitlis","Bolu","Burdur","Bursa","Çanakkale","Çankırı","Çorum","Denizli","Diyarbakır","Düzce","Edirne","Elazığ","Erzincan","Erzurum","Eskişehir","Gaziantep","Giresun","Gümüşhane","Hakkari","Hatay","Iğdır","Isparta","İstanbul","İzmir","Kahramanmaraş","Karabük","Karaman","Kars","Kastamonu","Kayseri","Kırıkkale","Kırklareli","Kırşehir","Kilis","Kocaeli","Konya","Kütahya","Malatya","Manisa","Mardin","Mersin","Muğla","Muş","Nevşehir","Niğde","Ordu","Osmaniye","Rize","Sakarya","Samsun","Siirt","Sinop","Sivas","Şanlıurfa","Şırnak","Tekirdağ","Tokat","Trabzon","Tunceli","Uşak","Van","Yalova","Yozgat","Zonguldak"}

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
    if requests is not None:
        try:
            r = requests.get(url, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                'Accept-Language': 'tr-TR,tr;q=0.9,en;q=0.8'
            }, timeout=20)
            if r.status_code == 200:
                return r.text
        except Exception:
            pass
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36'})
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
        if not any(k in metin_kucuk for k in ["personel", "memur", "işçi", "kpss", "alım", "sınav", "kadro", "istihdam", "başkanlığı", "bakanlığı", "rektörlüğü", "müdürlüğü"]):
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


def _ilan_gov_tr_donustur(ad):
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
    return {
        "id": ilan_id,
        "ad_id": ad["id"],
        "kaynak": "ilan.gov.tr",
        "kurum": (ad.get("advertiserName") or "Kamu Kurumu")[:65],
        "baslik": ad.get("title", ""),
        "tarih": tarih,
        "egitim": "Tüm Düzeyler / Belirtilmemiş",
        "ozet": ", ".join(dict.fromkeys(ozet_parcalari))[:200],
        "link": f"https://www.ilan.gov.tr{ad['urlStr']}",
    }


def ilan_detay_ayristir(baslik, html):
    soup = BeautifulSoup(html, "html.parser")

    def sade(t):
        return re.sub(r"\s+", " ", t.replace("İ", "i")).lower()

    metin = sade(soup.get_text(" "))
    tablo = sade(" ".join(t.get_text(" ") for t in soup.find_all("table")))

    kpss_nums = list(dict.fromkeys(re.findall(r"\b(?:kpss ?)?p ?(3|93|94)\b", metin)))
    kpss = [f"P{n}" for n in kpss_nums]

    egitim = []
    if re.search(r"(?<!ön )(?<!ön-)(?<!yüksek )\blisans\b", metin):
        egitim.append("Lisans")
    if re.search(r"\bön[ -]?lisans\b", metin):
        egitim.append("Ön Lisans")
    if re.search(r"\bortaöğretim|\blise(?!ns)", metin):
        egitim.append("Ortaöğretim")
    if re.search(r"\bilköğretim|\bilkokul", metin):
        egitim.append("İlköğretim")

    if not egitim:
        if "3" in kpss_nums:
            egitim.append("Lisans")
        if "93" in kpss_nums:
            egitim.append("Ön Lisans")
        if "94" in kpss_nums:
            egitim.append("Ortaöğretim")

    alan = sade(baslik) + " " + (tablo or metin)
    meslekler = [m.upper() for m in MESLEK_HAVUZU
                 if m != "kpss" and re.search(rf"\b{re.escape(m)}" + (r"\b" if len(m) <= 4 else ""), alan)]
    return egitim, kpss, meslekler


def ilan_gov_tr_detay_ekle(page, ilanlar):
    basarili = 0
    for ilan in ilanlar:
        ad_id = ilan.pop("ad_id", None)
        if not ad_id:
            continue
        try:
            with page.expect_response(
                lambda r: "GetAdDetail" in r.url and f"id={ad_id}" in r.url,
                timeout=15000
            ) as info:
                page.goto(ilan["link"], timeout=30000)
            data = info.value.json()
            html = data.get("result", {}).get("content", "")
            egitim, kpss, meslekler = ilan_detay_ayristir(ilan["baslik"], html or "")
        except Exception as e:
            print(f"[ilan.gov.tr] Detay {ad_id} alınamadı: {str(e)[:80]}")
            continue

        basarili += 1
        if egitim:
            ilan["egitim"] = ", ".join(egitim)
        ek = []
        if kpss:
            ek.append("KPSS: " + ", ".join(kpss))
        if meslekler:
            ek.append("Meslekler: " + ", ".join(meslekler[:6]))
        ilan["ozet"] = " | ".join(ek + [ilan["ozet"]])[:250]
        page.wait_for_timeout(300)

    print(f"[ilan.gov.tr] Detay: {basarili}/{len(ilanlar)} başarılı")


def ilan_gov_tr_cek(ats=5, max_ilan=100):
    print("\n=== ilan.gov.tr (Playwright) ===")
    if sync_playwright is None:
        print("[ilan.gov.tr] Playwright kurulu değil")
        return []

    profil_dir = os.path.join(tempfile.gettempdir(), "pw_profil_ilangovtr")
    os.makedirs(profil_dir, exist_ok=True)
    ilanlar = []

    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=profil_dir, headless=False,
                args=['--no-sandbox', '--disable-blink-features=AutomationControlled', '--disable-dev-shm-usage']
            )
            page = context.new_page()

            def on_response(response):
                if "AdsByFilter" in response.url:
                    try:
                        data = response.json()
                        ads = data.get("result", {}).get("ads", [])
                        for ad in ads:
                            ilanlar.append(_ilan_gov_tr_donustur(ad))
                    except Exception:
                        pass

            page.on("response", on_response)

            sayfa = 1
            bos_sayfa = 0
            while len(ilanlar) < max_ilan:
                onceki_sayi = len(ilanlar)
                url = f"https://www.ilan.gov.tr/ilan/tum-ilanlar/personel-alimi?ats={ats}&currentPage={sayfa}"
                print(f"[ilan.gov.tr] Sayfa {sayfa} açılıyor...")
                try:
                    page.goto(url, timeout=60000)
                except Exception as e:
                    print(f"[ilan.gov.tr] Sayfa {sayfa} açılamadı: {e}")
                    break

                if sayfa == 1:
                    page.wait_for_timeout(12000)
                else:
                    page.wait_for_timeout(6000)

                eklenen = len(ilanlar) - onceki_sayi
                print(f"[ilan.gov.tr] Sayfa {sayfa} sonrası toplam: {len(ilanlar)} (+{eklenen})")

                if eklenen == 0:
                    bos_sayfa += 1
                    if bos_sayfa >= 2:
                        print("[ilan.gov.tr] 2 boş sayfa, dur.")
                        break
                else:
                    bos_sayfa = 0

                sayfa += 1
                if sayfa > 20:
                    break

            page.remove_listener("response", on_response)
            ilanlar = list({i["id"]: i for i in ilanlar}.values())[:max_ilan]
            ilan_gov_tr_detay_ekle(page, ilanlar)
            context.close()
    except Exception as e:
        print(f"[ilan.gov.tr] Hata: {e}")

    benzersiz = {i["id"]: i for i in ilanlar}
    sonuc = list(benzersiz.values())[:max_ilan]
    for i in sonuc:
        i.pop("ad_id", None)
    print(f"[ilan.gov.tr] Toplam {len(sonuc)} benzersiz ilan")
    return sonuc


def resmi_gazete_tara():
    print("\n=== Resmî Gazete (Playwright) ===")
    ilanlar = []
    if sync_playwright is None:
        return ilanlar

    profil_dir = os.path.join(tempfile.gettempdir(), "pw_profil_rg")
    os.makedirs(profil_dir, exist_ok=True)

    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=profil_dir, headless=False,
                args=['--no-sandbox', '--disable-blink-features=AutomationControlled']
            )
            page = context.new_page()

            for gun_farki in range(3):
                hedef = datetime.now() - timedelta(days=gun_farki)
                tarih_str = hedef.strftime("%d.%m.%Y")
                yil, ay, gun_kod = hedef.strftime("%Y"), hedef.strftime("%m"), hedef.strftime("%Y%m%d")
                url = f"https://www.resmigazete.gov.tr/ilanlar/eskiilanlar/{yil}/{ay}/{gun_kod}-4.htm"
                try:
                    r = page.goto(url, timeout=30000)
                    page.wait_for_timeout(2000)
                except Exception as e:
                    print(f"[RG] {gun_kod}: hata {str(e)[:60]}")
                    continue
                if not r or r.status != 200:
                    print(f"[RG] {gun_kod}: status {r.status if r else '?'}")
                    continue

                linkler = page.evaluate("""() => {
                    return Array.from(document.querySelectorAll('a[href$=".pdf"]')).map(a => ({
                        baslik: a.innerText.trim(),
                        href: new URL(a.getAttribute('href'), location.href).href
                    })).filter(x => x.baslik.length > 10);
                }""")

                eklenen = 0
                for l in linkler:
                    analiz = analiz_et(l["baslik"])
                    if analiz:
                        ilan_id = hashlib.md5(l["href"].encode()).hexdigest()[:10]
                        ilanlar.append({
                            "id": ilan_id,
                            "kaynak": "Resmî Gazete",
                            "kurum": l["baslik"][:65],
                            "baslik": l["baslik"],
                            "tarih": tarih_str,
                            "egitim": analiz["egitim"],
                            "ozet": analiz["ozet"],
                            "link": l["href"],
                        })
                        eklenen += 1

                print(f"[RG] {gun_kod}: {len(linkler)} link, +{eklenen} ilan (toplam {len(ilanlar)})")

            context.close()
    except Exception as e:
        print(f"[RG] Hata: {e}")

    print(f"[Resmî Gazete] Toplam {len(ilanlar)} ilan")
    return ilanlar


def kariyer_kapisi_tara():
    print("\n=== Kariyer Kapısı (kk.json) ===")
    ilanlar = []
    try:
        with open("kk.json", "r", encoding="utf-8") as f:
            veri = json.load(f)
    except Exception as e:
        print(f"[KK] kk.json okunamadı: {e}")
        return ilanlar

    for item in veri:
        baslik = item.get("ilanBaslik") or ""
        kurum = item.get("kurumAdi") or ""
        guid = item.get("guid") or ""
        if not baslik:
            continue

        try:
            dt = datetime.fromisoformat((item.get("basTarih") or "").replace("Z", "+00:00"))
            tarih = dt.strftime("%d.%m.%Y")
        except Exception:
            tarih = datetime.now().strftime("%d.%m.%Y")

        analiz = analiz_et(baslik + " " + kurum, zorunlu_kabul=True)
        ilan_id = hashlib.md5(f"kk-{guid or baslik}".encode()).hexdigest()[:10]
        link = f"https://kariyerkapisi.gov.tr/IlanDetay?i={guid}" if guid else "https://kariyerkapisi.gov.tr/isealim"

        ilanlar.append({
            "id": ilan_id,
            "kaynak": "Kariyer Kapısı",
            "kurum": kurum[:65],
            "baslik": baslik,
            "tarih": tarih,
            "egitim": analiz["egitim"],
            "ozet": f"{item.get('ilanTuru', '')} - {item.get('birimAdi', '')}".strip(" -")[:200],
            "link": link,
        })

    print(f"[Kariyer Kapısı] Toplam {len(ilanlar)} ilan")
    return ilanlar


def iskur_ilan_satirini_ayristir(s, uiid=""):
    yer_match = re.search(r'Çalışma Yeri:\s*([^)]+)', s)
    yer = yer_match.group(1).strip() if yer_match else ""

    no_match = re.search(r'(00\d{9})', s)
    ilan_no = no_match.group(1) if no_match else ""

    calisma_match = re.search(r'(Özel|Kamu)\s*/\s*(Daimi|Geçici)\s*/\s*(Tam Zamanlı|Kısmi|Proje)', s)
    calisma = calisma_match.group(0) if calisma_match else ""

    poz_match = re.search(r'(\d+)\s*Açık Pozisyon', s)
    pozisyon = poz_match.group(1) + " pozisyon" if poz_match else ""

    isyeri = ""
    baslik = ""
    if calisma_match:
        once = s[:calisma_match.start()].strip()
        kelimeler = once.split()
        isyeri_kelimeler = []
        for w in reversed(kelimeler):
            if w.isupper() and len(w) > 1:
                isyeri_kelimeler.insert(0, w)
            else:
                break
        isyeri = " ".join(isyeri_kelimeler)[:60] if isyeri_kelimeler else ""
        if isyeri:
            baslik = once[:once.rfind(isyeri)].strip()
        else:
            baslik = once

    return {
        "baslik": baslik[:80],
        "isyeri": isyeri or "İŞKUR",
        "calisma": calisma,
        "pozisyon": pozisyon,
        "yer": yer,
        "ilan_no": ilan_no,
        "uiid": uiid,
    }


def iskur_tara_ortak(il_filtresi=None, max_sayfa=10, baslik_etiketi="İŞKUR"):
    print(f"\n=== {baslik_etiketi} (Playwright) ===")
    ilanlar = []
    if sync_playwright is None:
        return ilanlar

    TC = os.environ.get("ISKUR_TC", "")
    SIFRE = os.environ.get("ISKUR_SIFRE", "")
    if not TC or not SIFRE:
        print(f"[{baslik_etiketi}] ISKUR_TC / ISKUR_SIFRE env yok — girişsiz devam")

    profil_dir = os.path.join(tempfile.gettempdir(), "pw_profil_iskur")
    os.makedirs(profil_dir, exist_ok=True)

    try:
        with sync_playwright() as p:
            context = p.chromium.launch_persistent_context(
                user_data_dir=profil_dir, headless=False,
                args=['--no-sandbox', '--disable-blink-features=AutomationControlled']
            )
            page = context.new_page()

            page.goto("https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx", timeout=60000)
            page.wait_for_timeout(3000)

            if TC and SIFRE:
                try:
                    page.locator("a:has-text('İş Arayan Girişi')").first.click()
                    page.wait_for_timeout(1500)
                    page.locator("#ctl04_ctlPageTop_ucUserLogin_ctlPersonalUserId").fill(TC)
                    page.locator("#ctl04_ctlPageTop_ucUserLogin_ctlPersonalPassword").fill(SIFRE)
                    page.locator("#ctl04_ctlPageTop_ucUserLogin_ctlPersonalLogin").click()
                    page.wait_for_timeout(5000)
                    hala_girisli = page.locator("a:has-text('İş Arayan Girişi')").count() > 0
                    print(f"[{baslik_etiketi}] Giriş: {'❌ BAŞARISIZ' if hala_girisli else '✅ BAŞARILI'}")
                    if not hala_girisli:
                        page.goto("https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx", timeout=30000)
                        page.wait_for_timeout(3000)
                except Exception as e:
                    print(f"[{baslik_etiketi}] Giriş hatası: {e}")

            if il_filtresi:
                try:
                    secenek = page.evaluate("""(il) => {
                        const sel = document.querySelector('#ctl04_ctlIl');
                        if (!sel) return null;
                        for (const o of sel.options) {
                            if (o.text.toUpperCase().replace(/İ/g, 'I') === il.toUpperCase()) {
                                return o.value;
                            }
                        }
                        return null;
                    }""", il_filtresi.replace("İ", "I"))

                    if secenek:
                        page.select_option("#ctl04_ctlIl", secenek)
                        page.wait_for_timeout(1000)
                        print(f"[{baslik_etiketi}] İl filtresi: {il_filtresi} (value={secenek})")
                    else:
                        print(f"[{baslik_etiketi}] ⚠️ {il_filtresi} seçeneği bulunamadı")
                except Exception as e:
                    print(f"[{baslik_etiketi}] İl filtresi seçilemedi: {e}")

            try:
                page.locator("#ctl04_ctlAcikIsPageCommand_CommandItem_Search").click()
                page.wait_for_timeout(10000)
            except Exception as e:
                print(f"[{baslik_etiketi}] Ara butonu tıklanamadı: {e}")
                context.close()
                return ilanlar

            bugun = datetime.now().strftime("%d.%m.%Y")
            gorulen_idler = set()

            for sayfa_no in range(1, max_sayfa + 1):
                satirlar = []
                for deneme in range(3):
                    try:
                        satirlar = page.evaluate("""() => {
                            return Array.from(document.querySelectorAll('table tr')).map(tr => {
                                const txt = tr.innerText.replace(/\\s+/g, ' ').trim();
                                const link = tr.querySelector('a[href*="PopupJobDetails"]');
                                const href = link ? link.getAttribute('href') : '';
                                let uiid = '';
                                if (href) {
                                    const m = href.match(/uiID=([^&']+)/);
                                    if (m) uiid = m[1];
                                }
                                return {text: txt, uiid: uiid};
                            }).filter(x => x.text.length > 40);
                        }""")
                        break
                    except Exception as e:
                        print(f"[{baslik_etiketi}] Sayfa okuma deneme {deneme+1}: {str(e)[:50]}")
                        page.wait_for_timeout(3000)

                eklenen = 0
                for satir in satirlar:
                    s = satir["text"]
                    uiid = satir["uiid"]
                    if "Açık Pozisyon" not in s:
                        continue

                    parsed = iskur_ilan_satirini_ayristir(s, uiid)

                    benzersiz_anahtar = f"{parsed['baslik']}-{parsed['isyeri']}-{parsed['ilan_no']}"
                    ilan_id = hashlib.md5(f"iskur-{benzersiz_anahtar}".encode()).hexdigest()[:10]
                    if ilan_id in gorulen_idler:
                        continue
                    gorulen_idler.add(ilan_id)

                    analiz = analiz_et(parsed["baslik"] + " " + parsed["isyeri"], zorunlu_kabul=True)

                    ozet_parca = []
                    if parsed["calisma"]: ozet_parca.append(parsed["calisma"])
                    if parsed["pozisyon"]: ozet_parca.append(parsed["pozisyon"])
                    if parsed["yer"]: ozet_parca.append(f"Yer: {parsed['yer']}")
                    if parsed["ilan_no"]: ozet_parca.append(f"İlan No: {parsed['ilan_no']}")

                    if parsed["uiid"]:
                        link = f"https://esube.iskur.gov.tr/Istihdam/AcikIsIlanDetay.aspx?uiID={parsed['uiid']}"
                    else:
                        link = "https://esube.iskur.gov.tr/Istihdam/AcikIsIlanAra.aspx"

                    ilanlar.append({
                        "id": ilan_id,
                        "kaynak": "İŞKUR Açık İş",
                        "kurum": parsed["isyeri"][:65],
                        "baslik": parsed["baslik"] or s[:80],
                        "tarih": bugun,
                        "egitim": analiz["egitim"],
                        "ozet": " | ".join(ozet_parca)[:200],
                        "link": link,
                    })
                    eklenen += 1

                print(f"[{baslik_etiketi}] Sayfa {sayfa_no}: +{eklenen} ilan (toplam {len(ilanlar)})")

                if eklenen == 0:
                    print(f"[{baslik_etiketi}] Yeni ilan yok, son sayfa.")
                    break

                if sayfa_no < max_sayfa:
                    try:
                        sonraki = page.locator("#ctl04_ctlDataPagerDetay_btnNext")
                        if sonraki.count() == 0:
                            print(f"[{baslik_etiketi}] Sonraki Sayfa butonu yok, dur.")
                            break

                        sonraki.scroll_into_view_if_needed()
                        page.wait_for_timeout(2000)

                        basarili = False
                        for deneme in range(3):
                            try:
                                sonraki.click(timeout=60000)
                                page.wait_for_timeout(6000)
                                basarili = True
                                break
                            except Exception as e:
                                print(f"[{baslik_etiketi}] Sayfa geçişi deneme {deneme+1}: {str(e)[:60]}")
                                page.wait_for_timeout(3000)

                        if not basarili:
                            print(f"[{baslik_etiketi}] Sayfa geçişi 3 denemede başarısız, dur.")
                            break
                    except Exception as e:
                        print(f"[{baslik_etiketi}] Sayfa geçişi hata: {e}")
                        break

            context.close()
    except Exception as e:
        print(f"[{baslik_etiketi}] Hata: {e}")

    print(f"[{baslik_etiketi}] Toplam {len(ilanlar)} ilan")
    return ilanlar


def iskur_kurumdisi_tara():
    return iskur_tara_ortak(il_filtresi=None, max_sayfa=10, baslik_etiketi="İŞKUR Genel")


def iskur_gaziantep_tara():
    return iskur_tara_ortak(il_filtresi="GAZİANTEP", max_sayfa=30, baslik_etiketi="İŞKUR Gaziantep")


def parse_memurkapisi(tam):
    tam = tam.strip()
    tam_orijinal = tam

    m = re.match(r'^(Bugün|Yarın|Son tarih belirtilmemiş|Arşiv|\d+\s*gün kaldı)(?:\s*·\s*[^·]+?)?\s+', tam)
    if m:
        tam = tam[m.end():]

    kategori = ""
    for kat in ["Sürekli İşçi","Sözleşmeli Personel","Kamu İşçisi","Büro Personeli",
                "Öğretim Üyesi","Öğretim Elemanı","İşçi","Memur","Diğer","Kamu"]:
        if tam.startswith(kat + " "):
            kategori = kat
            tam = tam[len(kat)+1:]
            break

    kpss = ""
    m = re.search(r'\s+(P\d{2}(?:\s*,\s*P\d{2})*)\s*$', tam)
    if m:
        kpss = m.group(1)
        tam = tam[:m.start()].strip()

    egitim = ""
    for eg in ["Tüm Düzeyler","İlköğretim","Ortaöğretim","Lise / Ön Lisans",
               "Ön Lisans / Lisans","Lise","Ön Lisans","Lisans"]:
        if tam.endswith(" " + eg):
            egitim = eg
            tam = tam[:-(len(eg)+1)].strip()
            break

    kisi = ""
    m = re.search(r'\s+(\d+\s*kişi)\s*$', tam)
    if m:
        kisi = m.group(1)
        tam = tam[:m.start()].strip()

    cities = []
    parcalar = tam.split(", ")
    while parcalar and parcalar[-1].strip() in TR_CITIES:
        cities.insert(0, parcalar.pop().strip())
    tam = ", ".join(parcalar).strip()
    if not cities:
        for city in sorted(TR_CITIES, key=len, reverse=True):
            if tam.endswith(" " + city):
                cities.insert(0, city)
                tam = tam[:-(len(city)+1)].strip()
                break

    baslik = tam.strip() or tam_orijinal[:200]
    return {
        "baslik": baslik,
        "kategori": kategori,
        "sehir": ", ".join(cities),
        "kisi": kisi,
        "egitim": egitim,
        "kpss": kpss,
    }


def memurkapisi_detay_cek(url):
    if requests is None:
        return None
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
               "Accept-Language": "tr-TR,tr;q=0.9"}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        icerik = soup.find("article") or soup.find("main") or soup.body
        if not icerik:
            return None
        metin = icerik.get_text(" ", strip=True)
        metin_kucuk = metin.lower()

        egitimler = []
        if re.search(r'(?<!ön\s)(?<!önlisans\s)\blisans\b', metin_kucuk):
            egitimler.append("Lisans")
        if "ön lisans" in metin_kucuk or "önlisans" in metin_kucuk:
            egitimler.append("Ön Lisans")
        if "ortaöğretim" in metin_kucuk or "lise" in metin_kucuk:
            egitimler.append("Ortaöğretim")
        if "ilköğretim" in metin_kucuk or "ilkokul" in metin_kucuk:
            egitimler.append("İlköğretim")

        kpss = []
        for p in ["p3", "p93", "p94", "p10", "p121", "p48", "p6"]:
            if p in metin_kucuk:
                kpss.append(p.upper())

        bulunanlar = [m.upper() for m in MESLEK_HAVUZU if m in metin_kucuk]

        return {
            "egitim": ", ".join(dict.fromkeys(egitimler)) if egitimler else "Tüm Düzeyler / Belirtilmemiş",
            "kpss": ", ".join(dict.fromkeys(kpss)),
            "meslekler": list(dict.fromkeys(bulunanlar))[:15],
        }
    except Exception:
        return None


def memurkapisi_tara():
    print("\n=== MemurKapısı (detay ile) ===")
    ilanlar = []
    if requests is None:
        return ilanlar
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36",
               "Accept-Language": "tr-TR,tr;q=0.9"}
    try:
        r = requests.get("https://memurkapisi.com/", headers=headers, timeout=20)
        soup = BeautifulSoup(r.text, "html.parser")
        gorulen = set()
        kart_linkler = []
        for a in soup.select('a[href^="/ilan/"]'):
            href = a["href"]
            if href in gorulen:
                continue
            gorulen.add(href)
            kart_linkler.append({"href": href, "text": a.get_text(" ", strip=True)})

        print(f"[MK] {len(kart_linkler)} kart bulundu, detaylar çekiliyor...")

        for idx, kart in enumerate(kart_linkler, 1):
            href = kart["href"]
            tam = kart["text"]
            parsed = parse_memurkapisi(tam)
            link = f"https://memurkapisi.com{href}"

            detay = memurkapisi_detay_cek(link)

            egitim = detay["egitim"] if detay and detay["egitim"] != "Tüm Düzeyler / Belirtilmemiş" else (parsed["egitim"] or "Tüm Düzeyler / Belirtilmemiş")
            kpss = detay["kpss"] if detay else parsed["kpss"]
            meslekler = detay["meslekler"] if detay else []

            parcalar = parsed["baslik"].split()
            kurum_parca = []
            for p in parcalar:
                if p.isdigit():
                    break
                kurum_parca.append(p)
            kurum = " ".join(kurum_parca)[:65] if kurum_parca else parsed["baslik"][:65]

            ozet_parca = [parsed["kategori"], parsed["sehir"], parsed["kisi"]]
            if kpss:
                ozet_parca.append(f"KPSS: {kpss}")
            if meslekler:
                ozet_parca.append("Meslekler: " + ", ".join(meslekler[:6]))

            ilan_id = hashlib.md5(f"mk-{href}".encode()).hexdigest()[:10]
            ilanlar.append({
                "id": ilan_id,
                "kaynak": "MemurKapısı",
                "kurum": kurum or "Kamu Kurumu",
                "baslik": parsed["baslik"],
                "tarih": datetime.now().strftime("%d.%m.%Y"),
                "egitim": egitim,
                "ozet": " | ".join(filter(None, ozet_parca))[:200],
                "link": link,
            })

            if idx % 10 == 0:
                print(f"[MK] {idx}/{len(kart_linkler)} detay çekildi...")

    except Exception as e:
        print(f"[MK] Hata: {e}")
    print(f"[MemurKapısı] Toplam {len(ilanlar)} ilan")
    return ilanlar


def telegrama_uygun_mu(ilan, debug=False):
    tam_metin = (ilan["baslik"] + " " + ilan["ozet"] + " " + ilan["egitim"]).lower()

    if PROFIL_EGITIM not in tam_metin and "tüm düzeyler" not in tam_metin:
        if debug:
            print(f"  ❌ Eğitim uyumsuz: {ilan['baslik'][:60]} | egitim='{ilan['egitim']}'")
        return False

    if "İŞKUR" in ilan.get("kaynak", ""):
        if "gaziantep" in tam_metin:
            if debug:
                print(f"  ✅ İŞKUR Gaziantep: {ilan['baslik'][:50]}")
            return True
        else:
            if debug:
                print(f"  ❌ İŞKUR ama Gaziantep değil: {ilan['baslik'][:60]}")
            return False

    eslesen = [k for k in PROFIL_KELIMELERI if k in tam_metin]
    if not eslesen:
        if debug:
            print(f"  ❌ Kelime eşleşmedi: {ilan['baslik'][:60]}")
        return False

    if debug:
        print(f"  ✅ Geçti: {ilan['baslik'][:50]} | eşleşen: {eslesen[:3]}")
    return True


def main():
    print(f"🚀 Scraper başladı: {datetime.now().strftime('%d.%m.%Y %H:%M')}")

    eski_idler = set()
    try:
        with open("ilanlar.json", "r", encoding="utf-8") as f:
            eski_veri = json.load(f)
            for item in eski_veri.get("ilanlar", []):
                eski_idler.add(item.get("id", ""))
        print(f"📂 Eski json: {len(eski_idler)} ilan")
    except Exception:
        print("📂 Eski json yok, sıfırdan başlanıyor")

    yeni_ilanlar = []
    for kaynak_fn, ad in [
        (lambda: ilan_gov_tr_cek(ats=5, max_ilan=100), "ilan.gov.tr"),
        (resmi_gazete_tara, "Resmî Gazete"),
        (kariyer_kapisi_tara, "Kariyer Kapısı"),
        (iskur_kurumdisi_tara, "İŞKUR Genel"),
        (iskur_gaziantep_tara, "İŞKUR Gaziantep"),
        (memurkapisi_tara, "MemurKapısı"),
    ]:
        try:
            yeni_ilanlar.extend(kaynak_fn())
        except Exception as e:
            print(f"[{ad}] Kaynak çöktü: {e}")

    benzersiz = {}
    for i in yeni_ilanlar:
        benzersiz[i["id"]] = i
    yeni_liste = list(benzersiz.values())

    yeni_eklenen = 0
    telegram_gonderilen = 0
    debug_sayac = 0
    for ilan in yeni_liste:
        if ilan["id"] not in eski_idler:
            yeni_eklenen += 1

            tam_metin = (ilan["baslik"] + " " + ilan["ozet"] + " " + ilan["egitim"]).lower()
            is_gaziantep_iskur = "İŞKUR" in ilan.get("kaynak", "") and "gaziantep" in tam_metin
            debug = debug_sayac < 15 or is_gaziantep_iskur

            if telegrama_uygun_mu(ilan, debug=debug):
                telegram_gonderilen += 1
                msj = f"🚨 <b>Profilinize Uygun Yeni Kamu/İş İlanı!</b>\n\n📌 <b>Kaynak:</b> {ilan['kaynak']}\n🏛 <b>Kurum:</b> {ilan['kurum']}\n📝 <b>İlan:</b> {ilan['baslik']}\n\n🔗 <a href='{ilan['link']}'>İlanı Aç</a>"
                telegram_gonder(msj)
            debug_sayac += 1

    guncel_veri = {
        "guncelleme": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "ilanlar": yeni_liste[:1000]
    }

    with open("ilanlar.json", "w", encoding="utf-8") as f:
        json.dump(guncel_veri, f, ensure_ascii=False, indent=2)

    print(f"\n✅ TAMAMLANDI: {len(yeni_liste)} ilan, {yeni_eklenen} yeni, {telegram_gonderilen} Telegram gönderildi")
    print(f"   Eski: {len(eski_idler)} → Yeni: {len(yeni_liste)}")


if __name__ == "__main__":
    main()
