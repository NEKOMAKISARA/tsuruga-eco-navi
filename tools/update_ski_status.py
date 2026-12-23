#!/usr/bin/env python3
"""Refresh the bounded set of officially reported resort statuses.

No browser-dependent date is treated as an update time. Missing, stale, malformed,
or failed sources leave the previous record unchanged. Run without --previous on
the first publication. Network failures intentionally do not fail the workflow.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path
import json
import os
import re
import sys
import tempfile
from urllib.request import Request, urlopen

JST = timezone(timedelta(hours=9))
MAX_AGE = timedelta(hours=36)
HV = "https://www.hakubavalley.com/weather/"
OKU = "https://www.okutadami.co.jp/ski/index.html"
HV_NAMES = {
    "爺ガ岳スキー場": "爺ガ岳スキー場",
    "鹿島槍スキー場 ファミリーパーク": "鹿島槍スキー場",
    "White Resort 白馬さのさか": "白馬さのさか",
    "エイブル白馬五竜": "白馬五竜",
    "Hakuba47 マウンテンリゾート": "白馬47",
    "白馬八方尾根スキー場": "白馬八方尾根",
    "白馬岩岳スノーフィールド": "白馬岩岳",
    "つがいけマウンテンリゾート": "栂池高原",
    "白馬乗鞍温泉スキー場": "白馬乗鞍スキー場",
    "白馬コルチナスキー場": "白馬岩岳コルチナ",
}
STATUS = {
    "全面可能": "open", "全面滑走可": "open",
    "大部分可能": "partial", "一部可能": "partial",
    "閉鎖中": "closed", "オープン前": "closed",
    "営業終了": "closed",
}

# 滑れる範囲の公式表現。コース数が発表されない所の採点に使う
EXTENT = {"大部分可能": "most", "一部可能": "part"}

def plain(s):
    return " ".join(unescape(re.sub(r"<[^>]*>", " ", s)).split())

def capture(pattern, fragment):
    m = re.search(pattern, fragment, re.S)
    return plain(m.group(1)) if m else None

def within(dt, now):
    return now - MAX_AGE <= dt <= now + timedelta(minutes=5)

def observation(cm, stamp, source, point):
    return {"observedSnowCm": cm, "observedAt": stamp.isoformat(),
            "observedSource": source, "observedPoint": point}

def record(status, source, stamp, note):
    return {"asOf": stamp.date().isoformat(), "statusAt": stamp.isoformat(),
            "status": status, "source": source, "note": note}

def parse_hakuba(html, now):
    result = {}
    for block in re.findall(
            r'<div\s+class="report-item"\s*>(.*?)<!--\s*//report-item\s*-->', html, re.S):
        external = capture(r'<h3 class="gelande_name">(.*?)</h3>', block)
        name = HV_NAMES.get(external)
        label = capture(r'<div class="status-field slope_status".*?'
                        r'<span class="status-label">\s*\[(.*?)\]</span>', block)
        stamp_text = capture(r'<span class="date">(.*?)</span>', block)
        if not name or label not in STATUS or not stamp_text:
            continue
        try:
            stamp = datetime.strptime(stamp_text, "%Y/%m/%d %H:%M 現在").replace(tzinfo=JST)
        except ValueError:
            continue
        if not within(stamp, now):
            continue
        entry = record(STATUS[label], HV, stamp, "HAKUBA VALLEY公式：" + label)
        if label in EXTENT:
            entry["extent"] = EXTENT[label]
        snow = capture(r'<div class="status-field snow_status".*?'
                       r'<span class="status-item">(.*?)</span>', block)
        if snow and re.fullmatch(r"\d{1,3}", snow) and int(snow) <= 1000:
            # A zero on a pre-opening/closed card may be a placeholder.
            if int(snow) > 0 or STATUS[label] != "closed":
                entry.update(observation(int(snow), stamp, HV, "エリア公式発表・測定地点未指定"))
        if entry["status"] == "closed":
            entry["openCourses"] = 0
        result[name] = entry
    return result

def parse_okutadami(html, now):
    # The homepage's date omits the year, so require a season-dated NEWS link
    # in the same announcement, within 60 days. Never infer year from fetch time.
    match = re.search(r'<p class="c-enclosure">(.*?)</p>', html, re.S)
    if not match:
        return {}
    fragment = match.group(1)
    txt = plain(fragment)
    dt = re.search(r"\[\s*ゲレンデ情報\s*\]\s*(\d{1,2})/(\d{1,2})\s*(\d{1,2}):(\d{2})更新", txt)
    anchor = re.search(r'SKIRESORT_NEWS/(\d{4}-\d{2}-\d{2})\.html', fragment)
    if not dt or not anchor:
        return {}
    try:
        anchor_date = date.fromisoformat(anchor.group(1))
        m, d, h, minute = map(int, dt.groups())
        candidates = []
        for year in [anchor_date.year, anchor_date.year + 1]:
            try:
                candidate = datetime(year, m, d, h, minute, tzinfo=JST)
            except ValueError:
                continue
            if timedelta(0) <= candidate.date() - anchor_date <= timedelta(days=60):
                candidates.append(candidate)
        if len(candidates) != 1 or not within(candidates[0], now):
            return {}
        stamp = candidates[0]
    except ValueError:
        return {}
    # The text must clearly establish skiing, not a lift available only for sightseeing.
    if "山頂丸山ゲレンデのみの営業" in txt:
        entry = record("partial", OKU, stamp, "山頂丸山ゲレンデのみ営業")
    elif ("営業を休止" in txt or "スキー場は休業" in txt) and not any(
            word in txt for word in ("予定", "再開", "解除", "営業を開始")):
        entry = record("closed", OKU, stamp, "公式案内：営業休止")
        entry["openCourses"] = 0
    else:
        return {}
    # Match only the adjacent snow card and explicit summit label, and cross-check
    # its separately displayed update timestamp with the operations announcement.
    after = html[match.end():]
    card = re.search(r'<h4>積雪量</h4>(.*?)<h4>', after, re.S)
    local_time = re.search(r'<ul class="c-list-no_mark">(.*?)</ul>', after, re.S)
    if card and local_time:
        value = re.search(r"(\d{1,3})\s*cm\s*\(\s*山頂\s*\)", plain(card.group(1))
                          .replace("（", "(").replace("）", ")"))
        card_date = re.search(r"(\d{1,2})/(\d{1,2})\s*(\d{1,2}):(\d{2})更新",
                              plain(local_time.group(1)))
        if value and card_date and tuple(map(int, card_date.groups())) == (m, d, h, minute):
            entry.update(observation(int(value.group(1)), stamp, OKU, "山頂"))
    return {"奥只見丸山スキー場": entry}

def checked_time(value):
    try:
        dt = datetime.fromisoformat(value)
        return dt.astimezone(JST) if dt.tzinfo else None
    except (TypeError, ValueError):
        return None

def valid_date(value):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None

def retain_seed(seed, previous):
    # Preserve entries not present in the seed. A manually updated seed with a
    # newer day supersedes machine state on an older day; same-day previous data
    # is retained unless it lacks a newer observation.
    result = dict(seed["resorts"])
    for name, old in previous.get("resorts", {}).items():
        if not isinstance(old, dict) or not valid_date(old.get("asOf")):
            continue
        current = result.get(name)
        if not current or old["asOf"] >= current.get("asOf", ""):
            result[name] = old
    return result

def merge_update(old, new):
    if not old:
        return new
    new_time = checked_time(new.get("statusAt"))
    old_time = checked_time(old.get("statusAt"))
    if new["asOf"] < old.get("asOf", "") or (
            old_time and new_time and new_time <= old_time):
        return old
    # Same-day hand-verified seed may have more precise current course counts
    # and future-opening notices. Don't overwrite when machine report agrees.
    compatible = new["status"] == old.get("status") or (
        old.get("status") == "planned" and new["status"] == "closed")
    if new["asOf"] == old.get("asOf") and not old_time and compatible:
        merged = dict(old)
        if "extent" in new:
            merged["extent"] = new["extent"]
        # Do not attach statusAt: the status source remains the dated seed.
    else:
        merged = dict(new)
        if new["status"] == "closed":
            for key in ("plannedOpen", "closedFrom", "closedThrough"):
                if old.get(key) and old[key] >= new["asOf"]:
                    merged[key] = old[key]
            if any(k in merged for k in ("plannedOpen", "closedFrom", "closedThrough")):
                merged["plannedSource"] = old.get("plannedSource", old.get("source"))
                if old.get("plannedOpen") and old["plannedOpen"] > new["asOf"]:
                    merged["status"] = "planned"
        if "totalCourses" in old:
            merged["totalCourses"] = old["totalCourses"]
    # Observations use their own timestamp, never the status date.
    old_obs = checked_time(old.get("observedAt"))
    new_obs = checked_time(new.get("observedAt"))
    observation_keys = ("observedSnowCm", "observedAt", "observedSource", "observedPoint")
    source = new if new_obs and (not old_obs or new_obs > old_obs) else old
    for key in observation_keys:
        if key in source:
            merged[key] = source[key]
    return merged

def fetch(url):
    req = Request(url, headers={"User-Agent": "KawasakiSearch resort-status/1.0"})
    with urlopen(req, timeout=15) as response:
        raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("oversized status response")
        return raw.decode(response.headers.get_content_charset() or "utf-8", errors="strict")

def read_json(path, required=False):
    if path is None:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("resorts"), dict):
            raise ValueError("invalid status file")
        return data
    except (OSError, ValueError) as exc:
        if required:
            raise
        print(f"Previous status unavailable: {exc}", file=sys.stderr)
        return {}

def refresh(seed, previous, now, fetcher=fetch):
    result = retain_seed(seed, previous)
    for url, parser in ((HV, parse_hakuba), (OKU, parse_okutadami)):
        try:
            new = parser(fetcher(url), now)
            for name, entry in new.items():
                result[name] = merge_update(result.get(name), entry)
            print(f"{url}: {len(new)} fresh entries", file=sys.stderr)
        except Exception as exc:
            print(f"{url}: unchanged ({exc})", file=sys.stderr)
    as_of = max((entry.get("asOf", "") for entry in result.values()), default=seed.get("asOf", ""))
    return {"asOf": as_of, "resorts": result}

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--seed", default="ski-status.json")
    cli.add_argument("--previous")
    cli.add_argument("--out", required=True)
    args = cli.parse_args()
    data = refresh(read_json(args.seed, required=True), read_json(args.previous),
                   datetime.now(JST))
    output = Path(args.out)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent,
                                     delete=False) as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
        file.write("\n")
        temporary = file.name
    try:
        os.replace(temporary, output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)

if __name__ == "__main__":
    main()
