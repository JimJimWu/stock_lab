# -*- coding: utf-8 -*-
"""cloud_sync 單元測試：python -m unittest discover -s tests"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from cloud_sync import (  # noqa: E402
    INDUSTRY_DELETED_KEY,
    WATCHLIST_CLOUD_KEY,
    WATCHLIST_DELETED_KEY,
    empty_state,
    load_local_tombstones,
    merge_states,
    parse_records,
    save_local_tombstones,
    state_to_rows,
    write_state,
)


def cloud_state(watchlist=None, industry=None, del_wl=(), del_ind=()):
    state = empty_state()
    state["watchlist"] = dict(watchlist or {})
    state["industry"] = dict(industry or {})
    state["deleted_watchlist"] = set(del_wl)
    state["deleted_industry"] = set(del_ind)
    return state


class FakeSheet:
    """模擬 gspread Worksheet 的最小介面，記錄呼叫順序。"""

    def __init__(self, rows):
        self.rows = [list(r) for r in rows]
        self.calls = []

    def get_all_values(self):
        self.calls.append("get_all_values")
        return [list(r) for r in self.rows]

    def get_all_records(self):
        header = self.rows[0]
        return [dict(zip(header, r)) for r in self.rows[1:]]

    def update(self, range_name=None, values=None):
        self.calls.append("update")
        assert range_name == "A1"
        for i, row in enumerate(values):
            if i < len(self.rows):
                self.rows[i] = list(row)
            else:
                self.rows.append(list(row))

    def batch_clear(self, ranges):
        self.calls.append(("batch_clear", tuple(ranges)))
        for rng in ranges:
            start = int(rng.split(":")[0][1:])
            end = int(rng.split(":")[1][1:])
            for i in range(start - 1, min(end, len(self.rows))):
                self.rows[i] = ["", ""]

    def clear(self):  # 不應被呼叫
        raise AssertionError("write_state 不可呼叫 clear()")


class ParseRecordsTest(unittest.TestCase):
    def test_tombstone_filters_deleted(self):
        records = [
            {"sid": WATCHLIST_CLOUD_KEY, "data": json.dumps({"2330": "台積電", "2317": "鴻海"})},
            {"sid": WATCHLIST_DELETED_KEY, "data": json.dumps(["2317"])},
            {"sid": INDUSTRY_DELETED_KEY, "data": json.dumps(["2317"])},
            {"sid": "2330", "data": json.dumps({"name": "台積電"})},
            {"sid": "2317", "data": json.dumps({"name": "鴻海"})},
        ]
        state = parse_records(records)
        self.assertEqual(state["watchlist"], {"2330": "台積電"})
        self.assertEqual(state["industry"], {"2330": {"name": "台積電"}})
        self.assertEqual(state["deleted_watchlist"], {"2317"})

    def test_bad_json_is_ignored(self):
        state = parse_records([{"sid": "2330", "data": "not-json"}])
        self.assertEqual(state["industry"], {"2330": {}})


class MergeStatesTest(unittest.TestCase):
    def test_stale_session_does_not_wipe_other_device_additions(self):
        cloud = cloud_state(watchlist={"2330": "台積電", "9999": "新裝置加入"})
        merged = merge_states(cloud, incoming_watchlist={"2330": "台積電"})
        self.assertIn("9999", merged["watchlist"])

    def test_explicit_delete_sticks_and_blocks_resurrection(self):
        cloud = cloud_state(watchlist={"2330": "台積電", "2317": "鴻海"})
        merged = merge_states(
            cloud,
            incoming_watchlist={"2330": "台積電"},
            deleted_watchlist=["2317"],
        )
        self.assertNotIn("2317", merged["watchlist"])
        self.assertIn("2317", merged["deleted_watchlist"])

        # 另一台舊裝置之後同步，名單裡還留著 2317，也不能復活
        merged2 = merge_states(
            merged, incoming_watchlist={"2330": "台積電", "2317": "鴻海"}
        )
        self.assertNotIn("2317", merged2["watchlist"])

    def test_explicit_readd_clears_tombstone(self):
        cloud = cloud_state(watchlist={"2330": "台積電"}, del_wl={"2317"})
        merged = merge_states(
            cloud,
            incoming_watchlist={"2330": "台積電", "2317": "鴻海"},
            added_watchlist=["2317"],
        )
        self.assertEqual(merged["watchlist"]["2317"], "鴻海")
        self.assertNotIn("2317", merged["deleted_watchlist"])

    def test_cloud_industry_wins_over_stale_session(self):
        cloud = cloud_state(industry={"2330": {"name": "雲端新版"}})
        merged = merge_states(
            cloud, incoming_industry={"2330": {"name": "舊 session 版"}}
        )
        self.assertEqual(merged["industry"]["2330"]["name"], "雲端新版")

    def test_updated_industry_wins_and_clears_tombstone(self):
        cloud = cloud_state(industry={}, del_ind={"2330"})
        merged = merge_states(
            cloud,
            incoming_industry={"2330": {"name": "重新生成"}},
            updated_industry=["2330"],
        )
        self.assertEqual(merged["industry"]["2330"]["name"], "重新生成")
        self.assertNotIn("2330", merged["deleted_industry"])


class WriteStateTest(unittest.TestCase):
    def test_write_never_clears_first_and_trims_tail(self):
        old_rows = [["sid", "data"]] + [[str(i), "{}"] for i in range(10)]
        sheet = FakeSheet(old_rows)
        state = cloud_state(watchlist={"2330": "台積電"}, industry={"2330": {"name": "台積電"}})
        write_state(sheet, state)

        self.assertEqual(sheet.calls[0], "get_all_values")
        self.assertEqual(sheet.calls[1], "update")
        self.assertEqual(sheet.calls[2][0], "batch_clear")

        records = sheet.get_all_records()
        parsed = parse_records(records)
        self.assertEqual(parsed["watchlist"], {"2330": "台積電"})
        # 尾端舊列已被清掉，不會被 parse 成殘留百科
        self.assertEqual(set(parsed["industry"]), {"2330"})

    def test_round_trip_rows(self):
        state = cloud_state(
            watchlist={"2330": "台積電"},
            industry={"2330": {"name": "台積電"}},
            del_wl={"2317"},
            del_ind={"2317"},
        )
        rows = state_to_rows(state)
        records = [dict(zip(rows[0], r)) for r in rows[1:]]
        parsed = parse_records(records)
        self.assertEqual(parsed["watchlist"], state["watchlist"])
        self.assertEqual(parsed["industry"], state["industry"])
        self.assertEqual(parsed["deleted_watchlist"], {"2317"})
        self.assertEqual(parsed["deleted_industry"], {"2317"})


class LocalTombstoneTest(unittest.TestCase):
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "deleted_stocks.json")
            save_local_tombstones({"2317"}, {"2330"}, path=path)
            wl, ind = load_local_tombstones(path=path)
            self.assertEqual(wl, {"2317"})
            self.assertEqual(ind, {"2330"})

    def test_missing_file_returns_empty(self):
        wl, ind = load_local_tombstones(path="/nonexistent/deleted_stocks.json")
        self.assertEqual((wl, ind), (set(), set()))


if __name__ == "__main__":
    unittest.main()
