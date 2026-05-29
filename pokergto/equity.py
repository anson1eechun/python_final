"""勝率（equity）計算：蒙地卡羅模擬。

提供兩種常見情境：
  1. 對抗 N 個隨機手牌的對手 -> equity_vs_random
  2. 對抗某個特定範圍（range）的單一對手 -> equity_vs_range

回傳 EquityResult，內含勝/和/負機率與綜合 equity（和局依分池計算）。
"""

import random
from dataclasses import dataclass
from itertools import combinations

from .evaluator import evaluate


@dataclass
class EquityResult:
    equity: float        # 綜合勝率（含分池），0~1
    win: float           # 純贏的機率
    tie: float           # 和局機率
    lose: float          # 輸的機率
    iterations: int      # 實際模擬手數
    exact: bool = False  # 是否為精確列舉（非抽樣）

    def __str__(self) -> str:
        tag = "精確" if self.exact else f"模擬{self.iterations}手"
        return (f"Equity {self.equity*100:5.1f}%  "
                f"(贏 {self.win*100:.1f}% / 和 {self.tie*100:.1f}% / "
                f"輸 {self.lose*100:.1f}%) [{tag}]")


def _available_deck(used: set[int]) -> list[int]:
    return [c for c in range(52) if c not in used]


def equity_vs_random(hero: list[int],
                     board: list[int] | None = None,
                     num_opponents: int = 1,
                     dead: list[int] | None = None,
                     iters: int = 20000,
                     seed: int | None = None) -> EquityResult:
    """蒙地卡羅：手牌對抗 num_opponents 個隨機對手。"""
    if len(hero) != 2:
        raise ValueError("hero 必須是 2 張底牌")
    board = list(board or [])
    dead = list(dead or [])
    rng = random.Random(seed)

    used = set(hero) | set(board) | set(dead)
    deck = _available_deck(used)
    board_need = 5 - len(board)
    need = board_need + 2 * num_opponents
    if need > len(deck):
        raise ValueError("剩餘牌數不足以發牌")

    win = tie = 0.0
    for _ in range(iters):
        sample = rng.sample(deck, need)
        full_board = board + sample[:board_need]
        hero_score = evaluate(hero + full_board)

        idx = board_need
        best_opp = None
        for _o in range(num_opponents):
            opp = sample[idx:idx + 2]
            idx += 2
            s = evaluate(opp + full_board)
            if best_opp is None or s > best_opp:
                best_opp = s

        if hero_score > best_opp:
            win += 1
        elif hero_score == best_opp:
            tie += 1  # 簡化：和局時與最佳對手平分（多人同分的細節忽略）

    n = float(iters)
    win_p, tie_p = win / n, tie / n
    return EquityResult(
        equity=win_p + tie_p / 2.0,
        win=win_p, tie=tie_p, lose=1.0 - win_p - tie_p,
        iterations=iters, exact=False,
    )


def equity_vs_range(hero: list[int],
                    villain_range: list[tuple[int, int]],
                    board: list[int] | None = None,
                    dead: list[int] | None = None,
                    iters: int = 20000,
                    seed: int | None = None) -> EquityResult:
    """對抗單一對手的「範圍」。villain_range 是多組底牌組合 [(c1,c2), ...]。

    河牌圈（board 已 5 張）會自動改用精確列舉，掃過範圍內所有不衝突的組合。
    """
    if len(hero) != 2:
        raise ValueError("hero 必須是 2 張底牌")
    board = list(board or [])
    dead = list(dead or [])
    used = set(hero) | set(board) | set(dead)

    # 過濾掉與已知牌衝突的組合
    combos = [c for c in villain_range
              if c[0] not in used and c[1] not in used and c[0] != c[1]]
    if not combos:
        raise ValueError("對手範圍在排除已知牌後是空的")

    board_need = 5 - len(board)

    # 河牌圈：直接列舉整個範圍，精確
    if board_need == 0:
        hero_score = evaluate(hero + board)
        win = tie = 0.0
        for c in combos:
            s = evaluate([c[0], c[1]] + board)
            if hero_score > s:
                win += 1
            elif hero_score == s:
                tie += 1
        n = float(len(combos))
        win_p, tie_p = win / n, tie / n
        return EquityResult(
            equity=win_p + tie_p / 2.0,
            win=win_p, tie=tie_p, lose=1.0 - win_p - tie_p,
            iterations=len(combos), exact=True,
        )

    # 翻牌前 / 翻牌 / 轉牌：抽樣
    rng = random.Random(seed)
    win = tie = 0.0
    done = 0
    for _ in range(iters):
        c = combos[rng.randrange(len(combos))]
        if c[0] in used or c[1] in used:
            continue
        step_used = used | {c[0], c[1]}
        deck = [x for x in range(52) if x not in step_used]
        run = rng.sample(deck, board_need)
        full_board = board + run
        hero_score = evaluate(hero + full_board)
        opp_score = evaluate([c[0], c[1]] + full_board)
        if hero_score > opp_score:
            win += 1
        elif hero_score == opp_score:
            tie += 1
        done += 1

    n = float(done) if done else 1.0
    win_p, tie_p = win / n, tie / n
    return EquityResult(
        equity=win_p + tie_p / 2.0,
        win=win_p, tie=tie_p, lose=1.0 - win_p - tie_p,
        iterations=done, exact=False,
    )


def hand_vs_hand(hero: list[int], villain: list[int],
                 board: list[int] | None = None,
                 seed: int | None = None,
                 iters: int = 20000) -> EquityResult:
    """兩手底牌正面對決，剩餘公牌精確列舉（若組合數不多）或抽樣。"""
    board = list(board or [])
    used = set(hero) | set(villain) | set(board)
    deck = [c for c in range(52) if c not in used]
    board_need = 5 - len(board)

    # 組合數可接受就精確列舉
    from math import comb
    if comb(len(deck), board_need) <= 200000:
        win = tie = total = 0
        for run in combinations(deck, board_need):
            fb = board + list(run)
            hs = evaluate(hero + fb)
            vs = evaluate(villain + fb)
            if hs > vs:
                win += 1
            elif hs == vs:
                tie += 1
            total += 1
        n = float(total)
        win_p, tie_p = win / n, tie / n
        return EquityResult(win_p + tie_p / 2, win_p, tie_p,
                            1 - win_p - tie_p, total, exact=True)

    # 否則抽樣
    rng = random.Random(seed)
    win = tie = 0.0
    for _ in range(iters):
        run = rng.sample(deck, board_need)
        fb = board + run
        hs = evaluate(hero + fb)
        vs = evaluate(villain + fb)
        if hs > vs:
            win += 1
        elif hs == vs:
            tie += 1
    win_p, tie_p = win / iters, tie / iters
    return EquityResult(win_p + tie_p / 2, win_p, tie_p,
                        1 - win_p - tie_p, iters, exact=False)
