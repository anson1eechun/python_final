"""主視窗（PySide6）—— 全圖形化、即時更新的德州撲克 GTO 解算器。

設計：職業解算終端機風格（見 theme.py）。操作完全用點選，不需打字。
三個分頁：
  1. GTO 解算器：點牌桌選位置、點卡片選牌、拉滑桿設參數，即時顯示建議與範圍矩陣。
  2. 螢幕辨識：框選牌桌、擷取畫面辨識牌、自動更新、可訓練模板，辨識結果直接灌入解算器。
  3. GTO 教學：CFR 求解 Kuhn poker。
"""

import os
import random

import numpy as np
from PySide6 import QtWidgets, QtCore, QtGui

from ..cards import parse_cards, parse_card, card_to_str, RANKS, SUITS, card_rank, card_suit
from ..advisor import GameState, recommend
from .. import preflop as pf
from .. import cfr
from ..vision.calibration import TableLayout, extract_card_images
from ..vision.recognizer import CardRecognizer
from ..vision import synth
from .overlay import RegionSelector
from .theme import (C, STYLESHEET, ACTION_COLOR, ACTION_LABEL, font)
from .widgets import (CardBoard, DeckPicker, PokerTable, RangeMatrix,
                      Stepper, Segmented, LabeledSlider)

Qt = QtCore.Qt
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ASSETS = os.path.join(_ROOT, "assets")

FACING_OPTIONS = [
    ("未加注", "unopened"),
    ("加注", "raise"),
    ("3bet", "3bet"),
    ("下注", "bet"),
    ("全下", "allin"),
]
ACTION_EN = {"fold": "FOLD", "check": "CHECK", "call": "CALL",
             "bet": "BET", "raise": "RAISE", "jam": "ALL-IN"}


def bgr_to_pixmap(bgr, max_w=None):
    if bgr is None or bgr.size == 0:
        return QtGui.QPixmap()
    rgb = np.ascontiguousarray(bgr[:, :, ::-1])
    h, w = rgb.shape[:2]
    img = QtGui.QImage(rgb.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
    pm = QtGui.QPixmap.fromImage(img)
    if max_w and w > max_w:
        pm = pm.scaledToWidth(max_w, Qt.SmoothTransformation)
    return pm


# ===========================================================================
# 背景計算 worker（避免即時更新時卡 UI）
# ===========================================================================
class AdvisorWorker(QtCore.QThread):
    done = QtCore.Signal(object, object)   # (state, recommendation)

    def __init__(self, state, iters):
        super().__init__()
        self.state = state; self.iters = iters

    def run(self):
        try:
            rec = recommend(self.state, iters=self.iters)
            self.done.emit(self.state, rec)
        except Exception:
            self.done.emit(self.state, None)


class CfrWorker(QtCore.QThread):
    done = QtCore.Signal(dict)

    def __init__(self, iters):
        super().__init__(); self.iters = iters

    def run(self):
        self.done.emit(cfr.demo(self.iters))


# ===========================================================================
# 建議面板
# ===========================================================================
class RecommendationPanel(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        v = QtWidgets.QVBoxLayout(self); v.setSpacing(10); v.setContentsMargins(0, 0, 0, 0)

        self.chip = QtWidgets.QLabel("選擇底牌以開始")
        self.chip.setAlignment(Qt.AlignCenter)
        self.chip.setFixedHeight(78)
        self._chip_style("#2b2f36")

        self.mix = QtWidgets.QLabel(""); self.mix.setAlignment(Qt.AlignCenter)
        self.mix.setStyleSheet(f"color:{C.RAISE};")

        eqrow = QtWidgets.QHBoxLayout()
        self.eq_bar = QtWidgets.QProgressBar(); self.eq_bar.setRange(0, 100); self.eq_bar.setValue(0)
        self.eq_bar.setFormat("%p%")
        self.eq_cap = QtWidgets.QLabel("勝率"); self.eq_cap.setFont(font("num", 11))
        self.eq_cap.setStyleSheet(f"color:{C.TEXT_DIM};")
        eqrow.addWidget(self.eq_cap); eqrow.addWidget(self.eq_bar, 1)

        self.hand = QtWidgets.QLabel("—"); self.hand.setStyleSheet(f"color:{C.TEXT_DIM};")

        self.reasons = QtWidgets.QLabel(""); self.reasons.setWordWrap(True)
        self.reasons.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.reasons.setStyleSheet(f"color:{C.TEXT_DIM}; font-size:12px;")
        self.reasons.setMinimumHeight(78)

        v.addWidget(self.chip); v.addWidget(self.mix)
        v.addLayout(eqrow); v.addWidget(self.hand)
        v.addWidget(self.reasons, 1)

    def _chip_style(self, color, text_color="white"):
        self.chip.setStyleSheet(
            f"background:{color}; color:{text_color}; border-radius:12px;"
            f"font-family:'DIN Alternate'; font-size:30px; font-weight:800;")

    def show_placeholder(self, text):
        self.chip.setText(text); self._chip_style(C.ELEVATED, C.TEXT_DIM)
        self.mix.setText(""); self.eq_bar.setValue(0)
        self.hand.setText("—"); self.reasons.setText("")

    def show_rec(self, rec):
        color = ACTION_COLOR.get(rec.action, C.ELEVATED)
        en = ACTION_EN.get(rec.action, "")
        size = f"  {rec.size_bb:.1f}bb" if (rec.size_bb and rec.action in ("bet", "raise", "jam", "call")) else ""
        self.chip.setText(f"{ACTION_LABEL.get(rec.action, rec.action)} {en}{size}")
        self._chip_style(color, C.BG if rec.action in ("call", "bet", "check") else "white")
        self.mix.setText(("◆ " + rec.mix) if rec.mix else "")
        self.eq_bar.setValue(int(round(rec.equity * 100)))
        # 依勝率調整勝率條顏色
        ec = C.JAM if rec.equity < 0.33 else (C.RAISE if rec.equity < 0.5 else C.ACCENT)
        self.eq_bar.setStyleSheet(f"QProgressBar::chunk{{background:{ec};border-radius:7px;}}")
        self.hand.setText(f"成牌  {rec.hand_desc}　·　信心 {rec.confidence}")
        self.reasons.setText("\n".join(f"·  {r}" for r in rec.reasons))


# ===========================================================================
# 分頁 1：GTO 解算器
# ===========================================================================
class SolverTab(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self._last_rec = None
        self._worker = None
        self._pending = False
        self._iters = 10000
        self._build()
        self._debounce = QtCore.QTimer(self); self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self._launch)
        self._sync_table(); self._update_matrix(); self.schedule()

    def _build(self):
        root = QtWidgets.QHBoxLayout(self); root.setContentsMargins(16, 16, 16, 16); root.setSpacing(16)

        # ===== 左欄：牌桌 + 卡槽 + 選牌器 =====
        left = QtWidgets.QVBoxLayout(); left.setSpacing(14)
        self.table = PokerTable(); self.table.setMinimumHeight(300); self.table.setMaximumHeight(380)
        self.table.positionChanged.connect(self._on_position)
        left.addWidget(self.table, 2)

        self.board = CardBoard()
        self.board.changed.connect(self._on_cards)
        board_wrap = self._panel("牌局 BOARD & HOLE", self.board)
        left.addWidget(board_wrap)

        self.picker = DeckPicker(); self.picker.setMinimumHeight(150)
        self.picker.cardPicked.connect(self.board.place)
        clear_btn = QtWidgets.QPushButton("✕ 清空全部牌")
        clear_btn.clicked.connect(self.board.clear_all)
        pick_box = QtWidgets.QVBoxLayout(); pick_box.setSpacing(8)
        pick_box.addWidget(self.picker); pick_box.addWidget(clear_btn)
        pick_w = QtWidgets.QWidget(); pick_w.setLayout(pick_box)
        left.addWidget(self._panel("點選卡片 DECK", pick_w))
        left.addStretch(1)

        left_w = QtWidgets.QWidget(); left_w.setLayout(left)
        root.addWidget(left_w, 5)

        # ===== 右欄：參數 + 建議 + 範圍矩陣 =====
        right = QtWidgets.QVBoxLayout(); right.setSpacing(14)

        # 參數
        ctrl = QtWidgets.QGridLayout(); ctrl.setVerticalSpacing(12); ctrl.setHorizontalSpacing(10)
        self.opp = Stepper(1, 1, 8)
        self.opp.valueChanged.connect(lambda *_: (self._sync_table(), self.schedule()))
        self.stack = LabeledSlider(5, 200, 100); self.stack.valueChanged.connect(lambda *_: (self._sync_table(), self.schedule()))
        self.pot = LabeledSlider(0.5, 100, 1.5); self.pot.valueChanged.connect(lambda *_: (self._sync_table(), self.schedule()))
        self.tocall = LabeledSlider(0, 100, 0); self.tocall.valueChanged.connect(lambda *_: self.schedule())
        self.facing = Segmented(FACING_OPTIONS, 0)
        self.facing.selected.connect(lambda *_: self.schedule())

        def addrow(r, label, w):
            cap = QtWidgets.QLabel(label); cap.setFont(font("num", 11))
            cap.setStyleSheet(f"color:{C.TEXT_DIM}; letter-spacing:1px;")
            ctrl.addWidget(cap, r, 0); ctrl.addWidget(w, r, 1)
        addrow(0, "對手數", self.opp)
        addrow(1, "有效籌碼", self.stack)
        addrow(2, "底池", self.pot)
        addrow(3, "需跟注", self.tocall)
        addrow(4, "面對情況", self.facing)
        ctrl_w = QtWidgets.QWidget(); ctrl_w.setLayout(ctrl)
        right.addWidget(self._panel("牌局參數 PARAMETERS", ctrl_w))

        # 建議
        self.panel = RecommendationPanel()
        right.addWidget(self._panel("GTO 建議 SOLUTION", self.panel), 1)

        # 範圍矩陣
        self.matrix = RangeMatrix(); self.matrix.setFixedHeight(206)
        self.matrix_cap = QtWidgets.QLabel("翻牌前範圍")
        self.matrix_cap.setStyleSheet(f"color:{C.TEXT_DIM}; font-size:11px;")
        mbox = QtWidgets.QVBoxLayout(); mbox.setSpacing(6)
        mbox.addWidget(self.matrix_cap); mbox.addWidget(self.matrix)
        mw = QtWidgets.QWidget(); mw.setLayout(mbox)
        right.addWidget(self._panel("起手範圍 RANGE", mw))

        right_w = QtWidgets.QWidget(); right_w.setLayout(right); right_w.setFixedWidth(440)
        root.addWidget(right_w)

    def _panel(self, title, inner):
        box = QtWidgets.QGroupBox(title)
        lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(12, 14, 12, 12)
        lay.addWidget(inner)
        return box

    # ---- 狀態同步 ----
    def _position(self):
        return self.table._pos

    def _on_position(self, pos):
        self._update_matrix(); self.schedule()

    def _on_cards(self):
        self.picker.setUsed(self.board.used_cards())
        self._sync_table(); self._update_matrix(); self.schedule()

    def _sync_table(self):
        self.table.setState(pot=self.pot.value(), stack=self.stack.value(),
                            board=self.board.board_cards(), hole=self.board.hero_cards(),
                            opp=self.opp.value())

    def _update_matrix(self):
        pos = self._position()
        hero = self.board.hero_cards()
        hero_cls = pf.hand_class(hero) if len(hero) == 2 else None
        if len(self.board.board_cards()) == 0:
            facing = self.facing.current()
            if facing in ("raise", "3bet"):
                rng = pf.range_class_set(pf.vs_open_ranges(pos)["3bet"]) | \
                      pf.range_class_set(pf.vs_open_ranges(pos)["call"])
                self.matrix_cap.setText(f"{pos} 面對加注：3bet + 跟注範圍")
                color = C.CALL
            else:
                rng = pf.range_class_set(pf.rfi_range(pos))
                self.matrix_cap.setText(f"{pos} 開牌(RFI)範圍")
                color = C.BET
            self.matrix.setData(rng, hero_cls, color)
        else:
            # 翻後：矩陣淡出，僅標示英雄手牌
            self.matrix_cap.setText("（翻牌後請看上方建議與勝率）")
            self.matrix.setData(set(), hero_cls, C.ACCENT)

    # ---- 即時計算（去抖動 + worker）----
    def build_state(self):
        hero = self.board.hero_cards()
        if len(hero) != 2:
            return None
        board = self.board.board_cards()
        if len(board) not in (0, 3, 4, 5):
            return None
        return GameState(
            hero=hero, board=board, position=self._position(),
            num_opponents=self.opp.value(), stack_bb=self.stack.value(),
            pot_bb=self.pot.value(), to_call_bb=self.tocall.value(),
            facing=self.facing.current())

    def schedule(self):
        self._debounce.start(180)

    def _launch(self):
        state = self.build_state()
        if state is None:
            need = 2 - len(self.board.hero_cards())
            if need > 0:
                self.panel.show_placeholder("請選擇底牌")
            else:
                self.panel.show_placeholder("公牌需 0/3/4/5 張")
            return
        if self._worker and self._worker.isRunning():
            self._pending = True
            return
        self._worker = AdvisorWorker(state, self._iters)
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, state, rec):
        if rec is not None:
            self._last_rec = rec
            self.panel.show_rec(rec)
        if self._pending:
            self._pending = False
            self._launch()

    # ---- 給視覺辨識灌入 ----
    def apply_cards(self, hole_strs, board_strs):
        hole = [parse_card(s) for s in hole_strs]
        board = [parse_card(s) for s in board_strs]
        self.board.set_cards(hole, board)

    def recommend_sync(self):
        state = self.build_state()
        if state is None:
            return None
        rec = recommend(state, iters=8000)
        self._last_rec = rec
        self.panel.show_rec(rec)
        return rec


# ===========================================================================
# 分頁 2：螢幕辨識
# ===========================================================================
class VisionTab(QtWidgets.QWidget):
    push_to_solver = QtCore.Signal(list, list)

    def __init__(self):
        super().__init__()
        self.layout_cfg = TableLayout()
        self.recognizer = CardRecognizer()
        self.advise_fn = None
        self._capture = None
        self._last_table = None
        self._card_labels = []
        self._learn_edits = []
        self._build()
        self._load_defaults()

    def _cap(self):
        if self._capture is None:
            from ..vision.capture import ScreenCapture
            self._capture = ScreenCapture()
        return self._capture

    def _load_defaults(self):
        d = os.path.join(ASSETS, "templates", "synthetic")
        if os.path.isdir(d):
            try:
                self.recognizer.load(d)
                self.status.setText("已載入內建合成模板 · 可直接用展示模式")
            except Exception as e:
                self.status.setText(f"載入預設模板失敗：{e}")

    def _panel(self, title, inner):
        box = QtWidgets.QGroupBox(title)
        lay = QtWidgets.QVBoxLayout(box); lay.setContentsMargins(12, 14, 12, 12)
        lay.addWidget(inner)
        return box

    def _build(self):
        root = QtWidgets.QHBoxLayout(self); root.setContentsMargins(16, 16, 16, 16); root.setSpacing(16)
        ctrl = QtWidgets.QVBoxLayout(); ctrl.setSpacing(14)

        # ① 區域
        rg = QtWidgets.QGridLayout(); rg.setHorizontalSpacing(6); rg.setVerticalSpacing(8)
        self.tx, self.ty, self.tw, self.th = (QtWidgets.QSpinBox() for _ in range(4))
        for s in (self.tx, self.ty, self.tw, self.th): s.setRange(0, 8000)
        self.tw.setValue(1000); self.th.setValue(650)
        for i, (lbl, w) in enumerate([("X", self.tx), ("Y", self.ty), ("W", self.tw), ("H", self.th)]):
            cap = QtWidgets.QLabel(lbl); cap.setFont(font("num", 11)); cap.setStyleSheet(f"color:{C.TEXT_DIM};")
            rg.addWidget(cap, 0, i * 2); rg.addWidget(w, 0, i * 2 + 1)
        self.pick_btn = QtWidgets.QPushButton("🖱  框選螢幕牌桌區域")
        self.pick_btn.clicked.connect(self._pick_region)
        rg.addWidget(self.pick_btn, 1, 0, 1, 8)
        rgw = QtWidgets.QWidget(); rgw.setLayout(rg)
        ctrl.addWidget(self._panel("① 牌桌區域 REGION", rgw))

        # ② 子區域
        sg = QtWidgets.QGridLayout(); sg.setHorizontalSpacing(6); sg.setVerticalSpacing(8)
        self.hole_spins = [self._frac(v) for v in self.layout_cfg.hole]
        self.board_spins = [self._frac(v) for v in self.layout_cfg.board]
        c1 = QtWidgets.QLabel("底牌"); c1.setStyleSheet(f"color:{C.TEXT_DIM};")
        c2 = QtWidgets.QLabel("公牌"); c2.setStyleSheet(f"color:{C.TEXT_DIM};")
        sg.addWidget(c1, 0, 0)
        for i, s in enumerate(self.hole_spins): sg.addWidget(s, 0, i + 1)
        sg.addWidget(c2, 1, 0)
        for i, s in enumerate(self.board_spins): sg.addWidget(s, 1, i + 1)
        for s in self.hole_spins + self.board_spins:
            s.valueChanged.connect(self._refresh_preview)
        sgw = QtWidgets.QWidget(); sgw.setLayout(sg)
        ctrl.addWidget(self._panel("② 子區域校準 fx,fy,fw,fh", sgw))

        # ③ 擷取
        ag = QtWidgets.QVBoxLayout(); ag.setSpacing(8)
        self.demo_chk = QtWidgets.QCheckBox("展示模式（合成牌桌，免真實客戶端）"); self.demo_chk.setChecked(True)
        self.fourcolor_chk = QtWidgets.QCheckBox("四色牌組"); self.fourcolor_chk.toggled.connect(self._set_fourcolor)
        self.grab_btn = QtWidgets.QPushButton("📸  擷取並辨識"); self.grab_btn.setObjectName("primary")
        self.grab_btn.clicked.connect(self.grab_and_recognize)
        arow = QtWidgets.QHBoxLayout()
        self.auto_chk = QtWidgets.QCheckBox("自動更新 每"); self.auto_chk.toggled.connect(self._toggle_auto)
        self.interval = QtWidgets.QDoubleSpinBox(); self.interval.setRange(0.5, 30); self.interval.setValue(2.0); self.interval.setSuffix(" 秒")
        arow.addWidget(self.auto_chk); arow.addWidget(self.interval); arow.addStretch(1)
        ag.addWidget(self.demo_chk); ag.addWidget(self.fourcolor_chk); ag.addWidget(self.grab_btn); ag.addLayout(arow)
        agw = QtWidgets.QWidget(); agw.setLayout(ag)
        ctrl.addWidget(self._panel("③ 擷取與辨識 CAPTURE", agw))

        # IO
        io = QtWidgets.QGridLayout(); io.setSpacing(6)
        for i, (txt, fn) in enumerate([("儲存版面", self._save_layout), ("載入版面", self._load_layout),
                                       ("儲存模板", self._save_tpl), ("載入模板", self._load_tpl)]):
            b = QtWidgets.QPushButton(txt); b.clicked.connect(fn); io.addWidget(b, i // 2, i % 2)
        iow = QtWidgets.QWidget(); iow.setLayout(io)
        ctrl.addWidget(self._panel("版面 / 模板 I/O", iow))
        ctrl.addStretch(1)
        ctrl_w = QtWidgets.QWidget(); ctrl_w.setLayout(ctrl); ctrl_w.setFixedWidth(430)

        # 右：預覽 + 結果 + 即時建議
        self.preview = QtWidgets.QLabel("尚未擷取")
        self.preview.setAlignment(Qt.AlignCenter); self.preview.setMinimumSize(480, 300)
        self.preview.setStyleSheet(f"background:{C.SURFACE}; border:1px solid {C.BORDER}; border-radius:10px;")

        self.cards_box = QtWidgets.QWidget()
        self.cards_layout = QtWidgets.QHBoxLayout(self.cards_box); self.cards_layout.setAlignment(Qt.AlignLeft)

        self.advice = QtWidgets.QLabel("即時建議：辨識到底牌後顯示")
        self.advice.setAlignment(Qt.AlignCenter); self.advice.setFixedHeight(56)
        self.advice.setStyleSheet(f"background:{C.ELEVATED}; color:{C.TEXT_DIM}; border-radius:10px; font-family:'DIN Alternate'; font-size:19px; font-weight:700;")
        self.advice_hint = QtWidgets.QLabel("牌局參數沿用「GTO 解算器」分頁設定")
        self.advice_hint.setAlignment(Qt.AlignCenter); self.advice_hint.setStyleSheet(f"color:{C.TEXT_MUTE}; font-size:11px;")

        self.learn_btn = QtWidgets.QPushButton("🎓  學習下方標記的牌（修正後按此建立模板）")
        self.learn_btn.clicked.connect(self._learn)
        self.send_btn = QtWidgets.QPushButton("➡  套用到解算器看完整分析"); self.send_btn.setObjectName("primary")
        self.send_btn.clicked.connect(self._send)
        self.status = QtWidgets.QLabel("就緒"); self.status.setStyleSheet(f"color:{C.TEXT_MUTE};")

        right = QtWidgets.QVBoxLayout(); right.setSpacing(10)
        right.addWidget(self.preview, 1)
        cap = QtWidgets.QLabel("辨識結果（可修正標籤後學習）"); cap.setStyleSheet(f"color:{C.TEXT_DIM};")
        right.addWidget(cap); right.addWidget(self.cards_box)
        right.addWidget(self.learn_btn)
        right.addWidget(self.advice); right.addWidget(self.advice_hint)
        right.addWidget(self.send_btn); right.addWidget(self.status)
        right_w = QtWidgets.QWidget(); right_w.setLayout(right)

        root.addWidget(ctrl_w); root.addWidget(right_w, 1)
        self._timer = QtCore.QTimer(self); self._timer.timeout.connect(self.grab_and_recognize)

    def _frac(self, v):
        s = QtWidgets.QDoubleSpinBox(); s.setRange(0, 1); s.setSingleStep(0.01); s.setDecimals(3); s.setValue(v); s.setFixedWidth(68)
        return s

    def _set_fourcolor(self, on): self.recognizer.four_color = on

    def _sync_layout(self):
        self.layout_cfg.table = [self.tx.value(), self.ty.value(), self.tw.value(), self.th.value()]
        self.layout_cfg.hole = [s.value() for s in self.hole_spins]
        self.layout_cfg.board = [s.value() for s in self.board_spins]

    def _pick_region(self):
        self._sel = RegionSelector(); self._sel.selected.connect(self._on_region); self._sel.show()

    def _on_region(self, l, t, w, h):
        self.tx.setValue(l); self.ty.setValue(t); self.tw.setValue(w); self.th.setValue(h)
        self.demo_chk.setChecked(False); self.status.setText(f"牌桌區域 ({l},{t},{w},{h})")

    def grab_and_recognize(self):
        self._sync_layout()
        try:
            table = self._demo_table() if self.demo_chk.isChecked() else self._cap().grab(self.layout_cfg.table_region())
        except Exception as e:
            self.status.setText(f"擷取失敗：{e}（macOS 需開螢幕錄製權限）"); return
        self._last_table = table
        hi, bi = extract_card_images(table, self.layout_cfg)
        hr = self.recognizer.recognize_many(hi); br = self.recognizer.recognize_many(bi)
        self._card_labels = [("底", r) for r in hr] + [("公", r) for r in br]
        self._refresh_preview(); self._render_cards(hi + bi, hr + br)
        dh = [p for p, c in hr if p and c >= self.recognizer.min_confidence]
        db = [p for p, c in br if p and c >= self.recognizer.min_confidence]
        self.status.setText(f"辨識 · 底牌 {dh or '—'} · 公牌 {db or '—'}")
        if len(dh) == 2 and len(db) in (0, 3, 4, 5) and self.advise_fn:
            try:
                hl, col, eq = self.advise_fn(dh, db, False)
                self.advice.setText(f"{hl}　·　勝率 {eq*100:.0f}%")
                self.advice.setStyleSheet(f"background:{col}; color:white; border-radius:10px; font-family:'DIN Alternate'; font-size:19px; font-weight:700;")
            except Exception as e:
                self.advice.setText(f"建議失敗：{e}")

    def _demo_table(self):
        labels = [RANKS[card_rank(c)] + SUITS[card_suit(c)] for c in range(52)]
        random.shuffle(labels)
        n = random.choice([0, 3, 4, 5])
        return synth.render_table(labels[:2], labels[2:2 + n],
                                  four_color=self.recognizer.four_color, layout=self.layout_cfg)

    def _refresh_preview(self):
        if self._last_table is None: return
        self._sync_layout()
        import cv2
        vis = self._last_table.copy()
        tx, ty = self.layout_cfg.table[0], self.layout_cfg.table[1]
        for r in self.layout_cfg.hole_regions():
            cv2.rectangle(vis, (r.left - tx, r.top - ty), (r.left - tx + r.width, r.top - ty + r.height), (167, 212, 45), 2)
        for r in self.layout_cfg.board_regions():
            cv2.rectangle(vis, (r.left - tx, r.top - ty), (r.left - tx + r.width, r.top - ty + r.height), (127, 209, 70), 2)
        self.preview.setPixmap(bgr_to_pixmap(vis, max_w=600))

    def _render_cards(self, imgs, results):
        while self.cards_layout.count():
            it = self.cards_layout.takeAt(0)
            if it.widget(): it.widget().deleteLater()
        self._learn_edits = []
        for img, (pred, conf) in zip(imgs, results):
            col = QtWidgets.QVBoxLayout()
            thumb = QtWidgets.QLabel(); thumb.setPixmap(bgr_to_pixmap(img, max_w=58)); thumb.setAlignment(Qt.AlignCenter)
            edit = QtWidgets.QLineEdit(pred or ""); edit.setFixedWidth(58); edit.setAlignment(Qt.AlignCenter); edit.setPlaceholderText("空")
            tag = QtWidgets.QLabel(f"{conf:.2f}" if pred else "—"); tag.setAlignment(Qt.AlignCenter)
            tag.setStyleSheet(f"color:{C.ACCENT if conf >= self.recognizer.min_confidence else C.RAISE}; font-family:'DIN Alternate';")
            col.addWidget(thumb); col.addWidget(edit); col.addWidget(tag)
            w = QtWidgets.QWidget(); w.setLayout(col); self.cards_layout.addWidget(w)
            self._learn_edits.append((edit, img))

    def _learn(self):
        n = 0
        for edit, img in self._learn_edits:
            lbl = edit.text().strip()
            if len(lbl) == 2:
                try:
                    if self.recognizer.build_from_labeled(lbl[0].upper() + lbl[1].lower(), img): n += 1
                except Exception: pass
        self.status.setText(f"已學習 {n} 張 · 點數庫 {len(self.recognizer.rank_templates)}/13 花色 {len(self.recognizer.suit_templates)}/4")

    def _send(self):
        hole, board = [], []
        for kind, (pred, conf) in self._card_labels:
            if pred and conf >= self.recognizer.min_confidence:
                (hole if kind == "底" else board).append(pred)
        if len(hole) != 2:
            self.status.setText("底牌未完整辨識（需 2 張），請校準或修正後學習"); return
        self.push_to_solver.emit(hole, board)

    def _toggle_auto(self, on):
        self._timer.start(int(self.interval.value() * 1000)) if on else self._timer.stop()

    def _save_layout(self):
        self._sync_layout()
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "儲存版面", os.path.join(ASSETS, "layout.json"), "JSON (*.json)")
        if path: self.layout_cfg.save(path); self.status.setText(f"已儲存 {path}")

    def _load_layout(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "載入版面", ASSETS, "JSON (*.json)")
        if path:
            self.layout_cfg = TableLayout.load(path)
            self.tx.setValue(self.layout_cfg.table[0]); self.ty.setValue(self.layout_cfg.table[1])
            self.tw.setValue(self.layout_cfg.table[2]); self.th.setValue(self.layout_cfg.table[3])
            for s, v in zip(self.hole_spins, self.layout_cfg.hole): s.setValue(v)
            for s, v in zip(self.board_spins, self.layout_cfg.board): s.setValue(v)
            self.status.setText(f"已載入 {path}")

    def _save_tpl(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "模板儲存資料夾", ASSETS)
        if d: self.recognizer.save(d); self.status.setText(f"已儲存模板 {d}")

    def _load_tpl(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "模板資料夾", os.path.join(ASSETS, "templates"))
        if d:
            self.recognizer.load(d); self.fourcolor_chk.setChecked(self.recognizer.four_color)
            self.status.setText(f"已載入模板 · 點數 {len(self.recognizer.rank_templates)} 花色 {len(self.recognizer.suit_templates)}")


# ===========================================================================
# 分頁 3：CFR 教學
# ===========================================================================
class CfrTab(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        root = QtWidgets.QVBoxLayout(self); root.setContentsMargins(24, 24, 24, 24); root.setSpacing(16)
        title = QtWidgets.QLabel("CFR · 反事實後悔最小化")
        title.setFont(font("display", 24, QtGui.QFont.Bold)); title.setStyleSheet(f"color:{C.ACCENT};")
        intro = QtWidgets.QLabel(
            "PioSolver、GTO Wizard 等解算器的核心演算法。完整德州撲克博弈樹太大無法即時解，\n"
            "這裡用經典 Kuhn poker 示範 CFR 收斂到納許均衡（先手理論賽局值 = -1/18 ≈ -0.0556）。")
        intro.setStyleSheet(f"color:{C.TEXT_DIM};")
        row = QtWidgets.QHBoxLayout()
        self.iters = QtWidgets.QSpinBox(); self.iters.setRange(1000, 1000000); self.iters.setSingleStep(10000); self.iters.setValue(200000)
        self.run = QtWidgets.QPushButton("▶  開始訓練"); self.run.setObjectName("primary"); self.run.clicked.connect(self._run)
        row.addWidget(QtWidgets.QLabel("訓練次數")); row.addWidget(self.iters); row.addWidget(self.run); row.addStretch(1)
        self.out = QtWidgets.QTextEdit(); self.out.setReadOnly(True); self.out.setFont(font("mono", 13))
        root.addWidget(title); root.addWidget(intro); root.addLayout(row); root.addWidget(self.out, 1)

    def _run(self):
        self.run.setEnabled(False); self.out.setPlainText("訓練中…")
        self._w = CfrWorker(self.iters.value()); self._w.done.connect(self._show); self._w.start()

    def _show(self, result):
        self.out.setPlainText(cfr.format_demo(result)); self.run.setEnabled(True)


# ===========================================================================
# 主視窗
# ===========================================================================
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("PokerGTO · 視覺解算器")
        self.resize(1300, 880)
        self.setMinimumSize(1040, 620)
        central = QtWidgets.QWidget(); central.setObjectName("root")
        outer = QtWidgets.QVBoxLayout(central); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)

        # 頂部標題列
        bar = QtWidgets.QWidget(); bar.setFixedHeight(54)
        bl = QtWidgets.QHBoxLayout(bar); bl.setContentsMargins(20, 0, 20, 0)
        logo = QtWidgets.QLabel("POKER"); logo.setFont(font("display", 20, QtGui.QFont.Bold)); logo.setStyleSheet(f"color:{C.TEXT};")
        logo2 = QtWidgets.QLabel("GTO"); logo2.setFont(font("display", 20, QtGui.QFont.Bold)); logo2.setStyleSheet(f"color:{C.ACCENT};")
        sub = QtWidgets.QLabel("視覺解算器"); sub.setStyleSheet(f"color:{C.TEXT_MUTE}; font-size:12px;")
        bl.addWidget(logo); bl.addWidget(logo2); bl.addSpacing(10); bl.addWidget(sub); bl.addStretch(1)
        bar.setStyleSheet(f"background:{C.SURFACE}; border-bottom:1px solid {C.BORDER};")

        tabs = QtWidgets.QTabWidget()
        self.solver = SolverTab(); self.vision = VisionTab(); self.cfr_tab = CfrTab()
        tabs.addTab(self._scroll(self.solver), "  解算器  ")
        tabs.addTab(self._scroll(self.vision), "  螢幕辨識  ")
        tabs.addTab(self.cfr_tab, "  GTO 教學  ")
        outer.addWidget(bar); outer.addWidget(tabs, 1)
        self.setCentralWidget(central)

        self.vision.push_to_solver.connect(self._from_vision)
        self.vision.advise_fn = self._advise
        self._tabs = tabs

    def _scroll(self, w):
        sa = QtWidgets.QScrollArea(); sa.setWidget(w); sa.setWidgetResizable(True)
        sa.setFrameShape(QtWidgets.QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        return sa

    def _from_vision(self, hole, board):
        self.solver.apply_cards(hole, board)
        self.solver.recommend_sync()
        self._tabs.setCurrentIndex(0)

    def _advise(self, hole, board, switch):
        self.solver.apply_cards(hole, board)
        rec = self.solver.recommend_sync()
        if switch: self._tabs.setCurrentIndex(0)
        if rec is None: return "—", C.ELEVATED, 0.0
        return f"{ACTION_LABEL.get(rec.action, rec.action)} {ACTION_EN.get(rec.action,'')}" + \
               (f" {rec.size_bb:.1f}bb" if rec.size_bb and rec.action in ('bet','raise','jam','call') else ""), \
               ACTION_COLOR.get(rec.action, C.ELEVATED), rec.equity


def main():
    import sys
    app = QtWidgets.QApplication(sys.argv)
    app.setStyleSheet(STYLESHEET)
    win = MainWindow(); win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
