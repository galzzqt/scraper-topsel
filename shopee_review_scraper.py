"""
Shopee Product Review Scraper
================================
Menggunakan Playwright untuk menyadap trafik API Shopee 
ketika halaman produk (dan ulasannya) dimuat.

Instalasi:
    pip install playwright
    python -m playwright install chromium

Cara penggunaan:
    1. Login sekali:
         python shopee_review_scraper.py --save-login

    2. Scrape review:
         python shopee_review_scraper.py --url "https://shopee.co.id/...-i.SHOPID.ITEMID"
         python shopee_review_scraper.py --url "..." --output hasil.csv
         python shopee_review_scraper.py --url "..." --max-reviews 100
         python shopee_review_scraper.py --url "..." --headed
"""

import re
import csv
import time
import json
import argparse
import sys
from datetime import datetime
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("[ERROR] Library 'playwright' belum terinstall.")
    print("        Jalankan:")
    print("          pip install playwright")
    print("          python -m playwright install chromium")
    sys.exit(1)


# ─────────────────────────────────────────────
SCROLL_PAUSE = 2.0
STATE_FILE = Path(__file__).parent / "shopee_state.json"

CSV_FIELDS = [
    "comment_post_ID",
    "comment_author",
    "comment_author_email",
    "comment_content",
    "comment_date",
    "comment_approved",
    "rating",
]

# ─────────────────────────────────────────────
# Utilitas
# ─────────────────────────────────────────────

def parse_shopee_url(url: str) -> tuple[str, str]:
    m = re.search(r"i\.(\d+)\.(\d+)", url)
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"shopee\.co\.id/(\d+)/(\d+)", url)
    if m:
        return m.group(1), m.group(2)
    raise ValueError("URL tidak valid. Harus mengandung 'i.SHOPID.ITEMID'.")


def ts_to_str(ts) -> str:
    if not ts:
        return ""
    return datetime.fromtimestamp(int(ts)).strftime("%Y-%m-%d %H:%M:%S")


def extract_reviews_from_shopee_api(body: str) -> list[dict]:
    try:
        data = json.loads(body)
    except Exception:
        return []
    
    ratings = (data.get("data") or {}).get("ratings") or []
    return ratings


def parse_rating(raw: dict, no: int) -> dict:
    comment = (raw.get("comment") or "").replace("\n", " ").strip()
    author = raw.get("author_username", "")
    return {
        "comment_post_ID": "",
        "comment_author": author,
        "comment_author_email": f"{author}@shopee.com" if author else "",
        "comment_content": comment,
        "comment_date": ts_to_str(raw.get("ctime")),
        "comment_approved": 1,
        "rating": raw.get("rating_star", ""),
    }


# ─────────────────────────────────────────────
# Mode: Save Login
# ─────────────────────────────────────────────

def save_login():
    print("\n🔐 Mode Login")
    print("   Browser Chromium akan dibuka.")
    print("   Silakan login ke akun Shopee kamu (termasuk CAPTCHA/OTP jika ada).")
    print("   Setelah berhasil masuk ke halaman utama Shopee, tekan ENTER di sini.\n")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=False,
            channel="chrome",
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ]
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="id-ID",
            viewport={"width": 1366, "height": 900},
        )
        page = context.new_page()
        page.goto("https://shopee.co.id/buyer/login")
        
        input("   ✅ Sudah berhasil login? Tekan ENTER untuk menyimpan state... ")
        
        context.storage_state(path=STATE_FILE)
        print(f"\n💾 State login tersimpan: {STATE_FILE}")
        print("   Kamu sekarang bisa menjalankan scraper.\n")


# ─────────────────────────────────────────────
# Scraping via Playwright
# ─────────────────────────────────────────────

def scrape_shopee_reviews(
    url:         str,
    max_reviews: int | None = None,
    headed:      bool = False,
    debug:       bool = False,
) -> list[dict]:

    all_rows = []
    captured = []

    try:
        shop_id, item_id = parse_shopee_url(url)
    except ValueError as e:
        print(f"[ERROR] {e}")
        sys.exit(1)

    product_url = f"https://shopee.co.id/product/{shop_id}/{item_id}"

    print(f"\n📦 Memulai scraping review Shopee...")
    print(f"   URL : {product_url}")
    if max_reviews:
        print(f"   Max : {max_reviews} review")
    print()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=not headed,
            channel="chrome",
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )
        context_args = {
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "locale": "id-ID",
            "viewport": {"width": 1366, "height": 900},
        }
        if STATE_FILE.exists():
            context_args["storage_state"] = STATE_FILE

        context = browser.new_context(**context_args)
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = context.new_page()

        # ── Intercept response API Shopee ──
        def on_response(response):
            r_url = response.url
            if "/api/v2/item/get_ratings" not in r_url:
                return
            
            try:
                body = response.text()
                raw_reviews = extract_reviews_from_shopee_api(body)
                if raw_reviews:
                    if debug:
                        print("  [debug] ✅ Data review ditemukan di API!")
                    captured.append(raw_reviews)
            except Exception:
                pass

        page.on("response", on_response)

        # ── Buka halaman utama dulu agar dapat cookies awal ──
        print("  🌐 Membuka halaman utama shopee...", end=" ", flush=True)
        try:
            page.goto("https://shopee.co.id", wait_until="domcontentloaded", timeout=40_000)
            print("✔")
        except Exception as e:
            print(f"⚠ ({e})")
        time.sleep(2)
        
        # ── Buka halaman produk ──
        print("  🌐 Membuka halaman produk...", end=" ", flush=True)
        try:
            page.goto(product_url, wait_until="domcontentloaded", timeout=40_000)
            print("✔")
        except Exception as e:
            print(f"⚠ ({e})")
        
        time.sleep(3)

        # Cek bot protection
        if "login" in page.url.lower() or "captcha" in page.url.lower() or "verify" in page.url.lower():
            print("  ⚠ Halaman dialihkan (mungkin kena bot protection/login).")
            if not headed:
                print("  → Coba jalankan dengan --headed untuk menyelesaikan captcha.")
                browser.close()
                sys.exit(1)
            else:
                print("  → Selesaikan CAPTCHA di browser, lalu biarkan berjalan...")
                # Tunggu pengguna selesaikan captcha (misal sampai URL berubah atau halaman memuat ulasan)
                page.wait_for_timeout(10000)

        def flush():
            existing_keys = {(r["comment_author"], r["comment_content"]) for r in all_rows}
            added = 0
            for batch in captured:
                for raw in batch:
                    row = parse_rating(raw, len(all_rows) + 1)
                    key = (row["comment_author"], row["comment_content"])
                    
                    if key not in existing_keys:
                        all_rows.append(row)
                        existing_keys.add(key)
                        added += 1
            
            if added:
                print(f"     ✔ +{added} review API (total: {len(all_rows)})")
            captured.clear()

        # ── Scroll ke bawah sampai tab/bagian ulasan aktif ──
        print("  ⏬ Scroll ke bawah untuk meload ulasan...")
        
        for pct in [30, 60, 90, 100]:
            page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {pct/100})")
            time.sleep(1.5)
            flush()
            if all_rows: 
                break
        
        time.sleep(2)
        flush()

        # ── Loop Pagination (klik tombol halaman selanjutnya) ──
        no_new = 0
        for _ in range(80):
            if max_reviews and len(all_rows) >= max_reviews:
                print(f"  ✅ Target {max_reviews} review tercapai.")
                break
            
            prev_count = len(all_rows)

            next_buttons = [
                "button.shopee-icon-button--right",
                "button.shopee-page-controller__next-btn",
                "//button[contains(@class, 'shopee-icon-button--right')]"
            ]
            
            clicked = False
            for sel in next_buttons:
                try:
                    btn = page.locator(sel).last
                    if btn.is_visible(timeout=1000) and btn.is_enabled(timeout=500):
                        btn.click()
                        clicked = True
                        time.sleep(3)
                        break
                except Exception:
                    pass

            flush()
            
            if len(all_rows) > prev_count:
                no_new = 0
            else:
                if not clicked:
                    no_new += 1
                else:
                    no_new += 1
                    
                if no_new >= 3:
                    print("  ✅ Sudah mencapai halaman terakhir review atau mentok.")
                    break

        browser.close()

    return all_rows[:max_reviews] if max_reviews else all_rows


# ─────────────────────────────────────────────
# Export CSV
# ─────────────────────────────────────────────

def export_csv(rows: list[dict], output_path: str) -> str:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return str(path.resolve())


# ─────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Shopee Review Scraper — export ke CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Langkah 1 — Login (sekali saja):
  python shopee_review_scraper.py --save-login

Langkah 2 — Scrape:
  python shopee_review_scraper.py --url "https://shopee.co.id/...-i.SHOPID.ITEMID"
  python shopee_review_scraper.py --url "..." --output hasil.csv --max-reviews 200
        """,
    )
    parser.add_argument("--url",         metavar="URL", help="URL halaman produk")
    parser.add_argument("--save-login",  action="store_true", help="Login ke Shopee dan simpan state")
    parser.add_argument("--output", "-o", metavar="FILE",  default="shopee_reviews.csv")
    parser.add_argument("--max-reviews",  metavar="N", type=int, default=None)
    parser.add_argument("--headed", action="store_true", help="Menampilkan browser")
    parser.add_argument("--debug",  action="store_true")

    args = parser.parse_args()

    if args.save_login:
        save_login()
        return

    if not args.url:
        parser.print_help()
        sys.exit(1)

    rows = scrape_shopee_reviews(
        url         = args.url,
        max_reviews = args.max_reviews,
        headed      = args.headed,
        debug       = args.debug,
    )

    if not rows:
        print("\n⚠️  Tidak ada review ditemukan.")
        sys.exit(0)

    saved = export_csv(rows, args.output)
    print(f"\n📄 {len(rows)} review berhasil disimpan ke: {saved}")


if __name__ == "__main__":
    main()
