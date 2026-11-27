import csv

with open("raw_sales.csv", newline="", encoding="utf-8-sig") as fin, \
     open("filtered.csv", "w", newline="", encoding="utf-8-sig") as fout:
    reader = csv.DictReader(fin)
    writer = csv.writer(fout)
    writer.writerow(["company", "email", "amount"])
    for row in reader:
        if row["status"].strip() == "active" and float(row["amount"]) > 100:
            writer.writerow([row["company"], row["email"], row["amount"]])
