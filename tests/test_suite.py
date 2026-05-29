"""完整測試套件：一次驗證所有模組。

執行：  .venv/bin/python tests/test_suite.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pokergto.cards import parse_cards, card_to_str
from pokergto.evaluator import evaluate, evaluate_best5
from pokergto.equity import equity_vs_random, hand_vs_hand, equity_vs_range
from pokergto.ranges import parse_range, combo_to_class
from pokergto import preflop as pf
from pokergto.advisor import GameState, recommend
from pokergto import cfr

PASS, FAIL = 0, 0


def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  [OK]   {name} {extra}")
    else:
        FAIL += 1
        print(f"  [FAIL] {name} {extra}")


def test_evaluator():
    print("\n── 手牌評估器 ──")
    import random
    random.seed(1)
    mism = 0
    for _ in range(5000):
        deck = list(range(52)); random.shuffle(deck)
        if evaluate(deck[:7]) != evaluate_best5(deck[:7]):
            mism += 1
    check("5000 手直接評估 vs 暴力解一致", mism == 0, f"(不一致 {mism})")
    # 牌型大小
    sf = evaluate(parse_cards("9h 8h 7h 6h 5h"))
    fh = evaluate(parse_cards("Ac Ad Ah Kc Kd"))
    check("同花順 > 葫蘆", sf > fh)


def test_equity():
    print("\n── 勝率計算 ──")
    aa = equity_vs_random(parse_cards("As Ah"), iters=15000, seed=1)
    check("AA vs 隨機 ≈ 85%", 0.83 <= aa.equity <= 0.87, f"({aa.equity:.3f})")
    aakk = hand_vs_hand(parse_cards("As Ah"), parse_cards("Ks Kh"))
    check("AA vs KK ≈ 82%", 0.80 <= aakk.equity <= 0.84, f"({aakk.equity:.3f})")
    # 河牌 vs 範圍應為精確
    r = equity_vs_range(parse_cards("As Ks"), parse_range("QQ"),
                        board=parse_cards("Ah Kh 2c 7d 9s"))
    check("河牌 vs 範圍 精確列舉", r.exact)


def test_ranges():
    print("\n── 範圍解析 ──")
    check("AA = 6 組", len(parse_range("AA")) == 6)
    check("AKs = 4 組", len(parse_range("AKs")) == 4)
    check("TT+ = 30 組", len(parse_range("TT+")) == 30)
    check("A2s-A5s = 16 組", len(parse_range("A2s-A5s")) == 16)
    c = parse_range("AKs")[0]
    check("組合轉代號 AKs", combo_to_class(*c) == "AKs")


def test_preflop():
    print("\n── 翻牌前範圍 ──")
    from pokergto.ranges import range_percent
    utg = range_percent(parse_range(pf.rfi_range("UTG")))
    btn = range_percent(parse_range(pf.rfi_range("BTN")))
    check("UTG 開牌範圍 < BTN", utg < btn, f"({utg:.0f}% < {btn:.0f}%)")
    check("AA 在 UTG 開牌範圍", pf.in_range(parse_cards("As Ad"), pf.rfi_range("UTG")))
    check("72o 不在 UTG 開牌範圍", not pf.in_range(parse_cards("7c 2d"), pf.rfi_range("UTG")))
    check("短碼推牌越淺越寬",
          pf.jam_percent("BTN", 8) > pf.jam_percent("BTN", 20))
    check("強度表有 169 種", len(pf.STRENGTH) == 169)
    check("AA 是最強起手", pf.STRENGTH_ORDER[0] == "AA")


def test_advisor():
    print("\n── 決策建議 ──")
    r = recommend(GameState(hero=parse_cards("As Ad"), position="UTG"))
    check("AA UTG -> 加注", r.action == "raise")
    r = recommend(GameState(hero=parse_cards("7c 2d"), position="UTG"))
    check("72o UTG -> 棄牌", r.action == "fold")
    r = recommend(GameState(hero=parse_cards("As 5s"), position="BTN",
                            stack_bb=8, facing="unopened"))
    check("A5s 8bb BTN -> 全下", r.action == "jam")
    r = recommend(GameState(hero=parse_cards("As Kd"), board=parse_cards("Ah 7c 2s"),
                            pot_bb=6, num_opponents=1), iters=6000)
    check("頂對翻牌 -> 下注", r.action == "bet", f"(勝率 {r.equity:.2f})")
    r = recommend(GameState(hero=parse_cards("5c 4d"), board=parse_cards("Ah Kc 7s 2d 9h"),
                            pot_bb=10, to_call_bb=6), iters=2000)
    check("河牌高牌面對下注 -> 棄牌", r.action == "fold", f"(勝率 {r.equity:.2f})")


def test_cfr():
    print("\n── CFR 求解 ──")
    res = cfr.demo(iterations=120000)
    gv = res["game_value_p0"]
    check("Kuhn 賽局值 ≈ -1/18", abs(gv - (-1 / 18)) < 0.01, f"({gv:.4f})")
    s_k_bet = res["strategies"]["2"][1]   # K 先手下注頻率
    s_j_bet = res["strategies"]["0"][1]   # J 先手詐唬頻率
    check("K 一定跟注 (2b)", res["strategies"]["2b"][1] > 0.99)
    check("J 絕不跟注 (0b)", res["strategies"]["0b"][1] < 0.01)
    check("K下注≈3×J詐唬 (均衡關係)", abs(s_k_bet - 3 * s_j_bet) < 0.12,
          f"(K={s_k_bet:.2f}, 3J={3*s_j_bet:.2f})")


def test_vision():
    print("\n── 視覺辨識 ──")
    from pokergto.vision.synth import render_deck, render_table
    from pokergto.vision.calibration import TableLayout, extract_card_images
    from pokergto.vision.recognizer import CardRecognizer
    from pokergto.cards import RANKS, SUITS

    deck = render_deck()
    rec = CardRecognizer()
    for r in RANKS:
        rec.build_from_labeled(r + "s", deck[r + "s"])
    for s in SUITS:
        rec.build_from_labeled("A" + s, deck["A" + s])
    correct = sum(1 for l, im in deck.items() if rec.recognize(im)[0] == l)
    check("整副 52 張辨識率 = 100%", correct == 52, f"({correct}/52)")

    # 端對端：牌桌 -> 切分 -> 辨識
    layout = TableLayout(table=[0, 0, 1000, 650])
    table = render_table(["As", "Kh"], ["Ah", "7c", "2s"], layout=layout)
    h, b = extract_card_images(table, layout)
    dh = [p for p, c in rec.recognize_many(h) if p and c > 0.4]
    db = [p for p, c in rec.recognize_many(b) if p and c > 0.4]
    check("端對端還原底牌", dh == ["As", "Kh"], f"({dh})")
    check("端對端還原公牌", db == ["Ah", "7c", "2s"], f"({db})")


def main():
    print("=" * 56)
    print("德州撲克 GTO 視覺解算器 —— 完整測試套件")
    print("=" * 56)
    test_evaluator()
    test_equity()
    test_ranges()
    test_preflop()
    test_advisor()
    test_cfr()
    test_vision()
    print("\n" + "=" * 56)
    print(f"結果：通過 {PASS} 項，失敗 {FAIL} 項")
    print("=" * 56)
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
