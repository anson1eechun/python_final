"""決策建議引擎：把牌局狀態轉成 GTO 取向的行動建議。

整合：
  - 翻牌前查表（RFI / 面對加注應對 / 短碼 push-fold）
  - 翻牌後以「對抗範圍的勝率 + 底池賠率 + MDF + 價值/詐唬框架」做決策
  - 下注尺寸用底池比例與 GTO 常見尺度
輸出 Recommendation：主要行動、尺寸、勝率、信心、逐條理由，必要時給混合頻率。
"""

from dataclasses import dataclass, field

from . import preflop as pf
from .cards import cards_to_str, card_to_pretty, card_suit, card_rank
from .equity import equity_vs_random, equity_vs_range, EquityResult
from .evaluator import evaluate, describe
from .ranges import parse_range

STREET_NAME = {0: "翻牌前 Preflop", 3: "翻牌 Flop", 4: "轉牌 Turn", 5: "河牌 River"}


@dataclass
class GameState:
    hero: list[int]                 # 2 張底牌
    board: list[int] = field(default_factory=list)   # 0/3/4/5 張公牌
    position: str = "BTN"           # UTG/MP/CO/BTN/SB/BB
    num_opponents: int = 1          # 還在牌局的對手數
    stack_bb: float = 100.0         # 有效籌碼（以大盲為單位）
    pot_bb: float = 1.5             # 目前底池
    to_call_bb: float = 0.0         # 英雄需跟注的金額（0 = 可過牌）
    facing: str = "unopened"        # unopened/raise/3bet/bet/check/allin
    villain_range: str | None = None  # 可選：對手範圍字串，提升準確度

    @property
    def street(self) -> int:
        return len(self.board)


@dataclass
class Recommendation:
    action: str                     # fold/check/call/bet/raise/jam
    size_bb: float = 0.0            # 建議下注/加注到的金額（bb）
    equity: float = 0.0
    win_prob: float = 0.0
    confidence: str = "中"
    hand_desc: str = ""             # 目前成牌描述
    reasons: list[str] = field(default_factory=list)
    mix: str = ""                   # 混合策略註記，如 "加注70% / 跟注30%"
    equity_detail: EquityResult | None = None

    def headline(self) -> str:
        act = {
            "fold": "棄牌 FOLD", "check": "過牌 CHECK", "call": "跟注 CALL",
            "bet": "下注 BET", "raise": "加注 RAISE", "jam": "全下 ALL-IN",
        }.get(self.action, self.action)
        if self.size_bb and self.action in ("bet", "raise", "jam", "call"):
            return f"{act}  {self.size_bb:.1f} bb"
        return act


# ---------------------------------------------------------------------------
# 輔助：抽牌類outs、底池賠率
# ---------------------------------------------------------------------------
def count_draw_outs(hero: list[int], board: list[int]) -> tuple[int, list[str]]:
    """計算能讓英雄成「順子或更好」的補牌張數（順子/同花聽牌）。回傳 (outs, 說明)。"""
    if not (3 <= len(board) <= 4):
        return 0, []
    used = set(hero) | set(board)
    cur = evaluate(hero + board) if len(hero + board) >= 5 else None
    cur_cat = cur[0] if cur else -1
    outs = []
    for c in range(52):
        if c in used:
            continue
        new_score = evaluate(hero + board + [c])
        # 補到同花(5)或順子(4)以上，且比現在的類別好
        if new_score[0] >= 4 and new_score[0] > cur_cat:
            outs.append(c)
    notes = []
    # 判斷聽牌型態
    suits = [card_suit(x) for x in hero + board]
    for s in range(4):
        if suits.count(s) == 4:
            notes.append("同花聽牌")
            break
    return len(outs), notes


def pot_odds(to_call: float, pot: float) -> float:
    """跟注所需的最低勝率 = 跟注額 /（底池 + 跟注額）。"""
    if to_call <= 0:
        return 0.0
    return to_call / (pot + to_call)


def mdf(bet: float, pot: float) -> float:
    """最小防守頻率 MDF = 1 - bet/(pot+bet)。"""
    if bet <= 0:
        return 1.0
    return 1.0 - bet / (pot + bet)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def recommend(state: GameState, iters: int = 8000) -> Recommendation:
    if len(state.hero) != 2:
        raise ValueError("英雄底牌必須是 2 張")
    if state.street == 0:
        return _preflop(state)
    return _postflop(state, iters)


# ---------------------------------------------------------------------------
# 翻牌前
# ---------------------------------------------------------------------------
def _preflop(state: GameState) -> Recommendation:
    hero = state.hero
    cls = pf.hand_class(hero)
    rec = Recommendation(action="fold", hand_desc=f"起手 {cls}")
    # 用內建強度表填入翻前單挑勝率（僅供顯示參考，決策仍以範圍查表為準）
    rec.equity = pf.STRENGTH.get(cls, 0.0)
    rec.win_prob = rec.equity
    short = state.stack_bb <= 25

    # 面對全下：用勝率 vs 跟注範圍決定
    if state.facing == "allin":
        call_rng = state.villain_range or "88+, AQs+, AKo, AJs+, KQs"
        eq = equity_vs_range(hero, parse_range(call_rng), iters=6000)
        rec.equity = eq.equity
        rec.win_prob = eq.win
        rec.equity_detail = eq
        need = pot_odds(state.to_call_bb, state.pot_bb)
        rec.reasons.append(f"面對全下，估計對手範圍 [{call_rng}]")
        rec.reasons.append(f"勝率 {eq.equity*100:.1f}% vs 跟注所需 {need*100:.1f}%（底池賠率）")
        if eq.equity >= need + 0.03:
            rec.action = "call"
            rec.size_bb = state.to_call_bb
            rec.confidence = "高" if eq.equity >= need + 0.12 else "中"
            rec.reasons.append("勝率高於底池賠率，跟注有利可圖")
        else:
            rec.action = "fold"
            rec.reasons.append("勝率不足以支付底池賠率，棄牌")
        return rec

    # 短碼 push/fold
    if short and state.facing in ("unopened", "raise"):
        jam_pct = pf.jam_percent(state.position, state.stack_bb)
        jam_set = pf.top_range_by_percent(jam_pct)
        rec.reasons.append(
            f"短碼 {state.stack_bb:.0f}bb，{state.position} 開推範圍約前 {jam_pct:.0f}%")
        if cls in jam_set:
            rec.action = "jam"
            rec.size_bb = state.stack_bb
            rec.confidence = "高"
            rec.reasons.append(f"{cls} 落在開推範圍內 → 全下")
            return rec
        else:
            rec.reasons.append(f"{cls} 不在開推範圍 → 棄牌")
            # 落到下面一般邏輯也可，但短碼直接棄
            rec.action = "fold"
            return rec

    # 無人加注，輪到英雄：用 RFI
    if state.facing in ("unopened", "check"):
        rng = pf.rfi_range(state.position)
        rec.reasons.append(f"{state.position} 無人入池，RFI 開牌範圍")
        if pf.in_range(hero, rng):
            rec.action = "raise"
            rec.size_bb = 2.5 if state.position != "SB" else 3.0
            rec.confidence = "高"
            rec.reasons.append(f"{cls} 在 {state.position} 開牌範圍內 → 加注到 {rec.size_bb}bb")
        elif state.position == "BB" and state.facing == "check":
            rec.action = "check"
            rec.reasons.append("BB 可免費看翻牌 → 過牌")
        else:
            rec.action = "fold"
            rec.reasons.append(f"{cls} 不在開牌範圍 → 棄牌")
        return rec

    # 面對加注（raise/3bet）：3-bet / 跟注 / 棄牌
    ranges = pf.vs_open_ranges(state.position)
    rec.reasons.append(f"面對加注，{state.position} 應對範圍")
    if pf.in_range(hero, ranges["3bet"]):
        rec.action = "raise"
        # 3bet 尺寸：有位置約 3x，無位置約 4x（以對手加注額估算）
        open_size = max(state.to_call_bb, 2.5)
        ip = state.position in ("CO", "BTN")
        rec.size_bb = round(open_size * (3.0 if ip else 4.0), 1)
        rec.confidence = "高"
        rec.reasons.append(f"{cls} 在 3-bet 範圍 → 再加注到 {rec.size_bb}bb")
    elif pf.in_range(hero, ranges["call"]):
        rec.action = "call"
        rec.size_bb = state.to_call_bb
        rec.confidence = "中"
        rec.reasons.append(f"{cls} 在跟注範圍 → 跟注")
    else:
        rec.action = "fold"
        rec.reasons.append(f"{cls} 不在 3-bet 也不在跟注範圍 → 棄牌")
    return rec


# ---------------------------------------------------------------------------
# 翻牌後
# ---------------------------------------------------------------------------
def _postflop(state: GameState, iters: int) -> Recommendation:
    hero, board = state.hero, state.board
    made = evaluate(hero + board)
    rec = Recommendation(action="check", hand_desc=describe(made))

    # 估計勝率：有範圍就 vs 範圍，否則 vs 隨機（多人）
    if state.villain_range:
        eq = equity_vs_range(hero, parse_range(state.villain_range),
                             board=board, iters=iters)
        rng_note = f"對手範圍 [{state.villain_range}]"
    else:
        eq = equity_vs_random(hero, board=board,
                              num_opponents=state.num_opponents, iters=iters)
        rng_note = f"{state.num_opponents} 個隨機對手"
    rec.equity = eq.equity
    rec.win_prob = eq.win
    rec.equity_detail = eq
    rec.reasons.append(f"{STREET_NAME[state.street]}：目前成牌「{describe(made)}」")
    rec.reasons.append(f"勝率 {eq.equity*100:.1f}%（vs {rng_note}）")

    outs, draw_notes = count_draw_outs(hero, board)
    if draw_notes:
        rec.reasons.append("聽牌：" + "、".join(draw_notes) + f"（約 {outs} 張補牌）")

    pot = state.pot_bb
    eqv = eq.equity

    # ---- 面對下注：跟 / 加 / 棄 ----
    if state.to_call_bb > 0:
        need = pot_odds(state.to_call_bb, pot)
        rec.reasons.append(
            f"底池賠率：需 {need*100:.1f}% 勝率才值得跟注"
            f"（跟 {state.to_call_bb:.1f} 贏 {pot:.1f}）")
        if eqv >= 0.80:
            rec.action = "raise"
            rec.size_bb = round(state.to_call_bb + (pot + 2 * state.to_call_bb) * 0.8, 1)
            rec.confidence = "高"
            rec.reasons.append("勝率極高 → 加注榨取價值")
        elif eqv >= need + 0.15:
            # 強牌：價值加注或跟注（給混合）
            rec.action = "raise"
            rec.size_bb = round(state.to_call_bb + (pot + 2 * state.to_call_bb) * 0.66, 1)
            rec.confidence = "中"
            rec.mix = "加注(價值) 主, 也可跟注控池"
            rec.reasons.append("勝率明顯高於底池賠率 → 價值加注為主")
        elif eqv >= need:
            rec.action = "call"
            rec.size_bb = state.to_call_bb
            rec.confidence = "中" if eqv >= need + 0.05 else "低"
            rec.reasons.append("勝率高於底池賠率 → 跟注（抓詐/續聽）")
        else:
            # 勝率不足，但若有強聽牌可考慮半詐唬加注
            if outs >= 8 and state.street in (3, 4):
                rec.action = "raise"
                rec.size_bb = round(state.to_call_bb + (pot + 2 * state.to_call_bb) * 0.7, 1)
                rec.confidence = "低"
                rec.mix = "半詐唬加注 主, 否則棄牌"
                rec.reasons.append("成牌勝率不足，但聽牌強 → 半詐唬加注/棄牌混合")
            else:
                rec.action = "fold"
                rec.confidence = "中"
                rec.reasons.append("勝率低於底池賠率且無強聽牌 → 棄牌")
        return rec

    # ---- 可主動下注：下注(價值/詐唬) / 過牌 ----
    if eqv >= 0.78:
        rec.action = "bet"
        rec.size_bb = round(pot * 0.75, 1)
        rec.confidence = "高"
        rec.reasons.append("勝率很高 → 下注 75% 底池榨價值")
    elif eqv >= 0.60:
        rec.action = "bet"
        rec.size_bb = round(pot * 0.5, 1)
        rec.confidence = "中"
        rec.reasons.append("勝率不錯 → 下注 50% 底池（價值/保護）")
    elif eqv >= 0.45:
        # 邊緣牌：以過牌為主，部分下注
        rec.action = "check"
        rec.confidence = "中"
        rec.mix = "過牌為主，可小注 33% 偶爾"
        rec.reasons.append("中等勝率 → 過牌控池為主")
    else:
        # 弱牌：詐唬或放棄。有聽牌則半詐唬
        if outs >= 8 and state.street in (3, 4):
            rec.action = "bet"
            rec.size_bb = round(pot * 0.6, 1)
            rec.confidence = "低"
            rec.mix = "半詐唬下注 ~50%，否則過牌"
            rec.reasons.append("弱成牌但有強聽牌 → 半詐唬下注施壓")
        else:
            rec.action = "check"
            rec.confidence = "中"
            # GTO 詐唬頻率提示
            rec.mix = "以過牌/放棄為主，可低頻率詐唬"
            rec.reasons.append("勝率偏低且無聽牌 → 過牌；如要詐唬建議挑有阻斷牌時")
    return rec


def format_recommendation(state: GameState, rec: Recommendation) -> str:
    """組出一段人類可讀的建議文字（給 CLI / log 用）。"""
    lines = []
    hero_str = " ".join(card_to_pretty(c) for c in state.hero)
    board_str = " ".join(card_to_pretty(c) for c in state.board) or "(尚無公牌)"
    lines.append(f"底牌 {hero_str}   公牌 {board_str}")
    lines.append(f"位置 {state.position} | 對手 {state.num_opponents} | "
                 f"籌碼 {state.stack_bb:.0f}bb | 底池 {state.pot_bb:.1f}bb | "
                 f"需跟 {state.to_call_bb:.1f}bb")
    lines.append("─" * 48)
    lines.append(f"▶ 建議：{rec.headline()}   [信心:{rec.confidence}]")
    if rec.mix:
        lines.append(f"  混合策略：{rec.mix}")
    if rec.equity:
        lines.append(f"  勝率：{rec.equity*100:.1f}%   成牌：{rec.hand_desc}")
    lines.append("  理由：")
    for r in rec.reasons:
        lines.append(f"    • {r}")
    return "\n".join(lines)
