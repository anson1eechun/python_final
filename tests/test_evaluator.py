"""驗證手牌評估器：固定牌型 + 隨機交叉比對。"""
import random
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pokergto.cards import parse_cards
from pokergto.evaluator import evaluate, evaluate_best5, describe


def check(desc, hand, expect_cat):
    score = evaluate(parse_cards(hand))
    ok = score[0] == expect_cat
    print(f"[{'OK' if ok else 'FAIL'}] {desc:14s} {hand:20s} -> {describe(score)}  {score}")
    assert ok, f"{desc} 期望類別 {expect_cat} 但得到 {score[0]}"


def main():
    print("=== 固定牌型測試 ===")
    check("皇家同花順", "As Ks Qs Js Ts 2c 3d", 8)
    check("同花順",     "9h 8h 7h 6h 5h Ac Kd", 8)
    check("輪子同花順", "As 2s 3s 4s 5s Kh Qd", 8)
    check("四條",       "Ac Ad Ah As Kc 2d 3h", 7)
    check("葫蘆",       "Ac Ad Ah Kc Kd 2h 3s", 6)
    check("雙三條成葫蘆","Ac Ad Ah Kc Kd Ks 2s", 6)
    check("同花",       "As Ks 9s 5s 2s 3d 4h", 5)
    check("順子",       "9c 8d 7h 6s 5c Ad Kh", 4)
    check("輪子順",     "Ac 2d 3h 4s 5c Kd Qh", 4)
    check("三條",       "Ac Ad Ah Kc Qd 2h 3s", 3)
    check("兩對",       "Ac Ad Kc Kd Qh 2s 3c", 2)
    check("一對",       "Ac Ad Kc Qd Jh 2s 3c", 1)
    check("高牌",       "Ac Kd Qh Js 9c 2d 3h", 0)

    print("\n=== 大小關係測試 ===")
    sf = evaluate(parse_cards("9h 8h 7h 6h 5h"))
    quad = evaluate(parse_cards("Ac Ad Ah As Kc"))
    fh = evaluate(parse_cards("Ac Ad Ah Kc Kd"))
    assert sf > quad > fh, "牌型大小關係錯誤"
    # 同類別比踢腳
    aa_k = evaluate(parse_cards("Ac Ad Kc Qd Jh"))
    aa_q = evaluate(parse_cards("Ac Ad Qc Jd Th"))
    assert aa_k > aa_q, "踢腳比較錯誤"
    print("[OK] 牌型大小與踢腳比較皆正確")

    print("\n=== 隨機交叉比對 evaluate() vs evaluate_best5() ===")
    random.seed(42)
    mismatches = 0
    for _ in range(20000):
        deck = list(range(52))
        random.shuffle(deck)
        hand = deck[:7]
        if evaluate(hand) != evaluate_best5(hand):
            mismatches += 1
            print("  MISMATCH:", [c for c in hand])
    print(f"20000 手隨機牌，不一致 {mismatches} 手")
    assert mismatches == 0, "evaluate 與 evaluate_best5 結果不一致！"
    print("\n全部測試通過 ✅")


if __name__ == "__main__":
    main()
