"""CFR（Counterfactual Regret Minimization）求解器 —— 真正 GTO 的核心演算法。

PioSolver、GTO Wizard 這類商業解算器本質上都是 CFR 家族。完整德州撲克的
博弈樹太大，無法即時解；這裡用經典的 Kuhn poker 驗證演算法能收斂到納許均衡，
作為「真 GTO 求解」的示範與教學元件，並可延伸到自訂的簡化情境。

Kuhn poker：3 張牌(J<Q<K)，兩人各下注底注 1，各拿一張。可過牌(p)或下注(b) 1。
理論上先手玩家的賽局值 = -1/18 ≈ -0.0556。
"""

import random


class Node:
    """一個資訊集（infoset）：用 regret matching 維護策略。"""

    def __init__(self, infoset: str, n_actions: int = 2):
        self.infoset = infoset
        self.n = n_actions
        self.regret_sum = [0.0] * n_actions
        self.strategy_sum = [0.0] * n_actions

    def strategy(self, realization_weight: float) -> list[float]:
        """由累積後悔值算出當前策略（負後悔歸零後正規化）。"""
        strat = [r if r > 0 else 0.0 for r in self.regret_sum]
        total = sum(strat)
        if total > 0:
            strat = [s / total for s in strat]
        else:
            strat = [1.0 / self.n] * self.n
        for a in range(self.n):
            self.strategy_sum[a] += realization_weight * strat[a]
        return strat

    def average_strategy(self) -> list[float]:
        """整個訓練過程的平均策略 —— 這才是收斂到的納許均衡策略。"""
        total = sum(self.strategy_sum)
        if total > 0:
            return [s / total for s in self.strategy_sum]
        return [1.0 / self.n] * self.n


ACTIONS = ["p", "b"]   # p=過牌/棄牌, b=下注/跟注


class KuhnCFR:
    def __init__(self):
        self.nodes: dict[str, Node] = {}

    def _node(self, infoset: str) -> Node:
        if infoset not in self.nodes:
            self.nodes[infoset] = Node(infoset)
        return self.nodes[infoset]

    def _cfr(self, cards: list[int], history: str, p0: float, p1: float) -> float:
        plays = len(history)
        player = plays % 2
        opponent = 1 - player

        # ---- 終端節點報酬（站在當前玩家角度）----
        if plays >= 2:
            terminal_pass = history[-1] == "p"
            double_bet = history[-2:] == "bb"
            higher = cards[player] > cards[opponent]
            if terminal_pass:
                if history == "pp":
                    return 1 if higher else -1   # 雙方過牌，比牌，賭注 1
                return 1                          # 對手下注後棄牌，我贏底注 1
            if double_bet:
                return 2 if higher else -2        # 雙方下注，比牌，賭注 2

        infoset = str(cards[player]) + history
        node = self._node(infoset)
        strategy = node.strategy(p0 if player == 0 else p1)

        util = [0.0, 0.0]
        node_util = 0.0
        for a in range(2):
            next_history = history + ACTIONS[a]
            if player == 0:
                util[a] = -self._cfr(cards, next_history, p0 * strategy[a], p1)
            else:
                util[a] = -self._cfr(cards, next_history, p0, p1 * strategy[a])
            node_util += strategy[a] * util[a]

        # 反事實後悔值累積
        cf_reach = p1 if player == 0 else p0
        for a in range(2):
            node.regret_sum[a] += cf_reach * (util[a] - node_util)
        return node_util

    def train(self, iterations: int = 200000, seed: int = 0) -> float:
        rng = random.Random(seed)
        cards = [0, 1, 2]
        value = 0.0
        for _ in range(iterations):
            rng.shuffle(cards)
            value += self._cfr(cards, "", 1.0, 1.0)
        return value / iterations

    # ---- 用「最終平均策略」精確計算先手賽局值（走訪整棵樹）----
    def _ev(self, cards: list[int], history: str) -> float:
        plays = len(history)
        player = plays % 2
        opponent = 1 - player
        if plays >= 2:
            terminal_pass = history[-1] == "p"
            higher = cards[player] > cards[opponent]
            if terminal_pass:
                if history == "pp":
                    return 1 if higher else -1
                return 1
            if history[-2:] == "bb":
                return 2 if higher else -2
        infoset = str(cards[player]) + history
        strat = self.nodes[infoset].average_strategy()
        ev = 0.0
        for a in range(2):
            ev += strat[a] * -self._ev(cards, history + ACTIONS[a])
        return ev

    def average_game_value(self) -> float:
        """對全部 6 種發牌排列取平均，得到平均策略的精確先手賽局值。"""
        from itertools import permutations
        total = sum(self._ev(list(p), "") for p in permutations([0, 1, 2]))
        return total / 6.0


def _label(infoset: str) -> str:
    card = {"0": "J", "1": "Q", "2": "K"}[infoset[0]]
    hist = infoset[1:] or "(先手)"
    return f"{card} 持牌, 歷史 '{hist}'"


def demo(iterations: int = 200000) -> dict:
    """訓練 Kuhn poker 並回傳結果摘要（含賽局值與各資訊集策略）。"""
    solver = KuhnCFR()
    solver.train(iterations)
    strategies = {}
    for infoset in sorted(solver.nodes):
        strat = solver.nodes[infoset].average_strategy()
        strategies[infoset] = strat
    return {
        "iterations": iterations,
        "game_value_p0": solver.average_game_value(),   # 平均策略的精確值
        "theory_value_p0": -1.0 / 18.0,
        "strategies": strategies,
    }


def format_demo(result: dict) -> str:
    lines = []
    lines.append(f"Kuhn poker CFR 訓練 {result['iterations']} 次")
    lines.append(f"先手賽局值 = {result['game_value_p0']:.4f} "
                 f"(理論 {result['theory_value_p0']:.4f} = -1/18)")
    lines.append("─" * 52)
    lines.append(f"{'資訊集':28s} 過牌/棄  下注/跟")
    for infoset, strat in result["strategies"].items():
        lines.append(f"{_label(infoset):28s} {strat[0]:6.1%}  {strat[1]:6.1%}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_demo(demo()))
