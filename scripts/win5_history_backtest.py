"""過去WIN5（2023〜2026, 268回）で買い方を比べる。確定オッズを使う（締切直前の見え方に近い前提）。
実際の払戻金（100円あたり）で回収を数える。"""
import json, math, sys, collections
sys.path.insert(0, ".")
from backend.core import win5 as w5
d = json.load(open(sys.argv[1], encoding="utf-8"))
budget = int(sys.argv[2]) if len(sys.argv) > 2 else 30000
days = [x for x in d if all(r and r["odds"] and r["winner"] in r["odds"] for r in x["races"]) and x["payout"]]
print("days", len(days), "budget", budget)
def run(name, fn):
    st = ret = hits = 0; er = 0.0; hp = 0.0; big = []
    for x in days:
        probs, shares, marks, mk = [], [], [], []
        for r in x["races"]:
            p, v = w5.race_probs(r["odds"]); probs.append(p); shares.append(v)
        sales = x["sales"] or w5.DEFAULT_SALES
        carry = max(0.0, (x["payout"] * (x["hit_votes"] or 0)) - sales * w5.TAKE) if x["payout"] < 6e8 and x["hit_votes"] else 0.0
        kw = fn(x, probs)
        res = w5.optimize(probs, shares, kw.pop("marks", [{}] * 5), budget, sales=sales, carry=carry, **kw)
        st += res["stake"]; er += res["expected_return"] * res["stake"]; hp += res["hit_prob"]
        if all(r["winner"] in s for r, s in zip(x["races"], res["sets"])):
            hits += 1; ret += x["payout"]; big.append(x["payout"])
    print(f"{name:34s} 的中 {hits:3d}/{len(days)} (見立て {hp:5.1f}回)  回収 {ret / st * 100:6.1f}%  見立て期待回収 {er / st * 100:5.1f}%  的中時配当の中央 {sorted(big)[len(big)//2] if big else 0:>12,.0f}円")
fav = lambda r: min(r["odds"], key=r["odds"].get)
run("的中率最大", lambda x, p: {"objective": "hit"})
run("黒字で当たる確率最大（既定）", lambda x, p: {"objective": "profit"})
run("1倍台本命は最低2頭（保険）", lambda x, p: {"objective": "profit", "min_k": [2 if min(r["odds"].values()) < 2 else 1 for r in x["races"]]})
run("1倍台本命を消す", lambda x, p: {"objective": "profit", "marks": [{fav(r): "X"} if min(r["odds"].values()) < 2 else {} for r in x["races"]]})
run("2倍未満の本命を消す＋的中率最大", lambda x, p: {"objective": "hit", "marks": [{fav(r): "X"} if min(r["odds"].values()) < 2 else {} for r in x["races"]]})
run("全レース1番人気を消す", lambda x, p: {"objective": "hit", "marks": [{fav(r): "X"} for r in x["races"]]})
