"""設計系統：配色 token、字體、全域 QSS 樣式。

美學方向 ——「職業解算終端機 Pro Solver Terminal」：
  深炭黑底、撲克氈綠強調色、四色花色色碼、技術感數字字體。
  追求高密度資料下的清晰層次，而非通用 AI 介面。

字體系統（皆為 macOS 內建，避開通用的 Arial/Inter）：
  Futura       — 招牌字 / Logo（幾何、果斷）
  DIN Alternate— 數字 / 標籤 / 籌碼（工業、技術感）
  PingFang TC  — 中英內文（乾淨現代、中英兼容）
  Menlo        — 等寬資料
"""

from PySide6 import QtGui


class C:
    """色彩 token。"""
    BG          = "#0d1014"   # 最底
    SURFACE     = "#161b22"   # 面板
    ELEVATED    = "#1c232d"   # 突起面板 / 輸入
    HOVER       = "#222b36"
    BORDER      = "#2a323d"
    BORDER_HI   = "#3a4452"

    TEXT        = "#e6edf3"
    TEXT_DIM    = "#8b97a6"
    TEXT_MUTE   = "#5b6675"

    ACCENT      = "#2dd4a7"   # 訊號氈綠
    ACCENT_DIM  = "#1a9c79"
    ACCENT_SOFT = "#15312b"

    FELT        = "#1f6b4a"   # 牌桌氈面
    FELT_DARK   = "#123a28"
    RAIL        = "#0a2418"

    # 四色花色
    SPADE   = "#e6edf3"
    HEART   = "#ff5d6c"
    DIAMOND = "#3da5ff"
    CLUB    = "#46d17f"

    # 行動色（侵略性遞增）
    FOLD  = "#6b7585"
    CHECK = "#3da5ff"
    CALL  = "#2dd4a7"
    BET   = "#46d17f"
    RAISE = "#f5a623"
    JAM   = "#ff5d6c"

    # 範圍矩陣熱度
    HEAT_LOW  = "#1c232d"
    HEAT_MID  = "#2a7d5a"
    HEAT_HIGH = "#46d17f"


SUIT_COLOR = {"s": C.SPADE, "h": C.HEART, "d": C.DIAMOND, "c": C.CLUB}
SUIT_GLYPH = {"s": "♠", "h": "♥", "d": "♦", "c": "♣"}
ACTION_COLOR = {"fold": C.FOLD, "check": C.CHECK, "call": C.CALL,
                "bet": C.BET, "raise": C.RAISE, "jam": C.JAM}
ACTION_LABEL = {"fold": "棄牌", "check": "過牌", "call": "跟注",
                "bet": "下注", "raise": "加注", "jam": "全下"}


def font(role: str = "body", size: int = 13, weight=QtGui.QFont.Normal) -> QtGui.QFont:
    family = {
        "display": "Futura",
        "num": "DIN Alternate",
        "body": "PingFang TC",
        "mono": "Menlo",
    }.get(role, "PingFang TC")
    f = QtGui.QFont(family, size)
    f.setWeight(weight)
    return f


def apply_font(widget, role="body", size=13, weight=QtGui.QFont.Normal):
    widget.setFont(font(role, size, weight))
    return widget


STYLESHEET = f"""
* {{
    color: {C.TEXT};
    font-family: "PingFang TC", "Avenir Next", sans-serif;
    font-size: 13px;
}}
QMainWindow, QWidget#root {{ background: {C.BG}; }}
QWidget {{ background: transparent; }}

QGroupBox {{
    background: {C.SURFACE};
    border: 1px solid {C.BORDER};
    border-radius: 10px;
    margin-top: 16px;
    padding: 14px 12px 12px 12px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 14px; top: 2px;
    color: {C.ACCENT};
    font-family: "DIN Alternate";
    font-size: 12px;
    letter-spacing: 1px;
}}

QLabel {{ background: transparent; }}

QPushButton {{
    background: {C.ELEVATED};
    border: 1px solid {C.BORDER};
    border-radius: 8px;
    padding: 8px 12px;
    color: {C.TEXT};
}}
QPushButton:hover {{ background: {C.HOVER}; border-color: {C.BORDER_HI}; }}
QPushButton:pressed {{ background: {C.SURFACE}; }}
QPushButton:disabled {{ color: {C.TEXT_MUTE}; background: {C.SURFACE}; }}
QPushButton#primary {{
    background: {C.ACCENT}; color: {C.BG};
    border: none; font-weight: 700;
}}
QPushButton#primary:hover {{ background: #3ee6b8; }}

/* segmented / toggle 按鈕 */
QPushButton#seg {{
    background: {C.ELEVATED}; border: 1px solid {C.BORDER};
    border-radius: 7px; padding: 7px 10px; color: {C.TEXT_DIM};
}}
QPushButton#seg:checked {{
    background: {C.ACCENT_SOFT}; border-color: {C.ACCENT};
    color: {C.ACCENT}; font-weight: 600;
}}

QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit, QTextEdit {{
    background: {C.ELEVATED};
    border: 1px solid {C.BORDER};
    border-radius: 7px;
    padding: 6px 8px;
    selection-background-color: {C.ACCENT_DIM};
}}
QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {{
    border-color: {C.ACCENT};
}}
QComboBox QAbstractItemView {{
    background: {C.ELEVATED}; border: 1px solid {C.BORDER_HI};
    selection-background-color: {C.ACCENT_DIM};
}}

QSlider::groove:horizontal {{
    height: 5px; background: {C.BORDER}; border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: {C.ACCENT}; border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: {C.TEXT}; width: 16px; height: 16px;
    margin: -6px 0; border-radius: 8px;
}}
QSlider::handle:horizontal:hover {{ background: {C.ACCENT}; }}

QProgressBar {{
    border: none; border-radius: 7px; height: 22px;
    background: {C.ELEVATED}; text-align: center;
    font-family: "DIN Alternate"; color: {C.TEXT};
}}
QProgressBar::chunk {{ background: {C.ACCENT}; border-radius: 7px; }}

QTabWidget::pane {{ border: none; background: {C.BG}; }}
QTabBar::tab {{
    background: transparent; color: {C.TEXT_DIM};
    padding: 10px 20px; margin-right: 4px;
    border-bottom: 2px solid transparent;
    font-family: "DIN Alternate"; font-size: 14px;
}}
QTabBar::tab:selected {{
    color: {C.ACCENT}; border-bottom: 2px solid {C.ACCENT};
}}
QTabBar::tab:hover {{ color: {C.TEXT}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {C.BORDER_HI}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {C.TEXT_MUTE}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {C.BORDER_HI}; border-radius: 5px; min-width: 30px; }}

QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{
    width: 18px; height: 18px; border-radius: 5px;
    border: 1px solid {C.BORDER_HI}; background: {C.ELEVATED};
}}
QCheckBox::indicator:checked {{ background: {C.ACCENT}; border-color: {C.ACCENT}; }}

QToolTip {{
    background: {C.ELEVATED}; color: {C.TEXT};
    border: 1px solid {C.BORDER_HI}; border-radius: 6px; padding: 6px;
}}
"""
