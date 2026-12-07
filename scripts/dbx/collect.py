"""JRA 全レースの結果（着順・タイム・通過・上がり・単勝オッズ・人気・馬体重・騎手・調教師・ラップ・払戻）を集める。
使い方: python collect.py 2025 2026 out.jsonl   （途中から再開できる）"""
import sys, json, re, time, os
import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
y0, y1, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
WAIT = float(os.environ.get("WAIT", "1.5"))
T = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.replace("&nbsp;", " "))).strip()
TYPES = {"Tansho": "単勝", "Fukusho": "複勝", "Wakuren": "枠連", "Umaren": "馬連", "Wide": "ワイド", "Umatan": "馬単", "Fuku3": "3連複", "Tan3": "3連単"}
NSEL = {"単勝": 1, "複勝": 1, "枠連": 2, "馬連": 2, "ワイド": 2, "馬単": 2, "3連複": 3, "3連単": 3}

def get(url):
    for a in range(4):
        try:
            r = requests.get(url, headers=UA, timeout=20)
            time.sleep(WAIT)
            if r.status_code == 200:
                return r.content.decode("utf-8", "replace")
            print("status", r.status_code, url, flush=True)
            if r.status_code == 400 and a >= 2:
                print("BLOCKED", flush=True); sys.exit(3)
        except Exception as e:
            print("err", e, flush=True); time.sleep(WAIT)
        time.sleep(10 * (a + 1))
    return None

def tsec(s):
    m = re.match(r"(?:(\d+):)?(\d+)\.(\d)", s or "")
    return int(m.group(1) or 0) * 60 + int(m.group(2)) + int(m.group(3)) / 10 if m else None

def parse(rid, h):
    h = re.sub(r"\s+", " ", h)
    d1 = re.search(r'<div class="RaceData01">(.*?)</div>', h); t1 = T(d1.group(1)) if d1 else ""
    d2 = re.search(r'<div class="RaceData02">(.*?)</div>', h); t2 = T(d2.group(1)) if d2 else ""
    m = re.search(r"(芝|ダ|障)(\d{3,4})m", t1)
    trm = re.search(r"(?:馬場:|/\s*)(良|稍重|稍|重|不良|不)(?=\s|/|$)", t1)
    tr = trm.group(1) if trm else ""
    wx = re.search(r'aria-label="([^"]+)"', d1.group(1)) if d1 else None
    nm = re.search(r'<h1 class="RaceName">(.*?)</h1>', h)
    gi = re.search(r"Icon_GradeType(\d+)", nm.group(1) if nm else "")
    lap = re.findall(r'<tr class="HaronTime">(.*?)</tr>', h)
    laps = [float(x) for x in re.findall(r"<td>([\d.]+)</td>", lap[1])] if len(lap) > 1 else []
    rows = []
    for r in re.findall(r'<tr class="[^"]*HorseList[^"]*"[^>]*>(.*?)</tr>', h):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", r)
        if len(tds) < 15: continue
        hid = re.search(r"/horse/(\w+)", r); jid = re.search(r"/jockey/result/recent/(\w+)", r); tid = re.search(r"/trainer/result/recent/(\w+)", r)
        sa = T(tds[4]); w = re.match(r"(\d+)\s*\(?([+-]?\d+)?", T(tds[14]))
        if not T(tds[2]).isdigit(): continue
        rows.append({"rank": int(T(tds[0])) if T(tds[0]).isdigit() else None, "waku": int(T(tds[1])) if T(tds[1]).isdigit() else None, "no": int(T(tds[2])),
                     "hid": hid.group(1) if hid else "", "name": T(tds[3]), "sex": sa[:1], "age": int(sa[1:]) if sa[1:].isdigit() else None,
                     "kg": float(T(tds[5])) if re.match(r"^[\d.]+$", T(tds[5])) else None, "jid": jid.group(1) if jid else "", "jockey": T(tds[6]),
                     "time": tsec(T(tds[7])), "margin": T(tds[8]), "pop": int(T(tds[9])) if T(tds[9]).isdigit() else None,
                     "odds": float(T(tds[10])) if re.match(r"^[\d.]+$", T(tds[10])) else None, "l3f": float(T(tds[11])) if re.match(r"^[\d.]+$", T(tds[11])) else None,
                     "pass": [int(x) for x in re.findall(r"\d+", T(tds[12]))], "tid": tid.group(1) if tid else "", "trainer": T(tds[13]),
                     "bw": int(w.group(1)) if w else None, "bwd": int(w.group(2)) if w and w.group(2) else None})
    pays = {}
    for cls, name in TYPES.items():
        mm = re.search(rf'<tr class="{cls}">(.*?)</tr>', h)
        if not mm: continue
        res = re.search(r'<td class="Result">(.*?)</td>', mm.group(1)); pay = re.search(r'<td class="Payout">(.*?)</td>', mm.group(1))
        if not res or not pay: continue
        nums = [int(x) for x in re.findall(r"<span>\s*(\d+)\s*</span>", res.group(1))]
        ps = [int(x.replace(",", "")) for x in re.findall(r"([\d,]+)円", pay.group(1))]
        k = NSEL[name]; pays[name] = [[nums[i:i + k], p] for i, p in zip(range(0, len(nums), k), ps)]
    return {"rid": rid, "name": T(nm.group(1)) if nm else "", "grade": int(gi.group(1)) if gi else None, "d1": t1, "d2": t2,
            "surface": m.group(1) if m else "", "dist": int(m.group(2)) if m else 0, "track": tr, "weather": wx.group(1) if wx else "",
            "laps": laps, "rows": rows, "pays": pays}

done = set()
import glob as _g
for fn in _g.glob(os.path.join(os.path.dirname(os.path.abspath(out)), "r*.jsonl")):
    for line in open(fn, encoding="utf-8"):
        try: done.add(json.loads(line)["rid"])
        except Exception: pass
dates_f = out + ".dates.json"
if os.path.exists(dates_f):
    dates = json.load(open(dates_f))
else:
    dates = []
    for y in range(y0, y1 + 1):
        for mo in range(1, 13):
            h = get(f"https://race.netkeiba.com/top/calendar.html?year={y}&month={mo}")
            dates += sorted(set(re.findall(r"kaisai_date=(\d{8})", h or "")))
    dates = sorted(set(d for d in dates if d <= time.strftime("%Y%m%d")))
    json.dump(dates, open(dates_f, "w"))
if os.environ.get("REVERSE"): dates = dates[::-1]
print("dates", len(dates), "done", len(done), flush=True)
n = 0
with open(out, "a", encoding="utf-8") as fo:
    for d in dates:
        lst = get(f"https://race.netkeiba.com/top/race_list_sub.html?kaisai_date={d}") or ""
        ids = sorted(set(re.findall(r"race_id=(\d{12})", lst)))
        for rid in ids:
            if rid in done: continue
            h = get(f"https://race.netkeiba.com/race/result.html?race_id={rid}")
            if not h: continue
            try:
                rec = parse(rid, h)
            except Exception as e:
                print("parse err", rid, e, flush=True); continue
            if not rec["rows"]: continue
            rec["date"] = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            fo.write(json.dumps(rec, ensure_ascii=False) + "\n"); fo.flush()
            done.add(rid); n += 1
            if n % 100 == 0: print("races", n, d, flush=True)
print("FINISHED", n, flush=True)
