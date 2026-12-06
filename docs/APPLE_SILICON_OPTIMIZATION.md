# Apple Silicon M2 (16GB RAM / 256GB SSD) Optimization Guide

1. **Python 3.11 Native `arm64` Virtual Environments**
   - Always use `/Users/mohinkhan/.local/bin/python3.11` (`arm64`) rather than Rosetta or Python 3.14 for `backend/.venv` and `ai_engine/.venv`.
2. **PyTorch MPS + CPU Fallback**
   - `AI_DEVICE=auto` selects `mps` (Apple Metal GPU) when available and automatically falls back to `cpu` if any operator fails on MPS.
3. **Memory & Thermal Budgeting (16GB Unified Memory)**
   - Keep `AI_INFERENCE_WIDTH=640` and `AI_PROCESS_FPS=5` for single-camera local testing.
   - Use nano/small detection models (`yolov8n` / quantized ONNX) rather than `x`/`l` models.
4. **256GB SSD Protection**
   - Continuous 24/7 video recording is **disabled**.
   - Only pre/post-event violation clips (`VIDEO_CLIP_PRE_SECONDS=3`) and JPEG crops are saved.
   - Point `EVIDENCE_BASE_PATH` in `.env` to an external USB-C SSD (e.g., `/Volumes/TrafficSSD/evidence`) when testing long video runs.
