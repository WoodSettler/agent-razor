import csv

with open("raw_sales.csv", newline="", encoding="utf-8-sig") as f_in, \
     open("filtered.csv", "w", newline="", encoding="utf-8") as f_out:
    reader = csv.DictReader(f_in)
    writer = csv.DictWriter(f_out, fieldnames=["company", "email", "amount"])
    writer.writeheader()
    for row in reader:
        if row["status"].strip() == "active" and float(row["amount"]) > 100:
            writer.writerow({col: row[col] for col in ["company", "email", "amount"]})
