# VisionForward-Engine
ChronosGlass is a real-time deep learning overlay powered by a custom ConvLSTM architecture. It captures live screen feeds, runs an autoregressive GPU pipeline, and projects a translucent, ghosted visual forecast exactly 1 second into the future with live millisecond-latency benchmarking, keeping your active desktop workspace fully interactive.
# ChronosGlass 🔮

An advanced, real-time spatial-temporal computer vision pipeline that captures live desktop video telemetry and predicts visual sequences exactly **1.0 second into the future**. Powered by a custom **Convolutional LSTM (ConvLSTM)** network, the application features a dual-component suite: an interactive manual coordinate annotation utility and a high-frequency background autoregressive inference engine that projects ghosted future states over your active monitor space.

---

## 🏗️ Project Architecture & Component Structure

The repository is split into two specialized pipeline modules designed to bridge data collection with real-time deep learning inference:

### 1. Manual Image Annotator & Region Selector
* **`region_coords.json` / Bounding Coordinator Tool:** An interactive, lightweight fullscreen Tkinter workspace wrapper allowing you to draw precision bounding configurations over your display canvas. 
* **Manual Target Labeling Profile:** Maps coordinate indexes down to the exact pixel, ensuring that the tracking input feed perfectly references specific region windows on your local desktop layout.

### 2. Autoregressive Predictive Engine (`.ipynb` & `.py`)
* **`model_training.ipynb`:** The complete training script housing the data normalization pipeline, ConvLSTM network architecture, Mean Squared Error (MSE) loss metrics, and optimization loops.
* **`live_predictor.py`:** The multi-threaded runtime engine. A background capture loop continuously samples desktop screen pixels, streams them through the PyTorch model weights via a 25-step recursive look-ahead sequence, and pipes the output into a transparent, glass-panel PyQt5 HUD overlay running with millisecond latency benchmarking watermarks.

---

## 🛠️ System Requirements & Technical Stack

* **Operating System:** Windows 10/11 (DPI-aware process adjustments included)
* **Deep Learning Runtime:** PyTorch (CUDA acceleration strongly recommended for real-time <40ms processing loops)
* **GUI Environment:** PyQt5, Tkinter
* **Image Processing Engine:** OpenCV-Python, Pillow (PIL), NumPy

---

## 🚀 Getting Started & Execution Flow

### Step 1: Install Dependencies
Ensure you are operating in a Python environment with your GPU paths properly linked:
```bash
pip install torch torchvision numpy opencv-python Pillow PyQt5