# 🛒 Shopee Review Scraper

Tool Python untuk mengambil data review produk di Shopee dan mengexportnya sebagai file **CSV**.

---

## 📦 Instalasi

```bash
pip install -r requirements.txt
```

---

## 🚀 Cara Penggunaan

### 1. Dengan URL Produk (paling mudah)

```bash
python shopee_review_scraper.py --url "https://shopee.co.id/nama-produk-i.123456.789012"
```

### 2. Dengan Shop ID & Item ID

```bash
python shopee_review_scraper.py --shop-id 123456 --item-id 789012
```

### 3. Opsi Tambahan

| Opsi | Keterangan | Contoh |
|---|---|---|
| `--output` / `-o` | Nama file CSV output | `-o hasil.csv` |
| `--max-pages` / `-p` | Batasi jumlah halaman (1 hal = 20 review) | `-p 5` |
| `--filter` / `-f` | Filter: `semua`, `foto`, `komentar` | `-f foto` |

**Contoh lengkap:**

```bash
python shopee_review_scraper.py \
  --url "https://shopee.co.id/nama-produk-i.123456.789012" \
  --output review_produk.csv \
  --max-pages 10 \
  --filter semua
```

---

## 📄 Format Output CSV

File CSV memiliki kolom berikut:

| Kolom | Keterangan |
|---|---|
| `no` | Nomor urut |
| `rating` | Bintang (1–5) |
| `komentar` | Teks review pembeli |
| `nama_pembeli` | Username pembeli |
| `variasi_produk` | Variasi yang dibeli (warna, ukuran, dll.) |
| `tanggal_review` | Tanggal & waktu review |
| `jumlah_like` | Jumlah like pada review |
| `balasan_toko` | Balasan dari penjual (jika ada) |

File disimpan dengan **encoding UTF-8 BOM** agar langsung terbaca dengan benar di **Microsoft Excel**.

---

## 🔍 Cara Menemukan URL Produk

1. Buka halaman produk di Shopee
2. Copy URL dari address bar browser
3. Contoh: `https://shopee.co.id/Nama-Produk-i.12345678.98765432`

---

## ⚠️ Catatan Penting

- Tool ini menggunakan **endpoint internal Shopee** yang tidak resmi dan dapat berubah sewaktu-waktu.
- Gunakan jeda antar request (`DELAY_SECONDS`) yang sudah diatur untuk menghindari pemblokiran.
- Penggunaan tool ini untuk keperluan riset/analisis personal. Pastikan mematuhi [ToS Shopee](https://shopee.co.id/legaldoc/TermsOfService).

---

## 🛠 Troubleshooting

| Masalah | Solusi |
|---|---|
| `ModuleNotFoundError: requests` | Jalankan `pip install requests` |
| Review tidak muncul (0 data) | Shopee mungkin memblokir IP, coba lagi beberapa menit kemudian |
| URL tidak valid | Pastikan format URL: `...i.SHOPID.ITEMID` |
| File CSV tidak terbaca di Excel | Buka Excel → Data → From Text/CSV → pilih UTF-8 |
