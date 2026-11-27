import csv

with open("raw_sales.csv", newline="", encoding="utf-8") as f_in, \
     open("filtered.csv", "w", newline="", encoding="utf-8") as f_out:
    reader = csv.DictReader(f_in)
    writer = csv.DictWriter(f_out, fieldnames=["company", "email", "amount"])
    writer.writeheader()
    for row in reader:
        if row["status"] == "active" and float(row["amount"]) > 100:
            writer.writerow({k: row[k] for k in ("company", "email", "amount")})

print("done -> filtered.csv")
