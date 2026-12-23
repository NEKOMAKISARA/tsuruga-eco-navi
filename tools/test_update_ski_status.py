from update_ski_status import *

import unittest
from datetime import datetime
NOW = datetime(2026, 12, 23, 17, 49, tzinfo=JST)
def hv_entry(name="爺ガ岳スキー場", status="一部可能", snow="40", stamp="2026/12/23 17:08"):
    return (
        '<div class="report-item"><h3 class="gelande_name">'+name+'</h3>'
        '<div class="status-field slope_status"><span class="status-item"></span>'
        '<span class="status-label">[ '+status+' ]</span></div>'
        '<div class="status-field snow_status"><span class="status-item">'+snow+'</span>'
        '<span class="status-label">[ 積雪量 ]</span></div>'
        '<span class="date">'+stamp+' 現在</span></div><!-- //report-item -->'
    )
def oku_entry(year=2026, snow="30", stamp="12/23 8:00更新", card_stamp="12/23 8:00更新"):
    return (
        '<p class="c-enclosure"><span>[ ゲレンデ情報 ]</span>'+stamp+
        '<br>山頂丸山ゲレンデのみの営業とさせていただきます。<a href="/ski/SKIRESORT_NEWS/'+str(year)+'-12-21.html">こちら</a></p>'
        '<ul class="c-list-no_mark"><li>'+card_stamp+'</li></ul>'
        '<h4>積雪量</h4><div>'+snow+' cm（山頂）</div><h4>気温</h4>'
    )
class Tests(unittest.TestCase):
    def test_hv_valid(self):
        r = parse_hakuba(hv_entry(), NOW)["爺ガ岳スキー場"]
        self.assertEqual((r["status"],r["observedSnowCm"],r["asOf"]),
                         ("partial",40,"2026-12-23"))
    def test_hv_stale_bad_future(self):
        for kwargs in ({"stamp":"2026/12/21 08:00"}, {"stamp":"2026/12/24 08:00"},
                       {"status":""},{"name":"知らない"}, {"stamp":""}):
            self.assertEqual(parse_hakuba(hv_entry(**kwargs), NOW), {})
    def test_closed_placeholder(self):
        r = parse_hakuba(hv_entry(status="オープン前",snow="0"),NOW)["爺ガ岳スキー場"]
        self.assertEqual(r["status"], "closed")
        self.assertNotIn("observedSnowCm",r)
    def test_oku(self):
        r = parse_okutadami(oku_entry(),NOW)["奥只見丸山スキー場"]
        self.assertEqual(r["observedSnowCm"],30)
        self.assertEqual(r["status"],"partial")
        self.assertEqual(parse_okutadami(oku_entry(year=2025),NOW),{})
        n = parse_okutadami(oku_entry(card_stamp="12/22 8:00更新"),NOW)["奥只見丸山スキー場"]
        self.assertNotIn("observedSnowCm", n)
    def test_previous_merge(self):
        seed={"asOf":"2026-12-22","resorts":{"a":{"asOf":"2026-12-22","status":"partial"}}}
        prior={"asOf":"2026-12-23","resorts":{"b":{"asOf":"2026-12-23","status":"closed"}}}
        def error(_): raise TimeoutError()
        new=refresh(seed,prior,NOW,error)
        self.assertEqual(set(new["resorts"]), {"a","b"})
        self.assertEqual(new["resorts"]["b"],prior["resorts"]["b"])
    def test_closed_planned(self):
        old={"asOf":"2026-12-22","status":"planned","plannedOpen":"2026-12-26","source":"notice"}
        n=parse_hakuba(hv_entry(status="オープン前"),NOW)["爺ガ岳スキー場"]
        x=merge_update(old,n)
        self.assertEqual(x["status"],"planned")
        self.assertEqual(x["plannedSource"],"notice")
        self.assertEqual(x["openCourses"],0)
    def test_stale_count_removed(self):
        old={"asOf":"2026-12-22","status":"partial","openCourses":3}
        n=parse_hakuba(hv_entry(),NOW)["爺ガ岳スキー場"]
        self.assertNotIn("openCourses",merge_update(old,n))
    def test_seed_counts_same_day(self):
        old={"asOf":"2026-12-23","status":"partial","openCourses":3}
        n=parse_hakuba(hv_entry(),NOW)["爺ガ岳スキー場"]
        self.assertEqual(merge_update(old,n)["openCourses"],3)

if __name__ == '__main__':
    unittest.main()
