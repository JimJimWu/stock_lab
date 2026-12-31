"""自選與雷達精英臨時檔分開計數（純顯示）。

load_stock_dict 把不在自選的雷達精英併入清單並標「(⚡雷達)」，
側欄不能把臨時檔算成自選（62 自選 + 2 雷達曾顯示 64）。
CI 只裝 pandas/numpy，本檔用 AST 取出 app.py 的純函式，不 import app。
"""
import ast
import pathlib
import unittest

APP_PATH = pathlib.Path(__file__).resolve().parents[1] / "app.py"
APP = APP_PATH.read_text(encoding="utf-8")


def _load_counter():
    tree = ast.parse(APP)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "count_watchlist_and_radar":
            ns = {}
            exec(compile(ast.Module(body=[node], type_ignores=[]), str(APP_PATH), "exec"), ns)
            return ns["count_watchlist_and_radar"]
    raise AssertionError("count_watchlist_and_radar not found in app.py")


count_watchlist_and_radar = _load_counter()


class WatchlistRadarCountTest(unittest.TestCase):
    def test_radar_temp_not_counted_as_watchlist(self):
        stocks = {str(1000 + i): f"{1000 + i} (自選{i})" for i in range(62)}
        stocks["2034"] = "2034 (允強) (⚡雷達)"
        stocks["2355"] = "2355 (敬鵬) (⚡雷達)"
        self.assertEqual(count_watchlist_and_radar(stocks), (62, 2))

    def test_no_radar_and_empty(self):
        self.assertEqual(count_watchlist_and_radar({"2330": "2330 (台積電)"}), (1, 0))
        self.assertEqual(count_watchlist_and_radar({}), (0, 0))

    def test_sidebar_uses_split_counts(self):
        self.assertIn("count_watchlist_and_radar(current_stocks)", APP)
        self.assertIn("每日戰情室｜自選 {_wl_count} 檔{_radar_note}", APP)
        self.assertIn("自選清單｜共 {_wl_count} 檔{_radar_note}", APP)
        self.assertNotIn("自選 {len(current_stocks)} 檔", APP)
        self.assertNotIn("自選清單｜共 {len(current_stocks)} 檔", APP)


if __name__ == "__main__":
    unittest.main()
