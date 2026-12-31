# Jarvis Phone-Folders: phone-style desktop folders for Windows.
# Tiles sit on the desktop (left column), click a tile and a folder popup
# opens with the apps in a grid. Drag apps in/out, long-press to edit.
import os, sys, json, math, time, traceback, winreg
from pathlib import Path

from PyQt6.QtCore import (Qt, QPoint, QRect, QSize, QTimer, QUrl, QFileInfo,
                          QPropertyAnimation, QEasingCurve, QSequentialAnimationGroup,
                          pyqtSignal, pyqtProperty, QEvent)
from PyQt6.QtGui import (QPainter, QPainterPath, QColor, QFont, QIcon,
                         QPixmap, QAction, QDrag, QCursor, QDesktopServices,
                         QDragEnterEvent, QDropEvent)
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
                             QGridLayout, QLabel, QLineEdit, QMenu, QPushButton,
                             QMessageBox, QSystemTrayIcon,
                             QFileIconProvider, QScrollArea, QFrame,
                             QDialog, QListWidget, QListWidgetItem)

APP_NAME = "JarvisFolders"
__version__ = "2.0.0"
CONFIG_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP_NAME
CONFIG_FILE = CONFIG_DIR / "config.json"
MIME_APP = "application/x-jarvis-app"
ACCENT = "#2dd4bf"  # single theme colour, sampled from the HUD wallpaper
MUTED = [16, 24, 30, 232]

# ---------------------------------------------------------------- icons
_provider = QFileIconProvider()
_icon_cache = {}

def icon_pixmap(path, size=64):
    key = (path, size)
    if key in _icon_cache:
        return _icon_cache[key]
    pix = None
    try:
        icon = _provider.icon(QFileInfo(path))
        pix = icon.pixmap(size, size)
        if pix.isNull():
            pix = None
    except Exception:
        pix = None
    if pix is None or pix.width() == 0:
        pix = letter_pixmap(Path(path).stem, size)
    else:
        pix = pix.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    _icon_cache[key] = pix
    return pix

def letter_pixmap(name, size=64):
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    h = abs(hash(name)) % 360
    path = QPainterPath()
    r = 12
    from PyQt6.QtCore import QRectF
    rect = QRectF(pix.rect().adjusted(2, 2, -2, -2))
    path.addRoundedRect(rect, r, r)
    p.fillPath(path, QColor.fromHsv(h, 140, 170, 235))
    p.setPen(QColor(255, 255, 255))
    f = QFont("Segoe UI", 24, QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, (name[:1] or "?").upper())
    p.end()
    return pix

def elide(text, font, width, max_lines=2):
    fm = text  # placeholder, real work in draw
    return text

# ---------------------------------------------------------------- helpers
def rounded_rect_path(rect, radius):
    from PyQt6.QtCore import QRectF
    p = QPainterPath()
    p.addRoundedRect(QRectF(rect), radius, radius)
    return p

def draw_icon_clipped(painter, pix, rect, radius=8):
    if pix is None:
        return
    painter.save()
    painter.setClipPath(rounded_rect_path(rect, radius))
    x = rect.x() + (rect.width() - pix.width()) // 2
    y = rect.y() + (rect.height() - pix.height()) // 2
    painter.drawPixmap(x, y, pix)
    painter.restore()

# ---------------------------------------------------------------- AppTile
class AppTile(QWidget):
    def __init__(self, controller, folder, app, index):
        super().__init__()
        self.c = controller
        self.folder = folder
        self.app = app
        self.index = index
        self.setFixedSize(96, 100)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.hover = False
        self._press_pos = None
        self._dragging = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(ACCENT)
        if self.hover:
            r = QRect(3, 3, self.width() - 6, self.height() - 6)
            p.setBrush(QColor(255, 255, 255, 14))
            p.setPen(QColor(accent.red(), accent.green(), accent.blue(), 150))
            p.drawRoundedRect(r, 14, 14)
        pix = icon_pixmap(self.app["path"], 48)
        lift = -3 if self.hover else 0
        draw_icon_clipped(p, pix, QRect(24, 8 + lift, 48, 48), 11)
        # label (2 lines, elided)
        p.setPen(QColor(235, 245, 250))
        font = QFont("Segoe UI", 9)
        p.setFont(font)
        fm = p.fontMetrics()
        text = self.app["name"]
        lines, cur = [], ""
        for word in text.split():
            trial = (cur + " " + word).strip()
            if fm.horizontalAdvance(trial) <= self.width() - 12 or not cur:
                cur = trial
            else:
                lines.append(cur); cur = word
            if len(lines) == 2:
                break
        if cur and len(lines) < 2:
            lines.append(cur)
        if len(lines) == 2 and fm.horizontalAdvance(lines[1]) > self.width() - 12:
            lines[1] = fm.elidedText(lines[1], Qt.TextElideMode.ElideRight, self.width() - 12)
        y = 60 + lift
        for ln in lines[:2]:
            p.drawText(QRect(4, y, self.width() - 8, 15), Qt.AlignmentFlag.AlignHCenter, ln)
            y += 15
        # edit-mode minus badge
        if self.c.edit_mode:
            badge = QRect(self.width() - 26, 2, 20, 20)
            p.setBrush(QColor(244, 63, 94))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(badge)
            p.setPen(QColor(255, 255, 255))
            p.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, "−")
        p.end()

    def enterEvent(self, e):
        self.hover = True; self.repaint()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover = False; self.repaint()
        super().leaveEvent(e)

    def _badge_rect(self):
        return QRect(self.width() - 26, 2, 20, 20)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if self.c.edit_mode and self._badge_rect().contains(e.pos()):
                self.c.remove_app(self.folder, self.app)
                return
            self._press_pos = e.pos()
            self._dragging = False

    def mouseMoveEvent(self, e):
        if self._press_pos is None or self.c.edit_mode:
            return
        if (e.pos() - self._press_pos).manhattanLength() < 10:
            return
        self._dragging = True
        drag = QDrag(self)
        mime = drag.mimeData()
        payload = json.dumps({"folder_id": self.folder["id"], "path": self.app["path"]})
        mime.setData(MIME_APP, payload.encode())
        pix = QPixmap(64, 64); pix.fill(Qt.GlobalColor.transparent)
        pp = QPainter(pix)
        draw_icon_clipped(pp, icon_pixmap(self.app["path"], 56), QRect(4, 4, 56, 56), 12)
        pp.end()
        drag.setPixmap(pix)
        drag.setHotSpot(QPoint(32, 32))
        drag.exec(Qt.DropAction.CopyAction)
        self._dragging = False
        self._press_pos = None

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and not self._dragging and self._press_pos is not None:
            if not self.c.edit_mode:
                self.c.launch_app(self.app)
        self._press_pos = None

    # drop onto an app tile = reorder (swap) inside same folder
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME_APP):
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dropEvent(self, e):
        if e.mimeData().hasFormat(MIME_APP):
            try:
                data = json.loads(bytes(e.mimeData().data(MIME_APP)).decode())
                if data.get("folder_id") == self.folder["id"]:
                    self.c.swap_apps(self.folder, data["path"], self.app["path"])
            except Exception:
                pass
            e.acceptProposedAction()

class AddAppTile(AppTile):
    def __init__(self, controller, folder):
        # lightweight stand-in without AppTile init side effects on app dict
        QWidget.__init__(self)
        self.c = controller; self.folder = folder
        self.setFixedSize(96, 100)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor(ACCENT)
        r = QRect(14, 10, 68, 56)
        pen = p.pen()
        from PyQt6.QtCore import Qt as _Qt
        pen.setStyle(Qt.PenStyle.DashLine)
        pen.setColor(QColor(accent.red(), accent.green(), accent.blue(), 200 if self.hover else 130))
        pen.setWidthF(1.6)
        p.setPen(pen)
        p.setBrush(QColor(255, 255, 255, 10 if self.hover else 5))
        p.drawRoundedRect(r, 14, 14)
        p.setPen(QColor(220, 240, 250))
        p.setFont(QFont("Segoe UI", 22))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, "+")
        p.setFont(QFont("Segoe UI", 9))
        p.drawText(QRect(4, 70, self.width() - 8, 15), Qt.AlignmentFlag.AlignHCenter, "Add App")
        p.end()

    def enterEvent(self, e):
        self.hover = True; self.repaint(); super().enterEvent(e)
    def leaveEvent(self, e):
        self.hover = False; self.repaint(); super().leaveEvent(e)
    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.c.pick_apps(self.folder)

# ---------------------------------------------------------------- FolderTile
class FolderTile(QWidget):
    zoom_changed = pyqtSignal()
    ripple_changed = pyqtSignal()

    def __init__(self, controller, folder):
        super().__init__()
        self.c = controller
        self.folder = folder  # None => AddFolder tile
        self._zoom = 1.0
        self._ripple = -1.0
        self.hover = False
        self.drop_hi = False
        self.is_add = folder is None
        self.setFixedSize(96, 108)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowFlags(flags)
        self._press_pos = None
        self._dragged = False
        self._win_start = None
        self._global_start = None
        self._long_timer = QTimer(self)
        self._long_timer.setSingleShot(True)
        self._long_timer.timeout.connect(self._on_long_press)
        self._jiggle_timer = QTimer(self)
        self._jiggle_timer.timeout.connect(self.repaint)
        self._jiggle_angle = 0.0

    # animated properties -------------------------------------------------
    def _get_zoom(self): return self._zoom
    def _set_zoom(self, v):
        self._zoom = v; self.repaint()
    zoom = pyqtProperty(float, _get_zoom, _set_zoom, notify=zoom_changed)
    def _get_ripple(self): return self._ripple
    def _set_ripple(self, v):
        self._ripple = v; self.repaint()
    ripple = pyqtProperty(float, _get_ripple, _set_ripple, notify=ripple_changed)

    def animate_zoom(self, to, dur=140):
        a = QPropertyAnimation(self, b"zoom", self)
        a.setDuration(dur); a.setStartValue(self._zoom); a.setEndValue(to)
        a.setEasingCurve(QEasingCurve.Type.OutBack)
        a.start()
        return a

    def bounce(self):
        a1 = QPropertyAnimation(self, b"zoom", self)
        a1.setDuration(90); a1.setStartValue(1.0); a1.setEndValue(0.92)
        a2 = QPropertyAnimation(self, b"zoom", self)
        a2.setDuration(220); a2.setStartValue(0.92); a2.setEndValue(1.0)
        a2.setEasingCurve(QEasingCurve.Type.OutElastic)
        seq = QSequentialAnimationGroup()
        seq.addAnimation(a1); seq.addAnimation(a2); seq.start()

    def start_ripple(self):
        a = QPropertyAnimation(self, b"ripple", self)
        a.setDuration(420); a.setStartValue(0.0); a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.Type.OutCubic)
        a.start()

    def set_jiggle(self, on):
        if on and not self._jiggle_timer.isActive():
            self._jiggle_timer.start(55)
        elif not on and self._jiggle_timer.isActive():
            self._jiggle_timer.stop(); self._jiggle_angle = 0.0; self.repaint()

    # painting ------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, 40
        p.translate(cx, cy)
        if self.c.edit_mode and self._jiggle_timer.isActive():
            self._jiggle_angle = math.sin(time.time() * 14 + (cx % 7)) * 1.8
            p.rotate(self._jiggle_angle)
        p.scale(self._zoom, self._zoom)
        p.translate(-cx, -cy)
        accent_hex = ACCENT
        accent = QColor(accent_hex)
        tile = QRect(8, 4, 80, 72)
        # shadow
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawRoundedRect(tile.translated(0, 4), 18, 18)
        # glass body
        grad_rect = tile
        p.setBrush(QColor(MUTED[0], MUTED[1], MUTED[2], MUTED[3]))
        if self.is_add:
            pen = p.pen(); pen.setStyle(Qt.PenStyle.DashLine)
            pen.setColor(QColor(accent.red(), accent.green(), accent.blue(), 170))
            pen.setWidthF(1.6); p.setPen(pen)
        else:
            alpha = 230 if (self.hover or self.drop_hi) else 150
            p.setPen(QColor(accent.red(), accent.green(), accent.blue(), alpha))
            p.setPen(p.pen())
            from PyQt6.QtGui import QPen
            p.setPen(QPen(QColor(accent.red(), accent.green(), accent.blue(), alpha), 1.6))
        p.drawRoundedRect(tile, 18, 18)
        if self.drop_hi:
            p.setPen(QPen(QColor(255, 255, 255, 230), 2.0, Qt.PenStyle.DashLine))
            p.drawRoundedRect(tile.adjusted(3, 3, -3, -3), 15, 15)
        if self._ripple >= 0:
            r = 10 + self._ripple * 42
            alpha = int((1 - self._ripple) * 130)
            p.setPen(QColor(accent.red(), accent.green(), accent.blue(), alpha))
            p.drawEllipse(int(cx - r), int(cy - r), int(r * 2), int(r * 2))
        if self.is_add:
            p.setPen(QColor(220, 240, 250))
            p.setFont(QFont("Segoe UI", 26))
            p.drawText(tile, Qt.AlignmentFlag.AlignCenter, "+")
        else:
            apps = self.folder.get("apps", [])
            if apps:
                cell = 30
                positions = [(16, 12), (50, 12), (16, 43), (50, 43)]
                for i, (dx, dy) in enumerate(positions[:4]):
                    if i < len(apps):
                        pix = icon_pixmap(apps[i]["path"], 48).scaled(
                            26, 26, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation)
                        draw_icon_clipped(p, pix, QRect(dx, dy, cell - 4, cell - 4), 7)
            else:
                p.setPen(QColor(255, 255, 255, 110))
                p.setFont(QFont("Segoe UI", 10))
                p.drawText(tile, Qt.AlignmentFlag.AlignCenter, "Empty")
            # edit badge
            if self.c.edit_mode:
                badge = QRect(tile.right() - 14, tile.top() - 4, 20, 20)
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor(244, 63, 94))
                p.drawEllipse(badge)
                p.setBrush(QColor(255, 255, 255))
                p.drawRect(badge.center().x() - 5, badge.center().y() - 1, 10, 2)
        # label
        p.setPen(QColor(238, 246, 250, 245))
        p.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
        label = "New Folder" if self.is_add else self.folder.get("name", "Folder")
        fm = p.fontMetrics()
        label = fm.elidedText(label, Qt.TextElideMode.ElideRight, self.width() - 10)
        p.drawText(QRect(2, 80, self.width() - 4, 16), Qt.AlignmentFlag.AlignHCenter, label)
        p.end()

    # mouse ---------------------------------------------------------------
    def enterEvent(self, e):
        self.hover = True
        if not self.c.edit_mode:
            self.animate_zoom(1.07, 130)
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.hover = False
        if not self.c.edit_mode:
            self.animate_zoom(1.0, 140)
        super().leaveEvent(e)

    def _on_long_press(self):
        if not self.is_add and not self.c.edit_mode:
            self.c.set_edit(True)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._press_pos = e.pos()
            self._dragged = False
            self._win_start = self.pos()
            try:
                self._global_start = e.globalPosition().toPoint()
            except Exception:
                self._global_start = None
            self._long_timer.start(600)

    def mouseMoveEvent(self, e):
        # Drag the whole folder tile anywhere on the desktop; the drop
        # position is saved per-folder so it survives restarts.
        if self._press_pos is None or self._global_start is None:
            return
        if not (e.buttons() & Qt.MouseButton.LeftButton):
            return
        delta = e.globalPosition().toPoint() - self._global_start
        if delta.manhattanLength() < 10 and not self._dragged:
            return
        self._dragged = True
        self._long_timer.stop()
        target = self._win_start + delta
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            target.setX(max(geo.left(), min(target.x(), geo.right() - self.width())))
            target.setY(max(geo.top(), min(target.y(), geo.bottom() - self.height())))
        self.move(target)

    def mouseReleaseEvent(self, e):
        self._long_timer.stop()
        if e.button() != Qt.MouseButton.LeftButton or self._press_pos is None:
            return
        if self._dragged:
            self.c.save_tile_position(self)
            self._dragged = False
            self._press_pos = None
            return
        moved = (e.pos() - self._press_pos).manhattanLength()
        self._press_pos = None
        if moved > 8:
            return
        if self.is_add:
            self.c.add_folder()
            return
        if self.c.edit_mode:
            self.c.open_folder(self.folder)
            return
        self.bounce(); self.start_ripple()
        folder = self.folder
        QTimer.singleShot(120, lambda: self.c.open_folder(folder))

    def contextMenuEvent(self, e):
        if self.is_add:
            return
        m = QMenu(self)
        m.setStyleSheet(self.c.menu_qss)
        f = self.folder
        m.addAction("Open Folder", lambda: self.c.open_folder(f))
        m.addAction("Rename", lambda: self.c.open_folder(f, focus_name=True, edit=True))
        m.addAction("Add App…", lambda: self.c.pick_apps(f))
        m.addAction("Edit Mode", lambda: self.c.set_edit(True))
        m.addSeparator()
        m.addAction("Delete Folder", lambda: self.c.delete_folder(f))
        m.exec(self.mapToGlobal(e.pos()))

    # drag & drop ---------------------------------------------------------
    def dragEnterEvent(self, e):
        if self._mime_paths(e) is not None:
            self.drop_hi = True; self.repaint(); e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self.drop_hi = False; self.repaint(); super().dragLeaveEvent(e)

    def _mime_paths(self, e):
        md = e.mimeData()
        if md.hasFormat(MIME_APP):
            try:
                return ("jarvis", json.loads(bytes(md.data(MIME_APP)).decode()))
            except Exception:
                return None
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls() if u.isLocalFile()]
            paths = [p for p in paths if p.lower().endswith((".lnk", ".exe", ".url", ".bat"))]
            if paths:
                return ("files", paths)
        if md.hasText():
            t = md.text().strip()
            if t.lower().endswith((".lnk", ".exe")) and os.path.exists(t):
                return ("files", [t])
        return None

    def dropEvent(self, e):
        self.drop_hi = False; self.repaint()
        got = self._mime_paths(e)
        if got is None or self.is_add:
            return
        kind, data = got
        if kind == "files":
            self.c.add_apps(self.folder, data)
        else:
            self.c.move_app(data.get("folder_id"), data.get("path"), self.folder)
        self.bounce(); self.start_ripple()
        e.acceptProposedAction()

# ---------------------------------------------------------------- Popup
class FolderPopup(QWidget):
    def __init__(self, controller, folder, focus_name=False):
        super().__init__()
        self.c = controller
        self.folder = folder
        self._closing = False
        flags = (Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setFixedSize(452, 320)
        accent = QColor(ACCENT)
        accent_css = ACCENT

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.panel = QFrame(self)
        self.panel.setStyleSheet(
            f"QFrame{{background-color: rgba(9,15,19,242); border:1px solid {accent_css}55;"
            f"border-radius:20px;}}")
        root.addWidget(self.panel)
        lay = QVBoxLayout(self.panel)
        lay.setContentsMargins(18, 14, 18, 12)
        lay.setSpacing(10)

        head = QHBoxLayout()
        dot = QLabel("●"); dot.setStyleSheet(f"color:{accent_css}; font-size:13px;")
        head.addWidget(dot)
        self.name_edit = QLineEdit(folder.get("name", "Folder"), self.panel)
        self.name_edit.setStyleSheet(
            "QLineEdit{background:transparent; border:none; color:#eef6fa;"
            "font-size:17px; font-weight:700; padding:2px;}"
            "QLineEdit:focus{border-bottom:1px solid rgba(255,255,255,60);}")
        self.name_edit.textChanged.connect(self._name_changed)
        head.addWidget(self.name_edit, 1)
        self.count_lbl = QLabel("", self.panel)
        self.count_lbl.setStyleSheet("color:rgba(220,240,250,170); font-size:11px;")
        head.addWidget(self.count_lbl)
        self.edit_btn = QPushButton("Edit", self.panel)
        self.edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_btn.setStyleSheet(self.c.small_btn_qss(accent_css))
        self.edit_btn.clicked.connect(self._toggle_edit)
        head.addWidget(self.edit_btn)
        close_btn = QPushButton("✕", self.panel)
        close_btn.setFixedSize(28, 28)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.setStyleSheet(self.c.small_btn_qss(accent_css))
        close_btn.clicked.connect(self.close_animated)
        head.addWidget(close_btn)
        lay.addLayout(head)

        line = QFrame(self.panel); line.setFixedHeight(1)
        line.setStyleSheet(f"background-color:{accent_css}44; border:none;")
        lay.addWidget(line)

        self.scroll = QScrollArea(self.panel)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setStyleSheet(
            "QScrollArea{background:transparent; border:none;}"
            "QScrollBar:vertical{background:transparent; width:7px; margin:2px;}"
            "QScrollBar::handle:vertical{background:rgba(255,255,255,45); border-radius:3px; min-height:30px;}"
            "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0px;}"
            "QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}")
        self.grid_host = QWidget(self.scroll)
        self.grid_host.setStyleSheet("background:transparent;")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setSpacing(8)
        self.grid.setContentsMargins(2, 6, 2, 6)
        self.scroll.setWidget(self.grid_host)
        lay.addWidget(self.scroll, 1)

        foot = QHBoxLayout()
        self.hint = QLabel("Drag apps here from Explorer • Esc to close", self.panel)
        self.hint.setStyleSheet("color:rgba(210,232,242,150); font-size:11px;")
        foot.addWidget(self.hint, 1)
        lay.addLayout(foot)

        self._save_timer = QTimer(self); self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.c.save)
        self.rebuild_grid()
        if focus_name:
            self.name_edit.setFocus(); 
            QTimer.singleShot(60, lambda: (self.name_edit.selectAll()))

    def _name_changed(self, text):
        text = text.strip()
        if text:
            self.folder["name"] = text
            if self.c.tile_for(self.folder["id"]):
                self.c.tile_for(self.folder["id"]).repaint()
            self._save_timer.start(400)

    def _toggle_edit(self):
        self.c.set_edit(not self.c.edit_mode)

    def rebuild_grid(self):
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        apps = self.folder.get("apps", [])
        self.count_lbl.setText(f"{len(apps)} app{'s' if len(apps)!=1 else ''}")
        self.edit_btn.setText("Done" if self.c.edit_mode else "Edit")
        for i, app in enumerate(apps):
            t = AppTile(self.c, self.folder, app, i)
            self.grid.addWidget(t, i // 4, i % 4)
        if self.c.edit_mode:
            t = AddAppTile(self.c, self.folder)
            idx = len(apps)
            self.grid.addWidget(t, idx // 4, idx % 4)
        for col in range(4):
            self.grid.setColumnStretch(col, 1)
        self._fit_height()

    def _fit_height(self):
        count = len(self.folder.get("apps", [])) + (1 if self.c.edit_mode else 0)
        rows = max(1, (count + 3) // 4)
        h = min(468, 112 + rows * 108)
        self.setFixedHeight(max(210, h))

    def paintEvent(self, e):
        super().paintEvent(e)

    # pop-in / pop-out ----------------------------------------------------
    def show_animated(self, anchor_top_left):
        screen = QApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        x = min(anchor_top_left.x(), screen.right() - w - 8)
        y = max(screen.top() + 8, min(anchor_top_left.y(), screen.bottom() - h - 8))
        self._target_pos = QPoint(x, y)
        self.setWindowOpacity(0.0)
        self.move(QPoint(x - 14, y + 8))
        self.show()
        self.raise_()
        a = QPropertyAnimation(self, b"windowOpacity", self)
        a.setDuration(170); a.setStartValue(0.0); a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.Type.OutCubic); a.start()
        b = QPropertyAnimation(self, b"pos", self)
        b.setDuration(190); b.setStartValue(QPoint(x - 14, y + 8)); b.setEndValue(QPoint(x, y))
        b.setEasingCurve(QEasingCurve.Type.OutBack); b.start()

    def close_animated(self):
        if self._closing:
            return
        self._closing = True
        a = QPropertyAnimation(self, b"windowOpacity", self)
        a.setDuration(120); a.setStartValue(self.windowOpacity()); a.setEndValue(0.0)
        a.finished.connect(self._finish_close)
        a.start()
        self.c.popup = None

    def _finish_close(self):
        self.setWindowOpacity(1.0)
        self.hide(); self.deleteLater()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close_animated()
        else:
            super().keyPressEvent(e)

    def dragEnterEvent(self, e):
        _, got = (None, None)
        tmp = FolderTile._mime_paths(self, e) if False else None
        md = e.mimeData()
        if md.hasUrls() or md.hasFormat(MIME_APP):
            e.acceptProposedAction()
        else:
            super().dragEnterEvent(e)

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasFormat(MIME_APP):
            try:
                data = json.loads(bytes(md.data(MIME_APP)).decode())
                self.c.move_app(data.get("folder_id"), data.get("path"), self.folder)
                self.rebuild_grid()
            except Exception:
                pass
            e.acceptProposedAction(); return
        if md.hasUrls():
            paths = [u.toLocalFile() for u in md.urls()
                     if u.isLocalFile() and u.toLocalFile().lower().endswith((".lnk", ".exe", ".url", ".bat"))]
            if paths:
                self.c.add_apps(self.folder, paths)
                self.rebuild_grid()
            e.acceptProposedAction()

# ---------------------------------------------------------------- App picker
def enumerate_installed_apps():
    """Every addable app on this PC: Start Menu + Desktop shortcuts,
    then registry Uninstall entries (DisplayName/DisplayIcon/InstallLocation)."""
    found = {}

    def add(name, path):
        name = str(name).strip()
        path = str(path)
        if not name or not path:
            return
        key = os.path.normcase(os.path.abspath(path))
        if key not in found:
            found[key] = {"name": name, "path": path}

    roots = []
    for env in ("PROGRAMDATA", "APPDATA"):
        base = os.environ.get(env)
        if base:
            roots.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    roots.append(Path.home() / "OneDrive" / "Desktop")
    roots.append(Path.home() / "Desktop")
    for root in roots:
        if not root.exists():
            continue
        for f in root.rglob("*.lnk"):
            if "uninstall" in f.stem.lower():
                continue
            add(f.stem, f)
        for f in root.glob("*.exe"):
            add(f.stem, f)

    hives = [
        (winreg.HKEY_LOCAL_MACHINE, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    for hive, sub in hives:
        try:
            key = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        with key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    sk = winreg.OpenKey(key, winreg.EnumKey(key, i))
                except OSError:
                    continue
                with sk:
                    def val(n):
                        try:
                            return winreg.QueryValueEx(sk, n)[0]
                        except OSError:
                            return ""
                    disp = str(val("DisplayName") or "").strip()
                    if not disp or "uninstall" in disp.lower():
                        continue
                    icon = str(val("DisplayIcon") or "").split(",")[0].strip().strip('"')
                    path = icon if icon.lower().endswith(".exe") and os.path.isfile(icon) else ""
                    if not path:
                        loc = str(val("InstallLocation") or "").strip().strip('"')
                        if loc and os.path.isdir(loc):
                            exes = [e for e in Path(loc).glob("*.exe")
                                    if not any(k in e.stem.lower() for k in ("unins", "uninstall", "setup", "update"))]
                            if exes:
                                first = disp.split()[0].lower() if disp.split() else ""
                                exes.sort(key=lambda e: (first not in e.stem.lower(), len(e.stem)))
                                path = str(exes[0])
                    if path:
                        add(disp, path)

    seen, out = set(), []
    for a in sorted(found.values(), key=lambda x: x["name"].lower()):
        k = (a["name"].lower(), Path(a["path"]).stem.lower())
        if k in seen:
            continue
        seen.add(k)
        out.append(a)
    return out


class AppPickerDialog(QDialog):
    def __init__(self, folder):
        super().__init__(None)
        self.folder = folder
        self._existing = {a["path"].lower() for a in folder.get("apps", [])}
        self.setWindowTitle(f"Add apps — {folder.get('name', 'Folder')}")
        self.resize(620, 540)
        self.setStyleSheet(
            "QDialog{background-color:#0b1216;}"
            "QLineEdit{background-color:rgba(255,255,255,13); color:#eaf6fa; border:1px solid rgba(45,212,191,80);"
            "border-radius:10px; padding:8px 12px; font-size:13px;}"
            "QListWidget{background-color:rgba(255,255,255,6); color:#e6f3f8; border:1px solid rgba(255,255,255,25);"
            "border-radius:12px; padding:6px; font-size:13px; outline:none;}"
            "QListWidget::item{padding:6px 8px; border-radius:8px;}"
            "QListWidget::item:hover{background-color:rgba(45,212,191,35);}"
            "QListWidget::item:selected{background-color:rgba(45,212,191,55);}"
            "QPushButton{background-color:rgba(255,255,255,12); color:#eaf6fa; border:1px solid rgba(255,255,255,40);"
            "border-radius:10px; padding:8px 18px; font-size:12px;}"
            f"QPushButton#primary{{background-color:{ACCENT}; color:#06231f; font-weight:700; border:none;}}"
            "QLabel{color:rgba(220,240,250,170); font-size:11px;}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        self.search = QLineEdit(self)
        self.search.setPlaceholderText("Search all apps on this PC…")
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)
        self.list = QListWidget(self)
        self.list.itemDoubleClicked.connect(self._toggle)
        self.list.itemChanged.connect(lambda _i: self._update_count())
        lay.addWidget(self.list, 1)
        self.count_lbl = QLabel("", self)
        lay.addWidget(self.count_lbl)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = QPushButton("Cancel", self)
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.add_btn = QPushButton("Add Selected", self)
        self.add_btn.setObjectName("primary")
        self.add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_btn.clicked.connect(self.accept)
        row.addWidget(self.add_btn)
        lay.addLayout(row)

        for app in enumerate_installed_apps():
            item = QListWidgetItem(app["name"])
            item.setData(Qt.ItemDataRole.UserRole, app)
            item.setToolTip(app["path"])
            if app["path"].lower() in self._existing:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setCheckState(Qt.CheckState.Checked)
                item.setText(app["name"] + "  —  in folder")
            else:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self._icon_idx = 0
        self._icon_timer = QTimer(self)
        self._icon_timer.timeout.connect(self._load_icons_batch)
        self._update_count()

    def showEvent(self, e):
        super().showEvent(e)
        self.search.setFocus()
        self._icon_timer.start(30)

    def _load_icons_batch(self):
        end = min(self._icon_idx + 40, self.list.count())
        for i in range(self._icon_idx, end):
            item = self.list.item(i)
            app = item.data(Qt.ItemDataRole.UserRole)
            if app:
                item.setIcon(QIcon(icon_pixmap(app["path"], 32)))
        self._icon_idx = end
        if self._icon_idx >= self.list.count():
            self._icon_timer.stop()

    def _filter(self, text):
        q = text.strip().lower()
        for i in range(self.list.count()):
            item = self.list.item(i)
            app = item.data(Qt.ItemDataRole.UserRole) or {}
            hay = (app.get("name", "") + " " + app.get("path", "")).lower()
            item.setHidden(bool(q) and q not in hay)
        self._update_count()

    def _toggle(self, item):
        if item.flags() & Qt.ItemFlag.ItemIsEnabled:
            state = item.checkState()
            item.setCheckState(Qt.CheckState.Unchecked if state == Qt.CheckState.Checked
                               else Qt.CheckState.Checked)

    def _update_count(self):
        n = len(self.selected_apps())
        total = self.list.count()
        self.count_lbl.setText(f"{total} apps found  •  {n} selected")
        self.add_btn.setText(f"Add Selected ({n})" if n else "Add Selected")
        self.add_btn.setEnabled(n > 0)

    def selected_apps(self):
        out = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.checkState() == Qt.CheckState.Checked:
                app = item.data(Qt.ItemDataRole.UserRole)
                if app and app["path"].lower() not in self._existing:
                    out.append(app)
        return out


# ---------------------------------------------------------------- Controller
class Controller(QApplication):
    def __init__(self, argv):
        super().__init__(argv)
        self.config = self._load()
        self.edit_mode = False
        self._tiles_hidden = False
        self.tiles = []
        self.popup = None
        self._add_tile = None
        self._icon_provider = _provider
        self.menu_qss = (
            "QMenu{background-color:rgba(10,17,21,245); color:#e8f3f8; border:1px solid rgba(34,211,238,70);"
            "border-radius:10px; padding:6px; font-family:'Segoe UI'; font-size:12px;}"
            "QMenu::item{padding:6px 22px 6px 12px; border-radius:6px;}"
            "QMenu::item:selected{background:rgba(34,211,238,45);}"
            "QMenu::separator{height:1px; background:rgba(255,255,255,30); margin:5px 8px;}")
        self._build_tiles(cascade=True)
        self._build_tray()
        self.installEventFilter(self)
        # Win+D ("Show desktop") minimizes normal windows; bring tiles back
        # within a second so they behave like true desktop widgets.
        self._watch = QTimer(self)
        self._watch.timeout.connect(self._watch_tiles)
        self._watch.start(900)

    def _watch_tiles(self):
        if self._tiles_hidden:
            return
        # After Win+D the shell desktop layer ends up above our windows in
        # z-order (windows stay "visible" but buried). When the desktop is
        # the foreground, raise tiles/popup back above it — and never touch
        # z-order while the user is working in a normal app.
        desktop_fg = False
        try:
            import ctypes
            u = ctypes.windll.user32
            fg = u.GetForegroundWindow()
            if not fg:
                desktop_fg = True
            else:
                buf = ctypes.create_unicode_buffer(256)
                u.GetClassNameW(fg, buf, 256)
                desktop_fg = buf.value in ("Progman", "SHELLDLL_DefView", "SysListView32")
                if not desktop_fg:
                    parent = u.GetParent(fg)
                    if parent:
                        buf2 = ctypes.create_unicode_buffer(256)
                        u.GetClassNameW(parent, buf2, 256)
                        desktop_fg = buf2.value in ("Progman", "SHELLDLL_DefView")
        except Exception:
            desktop_fg = False
        targets = self.tiles + ([self._add_tile] if self._add_tile else [])
        if self.popup:
            targets = targets + [self.popup]
        for t in targets:
            try:
                if t.isMinimized() or not t.isVisible():
                    t.show()
                    if desktop_fg:
                        t.raise_()
                elif desktop_fg:
                    t.raise_()
            except Exception:
                pass

    # config --------------------------------------------------------------
    def _load(self):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        if CONFIG_FILE.exists():
            try:
                cfg = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                # v2 migration: single-colour theme, no sound settings.
                changed = False
                for f in cfg.get("folders", []):
                    for k in ("accent", "sound"):
                        if k in f:
                            f.pop(k); changed = True
                if "sound" in cfg:
                    cfg.pop("sound"); changed = True
                if changed:
                    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
                return cfg
            except Exception:
                pass
        cfg = self._seed()
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
        return cfg

    def _seed(self):
        desktop = Path(os.environ.get("USERPROFILE", "")) / "OneDrive" / "Desktop"
        if not desktop.exists():
            desktop = Path.home() / "Desktop"
        rules = [
            ("AI & Coding", ["claude", "chatgpt", "gemini", "opencode", "antigravity",
                             "visual studio code", "vs code", "notion", "cs50", "cursor"]),
            ("Games", ["steam", "hollow", "blasphemous", "roblox", "epic", "minecraft", "valorant"]),
            ("Tools & Files", ["localsend", "wiztree", "hackerrank", "zeno", "aida", "hwmonitor"]),
        ]
        folders = []
        by_name = {}
        for i, (fname, _) in enumerate(rules + [("Daily Use", [])]):
            f = {"id": str(i + 1), "name": fname, "apps": []}
            folders.append(f); by_name[fname] = f
        if desktop.exists():
            for item in sorted(desktop.iterdir(), key=lambda p: p.name.lower()):
                if item.suffix.lower() not in (".lnk", ".exe"):
                    continue
                low = item.stem.lower()
                target = by_name["Daily Use"]
                for fname, keys in rules:
                    if any(k in low for k in keys):
                        target = by_name[fname]; break
                target["apps"].append({"name": item.stem, "path": str(item)})
        folders = [f for f in folders if f["apps"]] or folders
        return {"folders": folders, "next_id": len(folders) + 1}

    def save(self):
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            CONFIG_FILE.write_text(json.dumps(self.config, indent=2), encoding="utf-8")
        except Exception:
            pass

    # style helpers ---------------------------------------------------------
    def small_btn_qss(self, accent):
        return (f"QPushButton{{background:rgba(255,255,255,10); color:#dff2fa; border:1px solid {accent}66;"
                f"border-radius:9px; padding:4px 10px; font-size:11px; font-family:'Segoe UI';}}"
                f"QPushButton:hover{{background:{accent}33;}}")

    # tiles -----------------------------------------------------------------
    def tile_for(self, fid):
        for t in self.tiles:
            if not t.is_add and t.folder and t.folder["id"] == str(fid):
                return t
        return None

    def _build_tiles(self, cascade=False):
        for t in self.tiles:
            t.close(); t.deleteLater()
        self.tiles = []
        if self._add_tile:
            self._add_tile.close(); self._add_tile.deleteLater(); self._add_tile = None
        folders = self.config.get("folders", [])
        for i, folder in enumerate(folders):
            t = FolderTile(self, folder)
            self.tiles.append(t)
            self._place_tile(t, i, cascade)
        add = FolderTile(self, None)
        self._add_tile = add
        self._place_tile(add, len(folders), cascade)

    def _saved_pos(self, tile, index):
        if tile.is_add:
            saved = self.config.get("add_pos")
        elif tile.folder:
            saved = tile.folder
        else:
            saved = None
        if saved and "x" in saved and "y" in saved:
            return int(saved["x"]), int(saved["y"])
        return 14, 16 + index * 112

    def save_tile_position(self, tile):
        pos = tile.pos()
        if tile.is_add:
            self.config["add_pos"] = {"x": int(pos.x()), "y": int(pos.y())}
        elif tile.folder:
            tile.folder["x"] = int(pos.x())
            tile.folder["y"] = int(pos.y())
        self.save()

    def _place_tile(self, tile, index, cascade=False):
        x, y = self._saved_pos(tile, index)
        if cascade:
            tile.setWindowOpacity(0.0)
            tile.move(x - 36, y)
            tile.show()
            QTimer.singleShot(120 + index * 85,
                              lambda t=tile, xx=x, yy=y: self._slide_in(t, xx, yy))
        else:
            tile.move(x, y); tile.show()

    def _slide_in(self, tile, x, y):
        a = QPropertyAnimation(tile, b"windowOpacity", tile)
        a.setDuration(260); a.setStartValue(0.0); a.setEndValue(1.0); a.start()
        b = QPropertyAnimation(tile, b"pos", tile)
        b.setDuration(300); b.setStartValue(QPoint(x - 36, y)); b.setEndValue(QPoint(x, y))
        b.setEasingCurve(QEasingCurve.Type.OutBack); b.start()

    def reset_tile_positions(self):
        for f in self.config.get("folders", []):
            f.pop("x", None); f.pop("y", None)
        self.config.pop("add_pos", None)
        self.save()
        self._build_tiles(cascade=False)

    def relayout_tiles(self):
        self.reset_tile_positions()

    # tray ------------------------------------------------------------------
    def _build_tray(self):
        icon = QIcon(letter_pixmap("J", 64))
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip(f"Jarvis Phone Folders v{__version__}")
        menu = QMenu()
        menu.setStyleSheet(self.menu_qss)
        self._tray_show = QAction("Hide Tiles", self)
        self._tray_show.triggered.connect(self._toggle_tiles)
        menu.addAction(self._tray_show)
        menu.addAction("New Folder", self.add_folder)
        menu.addAction("Reset Tile Positions", self.reset_tile_positions)
        self._tray_auto = QAction("Start with Windows", self)
        self._tray_auto.setCheckable(True)
        self._tray_auto.setChecked(self._autostart_enabled())
        self._tray_auto.triggered.connect(self._toggle_autostart)
        menu.addAction(self._tray_auto)
        menu.addSeparator()
        menu.addAction("Exit", self.quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda r: self._toggle_tiles() if r == QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.show()
        self._sync_tray_labels()

    def _sync_tray_labels(self):
        visible = any(t.isVisible() for t in self.tiles)
        self._tray_show.setText("Hide Tiles" if visible else "Show Tiles")

    # autostart (shortcut in the user's Startup folder) --------------------
    def _startup_lnk(self):
        appdata = os.environ.get("APPDATA", str(Path.home()))
        return (Path(appdata) / "Microsoft" / "Windows" / "Start Menu"
                / "Programs" / "Startup" / "JarvisFolders.lnk")

    def _autostart_enabled(self):
        return self._startup_lnk().exists()

    def _toggle_autostart(self, checked=False):
        import subprocess
        lnk = self._startup_lnk()
        try:
            if checked:
                lnk.parent.mkdir(parents=True, exist_ok=True)
                if getattr(sys, "frozen", False):
                    target, args = str(Path(sys.executable)), ""
                    workdir = str(Path(sys.executable).parent)
                else:
                    pyw = Path(sys.executable).with_name("pythonw.exe")
                    target = str(pyw if pyw.exists() else sys.executable)
                    args = f'"{Path(__file__).resolve()}"'
                    workdir = str(Path(__file__).resolve().parent)
                def q(s):
                    return "'" + str(s).replace("'", "''") + "'"
                script = (
                    f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(lnk)});"
                    f"$s.TargetPath={q(target)};$s.Arguments={q(args)};"
                    f"$s.WorkingDirectory={q(workdir)};$s.Save()")
                subprocess.run(["powershell", "-NoProfile", "-Command", script],
                               check=True, capture_output=True, timeout=30)
            else:
                lnk.unlink(missing_ok=True)
        except Exception:
            pass
        self._tray_auto.setChecked(self._autostart_enabled())

    def _toggle_tiles(self):
        visible = any(t.isVisible() for t in self.tiles)
        self._tiles_hidden = visible
        for t in self.tiles + ([self._add_tile] if self._add_tile else []):
            t.setVisible(not visible)
        if visible and self.popup:
            self.popup.close_animated()
        self._sync_tray_labels()

    # edit mode ---------------------------------------------------------------
    def set_edit(self, on):
        self.edit_mode = on
        for t in self.tiles:
            t.set_jiggle(on); t.repaint()
        if self._add_tile:
            self._add_tile.repaint()
        if self.popup and not self.popup._closing:
            self.popup.rebuild_grid()

    # folder ops ------------------------------------------------------------
    def open_folder(self, folder, focus_name=False, edit=False):
        if self.popup:
            old = self.popup; self.popup = None
            old.hide(); old.deleteLater()
        if edit:
            self.edit_mode = True
            for t in self.tiles: t.set_jiggle(True)
        tile = self.tile_for(folder["id"])
        self.popup = FolderPopup(self, folder, focus_name=focus_name)
        if tile:
            screen = QApplication.primaryScreen()
            right = screen.availableGeometry().right() if screen else 1920
            ax = tile.x() + tile.width() + 10
            if ax + self.popup.width() > right:
                ax = max(8, tile.x() - self.popup.width() - 10)
            anchor = QPoint(ax, tile.y() + 4)
        else:
            anchor = QPoint(118, 60)
        self.popup.show_animated(anchor)

    def add_folder(self):
        nid = self.config.get("next_id", 100)
        self.config["next_id"] = nid + 1
        idx = len(self.config.get("folders", []))
        folder = {"id": str(nid), "name": "New Folder",
                  "apps": []}
        self.config.setdefault("folders", []).append(folder)
        self.save()
        self._build_tiles(cascade=False)
        self.open_folder(folder, focus_name=True, edit=True)

    def delete_folder(self, folder):
        ret = QMessageBox.question(
            None, "Delete Folder",
            f"Delete '{folder.get('name','Folder')}'?\n\nApps won't be uninstalled, only removed from this folder.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        if ret != QMessageBox.StandardButton.Yes:
            return
        if self.popup:
            self.popup.close_animated(); self.popup = None
        self.config["folders"] = [f for f in self.config["folders"] if f["id"] != folder["id"]]
        self.edit_mode = False
        self.save(); self._build_tiles(cascade=False)

    # app ops -----------------------------------------------------------------
    def folder_by_id(self, fid):
        for f in self.config.get("folders", []):
            if f["id"] == str(fid):
                return f
        return None

    def add_apps(self, folder, items):
        existing = {a["path"].lower() for a in folder.get("apps", [])}
        added = 0
        for it in items:
            if isinstance(it, dict):
                name, p = it.get("name") or Path(it["path"]).stem, it["path"]
            else:
                name, p = Path(it).stem, it
            if p.lower() in existing:
                continue
            folder.setdefault("apps", []).append({"name": name, "path": p})
            existing.add(p.lower()); added += 1
        if added:
            self.save()
            t = self.tile_for(folder["id"])
            if t: t.repaint()
        return added

    def pick_apps(self, folder):
        dlg = AppPickerDialog(folder)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            chosen = dlg.selected_apps()
            if chosen and self.add_apps(folder, chosen):
                pass
            if self.popup and self.popup.folder is folder:
                self.popup.rebuild_grid()

    def remove_app(self, folder, app):
        folder["apps"] = [a for a in folder.get("apps", []) if a["path"] != app["path"]]
        self.save()
        t = self.tile_for(folder["id"])
        if t: t.repaint()
        if self.popup and self.popup.folder is folder:
            self.popup.rebuild_grid()

    def swap_apps(self, folder, path_a, path_b):
        apps = folder.get("apps", [])
        ia = ib = None
        for i, a in enumerate(apps):
            if a["path"] == path_a: ia = i
            if a["path"] == path_b: ib = i
        if ia is not None and ib is not None and ia != ib:
            apps[ia], apps[ib] = apps[ib], apps[ia]
            self.save()
            if self.popup and self.popup.folder is folder:
                self.popup.rebuild_grid()

    def move_app(self, from_fid, path, to_folder):
        src = self.folder_by_id(from_fid)
        if src is None or not path:
            return
        app = next((a for a in src.get("apps", []) if a["path"] == path), None)
        if app is None:
            return
        if src is to_folder:
            return
        src["apps"] = [a for a in src["apps"] if a["path"] != path]
        if not any(a["path"] == path for a in to_folder.get("apps", [])):
            to_folder.setdefault("apps", []).append(app)
        self.save()
        for f in (src, to_folder):
            t = self.tile_for(f["id"])
            if t: t.repaint()
        if self.popup:
            self.popup.rebuild_grid()

    def launch_app(self, app):
        path = app["path"]
        if self.popup:
            self.popup.close_animated()
        try:
            os.startfile(path)
        except Exception:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    # global events ------------------------------------------------------------
    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and self.popup and not self.popup._closing:
            try:
                pos = event.globalPosition().toPoint()
            except Exception:
                pos = None
            if pos is not None and not self.popup.geometry().contains(pos):
                p = self.popup
                QTimer.singleShot(0, p.close_animated)
        return super().eventFilter(obj, event)

def main():
    try:
        app = Controller(sys.argv)
        sys.exit(app.exec())
    except Exception:
        try:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            (CONFIG_DIR / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
        except Exception:
            pass
        raise

if __name__ == "__main__":
    main()
