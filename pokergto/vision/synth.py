"""合成撲克牌面產生器（PIL 繪製）。

用途：
  1. 離線驗證辨識管線（產生整副牌 -> 建模板 -> 辨識 -> 算準確率）。
  2. 無真實客戶端時的 GUI 展示 / 截圖模擬。
點數用系統字型，花色用手繪圖形（不依賴字型是否含 ♠♥♦♣）。
"""

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from ..cards import RANKS, SUITS, card_rank, card_suit

_FONT_PATH = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"

# 顏色（BGR 思維但 PIL 用 RGB，這裡存 RGB）
_RED = (200, 30, 40)
_BLACK = (20, 20, 20)
_BLUE = (30, 70, 200)
_GREEN = (20, 140, 50)

TWO_COLOR = {"s": _BLACK, "c": _BLACK, "h": _RED, "d": _RED}
FOUR_COLOR = {"s": _BLACK, "h": _RED, "d": _BLUE, "c": _GREEN}

RANK_DISPLAY = {"T": "10"}   # 顯示用：T -> 10


def _diamond(d: ImageDraw.ImageDraw, cx, cy, s, color):
    d.polygon([(cx, cy - s), (cx + s * 0.72, cy), (cx, cy + s), (cx - s * 0.72, cy)],
              fill=color)


def _heart(d, cx, cy, s, color):
    r = s * 0.55
    d.ellipse([cx - s * 0.65, cy - s * 0.7, cx - s * 0.65 + 2 * r, cy - s * 0.7 + 2 * r], fill=color)
    d.ellipse([cx + s * 0.65 - 2 * r, cy - s * 0.7, cx + s * 0.65, cy - s * 0.7 + 2 * r], fill=color)
    d.polygon([(cx - s * 0.95, cy - s * 0.1), (cx + s * 0.95, cy - s * 0.1), (cx, cy + s)], fill=color)


def _spade(d, cx, cy, s, color):
    # 倒過來的心 + 梗
    r = s * 0.55
    d.polygon([(cx - s * 0.95, cy + s * 0.1), (cx + s * 0.95, cy + s * 0.1), (cx, cy - s)], fill=color)
    d.ellipse([cx - s * 0.65, cy + s * 0.7 - 2 * r, cx - s * 0.65 + 2 * r, cy + s * 0.7], fill=color)
    d.ellipse([cx + s * 0.65 - 2 * r, cy + s * 0.7 - 2 * r, cx + s * 0.65, cy + s * 0.7], fill=color)
    d.polygon([(cx - s * 0.28, cy + s), (cx + s * 0.28, cy + s),
               (cx + s * 0.12, cy + s * 0.3), (cx - s * 0.12, cy + s * 0.3)], fill=color)


def _club(d, cx, cy, s, color):
    r = s * 0.5
    d.ellipse([cx - r, cy - s * 0.75, cx + r, cy - s * 0.75 + 2 * r], fill=color)      # 上
    d.ellipse([cx - s * 0.85, cy - s * 0.1, cx - s * 0.85 + 2 * r, cy - s * 0.1 + 2 * r], fill=color)  # 左
    d.ellipse([cx + s * 0.85 - 2 * r, cy - s * 0.1, cx + s * 0.85, cy - s * 0.1 + 2 * r], fill=color)  # 右
    d.polygon([(cx - s * 0.28, cy + s), (cx + s * 0.28, cy + s),
               (cx + s * 0.12, cy + s * 0.15), (cx - s * 0.12, cy + s * 0.15)], fill=color)


_SUIT_DRAW = {"d": _diamond, "h": _heart, "s": _spade, "c": _club}


def render_card(label: str, w: int = 120, h: int = 168,
                four_color: bool = False, bg=(245, 245, 245)) -> np.ndarray:
    """渲染一張牌（如 'As'），回傳 OpenCV BGR numpy 陣列。"""
    rank_ch, suit_ch = label[0].upper(), label[1].lower()
    palette = FOUR_COLOR if four_color else TWO_COLOR
    color = palette[suit_ch]

    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([2, 2, w - 3, h - 3], radius=int(w * 0.08),
                        outline=(170, 170, 170), width=2, fill=(255, 255, 255))

    # 左上角點數
    txt = RANK_DISPLAY.get(rank_ch, rank_ch)
    font = ImageFont.truetype(_FONT_PATH, int(h * 0.20))
    d.text((int(w * 0.08), int(h * 0.04)), txt, fill=color, font=font)

    # 點數下方的小花色
    _SUIT_DRAW[suit_ch](d, int(w * 0.17), int(h * 0.34), int(h * 0.055), color)
    # 牌面中央大花色
    _SUIT_DRAW[suit_ch](d, int(w * 0.5), int(h * 0.6), int(h * 0.16), color)

    rgb = np.asarray(img)
    return rgb[:, :, ::-1].copy()   # RGB -> BGR


def render_deck(four_color: bool = False) -> dict[str, np.ndarray]:
    """產生整副 52 張牌的影像字典 {label: bgr}。"""
    out = {}
    for c in range(52):
        label = RANKS[card_rank(c)] + SUITS[card_suit(c)]
        out[label] = render_card(label, four_color=four_color)
    return out


def render_table(hole: list[str], board: list[str],
                 four_color: bool = False, layout=None) -> np.ndarray:
    """把底牌+公牌排成一張類似牌桌的圖（綠底），給 GUI 展示 / 截圖模擬。

    依照傳入的 TableLayout 區域擺牌（預設用 TableLayout 預設值，table=[0,0,1000,650]），
    因此「render_table -> extract_card_images -> recognize」整條流程自洽可驗證。"""
    import cv2
    from .calibration import TableLayout
    if layout is None:
        layout = TableLayout(table=[0, 0, 1000, 650])
    tx, ty, W, H = layout.table
    table = np.full((H, W, 3), (40, 110, 60), dtype=np.uint8)  # 綠桌 (BGR)

    def paste(card_bgr, region):
        card = cv2.resize(card_bgr, (region.width, region.height))
        x, y = region.left - tx, region.top - ty
        table[y:y + region.height, x:x + region.width] = card

    for region, lbl in zip(layout.board_regions(), board):
        paste(render_card(lbl, four_color=four_color), region)
    for region, lbl in zip(layout.hole_regions(), hole):
        paste(render_card(lbl, four_color=four_color), region)
    return table
