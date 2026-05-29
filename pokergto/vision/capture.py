"""螢幕截取：用 mss 擷取整個螢幕或指定區域，回傳 OpenCV 可用的 BGR 影像。

mss 跨平台、速度快，足以做即時牌局擷取（可達數十 FPS）。
macOS 首次截圖需在「系統設定 → 隱私權與安全性 → 螢幕錄製」授權執行的終端機 / Python。
"""

from dataclasses import dataclass

import numpy as np

try:
    import mss
except ImportError:  # pragma: no cover
    mss = None


@dataclass
class Region:
    """螢幕上的一塊矩形區域（絕對座標，像素）。"""
    left: int
    top: int
    width: int
    height: int

    def as_dict(self) -> dict:
        return {"left": self.left, "top": self.top,
                "width": self.width, "height": self.height}

    def to_list(self) -> list[int]:
        return [self.left, self.top, self.width, self.height]

    @classmethod
    def from_list(cls, v) -> "Region":
        return cls(int(v[0]), int(v[1]), int(v[2]), int(v[3]))


class ScreenCapture:
    """封裝 mss，提供截圖功能。"""

    def __init__(self):
        if mss is None:
            raise RuntimeError("未安裝 mss，請執行 pip install mss")
        self._sct = mss.mss()

    def list_monitors(self) -> list[dict]:
        """回傳所有螢幕資訊；索引 0 是全部螢幕的聯集，1 起為各別螢幕。"""
        return self._sct.monitors

    def grab(self, region: Region | dict | None = None) -> np.ndarray:
        """截取指定區域（None = 主螢幕全螢幕），回傳 BGR 的 numpy 陣列。"""
        if region is None:
            mon = self._sct.monitors[1]   # 主螢幕
        elif isinstance(region, Region):
            mon = region.as_dict()
        else:
            mon = region
        shot = self._sct.grab(mon)
        # mss 回傳 BGRA，轉成 OpenCV 慣用的 BGR
        arr = np.asarray(shot)            # (h, w, 4) BGRA
        return arr[:, :, :3].copy()

    def grab_rgb(self, region: Region | dict | None = None) -> np.ndarray:
        """同 grab 但回傳 RGB（給 Qt / PIL 顯示用）。"""
        bgr = self.grab(region)
        return bgr[:, :, ::-1].copy()

    def monitor_size(self, index: int = 1) -> tuple[int, int]:
        m = self._sct.monitors[index]
        return m["width"], m["height"]

    def close(self):
        try:
            self._sct.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def crop(image: np.ndarray, region: Region) -> np.ndarray:
    """從已截取的大圖裡裁出一塊（相對該圖的座標）。"""
    return image[region.top:region.top + region.height,
                 region.left:region.left + region.width].copy()
