"""翻牌前 GTO 範圍表（6-max，約 100bb 籌碼深度的近似解）。

包含三大塊：
  1. RFI（無人入池時的開牌加注範圍）—— 依座位
  2. 面對開牌加注的應對（3-bet 價值/詐唬、跟注）—— 依英雄座位
  3. 短碼 push/fold —— 用全 169 種起手牌的勝率排名，依籌碼深度取前 N%

這些範圍是公開 GTO 圖表的合理近似，作為教學/實戰參考；
真正的逐點均衡由 cfr.py 的求解器示範。
"""

import json
import os

from .cards import card_rank
from .ranges import parse_range, combo_to_class

# 6-max 座位（由早到晚）
POSITIONS = ["UTG", "MP", "CO", "BTN", "SB", "BB"]

# ---------------------------------------------------------------------------
# 1. RFI 開牌範圍（無人加注、輪到英雄時）
# ---------------------------------------------------------------------------
RFI_RAW = {
    "UTG": "22+, A2s+, KTs+, QTs+, JTs, T9s, 98s, 87s, AJo+, KQo",
    "MP":  "22+, A2s+, KTs+, Q9s+, J9s+, T9s, 98s, 87s, 76s, ATo+, KJo+, QJo",
    "CO":  "22+, A2s+, K9s+, Q9s+, J8s+, T8s+, 97s+, 87s, 76s, 65s, 54s, "
           "A9o+, KTo+, QTo+, JTo",
    "BTN": "22+, A2s+, K5s+, Q7s+, J7s+, T7s+, 96s+, 86s+, 75s+, 65s, 54s, "
           "A2o+, K8o+, Q9o+, J9o+, T9o, 98o",
    "SB":  "22+, A2s+, K7s+, Q8s+, J8s+, T8s+, 97s+, 86s+, 76s, 65s, 54s, "
           "A4o+, K9o+, Q9o+, JTo",
}

# ---------------------------------------------------------------------------
# 2. 面對單一開牌加注的應對（英雄在不同座位的 3-bet / 跟注）
# ---------------------------------------------------------------------------
VS_OPEN_RAW = {
    # 預設（資訊不足時）：偏緊
    "default": {
        "3bet": "QQ+, AKs, AKo, A5s-A4s",
        "call": "JJ-22, AQs-AJs, KQs, QJs, JTs, AQo",
    },
    "CO": {
        "3bet": "TT+, AQs+, AKo, A5s-A3s, KJs+",
        "call": "99-22, AJs-ATs, KQs, KJs, QJs, JTs, T9s, AQo, KQo",
    },
    "BTN": {
        "3bet": "TT+, AJs+, AKo, AQo, A5s-A2s, KJs+, QJs",
        "call": "99-22, ATs-A8s, KTs+, QTs+, JTs, T9s, 98s, AJo, KQo",
    },
    "SB": {  # SB 面對開牌偏向 3-bet 或棄牌
        "3bet": "99+, AJs+, AKo, AQo, A5s-A2s, KJs+, QJs",
        "call": "88-22, ATs-A9s, KQs, KJs, QJs, JTs, T9s, KQo",
    },
    "BB": {  # BB 已投入大盲，跟注範圍很寬
        "3bet": "TT+, AQs+, AKo, A5s-A4s, KJs+",
        "call": "99-22, A2s+, K7s+, Q8s+, J8s+, T8s+, 97s+, 86s+, 76s, 65s, 54s, "
                "ATo+, KTo+, QTo+, JTo",
    },
}

# ---------------------------------------------------------------------------
# 3. 短碼 push/fold —— 載入全 169 種起手牌的勝率排名
# ---------------------------------------------------------------------------
_ASSET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "assets", "preflop_strength.json")
with open(_ASSET, encoding="utf-8") as _f:
    STRENGTH: dict[str, float] = json.load(_f)
# 由強到弱的牌型順序（json 已按此順序存）
STRENGTH_ORDER: list[str] = list(STRENGTH.keys())


def _class_combo_count(cls: str) -> int:
    """某牌型代號佔多少種具體組合：對子 6、同花 4、非同花 12。"""
    if len(cls) == 2:          # 對子，如 'AA'
        return 6
    return 4 if cls[2] == "s" else 12


# 不同籌碼深度（bb）下，後位開推的「推牌比例」近似（Nash 風格）
# 以 (籌碼上限, 比例%) 列出，往上找第一個符合的級距
_JAM_TIERS = [
    (3, 58), (5, 46), (7, 38), (9, 32), (11, 27),
    (13, 22), (15, 18), (18, 14), (22, 11), (25, 8),
]
# 各座位相對後位的鬆緊倍率（越早越緊）
_JAM_POS_FACTOR = {"UTG": 0.45, "MP": 0.60, "CO": 0.80, "BTN": 1.0, "SB": 1.10}


def jam_percent(position: str, stack_bb: float) -> float:
    """回傳該座位/籌碼深度建議的開推比例（佔全部起手牌的 %）。>25bb 回傳 0。"""
    base = 0.0
    for cap, pct in _JAM_TIERS:
        if stack_bb <= cap:
            base = pct
            break
    factor = _JAM_POS_FACTOR.get(position, 1.0)
    return base * factor


def top_range_by_percent(pct: float) -> set[str]:
    """依勝率排名取最強的前 pct% 牌型（以具體組合數計算）。"""
    if pct <= 0:
        return set()
    target = pct / 100.0 * 1326.0
    chosen: set[str] = set()
    acc = 0
    for cls in STRENGTH_ORDER:
        if acc >= target:
            break
        chosen.add(cls)
        acc += _class_combo_count(cls)
    return chosen


# ---------------------------------------------------------------------------
# 範圍的快取（字串 -> 具體組合集合 / 牌型代號集合）
# ---------------------------------------------------------------------------
_combo_cache: dict[str, set] = {}
_class_cache: dict[str, set] = {}


def _combos(range_str: str) -> set:
    if range_str not in _combo_cache:
        _combo_cache[range_str] = set(parse_range(range_str))
    return _combo_cache[range_str]


def _classes(range_str: str) -> set:
    if range_str not in _class_cache:
        _class_cache[range_str] = {combo_to_class(*c) for c in parse_range(range_str)}
    return _class_cache[range_str]


def hand_class(cards: list[int]) -> str:
    """兩張底牌轉成牌型代號，如 'AKs'。"""
    return combo_to_class(cards[0], cards[1])


def in_range(cards: list[int], range_str: str) -> bool:
    """這手牌是否落在某範圍字串內（用具體組合判斷，花色精確）。"""
    c = tuple(sorted(cards))
    return c in _combos(range_str)


def rfi_range(position: str) -> str:
    return RFI_RAW.get(position, RFI_RAW["UTG"])


def vs_open_ranges(hero_position: str) -> dict:
    return VS_OPEN_RAW.get(hero_position, VS_OPEN_RAW["default"])


def range_class_set(range_str: str) -> set:
    """供 GUI 畫範圍格用：回傳此範圍涵蓋的 169 牌型代號集合。"""
    return _classes(range_str)
