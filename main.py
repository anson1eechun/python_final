#!/usr/bin/env python3
"""德州撲克 GTO 視覺解算器 —— 啟動入口。

用法：
    python main.py            # 啟動圖形介面
    python main.py --cfr      # 在終端機跑 CFR(Kuhn poker) 求解示範
    python main.py --demo     # 終端機示範：合成牌桌 -> 辨識 -> GTO 建議
"""

import sys


def run_cfr():
    from pokergto import cfr
    print(cfr.format_demo(cfr.demo()))


def run_demo():
    from pokergto.vision.synth import render_deck, render_table
    from pokergto.vision.calibration import TableLayout, extract_card_images
    from pokergto.vision.recognizer import CardRecognizer
    from pokergto.cards import RANKS, SUITS, parse_cards
    from pokergto.advisor import GameState, recommend, format_recommendation

    deck = render_deck()
    rec = CardRecognizer()
    for r in RANKS:
        rec.build_from_labeled(r + "s", deck[r + "s"])
    for s in SUITS:
        rec.build_from_labeled("A" + s, deck["A" + s])

    layout = TableLayout(table=[0, 0, 1000, 650])
    hole, board = ["As", "Kh"], ["Ah", "7c", "2s"]
    table = render_table(hole, board, layout=layout)
    h_imgs, b_imgs = extract_card_images(table, layout)
    det_h = [p for p, c in rec.recognize_many(h_imgs) if p and c > 0.4]
    det_b = [p for p, c in rec.recognize_many(b_imgs) if p and c > 0.4]
    print(f"視覺辨識：底牌 {det_h}　公牌 {det_b}\n")
    st = GameState(hero=parse_cards(" ".join(det_h)),
                   board=parse_cards(" ".join(det_b)),
                   position="BTN", num_opponents=1, pot_bb=6, to_call_bb=0)
    print(format_recommendation(st, recommend(st)))


def main():
    if "--cfr" in sys.argv:
        run_cfr()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        from pokergto.gui.app import main as gui_main
        gui_main()


if __name__ == "__main__":
    main()
