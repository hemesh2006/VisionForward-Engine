import sys
import os
import json
import threading
import time
import ctypes
import tkinter as tk
from datetime import datetime

import cv2
import numpy as np
from PIL import ImageGrab

from PyQt5.QtWidgets import (QApplication, QWidget, QMainWindow, QLabel,
                              QPushButton, QSlider, QVBoxLayout, QHBoxLayout, QFrame)
from PyQt5.QtCore    import Qt, QTimer, QRect
from PyQt5.QtGui     import QPainter, QPen, QColor, QBrush

# ── DPI fix ─────────────────────────────────────────────────────────────────
if sys.platform == "win32":
    ctypes.windll.shcore.SetProcessDpiAwareness(1)

COORDS_FILE = "region_coords.json"


# ═══════════════════════════════════════════════════════════════════════════
#  1.  JSON HELPERS
# ═══════════════════════════════════════════════════════════════════════════

def save_region(region):
    x1, y1, x2, y2 = region
    data = {
        "x1": x1, "y1": y1,
        "x2": x2, "y2": y2,
        "width":  x2 - x1,
        "height": y2 - y1,
        "timestamp": datetime.now().isoformat()
    }
    with open(COORDS_FILE, "w") as f:
        json.dump(data, f, indent=2)
    print(f"[COORDS] Saved → {COORDS_FILE}")


def load_region():
    if not os.path.exists(COORDS_FILE):
        return None
    try:
        with open(COORDS_FILE) as f:
            d = json.load(f)
        return (d["x1"], d["y1"], d["x2"], d["y2"])
    except Exception as e:
        print(f"[COORDS] Load failed: {e}")
        return None


# ═══════════════════════════════════════════════════════════════════════════
#  2.  REGION SELECTOR  (tkinter fullscreen overlay)
# ═══════════════════════════════════════════════════════════════════════════

def select_region():
    result = {}

    root = tk.Tk()
    root.attributes("-fullscreen", True)
    root.attributes("-alpha", 0.25)
    root.attributes("-topmost", True)

    canvas = tk.Canvas(root, bg="gray", cursor="cross")
    canvas.pack(fill="both", expand=True)

    state = {"drawing": False, "rect": None,
             "sx": 0, "sy": 0, "dx": 0, "dy": 0}

    def on_press(e):
        state.update(drawing=True, sx=e.x_root, sy=e.y_root,
                     dx=e.x, dy=e.y)
        if state["rect"]:
            canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(
            e.x, e.y, e.x, e.y, outline="#FF3B3B", width=3)

    def on_drag(e):
        if state["drawing"]:
            canvas.coords(state["rect"], state["dx"], state["dy"], e.x, e.y)

    def on_release(e):
        result["region"] = (
            min(state["sx"], e.x_root), min(state["sy"], e.y_root),
            max(state["sx"], e.x_root), max(state["sy"], e.y_root),
        )
        root.destroy()

    canvas.bind("<ButtonPress-1>",   on_press)
    canvas.bind("<B1-Motion>",       on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.mainloop()
    return result.get("region")


# ═══════════════════════════════════════════════════════════════════════════
#  3.  TRANSPARENT BORDER OVERLAY  (PyQt5)
# ═══════════════════════════════════════════════════════════════════════════

class BorderOverlay(QWidget):
    def __init__(self, region, parent=None):
        super().__init__(parent)
        x1, y1, x2, y2 = region
        self._margin = 4

        self.setGeometry(
            x1 - self._margin,
            y1 - self._margin,
            (x2 - x1) + self._margin * 2,
            (y2 - y1) + self._margin * 2
        )
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool |
            Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)

        self._dash_offset = 0
        self._pulse       = 0.0
        self._pulse_dir   = 1
        self._recording   = False

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate)
        self._timer.start(40)
        self.show()

    def set_recording(self, recording: bool):
        self._recording = recording
        self.update()

    def _animate(self):
        self._dash_offset = (self._dash_offset + 2) % 40
        self._pulse += 0.06 * self._pulse_dir
        if self._pulse >= 1.0:
            self._pulse = 1.0; self._pulse_dir = -1
        elif self._pulse <= 0.0:
            self._pulse = 0.0; self._pulse_dir = 1
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        rect = QRect(2, 2, w - 4, h - 4)

        # Glow
        if self._recording:
            glow_color = QColor(255, 50, 50, int(60 + 80 * self._pulse))
        else:
            glow_color = QColor(50, 200, 255, int(30 + 50 * self._pulse))

        for spread in range(8, 0, -2):
            painter.setPen(QPen(glow_color, spread, Qt.SolidLine))
            painter.drawRect(rect.adjusted(-spread//2, -spread//2,
                                            spread//2,  spread//2))

        # Corner markers
        corner_color = QColor(255, 80, 80) if self._recording else QColor(80, 220, 255)
        pen = QPen(corner_color, 3, Qt.SolidLine)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        clen = 20

        corners = [
            [(rect.left(),  rect.top() + clen, rect.left(),  rect.top()),
             (rect.left(),  rect.top(),         rect.left() + clen, rect.top())],
            [(rect.right(), rect.top() + clen, rect.right(), rect.top()),
             (rect.right(), rect.top(),         rect.right() - clen, rect.top())],
            [(rect.left(),  rect.bottom() - clen, rect.left(),  rect.bottom()),
             (rect.left(),  rect.bottom(),         rect.left() + clen, rect.bottom())],
            [(rect.right(), rect.bottom() - clen, rect.right(), rect.bottom()),
             (rect.right(), rect.bottom(),         rect.right() - clen, rect.bottom())],
        ]
        for corner in corners:
            for x1, y1, x2, y2 in corner:
                painter.drawLine(x1, y1, x2, y2)

        # Animated dashed border
        dash_color = QColor(255, 120, 120, 200) if self._recording else QColor(120, 220, 255, 180)
        dash_pen = QPen(dash_color, 1.5, Qt.CustomDashLine)
        dash_pen.setDashPattern([6, 4])
        dash_pen.setDashOffset(self._dash_offset)
        painter.setPen(dash_pen)
        painter.drawRect(rect)

        # REC dot
        if self._recording:
            dot_alpha = int(180 + 75 * self._pulse)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(255, 50, 50, dot_alpha)))
            painter.drawEllipse(rect.right() - 14, rect.top() + 4, 10, 10)

        painter.end()


# ═══════════════════════════════════════════════════════════════════════════
#  4.  SCREEN RECORDER  (background thread)
# ═══════════════════════════════════════════════════════════════════════════

class ScreenRecorder:
    def __init__(self, region, fps=20, output_dir="recordings"):
        self.region      = region
        self.fps         = fps
        self.output_dir  = output_dir
        self._stop_event = threading.Event()
        self._thread     = None
        self.out_path    = None

    def start(self):
        os.makedirs(self.output_dir, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.out_path = os.path.join(self.output_dir, f"rec_{ts}.mp4")
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._record, daemon=True)
        self._thread.start()
        print(f"[REC] Started → {self.out_path}")

    def stop(self):
        self._stop_event.set()
        if self._thread:
            self._thread.join()
        print(f"[REC] Saved   → {self.out_path}")

    def is_recording(self):
        return self._thread is not None and self._thread.is_alive()

    def _record(self):
        x1, y1, x2, y2 = self.region
        w = (x2 - x1) & ~1
        h = (y2 - y1) & ~1
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(self.out_path, fourcc, self.fps, (w, h))
        interval = 1.0 / self.fps

        while not self._stop_event.is_set():
            t0 = time.time()
            img   = ImageGrab.grab(bbox=(x1, y1, x1 + w, y1 + h))
            frame = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
            writer.write(frame)
            wait = interval - (time.time() - t0)
            if wait > 0:
                time.sleep(wait)

        writer.release()


# ═══════════════════════════════════════════════════════════════════════════
#  5.  CONTROL PANEL  (PyQt5)
# ═══════════════════════════════════════════════════════════════════════════

class ControlPanel(QMainWindow):
    def __init__(self):
        super().__init__()
        self.recorder = None
        self.overlay  = None
        self.region   = None

        self.setWindowTitle("Screen Recorder")
        self.setFixedSize(340, 230)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Window)
        self._apply_style()
        self._build_ui()

    def _apply_style(self):
        self.setStyleSheet("""
            QMainWindow, QWidget#central { background: #0f0f13; }
            QLabel#title {
                color: #e0e0ff; font-size: 15px;
                font-weight: 700; letter-spacing: 2px;
            }
            QLabel#region_lbl {
                color: #6688aa; font-size: 11px;
                font-family: 'Consolas', monospace;
            }
            QPushButton {
                border-radius: 6px; font-size: 12px;
                font-weight: 600; padding: 6px 16px; border: none;
            }
            QPushButton#sel_btn {
                background: #1e2a3a; color: #50b8e8;
                border: 1px solid #50b8e8;
            }
            QPushButton#sel_btn:hover    { background: #253345; }
            QPushButton#sel_btn:disabled { color: #334; border-color: #334; }
            QPushButton#rec_btn {
                background: #1a3a1a; color: #50e870;
                border: 1px solid #50e870;
            }
            QPushButton#rec_btn:hover    { background: #204520; }
            QPushButton#rec_btn:disabled { color: #334; border-color: #334; }
            QPushButton#save_btn {
                background: #1a2a3a; color: #e8c050;
                border: 1px solid #e8c050; font-size: 11px; padding: 4px 10px;
            }
            QPushButton#save_btn:hover   { background: #22304a; }
            QSlider::groove:horizontal {
                height: 4px; background: #1e2a3a; border-radius: 2px;
            }
            QSlider::handle:horizontal {
                background: #50b8e8; width: 14px; height: 14px;
                margin: -5px 0; border-radius: 7px;
            }
            QSlider::sub-page:horizontal {
                background: #50b8e8; border-radius: 2px;
            }
            QFrame#divider { background: #1e2a3a; }
        """)

    def _build_ui(self):
        central = QWidget(); central.setObjectName("central")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        # Title
        title = QLabel("⬛ SCREEN RECORDER"); title.setObjectName("title")
        layout.addWidget(title)

        div = QFrame(); div.setObjectName("divider")
        div.setFixedHeight(1); layout.addWidget(div)

        # Region label
        self.region_lbl = QLabel("No region selected")
        self.region_lbl.setObjectName("region_lbl")
        layout.addWidget(self.region_lbl)

        # FPS row
        fps_row = QHBoxLayout()
        fps_lbl = QLabel("FPS"); fps_lbl.setStyleSheet("color:#6688aa;font-size:11px;")
        self.fps_val_lbl = QLabel("20")
        self.fps_val_lbl.setStyleSheet("color:#50b8e8;font-size:11px;min-width:24px;")
        self.fps_slider = QSlider(Qt.Horizontal)
        self.fps_slider.setRange(5, 60); self.fps_slider.setValue(20)
        self.fps_slider.valueChanged.connect(lambda v: self.fps_val_lbl.setText(str(v)))
        fps_row.addWidget(fps_lbl)
        fps_row.addWidget(self.fps_slider)
        fps_row.addWidget(self.fps_val_lbl)
        layout.addLayout(fps_row)

        # Main buttons
        btn_row = QHBoxLayout(); btn_row.setSpacing(10)
        self.sel_btn = QPushButton("⊹ Select Region"); self.sel_btn.setObjectName("sel_btn")
        self.rec_btn = QPushButton("▶  Start");        self.rec_btn.setObjectName("rec_btn")
        self.rec_btn.setEnabled(False)
        self.sel_btn.clicked.connect(self._select_region)
        self.rec_btn.clicked.connect(self._toggle_recording)
        btn_row.addWidget(self.sel_btn)
        btn_row.addWidget(self.rec_btn)
        layout.addLayout(btn_row)

        # Save / Load JSON buttons
        json_row = QHBoxLayout(); json_row.setSpacing(10)
        self.save_btn = QPushButton("💾 Save Coords"); self.save_btn.setObjectName("save_btn")
        self.load_btn = QPushButton("📂 Load Coords"); self.load_btn.setObjectName("save_btn")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save_coords)
        self.load_btn.clicked.connect(self._load_coords)
        json_row.addWidget(self.save_btn)
        json_row.addWidget(self.load_btn)
        layout.addLayout(json_row)

        # Status
        self.status_lbl = QLabel("Ready")
        self.status_lbl.setStyleSheet("color:#444;font-size:11px;font-style:italic;")
        layout.addWidget(self.status_lbl)

        # Auto-restore last saved region on startup
        saved = load_region()
        if saved:
            self._apply_region(saved, restored=True)

    # ── helpers ──────────────────────────────────────────────────────────────

    def _apply_region(self, region, restored=False):
        self.region = region
        x1, y1, x2, y2 = region
        suffix = "  ↺ restored" if restored else ""
        self.region_lbl.setText(
            f"({x1}, {y1}) → ({x2}, {y2})   [{x2-x1} × {y2-y1} px]{suffix}")
        self.rec_btn.setEnabled(True)
        self.save_btn.setEnabled(True)

        if self.overlay:
            self.overlay.close()
        self.overlay = BorderOverlay(region)

    def _set_status(self, text, color="#444"):
        self.status_lbl.setText(text)
        self.status_lbl.setStyleSheet(
            f"color:{color};font-size:11px;font-style:italic;")

    # ── slots ────────────────────────────────────────────────────────────────

    def _select_region(self):
        self.hide()
        QApplication.processEvents()
        time.sleep(0.15)

        region = select_region()

        self.show()
        if region:
            self._apply_region(region)
            save_region(region)          # auto-save on every new selection
            self._set_status("Region selected & saved.", "#50b8e8")

    def _save_coords(self):
        if self.region:
            save_region(self.region)
            self._set_status(f"Coords saved → {COORDS_FILE}", "#e8c050")

    def _load_coords(self):
        region = load_region()
        if region:
            self._apply_region(region, restored=True)
            self._set_status(f"Coords loaded from {COORDS_FILE}", "#e8c050")
        else:
            self._set_status("No saved coords found.", "#e85050")

    def _toggle_recording(self):
        if self.recorder and self.recorder.is_recording():
            # STOP
            self.recorder.stop()
            if self.overlay:
                self.overlay.set_recording(False)
            self.rec_btn.setText("▶  Start")
            self.rec_btn.setStyleSheet("")
            self.sel_btn.setEnabled(True)
            self.save_btn.setEnabled(True)
            self.load_btn.setEnabled(True)
            self._set_status(
                f"Saved: {os.path.basename(self.recorder.out_path)}", "#50e870")
        else:
            # START
            self.recorder = ScreenRecorder(
                region=self.region, fps=self.fps_slider.value())
            self.recorder.start()
            if self.overlay:
                self.overlay.set_recording(True)
            self.rec_btn.setText("⏹  Stop")
            self.rec_btn.setStyleSheet(
                "background:#3a1a1a;color:#e85050;border:1px solid #e85050;")
            self.sel_btn.setEnabled(False)
            self.save_btn.setEnabled(False)
            self.load_btn.setEnabled(False)
            self._set_status("● Recording…", "#e85050")

    def closeEvent(self, event):
        if self.recorder and self.recorder.is_recording():
            self.recorder.stop()
        if self.overlay:
            self.overlay.close()
        event.accept()


# ═══════════════════════════════════════════════════════════════════════════
#  6.  ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    panel = ControlPanel()
    panel.show()
    sys.exit(app.exec_())