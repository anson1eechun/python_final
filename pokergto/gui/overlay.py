"""全螢幕半透明疊層，讓使用者拖曳框選牌桌區域。

選取完成後發出 selected(left, top, width, height) 訊號（螢幕絕對座標）。
"""

from PySide6 import QtWidgets, QtCore, QtGui

Qt = QtCore.Qt


class RegionSelector(QtWidgets.QWidget):
    selected = QtCore.Signal(int, int, int, int)
    cancelled = QtCore.Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setCursor(Qt.CrossCursor)
        # 覆蓋整個虛擬桌面（含多螢幕）
        geo = QtGui.QGuiApplication.primaryScreen().virtualGeometry()
        self.setGeometry(geo)
        self._origin = None
        self._rubber = QtWidgets.QRubberBand(QtWidgets.QRubberBand.Rectangle, self)
        self._hint = "拖曳框選牌桌範圍，放開完成；按 Esc 取消"

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 90))
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255), 1))
        font = p.font(); font.setPointSize(16); p.setFont(font)
        p.drawText(self.rect().adjusted(0, 40, 0, 0),
                   Qt.AlignHCenter | Qt.AlignTop, self._hint)

    def mousePressEvent(self, e):
        self._origin = e.position().toPoint()
        self._rubber.setGeometry(QtCore.QRect(self._origin, QtCore.QSize()))
        self._rubber.show()

    def mouseMoveEvent(self, e):
        if self._origin is not None:
            self._rubber.setGeometry(
                QtCore.QRect(self._origin, e.position().toPoint()).normalized())

    def mouseReleaseEvent(self, e):
        if self._origin is None:
            return
        rect = QtCore.QRect(self._origin, e.position().toPoint()).normalized()
        self._rubber.hide()
        self.close()
        # 加上本 widget 在虛擬桌面的位移，換成絕對螢幕座標
        gx, gy = self.geometry().left(), self.geometry().top()
        if rect.width() > 8 and rect.height() > 8:
            self.selected.emit(rect.left() + gx, rect.top() + gy,
                               rect.width(), rect.height())
        else:
            self.cancelled.emit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.close()
            self.cancelled.emit()
