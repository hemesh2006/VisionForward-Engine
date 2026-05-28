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

import torch
import torch.nn as nn

from PyQt5.QtWidgets import (QApplication, QWidget, QMainWindow, QLabel,
                             QPushButton, QSlider, QVBoxLayout, QHBoxLayout, QFrame)
from PyQt5.QtCore    import Qt, QTimer, QRect
from PyQt5.QtGui     import QPainter, QPen, QColor, QBrush, QImage, QPixmap, QFont

if sys.platform == "win32":
    ctypes.windll.shcore.SetProcessDpiAwareness(1)

COORDS_FILE = "region_coords.json"

# =========================================================
# 1. MODEL ARCHITECTURE DEFINITION
# =========================================================
class ConvLSTMCell(nn.Module):
    def __init__(self, input_dim, hidden_dim, kernel_size=3):
        super(ConvLSTMCell, self).__init__()
        self.input_dim = input_dim
        self.hidden_dim = hidden_dim
        self.kernel_size = kernel_size
        self.padding = kernel_size // 2

        self.conv = nn.Conv2d(
            in_channels=self.input_dim + self.hidden_dim,
            out_channels=4 * self.hidden_dim,
            kernel_size=self.kernel_size,
            padding=self.padding
        )

    def forward(self, input_tensor, cur_state):
        h_cur, c_cur = cur_state
        combined = torch.cat([input_tensor, h_cur], dim=1)
        combined_conv = self.conv(combined)
        
        cc_i, cc_f, cc_o, cc_g = torch.split(combined_conv, self.hidden_dim, dim=1)
        
        i = torch.sigmoid(cc_i)
        f = torch.sigmoid(cc_f)
        o = torch.sigmoid(cc_o)
        g = torch.tanh(cc_g)

        c_next = f * c_cur + i * g
        h_next = o * torch.tanh(c_next)

        return h_next, c_next

class NextFramePredictor(nn.Module):
    def __init__(self, input_channels=3, hidden_channels=64):
        super(NextFramePredictor, self).__init__()
        self.hidden_channels = hidden_channels
        self.conv_lstm_cell = ConvLSTMCell(input_dim=input_channels, hidden_dim=hidden_channels)
        self.output_conv = nn.Conv2d(in_channels=hidden_channels, out_channels=input_channels, kernel_size=1)

    def forward(self, x):
        b, seq_len, c, h, w = x.size()
        h_state = torch.zeros(b, self.hidden_channels, h, w, device=x.device)
        c_state = torch.zeros(b, self.hidden_channels, h, w, device=x.device)
        
        for t in range(seq_len):
            h_state, c_state = self.conv_lstm_cell(x[:, t, :, :, :], (h_state, c_state))
            
        output = self.output_conv(h_state)
        return torch.sigmoid(output)


# ── JSON HELPERS ───────────────────────────────────────────────────────────
def save_region(region):
    x1, y1, x2, y2 = region
    data = {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "width": x2 - x1, "height": y2 - y1, "timestamp": datetime.now().isoformat()}
    with open(COORDS_FILE, "w") as f: json.dump(data, f, indent=2)

def load_region():
    if not os.path.exists(COORDS_FILE): return None
    try:
        with open(COORDS_FILE) as f: d = json.load(f)
        return (d["x1"], d["y1"], d["x2"], d["y2"])
    except Exception: return None


# ── REGION SELECTOR ────────────────────────────────────────────────────────
def select_region():
    result = {}
    root = tk.Tk()
    root.attributes("-fullscreen", True, "-alpha", 0.25, "-topmost", True)
    canvas = tk.Canvas(root, bg="gray", cursor="cross")
    canvas.pack(fill="both", expand=True)
    state = {"drawing": False, "rect": None, "sx": 0, "sy": 0, "dx": 0, "dy": 0}

    def on_press(e):
        state.update(drawing=True, sx=e.x_root, sy=e.y_root, dx=e.x, dy=e.y)
        if state["rect"]: canvas.delete(state["rect"])
        state["rect"] = canvas.create_rectangle(e.x, e.y, e.x, e.y, outline="#FF3B3B", width=3)
    def on_drag(e):
        if state["drawing"]: canvas.coords(state["rect"], state["dx"], state["dy"], e.x, e.y)
    def on_release(e):
        result["region"] = (min(state["sx"], e.x_root), min(state["sy"], e.y_root), max(state["sx"], e.x_root), max(state["sy"], e.y_root))
        root.destroy()

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.mainloop()
    return result.get("region")


# ═══════════════════════════════════════════════════════════════════════════
#  3. GLASS OVERLAY LAYER WITH TRANSPARENT FUTURE PREDICTIONS
# ═══════════════════════════════════════════════════════════════════════════
class BorderOverlay(QWidget):
    def __init__(self, region, parent=None):
        super().__init__(parent)
        self.x1, self.y1, self.x2, self.y2 = region
        self.setGeometry(self.x1, self.y1, self.x2 - self.x1, self.y2 - self.y1)
        
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_NoSystemBackground)

        self._current_prediction = None
        self._inference_time_ms = 0.0
        self._active_forecasting = False
        self._dash_offset = 0

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._animate_borders)
        self._timer.start(50)
        self.show()

    def update_prediction_frame(self, pred_bgr, inference_time):
        self._inference_time_ms = inference_time
        h, w, c = pred_bgr.shape
        q_img = QImage(pred_bgr.data, w, h, c * w, QImage.Format_BGR888)
        self._current_prediction = QPixmap.fromImage(q_img).scaled(self.width(), self.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        self.update()

    def set_forecasting_active(self, status: bool):
        self._active_forecasting = status
        if not status: self._current_prediction = None
        self.update()

    def _animate_borders(self):
        self._dash_offset = (self._dash_offset + 2) % 40
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        rect = QRect(0, 0, w, h)

        # Draw the model's 1-second future frame map as a translucent blueprint
        if self._active_forecasting and self._current_prediction is not None:
            painter.setOpacity(0.50)  # 50% opacity blend for clean contrast adjustment
            painter.drawPixmap(0, 0, self._current_prediction)
            painter.setOpacity(1.0)

        # Border framework lines
        border_color = QColor(232, 180, 50) if self._active_forecasting else QColor(80, 220, 255)
        dash_pen = QPen(border_color, 2, Qt.CustomDashLine)
        dash_pen.setDashPattern([8, 4])
        dash_pen.setDashOffset(self._dash_offset)
        painter.setPen(dash_pen)
        painter.drawRect(rect.adjusted(1, 1, -1, -1))

        # Status text rendering
        painter.setFont(QFont("Consolas", 9, QFont.Bold))
        if self._active_forecasting:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(0, 0, 0, 160)))
            painter.drawRect(4, h - 22, 165, 18)
            painter.setPen(QColor(255, 180, 50))
            painter.drawText(8, h - 9, f"🔮 +1s Forecast | {self._inference_time_ms:.1f}ms")
        else:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(0, 0, 0, 140)))
            painter.drawRect(4, h - 22, 90, 18)
            painter.setPen(QColor(80, 220, 255))
            painter.drawText(8, h - 9, "⏸ Engine Idle")

        painter.end()


# ═══════════════════════════════════════════════════════════════════════════
#  4. MULTI-STEP AUTOREGRESSIVE LOOK-AHEAD INFERENCE ENGINE
# ═══════════════════════════════════════════════════════════════════════════
class LiveInferenceEngine:
    def __init__(self, region, ui_callback):
        self.region = region
        self.ui_callback = ui_callback
        self._stop_event = threading.Event()
        self._thread = None
        
        self.seq_len = 5
        self.target_size = (256, 256)
        
        # -----------------------------------------------------
        # CONFIGURATION PARAMETERS FOR 1-SECOND FUTURE GENERATION
        # -----------------------------------------------------
        self.TARGET_FPS = 25  # Matches your video target cadence profile
        self.LOOK_AHEAD_FRAMES = 25  # 25 frames step transitions = 1.0 Second Forecast Window
        
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.model = NextFramePredictor(input_channels=3, hidden_channels=64).to(self.device)
        self.weights_path = "best_video_next_frame_model.pth"
        
        if os.path.exists(self.weights_path):
            checkpoint = torch.load(self.weights_path, map_location=self.device)
            self.model.load_state_dict(checkpoint['model_state_dict'])
            self.model.eval()
            print(f"[ENGINE] Loaded weights profile.")
        else:
            print("[WARNING] Weights missing. Using uninitialized state layers.")

    def start(self):
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._orchestrate_stream, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread: self._thread.join()

    def is_active(self):
        return self._thread is not None and self._thread.is_alive()

    def _orchestrate_stream(self):
        x1, y1, x2, y2 = self.region
        w, h = (x2 - x1) & ~1, (y2 - y1) & ~1
        frame_history_window = []

        while not self._stop_event.is_set():
            t_start = time.time()
            
            # 1. Grab raw screen pixels frame
            img = ImageGrab.grab(bbox=(x1, y1, x1 + w, y1 + h))
            frame_bgr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
            
            # 2. Normalize and format to torch tensor inputs structure
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            frame_resized = cv2.resize(frame_rgb, self.target_size)
            frame_norm = frame_resized.astype(np.float32) / 255.0
            frame_tensor = np.transpose(frame_norm, (2, 0, 1))
            
            frame_history_window.append(frame_tensor)
            if len(frame_history_window) > self.seq_len:
                frame_history_window.pop(0)
                
            # 3. If history queue path is full, trigger recursive look-ahead forecast loops
            if len(frame_history_window) == self.seq_len:
                # Deep copy current history stack to prevent breaking raw background context tracks
                working_sequence = list(frame_history_window)
                
                # Global inference loop execution block
                with torch.no_grad():
                    for step in range(self.LOOK_AHEAD_FRAMES):
                        # Convert look-ahead list to PyTorch input format -> (1, 5, 3, 256, 256)
                        input_tensor = torch.tensor(np.array(working_sequence), dtype=torch.float32).unsqueeze(0).to(self.device)
                        
                        # Generate the next immediate frame output tensor -> (1, 3, 256, 256)
                        predicted_tensor = self.model(input_tensor)
                        
                        # Squeeze out structural array formats to append directly back to context buffers
                        next_step_tensor = predicted_tensor.squeeze(0).cpu().numpy()
                        
                        # Slide history window sequence ahead recursively
                        working_sequence.append(next_step_tensor)
                        working_sequence.pop(0)
                
                # 4. Final step execution cleanup -> Convert final 1s forecast map into display pixels
                final_pred_np = np.transpose(working_sequence[-1], (1, 2, 0)) # Extract final element shape layout
                final_pred_np = np.clip(final_pred_np, 0.0, 1.0) * 255.0
                final_pred_np = final_pred_np.astype(np.uint8)
                pred_bgr = cv2.cvtColor(final_pred_np, cv2.COLOR_RGB2BGR)
                
                t_latency_ms = (time.time() - t_start) * 1000.0
                self.ui_callback(pred_bgr, t_latency_ms)
                
            # Restrain loop process parameters to maintain target capturing intervals
            t_elapsed = time.time() - t_start
            if t_elapsed < 0.04: time.sleep(0.04 - t_elapsed)


# ── CONTROL PANEL ──────────────────────────────────────────────────────────
class ControlPanel(QMainWindow):
    def __init__(self):
        super().__init__()
        self.engine = None; self.overlay = None; self.region = None
        self.setWindowTitle("Predictive Screen Engine")
        self.setFixedSize(340, 200)
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.Window)
        self._apply_style()
        self._build_ui()

    def _apply_style(self):
        self.setStyleSheet("""
            QMainWindow, QWidget#central { background: #0f0f13; }
            QLabel#title { color: #e0e0ff; font-size: 14px; font-weight: 700; letter-spacing: 1.5px; }
            QLabel#region_lbl { color: #6688aa; font-size: 11px; font-family: 'Consolas', monospace; }
            QPushButton { border-radius: 6px; font-size: 12px; font-weight: 600; padding: 7px 16px; border: none; }
            QPushButton#sel_btn { background: #1e2a3a; color: #50b8e8; border: 1px solid #50b8e8; }
            QPushButton#sel_btn:hover { background: #253345; }
            QPushButton#engine_btn { background: #1a3a1a; color: #50e870; border: 1px solid #50e870; }
            QPushButton#engine_btn:hover { background: #204520; }
            QPushButton#save_btn { background: #1a2a3a; color: #e8c050; border: 1px solid #e8c050; font-size: 11px; padding: 4px 10px; }
            QFrame#divider { background: #1e2a3a; }
        """)

    def _build_ui(self):
        central = QWidget(); central.setObjectName("central")
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)

        # TO THIS:
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)

        title = QLabel("🔮 1-SECOND LOOK-AHEAD ENGINE"); title.setObjectName("title")
        layout.addWidget(title)
        div = QFrame(); div.setObjectName("divider"); div.setFixedHeight(1); layout.addWidget(div)

        self.region_lbl = QLabel("No region selected"); self.region_lbl.setObjectName("region_lbl")
        layout.addWidget(self.region_lbl)

        btn_row = QHBoxLayout(); btn_row.setSpacing(10)
        self.sel_btn = QPushButton("⊹ Select Region"); self.sel_btn.setObjectName("sel_btn")
        self.engine_btn = QPushButton("▶ Live Forecast"); self.engine_btn.setObjectName("engine_btn")
        self.engine_btn.setEnabled(False)
        self.sel_btn.clicked.connect(self._select_region)
        self.engine_btn.clicked.connect(self._toggle_engine)
        btn_row.addWidget(self.sel_btn); btn_row.addWidget(self.engine_btn)
        layout.addLayout(btn_row)

        json_row = QHBoxLayout(); json_row.setSpacing(10)
        self.save_btn = QPushButton("💾 Save Coords"); self.save_btn.setObjectName("save_btn")
        self.load_btn = QPushButton("📂 Load Coords"); self.load_btn.setObjectName("save_btn")
        self.save_btn.setEnabled(False)
        self.save_btn.clicked.connect(self._save_coords)
        self.load_btn.clicked.connect(self._load_coords)
        json_row.addWidget(self.save_btn); json_row.addWidget(self.load_btn)
        layout.addLayout(json_row)

        self.status_lbl = QLabel("Ready"); self.status_lbl.setStyleSheet("color:#555;font-size:11px;font-style:italic;")
        layout.addWidget(self.status_lbl)

        saved = load_region()
        if saved: self._apply_region(saved, restored=True)

    def _apply_region(self, region, restored=False):
        self.region = region
        x1, y1, x2, y2 = region
        suffix = "  ↺ loaded JSON" if restored else ""
        self.region_lbl.setText(f"({x1}, {y1}) → ({x2}, {y2})   [{x2-x1}×{y2-y1} px]{suffix}")
        self.engine_btn.setEnabled(True); self.save_btn.setEnabled(True)
        if self.overlay: self.overlay.close()
        self.overlay = BorderOverlay(region)

    def _select_region(self):
        self.hide(); QApplication.processEvents(); time.sleep(0.15)
        region = select_region()
        self.show()
        if region:
            self._apply_region(region)
            save_region(region)

    def _save_coords(self):
        if self.region: save_region(self.region)
    def _load_coords(self):
        region = load_region()
        if region: self._apply_region(region, restored=True)

    def _toggle_engine(self):
        if self.engine and self.engine.is_active():
            self.engine.stop()
            if self.overlay: self.overlay.set_forecasting_active(False)
            self.engine_btn.setText("▶ Live Forecast")
            self.engine_btn.setStyleSheet("")
            self.sel_btn.setEnabled(True)
        else:
            self.engine = LiveInferenceEngine(self.region, self.overlay.update_prediction_frame if self.overlay else None)
            self.engine.start()
            if self.overlay: self.overlay.set_forecasting_active(True)
            self.engine_btn.setText("⏹ Stop Engine")
            self.engine_btn.setStyleSheet("background:#3a1a1a;color:#e85050;border:1px solid #e85050;")
            self.sel_btn.setEnabled(False)

    def closeEvent(self, event):
        if self.engine and self.engine.is_active(): self.engine.stop()
        if self.overlay: self.overlay.close()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    panel = ControlPanel()
    panel.show()
    sys.exit(app.exec_())