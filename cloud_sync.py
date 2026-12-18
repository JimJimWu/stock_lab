# -*- coding: utf-8 -*-
"""
雲端同步核心邏輯（自選股 watchlist + 產業百科 industry_db）。

設計原則（修 P0-1 / P0-2 資料安全）：
1. 寫入前先重讀雲端現況再合併，舊 session 不會全量覆寫另一裝置的新資料。
2. 絕不先 clear() 整張表：先以單次 update 覆寫新資料範圍，
   成功後才清掉尾端多餘的舊列。中途失敗時雲端仍保有大部分舊資料。
3. 刪除用 tombstone（刪除紀錄）保存：刪掉的自選股／百科不會因
   預設名單、本地舊檔或另一裝置的舊 session 合併而復活。
   使用者明確重新加入時，才移除該 tombstone。
4. 合併時雲端版本優先；只有呼叫端明確標示「新增／更新」的條目
   才以呼叫端版本為準，避免過期 session 蓋掉雲端較新的內容。

本模組不依賴 Streamlit，可獨立單元測試。
"""
import json
import os

WATCHLIST_CLOUD_KEY = "__WATCHLIST_DATA__"
WATCHLIST_DELETED_KEY = "__WATCHLIST_DELETED__"
INDUSTRY_DELETED_KEY = "__INDUSTRY_DELETED__"
TOMBSTONE_FILE = "deleted_stocks.json"

_RESERVED_KEYS = {WATCHLIST_CLOUD_KEY, WATCHLIST_DELETED_KEY, INDUSTRY_DELETED_KEY}


def empty_state():
    return {
        "watchlist": {},
        "industry": {},
        "deleted_watchlist": set(),
        "deleted_industry": set(),
    }


def _loads_dict(raw):
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _loads_id_set(raw):
    try:
        value = json.loads(raw)
    except (TypeError, ValueError):
        return set()
    if isinstance(value, (list, tuple, set)):
        return {str(v).strip() for v in value if str(v).strip()}
    return set()


def parse_records(records):
    """把 Google Sheet 的 get_all_records() 結果解析成同步狀態。

    tombstone 會在此直接套用：被刪除的條目不會出現在 watchlist / industry。
    """
    state = empty_state()
    for row in records or []:
        sid_key = str(row.get("sid", "")).strip()
        raw_json = row.get("data", "")
        if not sid_key or not raw_json:
            continue
        if sid_key == WATCHLIST_CLOUD_KEY:
            state["watchlist"] = {str(k): v for k, v in _loads_dict(raw_json).items()}
        elif sid_key == WATCHLIST_DELETED_KEY:
            state["deleted_watchlist"] = _loads_id_set(raw_json)
        elif sid_key == INDUSTRY_DELETED_KEY:
            state["deleted_industry"] = _loads_id_set(raw_json)
        else:
            state["industry"][sid_key] = _loads_dict(raw_json)

    for sid in state["deleted_watchlist"]:
        state["watchlist"].pop(sid, None)
    for sid in state["deleted_industry"]:
        state["industry"].pop(sid, None)
    return state


def merge_states(
    cloud,
    incoming_watchlist=None,
    incoming_industry=None,
    deleted_watchlist=(),
    deleted_industry=(),
    added_watchlist=(),
    updated_industry=(),
):
    """把呼叫端的資料合併進雲端現況，回傳新的同步狀態（純函式）。

    - deleted_*：本次明確刪除的代號，寫入 tombstone。
    - added_watchlist / updated_industry：本次明確新增或更新的代號，
      以呼叫端版本為準，並移除其 tombstone（重新加入）。
    - 其餘同代號條目以雲端版本為準，過期 session 蓋不掉新資料。
    - 雲端有、呼叫端沒有的條目會保留（另一裝置新增的不會消失），
      除非它在 tombstone 裡。
    """
    incoming_watchlist = {
        str(k): v
        for k, v in (incoming_watchlist or {}).items()
        if str(k) not in _RESERVED_KEYS
    }
    incoming_industry = {
        str(k): v
        for k, v in (incoming_industry or {}).items()
        if str(k) not in _RESERVED_KEYS
    }
    added = {str(s).strip() for s in added_watchlist if str(s).strip()}
    updated = {str(s).strip() for s in updated_industry if str(s).strip()}

    tomb_watchlist = (
        set(cloud["deleted_watchlist"])
        | {str(s).strip() for s in deleted_watchlist if str(s).strip()}
    ) - added
    tomb_industry = (
        set(cloud["deleted_industry"])
        | {str(s).strip() for s in deleted_industry if str(s).strip()}
    ) - updated

    watchlist = {**incoming_watchlist, **cloud["watchlist"]}
    for sid in added:
        if sid in incoming_watchlist:
            watchlist[sid] = incoming_watchlist[sid]

    industry = {**incoming_industry, **cloud["industry"]}
    for sid in updated:
        if sid in incoming_industry:
            industry[sid] = incoming_industry[sid]

    for sid in tomb_watchlist:
        watchlist.pop(sid, None)
    for sid in tomb_industry:
        industry.pop(sid, None)

    return {
        "watchlist": watchlist,
        "industry": industry,
        "deleted_watchlist": tomb_watchlist,
        "deleted_industry": tomb_industry,
    }


def state_to_rows(state):
    rows = [
        ["sid", "data"],
        [WATCHLIST_CLOUD_KEY, json.dumps(state["watchlist"], ensure_ascii=False)],
        [
            WATCHLIST_DELETED_KEY,
            json.dumps(sorted(state["deleted_watchlist"]), ensure_ascii=False),
        ],
        [
            INDUSTRY_DELETED_KEY,
            json.dumps(sorted(state["deleted_industry"]), ensure_ascii=False),
        ],
    ]
    for sid in sorted(state["industry"]):
        rows.append([str(sid), json.dumps(state["industry"][sid], ensure_ascii=False)])
    return rows


def write_state(sheet, state):
    """把狀態寫回 Google Sheet：先覆寫、後清尾，永遠不先 clear 整張表。"""
    rows = state_to_rows(state)
    old_row_count = len(sheet.get_all_values())
    sheet.update(range_name="A1", values=rows)
    if old_row_count > len(rows):
        sheet.batch_clear([f"A{len(rows) + 1}:B{old_row_count}"])
    return rows


def load_local_tombstones(path=TOMBSTONE_FILE):
    """讀本地刪除紀錄（雲端連不上時的備援）；不存在或損壞回傳空集合。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return set(), set()
    if not isinstance(data, dict):
        return set(), set()
    watchlist = {str(v).strip() for v in data.get("watchlist", []) if str(v).strip()}
    industry = {str(v).strip() for v in data.get("industry", []) if str(v).strip()}
    return watchlist, industry


def save_local_tombstones(deleted_watchlist, deleted_industry, path=TOMBSTONE_FILE):
    payload = {
        "watchlist": sorted(deleted_watchlist),
        "industry": sorted(deleted_industry),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=4)
