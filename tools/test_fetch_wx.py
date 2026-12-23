"""Open-Meteoにアクセスせず、予報集約と安全な出力をテストする。"""
import io
import json
import tempfile
import unittest
import urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import fetch_wx as wx


TODAY = date(2026, 12, 23)
N = (wx.NDAY + wx.PAST) * 24
T0 = int(datetime.combine(TODAY - timedelta(days=wx.PAST), datetime.min.time(), tzinfo=wx.JST).timestamp())
TIMES = [T0 + i * 3600 for i in range(N)]
PTS = [("A", "山頂", (36.0, 138.0, 1500)), ("A", "山麓", (36.1, 138.2, 1200))]


def example():
    h = {var: [1.0] * N for var in wx.VARS}
    h["time"] = TIMES[:]
    h["temperature_2m"][0] = None
    h["snow_depth"][0:2] = [None, 0.35]
    return {"hourly": h}


class FetchWeatherTests(unittest.TestCase):
    def test_batch_output_and_units(self):
        pause = Mock()
        fetch = Mock(side_effect=[example(), example()])
        with patch.object(wx, "BATCH_SIZE", 1):
            data = wx.build_forecast(PTS, TODAY, fetch, pause)
        self.assertEqual(data["t0"], T0)
        self.assertEqual(data["n"], N)
        self.assertEqual(len(data["s"]["A"]), 2)
        first = data["s"]["A"][0]
        self.assertEqual(first[:2], ["山頂", 1500])
        self.assertEqual(first[2][:2], [None, 10])
        self.assertEqual(first[8][:2], [None, 35])
        self.assertEqual(fetch.call_count, 2)
        self.assertIn("start_date=2026-12-21", fetch.call_args.args[0])
        self.assertIn("end_date=2027-01-07", fetch.call_args.args[0])
        pause.assert_called_once_with(wx.BATCH_PAUSE)

    def test_early_morning_jst_stays_in_api_range(self):
        # 日本の朝4時はUTCでは前日。最終日を1日短くし、配列の長さもそろえる
        early = datetime(2026, 12, 24, 4, 0, tzinfo=wx.JST)
        self.assertEqual(wx.last_day(early.date(), early), date(2027, 1, 7))
        late = datetime(2026, 12, 24, 9, 0, tzinfo=wx.JST)
        self.assertEqual(wx.last_day(late.date(), late), date(2027, 1, 8))
        item = example()
        item["hourly"] = {k: v[:-24] for k, v in item["hourly"].items()}
        fetch = Mock(return_value=[item])
        data = wx.build_forecast(PTS[:1], TODAY, fetch, Mock(), end=date(2027, 1, 6))
        self.assertEqual(data["n"], N - 24)
        self.assertIn("end_date=2027-01-06", fetch.call_args.args[0])

    def test_missing_point_rejected(self):
        with self.assertRaisesRegex(ValueError, "地点数"):
            wx.build_forecast(PTS, TODAY, lambda _: [example()], Mock())

    def test_misaligned_times_and_array_rejected(self):
        for name in ("time", "snowfall"):
            item = example()
            item["hourly"][name].pop()
            with self.subTest(name=name), self.assertRaises(ValueError):
                wx.build_forecast(PTS[:1], TODAY, lambda _: item, Mock())

    def test_bad_value_rejected(self):
        item = example()
        item["hourly"]["snow_depth"][0] = float("nan")
        with self.assertRaises(ValueError):
            wx.build_forecast(PTS[:1], TODAY, lambda _: item, Mock())

    def test_daily_quota_no_retry(self):
        err = urllib.error.HTTPError("url", 429, "quota", {}, io.BytesIO(b'{"reason":"Daily API request limit exceeded"}'))
        opener, pause = Mock(side_effect=err), Mock()
        with self.assertRaises(wx.QuotaError):
            wx.fetch_json("url", opener, pause)
        opener.assert_called_once()
        pause.assert_not_called()

    def test_minute_quota_bounded_retry(self):
        err = urllib.error.HTTPError("url", 429, "quota", {"Retry-After":"20"}, io.BytesIO(b'{"reason":"Minutely API request limit exceeded"}'))
        opener = Mock(side_effect=[err, io.BytesIO(b'{"ok":true}')])
        pause = Mock()
        self.assertEqual(wx.fetch_json("url", opener, pause), {"ok": True})
        pause.assert_called_once_with(20)
        self.assertEqual(opener.call_count, 2)

    def test_atomic_output_retains_previous_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "wx.json"
            dst.write_text('{"old":true}', encoding="utf-8")
            with self.assertRaises(ValueError):
                wx.write_atomic(dst, {"bad": float("nan")})
            self.assertEqual(json.loads(dst.read_text(encoding="utf-8")), {"old": True})
            self.assertEqual(list(Path(tmp).iterdir()), [dst])
            wx.write_atomic(dst, {"new": True})
            self.assertEqual(json.loads(dst.read_text(encoding="utf-8")), {"new": True})


if __name__ == "__main__":
    unittest.main()
