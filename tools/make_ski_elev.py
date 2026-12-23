"""ski.json に山頂・山麓（リフトの端で一番高い所・低い所）の標高を足す。
make_ski.py の後に実行する。標高は Open-Meteo の標高API（無料・キー不要）。回数制限があるので少しずつ。
各スキー場の6番目の要素: [山頂緯度, 山頂経度, 山頂標高m, 山麓緯度, 山麓経度, 山麓標高m]（緯度経度は1e5倍の整数）

使い方: python tools/make_ski_elev.py [--min-ends N]
  --min-ends N : リフトの端が N 個以上のスキー場だけ測り直す（省略時は全部）
リフトの端は間引かずに全部測る（間引くと本当の山頂が抜けて、標高が低く出る）。
"""
import argparse
import json
import os
import sys
import time
import urllib.request

P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ski.json")


def lift_ends(r):
    """重複を除いた、リフトの端すべて（無ければ中心）。"""
    c, L = (r[1], r[2]), r[4]
    return list(dict.fromkeys((c[0] + L[i], c[1] + L[i + 1]) for i in range(0, len(L) - 1, 2))) or [c]


def summit_base(es):
    """[(標高, (緯度, 経度)), ...] から6番目の要素を作る。"""
    hi, lo = max(es, key=lambda x: x[0]), min(es, key=lambda x: x[0])
    return [hi[1][0], hi[1][1], round(hi[0]), lo[1][0], lo[1][1], round(lo[0])]


def fetch(ch):
    u = ("https://api.open-meteo.com/v1/elevation?latitude=" + ",".join(f"{p[0]/1e5:.5f}" for p in ch)
         + "&longitude=" + ",".join(f"{p[1]/1e5:.5f}" for p in ch))
    for t in range(6):
        try:
            el = json.load(urllib.request.urlopen(u, timeout=60))["elevation"]
            if len(el) != len(ch):
                raise ValueError("地点数不一致")
            return el
        except Exception as e:
            print("retry", e, flush=True)
            time.sleep(30 * (t + 1))
    sys.exit("failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-ends", type=int, default=0)
    a = ap.parse_args()
    with open(P, encoding="utf-8") as f:
        d = json.load(f)
    todo = [r for r in d["s"] if len(r) < 6 or len(r[4]) // 2 >= a.min_ends]
    pts = list(dict.fromkeys(p for r in todo for p in lift_ends(r)))
    el = {}
    for i in range(0, len(pts), 100):
        ch = pts[i:i + 100]
        el.update(zip(ch, fetch(ch)))
        print(i + len(ch), "/", len(pts), flush=True)
        time.sleep(15)
    for r in todo:
        es = [(el[p], p) for p in lift_ends(r) if el[p] is not None and el[p] == el[p]]
        if not es:
            continue
        if len(r) > 5:
            r[5] = summit_base(es)
        else:
            r.append(summit_base(es))
    with open(P, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
