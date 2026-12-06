"""WIN5 の過去 268 回（1340 レース）の出馬表（5走前まで）を集める。1レース1行の jsonl に追記（途中から再開できる）"""
import sys, json, re, time, os, ast
sys.path.insert(0, r"C:\Users\wwmudagawa\Documents\馬\keiba_ai")
from backend.core import win5_data as wd
import requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
hist = json.load(open(sys.argv[1], encoding="utf-8"))
out = sys.argv[2]
done = set()
if os.path.exists(out):
    for line in open(out, encoding="utf-8"):
        try: done.add(json.loads(line)["rid"])
        except Exception: pass
T = lambda s: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.replace("&nbsp;", " "))).strip()

def parse(html):
    html = re.sub(r"\s+", " ", html.replace("&nbsp;", " "))
    m = re.search(r"(芝|ダ|障)(\d{4})m", html)
    d1 = re.search(r'<div class="RaceData01">(.*?)</div>', html)
    t1 = T(d1.group(1)) if d1 else ""
    tc = re.search(r"馬場:(\S+)", t1)
    cond = {"surface": m.group(1) if m else "", "distance": int(m.group(2)) if m else 0,
            "level": wd.today_level_from_html(html), "track": tc.group(1) if tc else ""}
    horses = {}
    for r in re.findall(r'<tr class="HorseList.*?</tr>', html):
        um = re.search(r'<td class="Waku"[^>]*>\s*(\d+)', r)
        if not um: continue
        nm = re.search(r'class="Horse02">.*?>([^<]+)</a>', r)
        ky = re.search(r'class="kyakusitu">(\S)<', r)
        jk = re.search(r'<td class="Jockey">.*?<a [^>]*>([^<]+)</a>.*?<span>([\d.]+)</span>', r)
        past = []
        for c in re.findall(r'<td class="Past[^"]*"[^>]*>(.*?)</td>', r):
            d = re.search(r"<span>(\d{4})\.(\d{2})\.(\d{2}) (\S+?)</span>\s*<span class=\"Num\">\s*([^<]*)</span>", c)
            if not d: continue
            rk = d.group(5).strip()
            cls = re.search(r'<div class="Data02">(.*?)</div>', c)
            d5 = re.search(r'<div class="Data05">\s*(芝|ダ|障)(\d{4})\s*([\d:.]*)\s*<strong>([^<]*)</strong>', c)
            fld = re.search(r'<div class="Data03">\s*(\d+)頭 (\d+)番 (\d+)人 (\S+)', c)
            d6 = re.search(r'<div class="Data06">(.*?)</div>', c)
            t6 = T(d6.group(1)) if d6 else ""
            mg = re.search(r'</a>\(([-\d.]+)\)</div>', c)
            f3 = re.search(r"\((\d{2}\.\d)\)", t6)
            bw = re.search(r"(\d{3})\(([+-]?\d+)\)", t6)
            ps = re.match(r"\s*([\d-]+)", t6)
            past.append({"date": f"{d.group(1)}-{d.group(2)}-{d.group(3)}", "venue": d.group(4),
                         "rank": int(rk) if rk.isdigit() else None, "class_name": T(cls.group(1)) if cls else "",
                         "surface": d5.group(1) if d5 else "", "distance": int(d5.group(2)) if d5 else 0, "time": d5.group(3) if d5 else "",
                         "track": d5.group(4) if d5 else "",
                         "field": int(fld.group(1)) if fld else None, "gate": int(fld.group(2)) if fld else None, "pop": int(fld.group(3)) if fld else None,
                         "jockey": fld.group(4) if fld else "", "margin": float(mg.group(1)) if mg else None,
                         "last3f": float(f3.group(1)) if f3 else None, "bw": int(bw.group(1)) if bw else None,
                         "passing": [int(x) for x in re.findall(r"\d+", ps.group(1))] if ps else []})
        horses[um.group(1)] = {"name": nm.group(1).strip() if nm else "", "style": ky.group(1) if ky else "",
                               "jockey": jk.group(1).strip() if jk else "", "kg": float(jk.group(2)) if jk else None,
                               "cancel": "Cancel" in r[:40], "past": past}
    return cond, horses

todo = []
for day in hist:
    ids = day["race_ids"] if isinstance(day["race_ids"], list) else ast.literal_eval(day["race_ids"])
    races = day["races"] if isinstance(day["races"], list) else ast.literal_eval(day["races"])
    for rid, rc in zip(ids, races):
        if rid not in done and rc.get("winner") and rc.get("odds"):
            todo.append((day["date"], rid, rc))
if len(sys.argv) > 3 and sys.argv[3] == "rev": todo.reverse()
print("todo", len(todo), "done", len(done), flush=True)
fails = 0
with open(out, "a", encoding="utf-8") as fo:
    for k, (date, rid, rc) in enumerate(todo):
        for attempt in range(3):
            try:
                rs = requests.get(f"https://race.netkeiba.com/race/shutuba_past.html?race_id={rid}", headers=UA, timeout=20)
                if rs.status_code != 200: raise RuntimeError(f"status {rs.status_code}")
                cond, horses = parse(rs.content.decode("utf-8", "replace"))
                if not horses: raise RuntimeError("no horses")
                ds = f"{date[:4]}-{date[4:6]}-{date[6:]}"
                for h in horses.values():
                    h["past"] = [p for p in h["past"] if p["date"] < ds]
                fo.write(json.dumps({"rid": rid, "date": ds, "winner": str(rc["winner"]), "odds": rc["odds"], "cond": cond, "h": horses}, ensure_ascii=False) + "\n")
                fo.flush(); fails = 0
                break
            except Exception as e:
                print("err", rid, e, flush=True); time.sleep(20 * (attempt + 1))
        else:
            fails += 1
            if fails >= 8:
                print("too many failures, stop", flush=True); break
        if k % 50 == 0: print(k, rid, flush=True)
        time.sleep(1.5)
print("finished", flush=True)
