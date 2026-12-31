"""操作說明與介面標籤一致性檢查（純文字，不 import app）。

介面改名或計數顯示改版時，這裡會先紅，提醒同步更新說明。
"""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANUAL = (ROOT / "docs" / "OPERATION_MANUAL.md").read_text(encoding="utf-8")
SIMPLE = (ROOT / "docs" / "OPERATION_MANUAL_SIMPLE.md").read_text(encoding="utf-8")
APP = (ROOT / "app.py").read_text(encoding="utf-8")


def test_manual_explains_radar_temp_counts():
    for text in (MANUAL, SIMPLE):
        assert "雷達臨時" in text
        assert "(⚡雷達)" in text
        assert "不算自選" in text
        assert "超過 4 天" in text
        assert "不要" in text and "移除" in text  # 不要誤刪雷達臨時檔


def test_manual_labels_match_sidebar():
    labels = [
        "選擇每日觀察標的",
        "搜尋自選股（代號或名稱）",
        "管理自選股｜移除目前標的",
        "🗑️ 移除目前標的",
        "⭐ 掃描自選股：誰剛亮金星？",
        "搜尋全市場｜加入自選",
        "請輸入代號或名稱搜尋",
        "➕ 加入每日戰情室",
        "歷史天數",
    ]
    for label in labels:
        assert label in APP, f"app.py 已無此標籤：{label}"
        assert label in MANUAL, f"操作說明未提及介面標籤：{label}"


def test_manual_no_stale_labels():
    assert "搜尋全市場並擴建雷達" not in MANUAL
    assert "歷史數據追蹤天數" not in MANUAL
    assert "超過 7 天會提醒過期" not in MANUAL
    assert "20 天" in MANUAL  # 百科更新提醒口徑與 app 一致


def test_manual_radar_temp_cannot_convert_yet():
    # app 目前雷達臨時期間按加入會被擋；說明必須寫實際行為，不能教走不通的流程
    for text in (MANUAL, SIMPLE):
        assert "不能直接轉正式自選" in text
    assert "只算自選" in MANUAL  # 「共 X 檔」只算自選
    for label in ("搜尋全市場｜加入自選", "➕ 加入每日戰情室",
                  "管理自選股｜移除目前標的", "選擇每日觀察標的"):
        assert label in SIMPLE, f"簡易版未提及介面標籤：{label}"
    for stale in ("搜尋全市場並擴建雷達", "歷史數據追蹤天數"):
        assert stale not in SIMPLE


def test_manual_autorefresh_toggle():
    label = "自動刷新（盤中每 5 分鐘）"
    assert label in APP
    for text in (MANUAL, SIMPLE):
        assert label in text
        assert "盤後" in text and "停止" in text
    assert "15 分鐘" not in MANUAL and "15 分鐘" not in SIMPLE
    assert "auto_refresh_enabled" in APP


class TestOperationManual(unittest.TestCase):
    def test_radar_counts(self):
        test_manual_explains_radar_temp_counts()

    def test_labels_match(self):
        test_manual_labels_match_sidebar()

    def test_no_stale(self):
        test_manual_no_stale_labels()

    def test_cannot_convert_yet(self):
        test_manual_radar_temp_cannot_convert_yet()

    def test_autorefresh_toggle(self):
        test_manual_autorefresh_toggle()


if __name__ == "__main__":
    unittest.main()
