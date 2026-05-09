"""
Google Maps Review Scraper
===========================
Mengambil review dari halaman Google Maps dan mengexportnya sebagai CSV.
Tidak memerlukan login.

Instalasi:
    pip install playwright
    python -m playwright install chromium

Cara penggunaan:
    python gmaps_review_scraper.py --url "https://maps.app.goo.gl/xxxxx"
    python gmaps_review_scraper.py --url "..." --output hasil.csv
    python gmaps_review_scraper.py --url "..." --max-reviews 100
    python gmaps_review_scraper.py --url "..." --sort terbaru
"""

import re
import csv
import time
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
SCROLL_PAUSE = 1.5

CSV_FIELDS = [
    "no",
    "nama_reviewer",
    "rating",
    "tanggal",
    "ulasan",
    "jumlah_foto",
    "likes",
]

SORT_OPTIONS = {
    "relevan":  1,   # Most relevant (default)
    "terbaru":  2,   # Newest
    "rating_tinggi": 3,
    "rating_rendah": 4,
}


# ─────────────────────────────────────────────
# Scraping
# ─────────────────────────────────────────────

def scrape_gmaps_reviews(
    url:         str,
    max_reviews: int | None = None,
    headed:      bool = False,
    sort_by:     str = "relevan",
) -> list[dict]:

    all_rows = []

    print(f"\n🗺️  Memulai scraping Google Maps review...")
    print(f"   URL     : {url}")
    print(f"   Sort    : {sort_by}")
    if max_reviews:
        print(f"   Max     : {max_reviews} review")
    print()

    # Resolve short URL ke full URL (mencegah redirect login)
    print("  🔗 Memproses URL...", end=" ", flush=True)
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0 Safari/537.36'})
        resp = urllib.request.urlopen(req)
        url = resp.geturl()
    except Exception:
        pass
    print("✔")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=not headed,
            args=["--lang=id-ID", "--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="id-ID",
            viewport={"width": 1280, "height": 900},
        )
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = context.new_page()

        # ── Buka URL ──
        print("  🌐 Membuka halaman Google Maps...", end=" ", flush=True)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)

            # Terima cookies Google jika muncul
            for btn_text in ["Terima semua", "Accept all", "Setuju"]:
                try:
                    btn = page.get_by_role("button", name=re.compile(btn_text, re.I))
                    if btn.first.is_visible(timeout=3000):
                        btn.first.click()
                        time.sleep(1)
                        break
                except Exception:
                    pass

            print("✔")
        except Exception as e:
            print(f"⚠ ({e})")

        time.sleep(3)

        # ── Klik tab "Ulasan" ──
        print("  🖱 Membuka tab Ulasan...", end=" ", flush=True)
        review_tab_clicked = False
        for tab_text in ["Ulasan", "Reviews", "Resensi"]:
            try:
                tab = page.get_by_role("tab", name=re.compile(tab_text, re.I))
                if tab.first.is_visible(timeout=3000):
                    tab.first.click()
                    review_tab_clicked = True
                    time.sleep(2)
                    break
            except Exception:
                pass

        # Fallback: cari tombol yang mengandung kata ulasan
        if not review_tab_clicked:
            try:
                btn = page.get_by_text(re.compile(r"ulasan|review", re.I)).first
                btn.click()
                time.sleep(2)
            except Exception:
                pass

        print("✔")

        # ── Atur sorting jika bukan default ──
        sort_val = SORT_OPTIONS.get(sort_by, 1)
        if sort_val != 1:
            try:
                # Klik tombol sort
                for sort_label in ["Paling relevan", "Sort", "Urutkan"]:
                    try:
                        sb = page.get_by_role("button", name=re.compile(sort_label, re.I))
                        if sb.first.is_visible(timeout=2000):
                            sb.first.click()
                            time.sleep(1)
                            break
                    except Exception:
                        pass

                # Pilih opsi sort
                sort_texts = {
                    2: ["Terbaru", "Newest"],
                    3: ["Rating tertinggi", "Highest rating"],
                    4: ["Rating terendah", "Lowest rating"],
                }
                for opt_text in sort_texts.get(sort_val, []):
                    try:
                        opt = page.get_by_role("menuitem", name=re.compile(opt_text, re.I))
                        if opt.first.is_visible(timeout=2000):
                            opt.first.click()
                            time.sleep(2)
                            break
                    except Exception:
                        pass
            except Exception:
                pass

        # ── Scroll panel review untuk memuat semua ──
        print("  ⏬ Scroll untuk memuat semua review...")

        # Cari scrollable panel review
        review_panel = None
        panel_selectors = [
            "div[aria-label*='ulasan' i]",
            "div[aria-label*='review' i]",
            "div.m6QErb.DxyBCb",
            "div.m6QErb",
        ]
        for sel in panel_selectors:
            try:
                el = page.locator(sel).last
                if el.is_visible(timeout=2000):
                    review_panel = el
                    break
            except Exception:
                pass

        prev_count = 0
        no_new     = 0

        for scroll_i in range(200):   # max 200 scroll
            # Expand semua teks "Selengkapnya / More" yang ada
            for more_text in ["Selengkapnya", "More", "Baca selengkapnya"]:
                try:
                    btns = page.get_by_role("button", name=re.compile(more_text, re.I)).all()
                    for b in btns:
                        try:
                            if b.is_visible(timeout=200):
                                b.click()
                                time.sleep(0.2)
                        except Exception:
                            pass
                except Exception:
                    pass

            # Hitung jumlah card review yang sudah load
            card_count = page.locator("div[data-review-id]").count()

            if max_reviews and card_count >= max_reviews:
                break

            # Scroll
            if review_panel:
                try:
                    review_panel.evaluate("el => el.scrollBy(0, 1200)")
                except Exception:
                    page.evaluate("window.scrollBy(0, 800)")
            else:
                page.evaluate("window.scrollBy(0, 800)")

            time.sleep(SCROLL_PAUSE)

            new_count = page.locator("div[data-review-id]").count()
            print(f"  📄 Review ter-load: {new_count}", end="\r")

            if new_count == prev_count:
                no_new += 1
                if no_new >= 5:
                    break
            else:
                no_new = 0

            prev_count = new_count

        total_loaded = page.locator("div[data-review-id]").count()
        print(f"\n  ✔ Total {total_loaded} review ter-load")

        # ── Ekstrak data dari DOM ──
        print("  📊 Mengekstrak data review...")

        cards = page.locator("div[data-review-id]").all()

        for i, card in enumerate(cards):
            if max_reviews and len(all_rows) >= max_reviews:
                break
            try:
                row = extract_review_from_card(card, len(all_rows) + 1)
                if row:
                    all_rows.append(row)
            except Exception as e:
                pass

        browser.close()

    return all_rows


def extract_review_from_card(card, no: int) -> dict | None:
    """Ekstrak satu review dari card element."""
    try:
        # ── Nama reviewer ──
        name = ""
        for sel in [
            "div.d4r55", ".kvMYJc", "[class*='fontHeadlineSmall']",
            "button[aria-label]", "a[href*='contrib']",
        ]:
            try:
                el = card.locator(sel).first
                if el.is_visible(timeout=200):
                    name = el.inner_text(timeout=500).strip()
                    if name:
                        break
            except Exception:
                pass

        # ── Rating (bintang) ──
        rating = ""
        try:
            star_el = card.locator("span[aria-label*='bintang'], span[aria-label*='star']").first
            aria    = star_el.get_attribute("aria-label") or ""
            nums    = re.findall(r"\d+", aria)
            rating  = nums[0] if nums else ""
        except Exception:
            pass

        # ── Tanggal ──
        date_text = ""
        for sel in ["span.rsqaWe", "span[class*='DU9Pgb']", ".loJjTe", ".dehysf"]:
            try:
                el = card.locator(sel).first
                if el.is_visible(timeout=200):
                    date_text = el.inner_text(timeout=500).strip()
                    if date_text:
                        break
            except Exception:
                pass

        # ── Teks ulasan ──
        review_text = ""
        for sel in ["span.wiI7pd", ".MyEned span", "span[data-expandable-section]"]:
            try:
                el = card.locator(sel).first
                if el.is_visible(timeout=200):
                    review_text = el.inner_text(timeout=500).strip()
                    if review_text:
                        break
            except Exception:
                pass

        # ── Jumlah foto ──
        photo_count = 0
        try:
            photos = card.locator("button[aria-label*='foto'], img[src*='photo']").count()
            photo_count = photos
        except Exception:
            pass

        # ── Likes (helpful) ──
        likes = 0
        try:
            like_el = card.locator("span.pkWtMe, span[aria-label*='berguna'], button[aria-label*='Berguna']").first
            like_text = like_el.inner_text(timeout=300).strip()
            nums = re.findall(r"\d+", like_text)
            likes = int(nums[0]) if nums else 0
        except Exception:
            pass

        if not name and not review_text:
            return None

        return {
            "no":           no,
            "nama_reviewer": name,
            "rating":        rating,
            "tanggal":       date_text,
            "ulasan":        review_text.replace("\n", " "),
            "jumlah_foto":   photo_count,
            "likes":         likes,
        }
    except Exception:
        return None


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
        description="Google Maps Review Scraper — export ke CSV",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Contoh:
  python gmaps_review_scraper.py --url "https://maps.app.goo.gl/xxxxx"
  python gmaps_review_scraper.py --url "..." --output hasil.csv --max-reviews 50
  python gmaps_review_scraper.py --url "..." --sort terbaru --headed
        """,
    )
    parser.add_argument("--url",         required=True, metavar="URL")
    parser.add_argument("--output", "-o", metavar="FILE",  default="gmaps_reviews.csv")
    parser.add_argument("--max-reviews",  metavar="N",    type=int, default=None)
    parser.add_argument("--sort",
        choices=["relevan", "terbaru", "rating_tinggi", "rating_rendah"],
        default="relevan",
        help="Urutan review (default: relevan)"
    )
    parser.add_argument("--headed", action="store_true", help="Tampilkan jendela browser")

    args = parser.parse_args()

    rows = scrape_gmaps_reviews(
        url         = args.url,
        max_reviews = args.max_reviews,
        headed      = args.headed,
        sort_by     = args.sort,
    )

    if not rows:
        print("\n⚠️  Tidak ada review yang ditemukan.")
        print("   → Coba tambahkan --headed untuk melihat browser")
        sys.exit(0)

    saved = export_csv(rows, args.output)
    print(f"\n📄 {len(rows)} review berhasil disimpan ke: {saved}")


if __name__ == "__main__":
    main()
