"""append records (JSON lines on stdin) to attestations.jsonl, and log lines to search_log.csv
usage: python add.py rec  < records.jsonl
       python add.py log  < log.jsonl"""
import sys, json, csv, os, datetime
kind = sys.argv[1]
rows = [json.loads(l) for l in sys.stdin if l.strip()]
if kind == "rec":
    with open("attestations.jsonl", "a") as f:
        for r in rows: f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("records total:", sum(1 for _ in open("attestations.jsonl")))
else:
    new = not os.path.exists("search_log.csv")
    with open("search_log.csv", "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["n","date","pass","query_or_url","target_source","hits","records_added","note"])
        if new: w.writeheader()
        n0 = sum(1 for _ in open("search_log.csv")) if not new else 1
        for i, r in enumerate(rows):
            r.setdefault("date", str(datetime.date.today())); r["n"] = n0 + i
            w.writerow({k: r.get(k, "") for k in w.fieldnames})
    print("log lines:", sum(1 for _ in open("search_log.csv")) - 1)
