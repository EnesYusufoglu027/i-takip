import requests
from playwright.sync_api import sync_playwright

SITE = "https://kariyerkapisi.gov.tr/isealim"
API = "https://api.kariyerkapisi.gov.tr/api/ilan/GetIseAlimPage"
BODY = {"krM_ID": 0, "searchText": "", "il": "0", "ilanTuru": "0"}

print("=== 1) requests ===")
for method, url in [("GET", SITE), ("POST", API)]:
    try:
        r = requests.request(method, url, json=BODY if method == "POST" else None, timeout=30)
        print(method, url, "->", r.status_code, r.text[:150].replace("\n", " "))
    except Exception as e:
        print(method, url, "-> HATA:", type(e).__name__, str(e)[:200])

print("=== 2) Playwright ===")
with sync_playwright() as p:
    browser = p.chromium.launch(headless=False, args=["--disable-blink-features=AutomationControlled"])
    page = browser.new_page()
    page.on("requestfailed", lambda r: print("BASARISIZ:", r.url[:120], r.failure))
    page.on("response", lambda r: "kariyerkapisi" in r.url and print("YANIT:", r.status, r.url[:120]))
    try:
        page.goto(SITE, timeout=60000)
        page.wait_for_timeout(30000)
        print("Baslik:", page.title())
        print("Metin:", page.inner_text("body")[:300].replace("\n", " "))
    except Exception as e:
        print("goto HATA:", str(e)[:200])
    browser.close()
