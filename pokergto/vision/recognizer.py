"""撲克牌辨識：從一張牌的子圖判讀點數與花色。

策略（對任意客戶端都通用、可訓練）：
  1. 取牌面左上角 —— 那裡有「點數在上、花色在下」的小標記。
  2. 用 HSV 把有色/黑色的「墨水」從白底分離出來，分別框出點數字符與花色圖案。
  3. 點數：與模板庫做正規化相關係數比對，取最高分。
  4. 花色：先用顏色判斷紅/黑（或四色牌的紅/藍/綠/黑）縮小候選，再用形狀模板確認。

由於每個平台牌面設計不同，模板庫可由使用者在校準時「指認已知牌」即時建立
（build_from_labeled）。本檔也能配合 synth.py 產生的標準牌面離線驗證整條流程。
"""

import os

import cv2
import numpy as np

from ..cards import RANKS, SUITS

GLYPH_SIZE = 48   # 模板統一縮放尺寸
_MATCH_PAD = 5    # 比對時查詢圖外擴的邊界，容忍些微對齊誤差


# ---------------------------------------------------------------------------
# 影像 -> 墨水遮罩 / 角落字符擷取
# ---------------------------------------------------------------------------
def _ink_mask(bgr: np.ndarray) -> np.ndarray:
    """把白/淺底上的有色或黑色墨水標成 255，其餘 0。"""
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    s, v = hsv[:, :, 1], hsv[:, :, 2]
    # 有顏色（高飽和）或很暗（黑字）都算墨水；白底飽和低又亮 -> 排除
    mask = ((s > 60) | (v < 150)).astype(np.uint8) * 255
    return mask


def _bbox_crop(mask: np.ndarray, src: np.ndarray | None = None) -> np.ndarray | None:
    """找出 mask 中墨水的外接矩形並裁切（src 給定則裁 src，否則裁 mask）。"""
    ys, xs = np.where(mask > 0)
    if len(xs) < 8:                      # 墨水太少視為空
        return None
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    img = src if src is not None else mask
    return img[y0:y1 + 1, x0:x1 + 1]


def _normalize_glyph(glyph: np.ndarray) -> np.ndarray:
    """把字符圖正規化成固定大小的灰階 float32（置中、保持比例）。"""
    if glyph.ndim == 3:
        glyph = cv2.cvtColor(glyph, cv2.COLOR_BGR2GRAY)
    h, w = glyph.shape
    scale = (GLYPH_SIZE - 6) / max(h, w)
    nh, nw = max(1, int(h * scale)), max(1, int(w * scale))
    resized = cv2.resize(glyph, (nw, nh), interpolation=cv2.INTER_AREA)
    # 重新二值化，去掉縮放產生的灰階邊緣，讓紅/黑同一字符形狀一致
    resized = np.where(resized > 64, 255, 0).astype(np.uint8)
    canvas = np.zeros((GLYPH_SIZE, GLYPH_SIZE), dtype=np.uint8)
    oy, ox = (GLYPH_SIZE - nh) // 2, (GLYPH_SIZE - nw) // 2
    canvas[oy:oy + nh, ox:ox + nw] = resized
    return canvas.astype(np.float32)


def _suit_color(suit_bgr: np.ndarray, suit_mask: np.ndarray) -> str:
    """判斷花色墨水的顏色類別：'red' / 'black' / 'blue' / 'green'。"""
    ys, xs = np.where(suit_mask > 0)
    if len(xs) == 0:
        return "black"
    pix = suit_bgr[ys, xs].astype(np.float32)   # BGR
    b, g, r = pix[:, 0].mean(), pix[:, 1].mean(), pix[:, 2].mean()
    mx = max(b, g, r)
    if mx < 90 and abs(r - g) < 40 and abs(g - b) < 40:
        return "black"
    if r >= g and r >= b and (r - max(g, b)) > 25:
        return "red"
    if b >= g and b >= r and (b - max(g, r)) > 25:
        return "blue"
    if g >= r and g >= b and (g - max(r, b)) > 20:
        return "green"
    return "black"


# 四色牌的顏色 -> 花色；兩色牌時 red={h,d} black={s,c} 需靠形狀
FOUR_COLOR_MAP = {"black": "s", "red": "h", "blue": "d", "green": "c"}
TWO_COLOR_CANDIDATES = {"red": ["h", "d"], "black": ["s", "c"],
                        "blue": ["d"], "green": ["c"]}


def extract_glyphs(card_bgr: np.ndarray):
    """從整張牌裁出（點數字符灰階圖, 花色字符灰階圖, 花色顏色類別）。
    任一無法取得回傳 None。"""
    h, w = card_bgr.shape[:2]
    if h < 16 or w < 12:
        return None
    # 左上角：點數在上、花色在下
    corner = card_bgr[0:int(h * 0.72), 0:int(w * 0.5)]
    ch = corner.shape[0]
    rank_zone = corner[0:int(ch * 0.60), :]
    suit_zone = corner[int(ch * 0.52):, :]

    rank_mask = _ink_mask(rank_zone)
    suit_mask = _ink_mask(suit_zone)
    # 用「二值化墨水形狀」做字符圖，與顏色/亮度無關（紅5 與 黑5 形狀相同）
    rank_crop = _bbox_crop(rank_mask, rank_mask)
    suit_crop = _bbox_crop(suit_mask, suit_mask)
    if rank_crop is None or suit_crop is None:
        return None

    # 花色顏色：用 suit_zone 的彩色 + 其遮罩
    color = _suit_color(suit_zone, suit_mask)
    rank_glyph = _normalize_glyph(rank_crop)
    suit_glyph = _normalize_glyph(suit_crop)
    return rank_glyph, suit_glyph, color


def _match(glyph: np.ndarray, templates: dict[str, np.ndarray]) -> tuple[str | None, float]:
    """與模板字典比對，回傳 (最佳標籤, 分數 -1~1)。

    把查詢字符外擴一圈，讓模板在上面滑動取最高分，容忍 ±_MATCH_PAD 的對齊誤差。"""
    padded = cv2.copyMakeBorder(glyph, _MATCH_PAD, _MATCH_PAD, _MATCH_PAD, _MATCH_PAD,
                                cv2.BORDER_CONSTANT, value=0)
    best_lbl, best_score = None, -2.0
    for lbl, tmpl in templates.items():
        res = cv2.matchTemplate(padded, tmpl, cv2.TM_CCOEFF_NORMED)
        score = float(res.max())
        if score > best_score:
            best_score, best_lbl = score, lbl
    return best_lbl, best_score


# ---------------------------------------------------------------------------
# 主辨識器
# ---------------------------------------------------------------------------
class CardRecognizer:
    def __init__(self, four_color: bool = False):
        self.four_color = four_color
        self.rank_templates: dict[str, np.ndarray] = {}   # 'A'.. -> glyph
        self.suit_templates: dict[str, np.ndarray] = {}   # 's'.. -> glyph
        self.min_confidence = 0.40

    # ---- 訓練：由已知牌建立模板 ----
    def build_from_labeled(self, label: str, card_bgr: np.ndarray) -> bool:
        """傳入已知牌（如 'As'）的子圖，擷取並登記其點數與花色模板。"""
        g = extract_glyphs(card_bgr)
        if g is None:
            return False
        rank_glyph, suit_glyph, _ = g
        rank_ch, suit_ch = label[0].upper(), label[1].lower()
        self.rank_templates[rank_ch] = rank_glyph
        self.suit_templates[suit_ch] = suit_glyph
        return True

    # ---- 辨識 ----
    @staticmethod
    def is_empty(card_bgr: np.ndarray) -> bool:
        """判斷此格是否沒有牌（白底比例過低 -> 多半是桌面/空位）。"""
        if card_bgr.size == 0:
            return True
        gray = cv2.cvtColor(card_bgr, cv2.COLOR_BGR2GRAY)
        white_frac = float((gray > 180).mean())
        return white_frac < 0.12

    def recognize(self, card_bgr: np.ndarray) -> tuple[str | None, float]:
        """辨識單張牌，回傳 (牌字串如 'As' 或 None, 信心 0~1)。"""
        if self.is_empty(card_bgr):
            return None, 0.0
        g = extract_glyphs(card_bgr)
        if g is None:
            return None, 0.0
        rank_glyph, suit_glyph, color = g

        # 點數
        if not self.rank_templates:
            return None, 0.0
        rank_lbl, rank_score = _match(rank_glyph, self.rank_templates)

        # 花色：四色牌直接用顏色；否則用顏色縮小候選再比形狀
        if self.four_color and color in FOUR_COLOR_MAP:
            suit_lbl = FOUR_COLOR_MAP[color]
            suit_score = 1.0
        else:
            cands = TWO_COLOR_CANDIDATES.get(color)
            pool = self.suit_templates
            if cands:
                pool = {k: v for k, v in self.suit_templates.items() if k in cands}
            if not pool:
                pool = self.suit_templates
            suit_lbl, suit_score = _match(suit_glyph, pool) if pool else (None, 0.0)

        if rank_lbl is None or suit_lbl is None:
            return None, 0.0
        conf = min(rank_score, suit_score if suit_score <= 1 else rank_score)
        conf = max(0.0, conf)
        if conf < self.min_confidence:
            return f"{rank_lbl}{suit_lbl}", conf   # 仍回傳，但信心低由上層決定
        return f"{rank_lbl}{suit_lbl}", conf

    def recognize_many(self, imgs: list[np.ndarray]):
        return [self.recognize(im) for im in imgs]

    # ---- 模板存 / 讀（存成 PNG 方便檢視）----
    def save(self, directory: str):
        os.makedirs(directory, exist_ok=True)
        meta = {"four_color": self.four_color}
        for ch, g in self.rank_templates.items():
            cv2.imwrite(os.path.join(directory, f"rank_{ch}.png"), g)
        for ch, g in self.suit_templates.items():
            cv2.imwrite(os.path.join(directory, f"suit_{ch}.png"), g)
        import json
        with open(os.path.join(directory, "meta.json"), "w") as f:
            json.dump(meta, f)

    def load(self, directory: str):
        import json
        meta_path = os.path.join(directory, "meta.json")
        if os.path.exists(meta_path):
            with open(meta_path) as f:
                self.four_color = json.load(f).get("four_color", False)
        for fn in os.listdir(directory):
            path = os.path.join(directory, fn)
            if fn.startswith("rank_") and fn.endswith(".png"):
                ch = fn[5:-4]
                self.rank_templates[ch] = cv2.imread(path, cv2.IMREAD_GRAYSCALE).astype(np.float32)
            elif fn.startswith("suit_") and fn.endswith(".png"):
                ch = fn[5:-4]
                self.suit_templates[ch] = cv2.imread(path, cv2.IMREAD_GRAYSCALE).astype(np.float32)
        return self

    @property
    def trained(self) -> bool:
        return len(self.rank_templates) >= 13 and len(self.suit_templates) >= 1
