"""撲克牌的基本表示。

整副牌用 0~51 的整數編碼，方便手牌評估時做位元運算：
    card = rank * 4 + suit
    rank: 0~12 對應 2,3,...,K,A
    suit: 0~3 對應 c(梅花) d(方塊) h(紅心) s(黑桃)

對外則用字串表示一張牌，例如 "As" = 黑桃A、"Th" = 紅心10、"2c" = 梅花2。
"""

RANKS = "23456789TJQKA"          # rank 索引 0~12
SUITS = "cdhs"                    # suit 索引 0~3
SUIT_SYMBOLS = {"c": "♣", "d": "♦", "h": "♥", "s": "♠"}

# 方便查表：字元 -> 索引
_RANK_TO_IDX = {ch: i for i, ch in enumerate(RANKS)}
_SUIT_TO_IDX = {ch: i for i, ch in enumerate(SUITS)}


def make_card(rank_idx: int, suit_idx: int) -> int:
    """由 rank/suit 索引組出整數牌。"""
    return rank_idx * 4 + suit_idx


def card_rank(card: int) -> int:
    return card >> 2          # 等同 card // 4


def card_suit(card: int) -> int:
    return card & 3           # 等同 card % 4


def parse_card(text: str) -> int:
    """把 "As" 這種字串轉成整數牌。大小寫皆可。"""
    text = text.strip()
    if len(text) != 2:
        raise ValueError(f"無法解析牌：{text!r}（長度需為 2，例如 'As'）")
    r, s = text[0].upper(), text[1].lower()
    if r not in _RANK_TO_IDX:
        raise ValueError(f"無效的點數：{r!r}，可用 {RANKS}")
    if s not in _SUIT_TO_IDX:
        raise ValueError(f"無效的花色：{s!r}，可用 {SUITS}")
    return make_card(_RANK_TO_IDX[r], _SUIT_TO_IDX[s])


def card_to_str(card: int) -> str:
    """整數牌轉回 "As" 格式。"""
    return RANKS[card_rank(card)] + SUITS[card_suit(card)]


def card_to_pretty(card: int) -> str:
    """轉成帶花色符號的好看格式，例如 'A♠'。"""
    return RANKS[card_rank(card)] + SUIT_SYMBOLS[SUITS[card_suit(card)]]


def parse_cards(text: str) -> list[int]:
    """解析一串牌，可用空白或逗號分隔，也接受連寫如 'AsKsQs'。"""
    text = text.strip()
    if not text:
        return []
    # 先用常見分隔符切開
    raw = text.replace(",", " ").split()
    tokens: list[str] = []
    for chunk in raw:
        if len(chunk) > 2 and len(chunk) % 2 == 0:
            # 連寫格式 AsKsQs -> 每兩字一張
            for i in range(0, len(chunk), 2):
                tokens.append(chunk[i:i + 2])
        else:
            tokens.append(chunk)
    cards = [parse_card(t) for t in tokens]
    if len(set(cards)) != len(cards):
        raise ValueError(f"有重複的牌：{text!r}")
    return cards


def cards_to_str(cards: list[int]) -> str:
    return " ".join(card_to_str(c) for c in cards)


# 整副 52 張牌
FULL_DECK = list(range(52))
