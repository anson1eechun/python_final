"""撲克「範圍（range）」語法解析。

把人類常用的範圍寫法展開成一組具體的底牌組合 [(card, card), ...]，
供勝率計算與 GTO 對抗使用。支援：

  單一牌型     AA            6 組口袋對
               AKs           4 組同花
               AKo          12 組非同花
               AK           16 組（同花+非同花）
  加號展開     TT+           TT, JJ, QQ, KK, AA
               ATs+          ATs, AJs, AQs, AKs   （固定高張、踢腳往上）
               K9o+          K9o, KTo, KJo, KQo
  區間展開     22-55         22, 33, 44, 55
               A2s-A5s       A2s, A3s, A4s, A5s
               T9s-54s       T9s, 98s, 87s, 76s, 65s, 54s （同差連張對角線）

  以逗號或空白分隔多個 token，例如 "TT+, AQs+, AKo, A5s-A2s"。

註：非對子的「+」一律解讀為「固定較高張、踢腳往上加到高張的下一張」。
    連張遞增請用區間寫法（如 54s-T9s），語意最明確不會誤會。
"""

from itertools import combinations

from .cards import RANKS, card_rank, card_suit

Combo = tuple[int, int]


def _rank_idx(ch: str) -> int:
    ch = ch.upper()
    if ch not in RANKS:
        raise ValueError(f"無效點數 {ch!r}")
    return RANKS.index(ch)


def combos_for(rhi: int, rlo: int, stype: str | None) -> list[Combo]:
    """產生某個牌型的所有具體組合。

    rhi/rlo 為點數索引（rhi >= rlo），stype 為 's'/'o'/None。
    回傳的每個組合是 (小牌, 大牌) 的整數 tuple。
    """
    out: list[Combo] = []
    if rhi == rlo:  # 對子
        for s1, s2 in combinations(range(4), 2):
            out.append(tuple(sorted((rhi * 4 + s1, rhi * 4 + s2))))
        return out
    for s1 in range(4):
        for s2 in range(4):
            if stype == "s" and s1 != s2:
                continue
            if stype == "o" and s1 == s2:
                continue
            c1, c2 = rhi * 4 + s1, rlo * 4 + s2
            out.append(tuple(sorted((c1, c2))))
    return out


def _parse_class(token: str) -> tuple[int, int, str | None]:
    """解析單一牌型 token，如 'AKs' -> (12, 11, 's')，'AA' -> (12,12,None)。"""
    token = token.strip()
    stype: str | None = None
    if token and token[-1] in "so":
        stype = token[-1]
        token = token[:-1]
    if len(token) != 2:
        raise ValueError(f"無法解析牌型 {token!r}")
    r1, r2 = _rank_idx(token[0]), _rank_idx(token[1])
    rhi, rlo = max(r1, r2), min(r1, r2)
    if rhi == rlo and stype is not None:
        raise ValueError(f"對子不該有 s/o 後綴：{token!r}")
    return rhi, rlo, stype


def _expand_plus(token: str) -> list[Combo]:
    base = token[:-1]  # 去掉 '+'
    rhi, rlo, stype = _parse_class(base)
    out: list[Combo] = []
    if rhi == rlo:  # 對子往上到 AA
        for r in range(rlo, 13):
            out += combos_for(r, r, None)
    else:  # 固定高張，踢腳往上加到 rhi-1
        for r in range(rlo, rhi):
            out += combos_for(rhi, r, stype)
    return out


def _expand_dash(token: str) -> list[Combo]:
    a, b = token.split("-", 1)
    ra_hi, ra_lo, sta = _parse_class(a)
    rb_hi, rb_lo, stb = _parse_class(b)
    if sta != stb:
        raise ValueError(f"區間兩端的 s/o 必須一致：{token!r}")
    out: list[Combo] = []
    if ra_hi == ra_lo and rb_hi == rb_lo:  # 對子區間 22-55
        lo, hi = sorted((ra_hi, rb_hi))
        for r in range(lo, hi + 1):
            out += combos_for(r, r, None)
    elif ra_hi == rb_hi:  # 固定高張、踢腳區間 A2s-A5s
        lo, hi = sorted((ra_lo, rb_lo))
        for r in range(lo, hi + 1):
            out += combos_for(ra_hi, r, sta)
    elif (ra_hi - ra_lo) == (rb_hi - rb_lo):  # 同差連張對角線 54s-T9s
        gap = ra_hi - ra_lo
        hi_top = max(ra_hi, rb_hi)
        lo_top = min(ra_hi, rb_hi)
        for top in range(lo_top, hi_top + 1):
            out += combos_for(top, top - gap, sta)
    else:
        raise ValueError(f"無法解析區間 {token!r}")
    return out


def parse_range(text: str) -> list[Combo]:
    """解析整個範圍字串，回傳去重後的組合清單。"""
    if not text or not text.strip():
        return []
    tokens = text.replace(",", " ").split()
    seen: set[Combo] = set()
    for tok in tokens:
        if "-" in tok and not tok.endswith("-"):
            combos = _expand_dash(tok)
        elif tok.endswith("+"):
            combos = _expand_plus(tok)
        else:
            rhi, rlo, stype = _parse_class(tok)
            combos = combos_for(rhi, rlo, stype)
        seen.update(combos)
    return sorted(seen)


def combo_to_class(c1: int, c2: int) -> str:
    """把一個具體組合轉成 169 格的牌型代號，如 'AKs' / 'AKo' / 'AA'。"""
    r1, r2 = card_rank(c1), card_rank(c2)
    if r1 == r2:
        return RANKS[r1] * 2
    hi, lo = (r1, r2) if r1 > r2 else (r2, r1)
    suited = card_suit(c1) == card_suit(c2)
    return f"{RANKS[hi]}{RANKS[lo]}{'s' if suited else 'o'}"


def range_percent(combos: list[Combo]) -> float:
    """此範圍佔全部 1326 種起手牌的百分比。"""
    return len(combos) / 1326.0 * 100.0


# 全部 1326 種起手組合（隨機對手用）
ALL_COMBOS: list[Combo] = [tuple(sorted((a, b)))
                           for a, b in combinations(range(52), 2)]
