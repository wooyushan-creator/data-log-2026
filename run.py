import csv
from datetime import datetime, timedelta, timezone
import json
import os
import urllib.request

# 台北市 YouBike 2.0 即時資料網址
URL = "https://tcgbusfs.blob.core.windows.net/dotapp/youbike/v2/youbike_immediate.json"

# 你的起點時間（台灣時間 UTC+8）：從你開始執行這支程式的那天算起
START_DATE_STR = "2026-12-19 00:00:00"

tw_tz = timezone(timedelta(hours=8))
now = datetime.now(tw_tz)
start_dt = datetime.strptime(START_DATE_STR, "%Y-%m-%d %H:%M:%S").replace(tzinfo=tw_tz)

# 如果現在早於起點，就先歸在 batch_01
elapsed_days = max(0, (now - start_dt).total_seconds() / 86400)
batch_num = int(elapsed_days // 7) + 1
batch_id = f"batch_{batch_num:02d}"

batch_start = start_dt + timedelta(days=(batch_num - 1) * 7)
batch_end = batch_start + timedelta(days=7)

timestamp = now.strftime("%Y-%m-%d %H:%M:%S")

# 每個 7 天區間各自一個資料夾，內含原始紀錄與歸納摘要
batch_dir = os.path.join("data", batch_id)
os.makedirs(batch_dir, exist_ok=True)

raw_csv = os.path.join(batch_dir, "raw.csv")
summary_csv = os.path.join(batch_dir, "summary.csv")

# 抓資料
req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=30) as resp:
    stations = json.loads(resp.read().decode("utf-8"))

raw_exists = os.path.isfile(raw_csv)
with open(raw_csv, mode="a", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    if not raw_exists:
        writer.writerow([
            "record_time", "batch_id", "sno", "sna", "sarea",
            "total", "available_rent_bikes", "available_return_bikes",
            "latitude", "longitude", "mday", "act"
        ])
    for s in stations:
        writer.writerow([
            timestamp,
            batch_id,
            s.get("sno"),
            s.get("sna"),
            s.get("sarea"),
            s.get("total", s.get("Quantity")),
            s.get("available_rent_bikes", s.get("sbi")),
            s.get("available_return_bikes", s.get("bemp")),
            s.get("latitude", s.get("lat")),
            s.get("longitude", s.get("lng")),
            s.get("mday"),
            s.get("act"),
        ])

# 歸納本 7 天區間的站點統計（每次執行更新一份 summary.csv，方便直接看結果）
stats = {}
with open(raw_csv, mode="r", newline="", encoding="utf-8-sig") as f:
    reader = csv.DictReader(f)
    for row in reader:
        sno = row["sno"]
        if sno not in stats:
            stats[sno] = {
                "batch_id": batch_id,
                "batch_start": batch_start.strftime("%Y-%m-%d %H:%M:%S"),
                "batch_end": batch_end.strftime("%Y-%m-%d %H:%M:%S"),
                "sno": sno,
                "sna": row["sna"],
                "sarea": row["sarea"],
                "samples": 0,
                "sum_rent": 0.0,
                "sum_return": 0.0,
                "empty_count": 0,
                "full_count": 0,
                "last_record_time": row["record_time"],
            }
        st = stats[sno]
        try:
            rent = float(row["available_rent_bikes"] or 0)
        except ValueError:
            rent = 0.0
        try:
            ret = float(row["available_return_bikes"] or 0)
        except ValueError:
            ret = 0.0

        st["samples"] += 1
        st["sum_rent"] += rent
        st["sum_return"] += ret
        if rent == 0:
            st["empty_count"] += 1
        if ret == 0:
            st["full_count"] += 1
        st["last_record_time"] = row["record_time"]

with open(summary_csv, mode="w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    writer.writerow([
        "batch_id", "batch_start", "batch_end", "last_record_time",
        "sno", "sna", "sarea", "samples",
        "avg_available_rent_bikes", "avg_available_return_bikes",
        "empty_count", "full_count"
    ])
    for sno, st in stats.items():
        n = st["samples"] or 1
        writer.writerow([
            st["batch_id"],
            st["batch_start"],
            st["batch_end"],
            st["last_record_time"],
            st["sno"],
            st["sna"],
            st["sarea"],
            st["samples"],
            round(st["sum_rent"] / n, 2),
            round(st["sum_return"] / n, 2),
            st["empty_count"],
            st["full_count"],
        ])

print(f"[{timestamp}] {batch_id} ({batch_start:%Y-%m-%d} ~ {batch_end:%Y-%m-%d}) 寫入 {len(stations)} 筆，已更新 {summary_csv}")
