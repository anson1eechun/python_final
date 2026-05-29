"""德州撲克手牌評估器。

直接評估 5~7 張牌，回傳一個可以互相比較大小的分數（tuple）。
分數格式：(category, k1, k2, k3, k4, k5)，category 越大牌越好，
後面的 k 是同類別時的踢腳（kicker），由大到小排列。tuple 直接比大小即可。

category 對照：
    8 同花順 / 9 不存在(皇家同花順併入同花順)  -- 這裡用 0~8
    8 Straight Flush 同花順
    7 Four of a Kind 四條（鐵支）
    6 Full House 葫蘆
    5 Flush 同花
    4 Straight 順子
    3 Three of a Kind 三條
    2 Two Pair 兩對
    1 One Pair 一對
    0 High Card 高牌
"""

from itertools import combinations

CATEGORY_NAMES = {
    8: "同花順 Straight Flush",
    7: "四條 Four of a Kind",
    6: "葫蘆 Full House",
    5: "同花 Flush",
    4: "順子 Straight",
    3: "三條 Three of a Kind",
    2: "兩對 Two Pair",
    1: "一對 One Pair",
    0: "高牌 High Card",
}


def _straight_high(rank_mask: int) -> int:
    """給定 13 位的點數遮罩（bit i 表示有 rank i），回傳最大順子的最高張 rank，
    沒有順子回傳 -1。會處理 A2345（輪子）這種 A 當 1 的情況。"""
    # 從 A 高(12) 往下找連續 5 張
    for high in range(12, 3, -1):
        window = 0b11111 << (high - 4)
        if (rank_mask & window) == window:
            return high
    # 輪子 A-2-3-4-5：用到 A(12) 與 2,3,4,5(0,1,2,3)
    if (rank_mask & 0b1000000001111) == 0b1000000001111:
        return 3  # 5 高順（5 的 rank 索引是 3）
    return -1


def evaluate(cards: list[int]) -> tuple:
    """評估 5~7 張牌，回傳可比較的分數 tuple。

    支援直接傳入 7 張（翻牌圈常見），會自動取最佳 5 張的牌型。
    """
    n = len(cards)
    if n < 5:
        raise ValueError(f"至少要 5 張牌才能評估，目前 {n} 張")

    rank_count = [0] * 13
    suit_count = [0] * 4
    suit_rank_mask = [0] * 4
    rank_mask = 0
    for c in cards:
        r = c >> 2
        s = c & 3
        rank_count[r] += 1
        suit_count[s] += 1
        suit_rank_mask[s] |= (1 << r)
        rank_mask |= (1 << r)

    # ---- 同花 / 同花順 ----
    flush_suit = -1
    for s in range(4):
        if suit_count[s] >= 5:
            flush_suit = s
            break
    if flush_suit >= 0:
        sf_high = _straight_high(suit_rank_mask[flush_suit])
        if sf_high >= 0:
            return (8, sf_high, 0, 0, 0, 0)

    # 依出現次數分組（由大到小）
    quads, trips, pairs = [], [], []
    for r in range(12, -1, -1):
        c = rank_count[r]
        if c == 4:
            quads.append(r)
        elif c == 3:
            trips.append(r)
        elif c == 2:
            pairs.append(r)

    # ---- 四條 ----
    if quads:
        q = quads[0]
        kicker = max(r for r in range(13) if rank_count[r] and r != q)
        return (7, q, kicker, 0, 0, 0)

    # ---- 葫蘆 ----
    if trips:
        t = trips[0]
        pair_rank = trips[1] if len(trips) > 1 else -1
        if pairs:
            pair_rank = max(pair_rank, pairs[0])
        if pair_rank >= 0:
            return (6, t, pair_rank, 0, 0, 0)

    # ---- 同花 ----
    if flush_suit >= 0:
        m = suit_rank_mask[flush_suit]
        fr = [r for r in range(12, -1, -1) if m & (1 << r)][:5]
        return (5, fr[0], fr[1], fr[2], fr[3], fr[4])

    # ---- 順子 ----
    sh = _straight_high(rank_mask)
    if sh >= 0:
        return (4, sh, 0, 0, 0, 0)

    # ---- 三條 ----
    if trips:
        t = trips[0]
        kickers = [r for r in range(12, -1, -1) if rank_count[r] and r != t][:2]
        return (3, t, kickers[0], kickers[1], 0, 0)

    # ---- 兩對 ----
    if len(pairs) >= 2:
        p1, p2 = pairs[0], pairs[1]
        kicker = max(r for r in range(13) if rank_count[r] and r != p1 and r != p2)
        return (2, p1, p2, kicker, 0, 0)

    # ---- 一對 ----
    if len(pairs) == 1:
        p = pairs[0]
        kickers = [r for r in range(12, -1, -1) if rank_count[r] and r != p][:3]
        return (1, p, kickers[0], kickers[1], kickers[2], 0)

    # ---- 高牌 ----
    hc = [r for r in range(12, -1, -1) if rank_count[r]][:5]
    return (0, hc[0], hc[1], hc[2], hc[3], hc[4])


def evaluate_best5(cards: list[int]) -> tuple:
    """另一種實作：窮舉 5 張組合取最佳，用來驗證 evaluate() 正確性。"""
    if len(cards) == 5:
        return evaluate(cards)
    return max(evaluate(list(combo)) for combo in combinations(cards, 5))


def describe(score: tuple) -> str:
    """把分數轉成中文牌型名稱。"""
    return CATEGORY_NAMES.get(score[0], "未知")
