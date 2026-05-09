import csv
import glob
import os

CSV_FIELDS = [
    "comment_post_ID",
    "comment_author",
    "comment_author_email",
    "comment_content",
    "comment_date",
    "comment_approved",
    "rating",
]

def convert_file(input_file):
    # skip if it's the target format or the script itself
    if "woo" in input_file.lower():
        return
        
    output_file = input_file.replace('.csv', '_woo.csv')
    
    with open(input_file, 'r', encoding='utf-8-sig') as f_in:
        reader = csv.DictReader(f_in)
        if "nama_pembeli" not in reader.fieldnames:
            print(f"Skipping {input_file} (doesn't look like original shopee format)")
            return
            
        rows = list(reader)

    with open(output_file, 'w', newline='', encoding='utf-8-sig') as f_out:
        writer = csv.DictWriter(f_out, fieldnames=CSV_FIELDS)
        writer.writeheader()
        
        for row in rows:
            author = row.get("nama_pembeli", "")
            writer.writerow({
                "comment_post_ID": "",
                "comment_author": author,
                "comment_author_email": f"{author}@shopee.com" if author else "",
                "comment_content": row.get("komentar", ""),
                "comment_date": row.get("tanggal_review", ""),
                "comment_approved": 1,
                "rating": row.get("rating", ""),
            })
    print(f"Converted: {input_file} -> {output_file}")

def main():
    csv_files = glob.glob('*.csv')
    for f in csv_files:
        convert_file(f)

if __name__ == '__main__':
    main()
