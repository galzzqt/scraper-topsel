"""
Tokopedia Product Review Scraper
================================
Menggunakan Playwright untuk menyadap trafik GraphQL API Tokopedia 
ketika halaman produk (dan ulasannya) dimuat.

Instalasi:
    pip install playwright
    python -m playwright install chromium

Cara penggunaan:
    python tokopedia_review_scraper.py --url "https://www.tokopedia.com/shopdomain/product-name"
    python tokopedia_review_scraper.py --url "..." --output hasil.csv
    python tokopedia_review_scraper.py --url "..." --max-reviews 100
    python tokopedia_review_scraper.py --url "..." --headed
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
    from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
except ImportError:
    print("[ERROR] Library 'playwright' belum terinstall.")
    print("        Jalankan:")
    print("          pip install playwright")
    print("          python -m playwright install chromium")
    sys.exit(1)


# ─────────────────────────────────────────────
COOKIES_FILE = Path(__file__).parent / "tokopedia_cookies.json"
SCROLL_PAUSE = 2.0

CSV_FIELDS = [
    "no",
    "rating",
    "komentar",
    "nama_pembeli",
    "variasi_produk",
    "tanggal_review",
    "jumlah_like",
    "balasan_toko",
]

# ─────────────────────────────────────────────
# Utilitas
# ─────────────────────────────────────────────

def ts_to_str(date_str: str) -> str:
    """Konversi waktu Tokopedia ke format string, misalnya '2024-04-12T...'."""
    if not date_str:
        return ""
    try:
        # Hapus bagian timezone atau parsing langsung jika bisa
        dt = datetime.fromisoformat(date_str.replace('Z', '+00:00'))
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return date_str


def extract_reviews_from_graphql(body: str) -> list[dict]:
    """Cari data 'productrevGetProductReviewList' dari JSON response Tokopedia."""
    results = []
    try:
        data = json.loads(body)
    except Exception:
        return results

    def find_reviews(obj):
        if isinstance(obj, list):
            for item in obj:
                find_reviews(item)
        elif isinstance(obj, dict):
            # Cek apakah ini bagian dari productReviewList Tokopedia
            if "productrevGetProductReviewList" in obj:
                rev_list = obj["productrevGetProductReviewList"].get("list", [])
                if rev_list:
                    results.extend(rev_list)
            for v in obj.values():
                find_reviews(v)

    find_reviews(data)
    return results


def parse_rating(raw: dict, no: int) -> dict:
    """Format satu objek rating GraphQL ke dictionary CSV."""
    # Variasi (varian) biasanya ada di raw.variantName
    variant = raw.get("variantName", "")
    
    # Balasan toko
    shop_replies = raw.get("reply", [])
    reply_text = ""
    if isinstance(shop_replies, list) and shop_replies:
        reply_text = shop_replies[0].get("message", "").replace("\n", " ").strip()
    elif isinstance(shop_replies, dict):
        reply_text = shop_replies.get("message", "").replace("\n", " ").strip()

    # Ekstrak nama pembeli (Tokopedia menyimpan ini di objek 'user')
    pembeli = ""
    user_obj = raw.get("user") or raw.get("reviewer")
    if isinstance(user_obj, dict):
        pembeli = user_obj.get("fullName") or user_obj.get("name") or ""
    if not pembeli:
        pembeli = raw.get("reviewerFullName") or raw.get("reviewerName") or ""

    return {
        "no":             no,
        "rating":         raw.get("rating", ""),
        "komentar":       (raw.get("message") or "").replace("\n", " ").strip(),
        "nama_pembeli":   pembeli,
        "variasi_produk": variant,
        "tanggal_review": ts_to_str(raw.get("createTime")),
        "jumlah_like":    raw.get("likeCount", 0),
        "balasan_toko":   reply_text,
    }


# ─────────────────────────────────────────────
# Mode Login: simpan cookies
# ─────────────────────────────────────────────

def save_login():
    """
    Buka browser, biarkan user login ke Tokopedia,
    lalu simpan cookies ke file JSON.
    """
    print("\n🔐 Mode Login Tokopedia")
    print("   Browser akan dibuka. Silakan login ke akun Tokopedia kamu.")
    print("   (Selesaikan CAPTCHA/OTP jika ada).")
    print("   Setelah berhasil login ke beranda, tekan ENTER di sini.\n")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=False,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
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
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = context.new_page()
        page.goto("https://www.tokopedia.com/login", timeout=30_000)

        input("   ✅ Sudah login? Tekan ENTER untuk menyimpan sesi...")

        cookies = context.cookies()
        COOKIES_FILE.write_text(json.dumps(cookies, indent=2, ensure_ascii=False))

        browser.close()

    print(f"\n💾 Cookies tersimpan di: {COOKIES_FILE}")
    print("   Sekarang kamu bisa menjalankan scraper tanpa terhalang login.\n")


# ─────────────────────────────────────────────
# Scraping via Playwright
# ─────────────────────────────────────────────

def scrape_tokopedia_reviews(
    url:         str,
    max_reviews: int | None = None,
    headed:      bool = False,
    debug:       bool = False,
) -> list[dict]:

    all_rows = []
    captured = []

    print(f"\n📦 Memulai scraping review Tokopedia...")
    print(f"   URL : {url}")
    if max_reviews:
        print(f"   Max : {max_reviews} review")
    print()

    # Load cookies jika ada
    cookies = []
    if COOKIES_FILE.exists():
        try:
            cookies = json.loads(COOKIES_FILE.read_text())
        except Exception:
            pass

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=not headed,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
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
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        if cookies:
            context.add_cookies(cookies)
            
        page = context.new_page()

        # ── Intercept response GraphQL API ──
        def on_response(response):
            r_url = response.url
            if "/graphql" not in r_url and "/gql" not in r_url:
                return
            
            try:
                body = response.text()
                raw_reviews = extract_reviews_from_graphql(body)
                if raw_reviews:
                    if debug:
                        print("  [debug] ✅ Data review ditemukan di GraphQL!")
                    captured.append(raw_reviews)
            except Exception:
                pass

        page.on("response", on_response)

        # ── Buka halaman produk ──
        print("  🌐 Membuka halaman produk...", end=" ", flush=True)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=40_000)
            print("✔")
        except Exception as e:
            print(f"⚠ ({e})")
        
        time.sleep(3)

        # Cek bot protection
        if "login" in page.url.lower() or "captcha" in page.url.lower() or "halaman-tidak-ditemukan" in page.url.lower():
            print("  ⚠ Halaman dialihkan (mungkin kena bot protection/login).")
            if not headed:
                print("  → Coba jalankan dengan --headed untuk menyelesaikan captcha.")
                browser.close()
                sys.exit(1)

        def flush():
            """Proses review yang baru ditangkap dari GraphQL."""
            existing_ids = {r.get("reviewId") for batch in captured for r in batch if "reviewId" in r}
            # Tokopedia tiap review biasanya punya reviewId, tapi kita dedup pakai nama & komen sbg fallback
            existing_keys = {(r["nama_pembeli"], r["komentar"]) for r in all_rows}
            
            added = 0
            for batch in captured:
                for raw in batch:
                    # Parse
                    row = parse_rating(raw, len(all_rows) + 1)
                    key = (row["nama_pembeli"], row["komentar"])
                    
                    if key not in existing_keys:
                        all_rows.append(row)
                        existing_keys.add(key)
                        added += 1
            
            if added:
                print(f"     ✔ +{added} review API (total: {len(all_rows)})")
            captured.clear()

        # ── Scroll ke bawah sampai tab/bagian ulasan aktif ──
        print("  ⏬ Scroll ke bawah untuk meload ulasan...")
        
        # Scroll perlahan untuk trigger lazy load API Ulasan Tokopedia
        for pct in [30, 50, 70, 90, 100]:
            page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {pct/100})")
            time.sleep(1.5)
            flush()
            if all_rows: 
                break

        # Jika masih kosong, coba klik tab Ulasan
        if not all_rows:
            tab_selectors = [
                "[data-testid='pdpTabReview']",
                "text=Ulasan",
                "//button[contains(., 'Ulasan')]"
            ]
            for sel in tab_selectors:
                try:
                    el = page.locator(sel).first
                    if el.is_visible(timeout=1500):
                        el.click()
                        time.sleep(3)
                        flush()
                        break
                except Exception:
                    continue

        # ── Loop Pagination (klik tombol halaman selanjutnya) ──
        no_new = 0
        for _ in range(80):
            if max_reviews and len(all_rows) >= max_reviews:
                print(f"  ✅ Target {max_reviews} review tercapai.")
                break
            
            prev_count = len(all_rows)

            # Coba cari elemen pagination NEXT (Laman berikutnya)
            # Selector Tokopedia berubah-ubah, kita coba beberapa kemungkinan
            next_buttons = [
                "[data-testid='btnPaginationNext']",
                "button[aria-label='Laman berikutnya']",
                "button[aria-label='Halaman berikutnya']",
                "button[aria-label='Next page']",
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
            
            # Jika tidak ada tombol next, atau review tidak bertambah
            if len(all_rows) > prev_count:
                no_new = 0
            else:
                # Jika tidak diklik dan review tdk nambah, mungkin sudah mentok/tidak ada next
                if not clicked:
                    no_new += 1
                else:
                    no_new += 1
                    
                if no_new >= 3:
                    print("  ✅ Sudah mencapai halaman terakhir review.")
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
        description="Tokopedia Review Scraper — export ke CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--url",         metavar="URL", help="URL halaman produk")
    src.add_argument("--save-login",  action="store_true", help="Login & simpan cookies")

    parser.add_argument("--output", "-o", metavar="FILE",  default="tokopedia_reviews.csv")
    parser.add_argument("--max-reviews",  metavar="N", type=int, default=None)
    parser.add_argument("--headed", action="store_true", help="Menampilkan browser")
    parser.add_argument("--debug",  action="store_true")

    args = parser.parse_args()

    if args.save_login:
        save_login()
        return

    rows = scrape_tokopedia_reviews(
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
