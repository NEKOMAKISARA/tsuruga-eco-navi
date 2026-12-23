"""全国のスキー場の予報を Open-Meteo から取得し、wx.json にまとめる。

使い方: python tools/fetch_wx.py [出力先 wx.json]
山頂・山麓の地点、配列の形式と単位は ski.html と互換に保つ。
降雪 cm×10、雨 mm×10、気温/風×10、積雪 cm（Open-Meteo の m×100）。
"""
import json
import math
import os
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

NDAY, PAST = 16, 2
BATCH_SIZE = 30
BATCH_PAUSE = 8
MAX_ATTEMPTS = 4
RETRY_DELAYS = (15, 30, 60)
ROOT = Path(__file__).resolve().parent.parent
JST = timezone(timedelta(hours=9))
VARS = (
    "temperature_2m", "snowfall", "rain", "weather_code",
    "wind_speed_10m", "wind_gusts_10m", "snow_depth",
)


class QuotaError(RuntimeError):
    """しばらく再試行しても回復しない時間/日単位の利用上限。"""


def locations(resorts):
    pts = []
    for r in resorts:
        e = r[5] if len(r) > 5 else None
        if not e:
            continue
        rid = f"{r[0]}@{r[1]},{r[2]}"
        top = (e[0] / 1e5, e[1] / 1e5, e[2])
        base = (e[3] / 1e5, e[4] / 1e5, e[5])
        if top[2] - base[2] >= 80:
            pts.append((rid, "山頂", top))
        pts.append((rid, "山麓", base))
    if not pts or len({(rid, nm) for rid, nm, _ in pts}) != len(pts):
        raise ValueError("地点なし、または重複地点")
    return pts


def last_day(today, now=None):
    """予報の最終日。Open-Meteo の範囲は UTC の今日から16日間なので、日本の0〜9時は1日短くする（超えると400で全部失敗する）。"""
    utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date()
    return min(today, utc) + timedelta(days=NDAY - 1)


def url_for(batch, today, end=None):
    # JSTの深夜0時を途中でまたいでも、全バッチの日時範囲を同じにする。
    query = {
        "latitude": ",".join(f"{p[2][0]:.4f}" for p in batch),
        "longitude": ",".join(f"{p[2][1]:.4f}" for p in batch),
        "elevation": ",".join(str(p[2][2]) for p in batch),
        "hourly": ",".join(VARS),
        "start_date": (today - timedelta(days=PAST)).isoformat(),
        "end_date": (end or today + timedelta(days=NDAY - 1)).isoformat(),
        "timezone": "Asia/Tokyo",
        "timeformat": "unixtime",
        "wind_speed_unit": "ms",
    }
    return "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(query)


def fetch_json(url, opener=None, pause=None):
    opener = opener or urllib.request.urlopen
    pause = pause or time.sleep
    for attempt in range(MAX_ATTEMPTS):
        try:
            with opener(url, timeout=45) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            msg = exc.read().decode("utf-8", "replace")
            if exc.code == 429:
                why = msg.lower()
                # 日次・時間単位の枠超過時はリトライせず、前回の公開データを残す。
                if any(word in why for word in ("daily", "hourly", "per day", "per hour", "monthly")):
                    raise QuotaError("Open-Meteo quota: " + msg[:200]) from exc
            elif exc.code < 500 and exc.code != 408:
                print("HTTP", exc.code, msg[:200], flush=True)
                raise
            print("retry", exc.code, msg[:120], flush=True)
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            delay = int(retry_after) if retry_after.isdigit() else 0
            if delay > 60:
                raise QuotaError("Open-Meteo retry-after >60s") from exc
        except (OSError, ValueError) as exc:
            print("retry", exc, flush=True)
            delay = 0
        if attempt + 1 == MAX_ATTEMPTS:
            raise RuntimeError("Open-Meteo: 取得できません")
        pause(max(delay, RETRY_DELAYS[attempt]))
    raise AssertionError("unreachable")


def validate_point(item, expected_times):
    if not isinstance(item, dict) or not isinstance(item.get("hourly"), dict):
        raise ValueError("不正な予報地点")
    h = item["hourly"]
    if h.get("time") != expected_times:
        raise ValueError("予報の時刻範囲不一致")
    for name in VARS:
        values = h.get(name)
        if not isinstance(values, list) or len(values) != len(expected_times):
            raise ValueError(f"予報配列不一致: {name}")
        if any(v is not None and (type(v) not in (int, float) or not math.isfinite(v)) for v in values):
            raise ValueError(f"予報値不正: {name}")
    # 欠測のnullは0にせず、そのまま保持する。
    return h


def scaled(values, factor=10):
    return [None if v is None else round(v * factor) for v in values]


def build_forecast(pts, today=None, fetch=None, pause=None, end=None):
    if today is None:
        now = datetime.now(JST)
        today, end = now.date(), last_day(now.date(), now)
    end = end or today + timedelta(days=NDAY - 1)
    fetch = fetch or fetch_json
    pause = pause or time.sleep
    t0 = int(datetime.combine(today - timedelta(days=PAST), datetime.min.time(), tzinfo=JST).timestamp())
    n = (PAST + (end - today).days + 1) * 24
    expected_times = [t0 + 3600 * i for i in range(n)]
    out = {}
    for i in range(0, len(pts), BATCH_SIZE):
        ch = pts[i:i + BATCH_SIZE]
        res = fetch(url_for(ch, today, end))
        if isinstance(res, dict):
            res = [res]
        if not isinstance(res, list) or len(res) != len(ch):
            raise ValueError(f"地点数不一致: {i}")
        for (rid, nm, p), x in zip(ch, res):
            h = validate_point(x, expected_times)
            out.setdefault(rid, []).append([
                nm, p[2],
                scaled(h["temperature_2m"]), scaled(h["snowfall"]),
                scaled(h["rain"]), h["weather_code"],
                scaled(h["wind_speed_10m"]), scaled(h["wind_gusts_10m"]),
                scaled(h["snow_depth"], 100),
            ])
        print(i + len(ch), "/", len(pts), flush=True)
        if i + len(ch) < len(pts):
            pause(BATCH_PAUSE)
    if sum(len(p) for p in out.values()) != len(pts):
        raise ValueError("全地点を取得できませんでした")
    return {"t": int(time.time()), "t0": t0, "n": n, "s": out}


def write_atomic(out, data):
    # 完成したJSONだけを置き換える。中断・失敗しても従来の出力は壊さない。
    out = Path(out)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=out.parent,
                                         prefix=out.name + ".", delete=False) as f:
            tmp = Path(f.name)
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        os.replace(tmp, out)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "wx.json"
    with (ROOT / "ski.json").open(encoding="utf-8") as f:
        pts = locations(json.load(f)["s"])
    print("地点", len(pts), flush=True)
    data = build_forecast(pts)
    write_atomic(out, data)
    print("書き出し", out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
