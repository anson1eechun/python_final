"""牌桌版面校準。

不同撲克客戶端 / 網站的牌桌位置都不一樣，所以採「先標定大區域，再自動切分」：
  - table  : 牌桌在螢幕上的絕對矩形（截圖範圍）
  - hole   : 底牌所在的子區域（相對 table 的比例），自動均分成 N 張
  - board  : 公牌所在的子區域（相對 table 的比例），自動均分成 5 張
  - pot/stack: 可選的文字區域，給 OCR 用

子區域用「相對比例」儲存，所以即使重開視窗、位置稍移，只要重標 table 就能沿用。
版面存成 JSON，方便不同平台各存一份。
"""

import json
from dataclasses import dataclass, field, asdict

from .capture import Region


@dataclass
class TableLayout:
    name: str = "default"
    table: list[int] = field(default_factory=lambda: [0, 0, 1470, 956])  # 絕對座標
    # 以下都是相對 table 的比例 [fx, fy, fw, fh]，0~1
    hole: list[float] = field(default_factory=lambda: [0.42, 0.62, 0.16, 0.18])
    board: list[float] = field(default_factory=lambda: [0.34, 0.36, 0.32, 0.16])
    pot: list[float] = field(default_factory=lambda: [0.44, 0.30, 0.12, 0.05])
    hero_stack: list[float] = field(default_factory=lambda: [0.44, 0.80, 0.12, 0.05])
    num_hole: int = 2
    num_board: int = 5
    inner_pad: float = 0.06   # 切分每張牌時往內縮的比例，避開邊框

    # ---- 相對比例 -> 絕對螢幕 Region ----
    def _frac_to_region(self, frac: list[float]) -> Region:
        tx, ty, tw, th = self.table
        fx, fy, fw, fh = frac
        return Region(int(tx + fx * tw), int(ty + fy * th),
                      int(fw * tw), int(fh * th))

    def table_region(self) -> Region:
        return Region.from_list(self.table)

    def pot_region(self) -> Region:
        return self._frac_to_region(self.pot)

    def hero_stack_region(self) -> Region:
        return self._frac_to_region(self.hero_stack)

    def _split_columns(self, frac: list[float], n: int) -> list[Region]:
        """把一塊相對區域水平均分成 n 欄，各欄往內縮 inner_pad，回傳絕對 Region。"""
        base = self._frac_to_region(frac)
        col_w = base.width / n
        pad_x = col_w * self.inner_pad
        pad_y = base.height * self.inner_pad
        regions = []
        for i in range(n):
            left = base.left + col_w * i + pad_x
            regions.append(Region(
                int(left), int(base.top + pad_y),
                int(col_w - 2 * pad_x), int(base.height - 2 * pad_y)))
        return regions

    def hole_regions(self) -> list[Region]:
        return self._split_columns(self.hole, self.num_hole)

    def board_regions(self) -> list[Region]:
        return self._split_columns(self.board, self.num_board)

    # ---- 存 / 讀 ----
    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str) -> "TableLayout":
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return cls(**data)


def extract_card_images(full_image, layout: TableLayout,
                        only_filled: bool = False):
    """從整張截圖中裁出各張牌的子圖。

    full_image 必須是「以 table 左上角為原點」的截圖（即截 table_region 得到的圖），
    回傳 (hole_imgs, board_imgs)，每個元素是一張牌的 BGR 子圖。
    """
    tx, ty = layout.table[0], layout.table[1]

    def crop_abs(r: Region):
        # 子區域是絕對螢幕座標，要減掉 table 原點換成圖內座標
        x0 = r.left - tx
        y0 = r.top - ty
        return full_image[y0:y0 + r.height, x0:x0 + r.width].copy()

    hole_imgs = [crop_abs(r) for r in layout.hole_regions()]
    board_imgs = [crop_abs(r) for r in layout.board_regions()]
    return hole_imgs, board_imgs
