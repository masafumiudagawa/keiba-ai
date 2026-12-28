import re, requests
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}
TYPES = {"Tansho": "単勝", "Fukusho": "複勝", "Wakuren": "枠連", "Umaren": "馬連", "Wide": "ワイド", "Umatan": "馬単", "Fuku3": "3連複", "Tan3": "3連単"}
def T(s): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s.replace("&nbsp;", " "))).strip()
def fetch_payouts(rid):
    h = requests.get(f"https://{'nar' if int(str(rid)[4:6]) > 10 else 'race'}.netkeiba.com/race/result.html?race_id={rid}", headers=UA, timeout=20).content.decode("utf-8", "replace")
    h = re.sub(r"\s+", " ", h)
    out = {}
    for cls, name in TYPES.items():
        m = re.search(rf'<tr class="{cls}">(.*?)</tr>', h)
        if not m: continue
        row = m.group(1)
        res = re.search(r'<td class="Result">(.*?)</td>', row)
        pay = re.search(r'<td class="Payout">(.*?)</td>', row)
        if not res or not pay: continue
        nums = [int(x) for x in re.findall(r"<span>\s*(\d+)\s*</span>", res.group(1))]
        pays = [int(x.replace(",", "")) for x in re.findall(r"([\d,]+)円", pay.group(1))]
        k = {"単勝": 1, "複勝": 1, "枠連": 2, "馬連": 2, "ワイド": 2, "馬単": 2, "3連複": 3, "3連単": 3}[name]
        combos = [nums[i:i + k] for i in range(0, len(nums), k)]
        out[name] = [{"sel": c, "pay": p} for c, p in zip(combos, pays)]
    order = []
    for r in re.findall(r'<tr class="HorseList[^"]*">(.*?)</tr>', h)[:3]:
        tds = re.findall(r"<td[^>]*>(.*?)</td>", r)
        if len(tds) > 2: order.append(int(T(tds[2])) if T(tds[2]).isdigit() else None)
    return {"payouts": out, "order": order}
if __name__ == "__main__":
    import json, sys
    print(json.dumps(fetch_payouts(sys.argv[1]), ensure_ascii=False))
