"""自訂圖形元件：全部用點選操作，不需打字。

  paint_card  — 共用的卡牌繪製
  CardSlot    — 單一卡槽（英雄底牌 / 公牌位），可點選、可清除
  DeckPicker  — 52 張可點卡片網格，已用牌變灰
  CardBoard   — 底牌 + 公牌卡槽集合，管理「作用中卡槽」與自動跳格
  PokerTable  — 手繪牌桌，6 座位可點選位置
  RangeMatrix — 13×13 起手牌矩陣
  Stepper / Segmented — 無打字的數值 / 選項控制
"""

from PySide6 import QtWidgets, QtCore, QtGui

from .theme import C, SUIT_COLOR, SUIT_GLYPH
from ..cards import RANKS, SUITS, card_rank, card_suit, make_card

Qt = QtCore.Qt
Signal = QtCore.Signal


def _rank_text(r: int, long=False) -> str:
    return "10" if (RANKS[r] == "T" and long) else RANKS[r]


def paint_card(p: QtGui.QPainter, rect: QtCore.QRectF, card: int,
               *, mini=False, dim=False):
    """在 rect 畫一張牌（深色卡片 + 花色亮色點數）。"""
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    radius = 5.0 if mini else 9.0
    s = SUITS[card_suit(card)]
    r = card_rank(card)
    sc = QtGui.QColor(SUIT_COLOR[s]) if not dim else QtGui.QColor(C.TEXT_MUTE)

    # 底 + 花色微染
    p.setPen(Qt.NoPen)
    p.setBrush(QtGui.QColor(C.ELEVATED if not dim else C.SURFACE))
    p.drawRoundedRect(rect, radius, radius)
    if not dim:
        tint = QtGui.QColor(sc); tint.setAlpha(26)
        p.setBrush(tint); p.drawRoundedRect(rect, radius, radius)
    # 邊框
    pen = QtGui.QPen(sc if not dim else QtGui.QColor(C.BORDER), 1.4 if not mini else 1.0)
    p.setPen(pen); p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rect.adjusted(0.7, 0.7, -0.7, -0.7), radius, radius)

    p.setPen(sc)
    if mini:
        f = QtGui.QFont("DIN Alternate", max(8, int(rect.height() * 0.40)))
        f.setBold(True); p.setFont(f)
        p.drawText(rect.adjusted(0, -rect.height() * 0.06, 0, 0),
                   Qt.AlignCenter, _rank_text(r))
    else:
        fr = QtGui.QFont("DIN Alternate", max(12, int(rect.height() * 0.30)))
        fr.setBold(True); p.setFont(fr)
        p.drawText(rect.adjusted(rect.width() * 0.12, rect.height() * 0.05, 0, 0),
                   Qt.AlignLeft | Qt.AlignTop, _rank_text(r, long=True))
        fs = QtGui.QFont("Arial", max(14, int(rect.height() * 0.36)))
        p.setFont(fs)
        p.drawText(rect.adjusted(0, rect.height() * 0.10, -rect.width() * 0.10, 0),
                   Qt.AlignRight | Qt.AlignBottom, SUIT_GLYPH[s])


class CardSlot(QtWidgets.QWidget):
    """單一卡槽：空槽顯示虛線框，填牌顯示牌面；點選發出 clicked(self)。"""
    clicked = Signal(object)

    def __init__(self, w=62, h=88):
        super().__init__()
        self._card = None
        self._active = False
        self.setFixedSize(w, h)
        self.setCursor(Qt.PointingHandCursor)

    def card(self):
        return self._card

    def setCard(self, card):
        self._card = card; self.update()

    def setActive(self, on):
        self._active = on; self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        rect = QtCore.QRectF(2, 2, self.width() - 4, self.height() - 4)
        if self._card is None:
            p.setPen(QtGui.QPen(QtGui.QColor(C.ACCENT if self._active else C.BORDER_HI),
                                1.6, Qt.DashLine))
            p.setBrush(QtGui.QColor(C.ACCENT_SOFT if self._active else C.SURFACE))
            p.drawRoundedRect(rect, 9, 9)
            p.setPen(QtGui.QColor(C.ACCENT if self._active else C.TEXT_MUTE))
            p.setFont(QtGui.QFont("PingFang TC", 22))
            p.drawText(rect, Qt.AlignCenter, "+")
        else:
            paint_card(p, rect, self._card)
        if self._active:
            p.setPen(QtGui.QPen(QtGui.QColor(C.ACCENT), 2.2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), 10, 10)

    def mousePressEvent(self, e):
        self.clicked.emit(self)


class DeckPicker(QtWidgets.QWidget):
    """52 張可點卡片網格（4 花色 × 13 點數）。已用牌變灰不可選。"""
    cardPicked = Signal(int)

    ROWS = "shdc"          # 由上到下的花色
    def __init__(self):
        super().__init__()
        self._used = set()
        self._hover = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(150)
        self.setCursor(Qt.PointingHandCursor)

    def setUsed(self, used):
        self._used = set(used); self.update()

    def _geometry(self):
        gap = 4
        cols, rows = 13, 4
        cw = (self.width() - gap * (cols + 1)) / cols
        ch = (self.height() - gap * (rows + 1)) / rows
        return gap, cw, ch

    def _card_at(self, pos):
        gap, cw, ch = self._geometry()
        for ri, s in enumerate(self.ROWS):
            for ci in range(13):
                x = gap + ci * (cw + gap)
                y = gap + ri * (ch + gap)
                if QtCore.QRectF(x, y, cw, ch).contains(pos):
                    r = 12 - ci      # A(12) 在最左
                    return make_card(r, SUITS.index(s))
        return -1

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        gap, cw, ch = self._geometry()
        for ri, s in enumerate(self.ROWS):
            for ci in range(13):
                r = 12 - ci
                card = make_card(r, SUITS.index(s))
                x = gap + ci * (cw + gap)
                y = gap + ri * (ch + gap)
                rect = QtCore.QRectF(x, y, cw, ch)
                dim = card in self._used
                paint_card(p, rect, card, mini=True, dim=dim)
                if card == self._hover and not dim:
                    p.setPen(QtGui.QPen(QtGui.QColor(C.ACCENT), 1.8))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(rect, 5, 5)

    def mouseMoveEvent(self, e):
        c = self._card_at(e.position())
        if c != self._hover:
            self._hover = c; self.update()

    def leaveEvent(self, _):
        self._hover = -1; self.update()

    def mousePressEvent(self, e):
        c = self._card_at(e.position())
        if c >= 0 and c not in self._used:
            self.cardPicked.emit(c)


class CardBoard(QtWidgets.QWidget):
    """底牌(2) + 公牌(5) 卡槽，管理作用中卡槽與自動跳格。"""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._active = 0
        self.hero_slots = [CardSlot(66, 94) for _ in range(2)]
        self.board_slots = [CardSlot(60, 86) for _ in range(5)]
        self._all = self.hero_slots + self.board_slots
        for i, sl in enumerate(self._all):
            sl.clicked.connect(lambda s, idx=i: self._on_slot(idx))
        self._build()
        self._set_active(0)

    def _build(self):
        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0); root.setSpacing(18)

        def group(title, slots, gap=8):
            box = QtWidgets.QVBoxLayout(); box.setSpacing(6)
            lbl = QtWidgets.QLabel(title)
            lbl.setFont(QtGui.QFont("DIN Alternate", 11))
            lbl.setStyleSheet(f"color:{C.TEXT_DIM}; letter-spacing:1px;")
            row = QtWidgets.QHBoxLayout(); row.setSpacing(gap)
            for s in slots:
                row.addWidget(s)
            box.addWidget(lbl); box.addLayout(row)
            w = QtWidgets.QWidget(); w.setLayout(box)
            return w

        root.addWidget(group("我的底牌 HOLE", self.hero_slots))
        sep = QtWidgets.QFrame(); sep.setFrameShape(QtWidgets.QFrame.VLine)
        sep.setStyleSheet(f"color:{C.BORDER};")
        root.addWidget(sep)
        root.addWidget(group("公牌 BOARD", self.board_slots, gap=6))
        root.addStretch(1)

    def _set_active(self, idx):
        self._active = idx
        for i, s in enumerate(self._all):
            s.setActive(i == idx)

    def _next_empty(self):
        for i, s in enumerate(self._all):
            if s.card() is None:
                return i
        return -1

    def _on_slot(self, idx):
        s = self._all[idx]
        if s.card() is not None:
            s.setCard(None)          # 點已填的槽 -> 清除
        self._set_active(idx)
        self.changed.emit()

    def place(self, card):
        """把牌放進作用中卡槽，然後跳到下一個空槽。"""
        self._all[self._active].setCard(card)
        nxt = self._next_empty()
        self._set_active(nxt if nxt >= 0 else self._active)
        self.changed.emit()

    def clear_all(self):
        for s in self._all:
            s.setCard(None)
        self._set_active(0)
        self.changed.emit()

    def hero_cards(self):
        return [s.card() for s in self.hero_slots if s.card() is not None]

    def board_cards(self):
        return [s.card() for s in self.board_slots if s.card() is not None]

    def used_cards(self):
        return {s.card() for s in self._all if s.card() is not None}

    def set_cards(self, hole, board):
        """供視覺辨識灌入（hole/board 為整數牌 list）。"""
        for s in self._all:
            s.setCard(None)
        for sl, c in zip(self.hero_slots, hole):
            sl.setCard(c)
        for sl, c in zip(self.board_slots, board):
            sl.setCard(c)
        nxt = self._next_empty()
        self._set_active(nxt if nxt >= 0 else 0)
        self.changed.emit()


# ---------------------------------------------------------------------------
# 撲克桌：點座位選位置
# ---------------------------------------------------------------------------
class PokerTable(QtWidgets.QWidget):
    positionChanged = Signal(str)

    POSITIONS = ["UTG", "MP", "CO", "BTN", "SB", "BB"]
    # 6 個座位的中心（佔元件寬高的比例）
    SEATS = [(0.50, 0.90), (0.13, 0.62), (0.13, 0.22),
             (0.87, 0.22), (0.87, 0.62), (0.50, 0.07)]

    def __init__(self):
        super().__init__()
        self._pos = "BTN"
        self._pot = 1.5
        self._stack = 100.0
        self._board = []
        self._hole = []
        self._opp = 1
        self.setMinimumSize(420, 248)
        self.setCursor(Qt.PointingHandCursor)
        self._seat_rects = []

    def setState(self, position=None, pot=None, stack=None, board=None, hole=None, opp=None):
        if position is not None: self._pos = position
        if pot is not None: self._pot = pot
        if stack is not None: self._stack = stack
        if board is not None: self._board = board
        if hole is not None: self._hole = hole
        if opp is not None: self._opp = opp
        self.update()

    def _seat_center(self, i):
        return QtCore.QPointF(self.SEATS[i][0] * self.width(),
                              self.SEATS[i][1] * self.height())

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        W, H = self.width(), self.height()
        # 桌面橢圓（外圈 rail + 內圈氈面）
        margin_x, margin_y = W * 0.13, H * 0.16
        outer = QtCore.QRectF(margin_x - 10, margin_y - 10,
                              W - 2 * margin_x + 20, H - 2 * margin_y + 20)
        inner = QtCore.QRectF(margin_x, margin_y, W - 2 * margin_x, H - 2 * margin_y)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(C.RAIL))
        p.drawRoundedRect(outer, outer.height() / 2, outer.height() / 2)
        grad = QtGui.QRadialGradient(inner.center(), inner.width() / 2)
        grad.setColorAt(0, QtGui.QColor(C.FELT))
        grad.setColorAt(1, QtGui.QColor(C.FELT_DARK))
        p.setBrush(grad)
        p.drawRoundedRect(inner, inner.height() / 2, inner.height() / 2)

        # 底池
        p.setPen(QtGui.QColor(C.TEXT))
        p.setFont(QtGui.QFont("DIN Alternate", 13, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(0, inner.top() + inner.height() * 0.20, W, 22),
                   Qt.AlignHCenter, f"POT  {self._pot:.1f} bb")

        # 公牌（桌面中央）
        n = len(self._board)
        cw, ch = 40, 56
        total = max(n, 1) * (cw + 6) - 6
        bx = (W - total) / 2
        by = inner.center().y() - ch / 2 + 6
        for i, c in enumerate(self._board):
            paint_card(p, QtCore.QRectF(bx + i * (cw + 6), by, cw, ch), c)

        # 座位
        self._seat_rects = []
        for i, pos in enumerate(self.POSITIONS):
            ctr = self._seat_center(i)
            sw, sh = 84, 46
            rect = QtCore.QRectF(ctr.x() - sw / 2, ctr.y() - sh / 2, sw, sh)
            self._seat_rects.append((rect, pos))
            is_hero = pos == self._pos
            p.setPen(QtGui.QPen(QtGui.QColor(C.ACCENT), 2) if is_hero
                     else QtGui.QPen(QtGui.QColor(C.BORDER_HI), 1))
            p.setBrush(QtGui.QColor(C.ACCENT_SOFT if is_hero else C.ELEVATED))
            p.drawRoundedRect(rect, 8, 8)
            # 位置名
            p.setPen(QtGui.QColor(C.ACCENT if is_hero else C.TEXT))
            p.setFont(QtGui.QFont("DIN Alternate", 13, QtGui.QFont.Bold))
            p.drawText(QtCore.QRectF(rect.left(), rect.top() + 4, rect.width(), 18),
                       Qt.AlignHCenter, pos)
            # 籌碼 / YOU
            p.setPen(QtGui.QColor(C.ACCENT if is_hero else C.TEXT_DIM))
            p.setFont(QtGui.QFont("DIN Alternate", 10))
            sub = "● YOU" if is_hero else f"{self._stack:.0f} bb"
            p.drawText(QtCore.QRectF(rect.left(), rect.bottom() - 18, rect.width(), 16),
                       Qt.AlignHCenter, sub)
            # 英雄座位旁畫底牌
            if is_hero and self._hole:
                hx = ctr.x() - (len(self._hole) * 30) / 2
                hy = rect.top() - 46
                for k, c in enumerate(self._hole):
                    paint_card(p, QtCore.QRectF(hx + k * 30, hy, 26, 38), c, mini=True)

        # 莊家按鈕（BTN 座位旁）
        btn_i = self.POSITIONS.index("BTN")
        bc = self._seat_center(btn_i)
        p.setBrush(QtGui.QColor(C.TEXT)); p.setPen(Qt.NoPen)
        p.drawEllipse(QtCore.QPointF(bc.x() - 50, bc.y()), 11, 11)
        p.setPen(QtGui.QColor(C.BG)); p.setFont(QtGui.QFont("DIN Alternate", 10, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(bc.x() - 61, bc.y() - 9, 22, 18), Qt.AlignCenter, "D")

    def mousePressEvent(self, e):
        for rect, pos in self._seat_rects:
            if rect.contains(e.position()):
                if pos != self._pos:
                    self._pos = pos; self.update()
                    self.positionChanged.emit(pos)
                return


# ---------------------------------------------------------------------------
# 13×13 起手牌矩陣
# ---------------------------------------------------------------------------
class RangeMatrix(QtWidgets.QWidget):
    ORDER = "AKQJT98765432"

    def __init__(self):
        super().__init__()
        self._active = set()      # 在範圍內的牌型代號
        self._color = C.ACCENT
        self._hero = None         # 標示英雄手牌代號
        self.setMinimumSize(220, 188)

    def setData(self, active: set, hero_class=None, color=C.ACCENT):
        self._active = set(active or [])
        self._hero = hero_class
        self._color = color
        self.update()

    def _cell_label(self, i, j):
        hi, lo = self.ORDER[min(i, j)], self.ORDER[max(i, j)]
        if i == j:
            return hi + hi
        return f"{hi}{lo}{'s' if i < j else 'o'}"

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        n = 13
        gap = 2
        cw = (self.width() - gap * (n + 1)) / n
        ch = (self.height() - gap * (n + 1)) / n
        base = QtGui.QColor(self._color)
        for i in range(n):
            for j in range(n):
                lbl = self._cell_label(i, j)
                x = gap + j * (cw + gap)
                y = gap + i * (ch + gap)
                rect = QtCore.QRectF(x, y, cw, ch)
                inrange = lbl in self._active
                if inrange:
                    c = QtGui.QColor(base);
                    p.setBrush(c)
                else:
                    p.setBrush(QtGui.QColor(C.HEAT_LOW))
                p.setPen(Qt.NoPen)
                p.drawRoundedRect(rect, 3, 3)
                # 英雄手牌外框
                if lbl == self._hero:
                    p.setPen(QtGui.QPen(QtGui.QColor(C.TEXT), 2)); p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 3, 3)
                # 文字
                p.setPen(QtGui.QColor(C.BG if inrange else C.TEXT_MUTE))
                p.setFont(QtGui.QFont("DIN Alternate", max(7, int(min(cw, ch) * 0.36))))
                p.drawText(rect, Qt.AlignCenter, lbl)


# ---------------------------------------------------------------------------
# 無打字數值 / 選項控制
# ---------------------------------------------------------------------------
class Stepper(QtWidgets.QWidget):
    """[−] 數值 [＋] 整數步進器。"""
    valueChanged = Signal(int)

    def __init__(self, value=1, lo=1, hi=8, suffix=""):
        super().__init__()
        self._v, self._lo, self._hi, self._sfx = value, lo, hi, suffix
        row = QtWidgets.QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(6)
        self.minus = QtWidgets.QPushButton("−"); self.plus = QtWidgets.QPushButton("＋")
        for b in (self.minus, self.plus):
            b.setFixedSize(32, 30)
        self.lbl = QtWidgets.QLabel(); self.lbl.setAlignment(Qt.AlignCenter)
        self.lbl.setFont(QtGui.QFont("DIN Alternate", 15, QtGui.QFont.Bold))
        self.lbl.setMinimumWidth(54)
        self.minus.clicked.connect(lambda: self._set(self._v - 1))
        self.plus.clicked.connect(lambda: self._set(self._v + 1))
        row.addWidget(self.minus); row.addWidget(self.lbl); row.addWidget(self.plus)
        self._refresh()

    def _set(self, v):
        v = max(self._lo, min(self._hi, v))
        if v != self._v:
            self._v = v; self._refresh(); self.valueChanged.emit(v)

    def _refresh(self):
        self.lbl.setText(f"{self._v}{self._sfx}")

    def value(self):
        return self._v


class Segmented(QtWidgets.QWidget):
    """一排互斥切換按鈕，回傳選中項的 data。"""
    selected = Signal(object)

    def __init__(self, items, current=0):
        super().__init__()
        row = QtWidgets.QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(4)
        self._group = QtWidgets.QButtonGroup(self); self._group.setExclusive(True)
        self._data = []
        for idx, (label, data) in enumerate(items):
            b = QtWidgets.QPushButton(label); b.setObjectName("seg"); b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self._group.addButton(b, idx); self._data.append(data)
            row.addWidget(b)
            if idx == current:
                b.setChecked(True)
        self._group.idClicked.connect(lambda i: self.selected.emit(self._data[i]))

    def current(self):
        return self._data[self._group.checkedId()]


class LabeledSlider(QtWidgets.QWidget):
    """滑桿 + DIN 數值顯示（無打字）。內部以 0.5 為刻度。"""
    valueChanged = Signal(float)

    def __init__(self, lo, hi, value, suffix=" bb", step=0.5):
        super().__init__()
        self._step = step; self._sfx = suffix
        row = QtWidgets.QHBoxLayout(self); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(10)
        self.slider = QtWidgets.QSlider(Qt.Horizontal)
        self.slider.setRange(int(lo / step), int(hi / step))
        self.slider.setValue(int(value / step))
        self.val = QtWidgets.QLabel(); self.val.setFont(QtGui.QFont("DIN Alternate", 13, QtGui.QFont.Bold))
        self.val.setMinimumWidth(64); self.val.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.slider.valueChanged.connect(self._on)
        row.addWidget(self.slider, 1); row.addWidget(self.val)
        self._refresh()

    def _on(self, _):
        self._refresh(); self.valueChanged.emit(self.value())

    def value(self):
        return self.slider.value() * self._step

    def setValue(self, v):
        self.slider.setValue(int(v / self._step))

    def _refresh(self):
        self.val.setText(f"{self.value():.1f}{self._sfx}")
