#!/usr/bin/env bash
# Dipakai sebagai statusLine Claude Code. Claude Code mengirim JSON ke stdin; bila akun punya batas
# pemakaian, di dalamnya ada rate_limits (5 jam dan mingguan). Skrip ini menyimpan HANYA rate_limits
# ke data/ratelimit.json supaya panel bisa menampilkannya, lalu mencetak satu baris pendek.
python3 -c '
import json, sys, time, os
try:
    d = json.load(sys.stdin)
except ValueError:
    sys.exit(0)
rl = d.get("rate_limits")
if isinstance(rl, dict):
    tujuan = os.path.expanduser("~/chatloop-api/data/ratelimit.json")
    with open(tujuan + ".tmp", "w") as f:
        json.dump({"diambil": time.time(), "rate_limits": rl, "model": d.get("model"), "effort": d.get("effort")}, f)
    os.replace(tujuan + ".tmp", tujuan)
    teks = []
    for k, v in rl.items():
        if isinstance(v, dict) and v.get("used_percentage") is not None:
            teks.append("%s %s%%" % (k, v["used_percentage"]))
    print(" · ".join(teks))
'
