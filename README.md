# Smart Traffic AI

**AI-Powered Traffic Monitoring, Vehicle Recognition & Violation Management Platform**  
*Target Pilot: Jaipur, Rajasthan (Local-first development on Apple Silicon M2)*

---

## Architecture Overview

Smart Traffic AI is organized into four decoupled layers:

1. **AI Engine (`ai_engine/`)** — Modular computer vision pipeline (RTSP/video ingestion, vehicle detection with Apple Silicon `mps`/CPU fallback, ByteTrack tracking, ANPR/OCR, helmet & seatbelt compliance with quality gating, signal-state & stop-line/zebra-crossing violation analysis, and tamper-evident SHA-256 evidence packaging).
2. **Backend API (`backend/`)** — Python 3.11 + FastAPI + SQLAlchemy (async) + Alembic + PostgreSQL 16. Handles JWT auth/rotation/revocation, RBAC (6 roles, 15 permissions), encrypted camera credentials, violation review workflows, WebSocket alerts, evidence media streaming, CSV/PDF reports, audit logs, and mock VAHAN/e-Challan interfaces.
3. **Flutter Mobile (`flutter_mobile/`)** — Field officer app (Android / iOS-ready) using Riverpod, Dio, GoRouter, FlutterSecureStorage, and Material 3.
4. **Flutter Web Admin (`flutter_admin/`)** — Control room & administrator web dashboard using Riverpod, Dio, GoRouter, and Material 3.

---

## Quick Start (Local Apple Silicon M2)

### 1. Start PostgreSQL & Backend API
```bash
brew services start postgresql@16
cd "/Users/mohinkhan/Documents/Projects/SMART TRAFFIC AI/backend"
source .venv/bin/activate
alembic upgrade head
python -m app.database.seed
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- Swagger OpenAPI docs: `http://127.0.0.1:8000/docs`
- Local dev seeded admin: `admin@smarttraffic.dev` / `ChangeMe@Jaipur2026`

### 2. Run Automated Tests
```bash
cd "/Users/mohinkhan/Documents/Projects/SMART TRAFFIC AI/ai_engine" && .venv/bin/pytest -v
cd "/Users/mohinkhan/Documents/Projects/SMART TRAFFIC AI/backend" && .venv/bin/pytest -v
```

### 3. Run Local AI Camera Worker (Test Video or Authorized RTSP)
```bash
cd "/Users/mohinkhan/Documents/Projects/SMART TRAFFIC AI"
ai_engine/.venv/bin/python scripts/run_camera_worker.py \
  --camera-id <CAMERA_UUID> \
  --source /path/to/sample_traffic.mp4 \
  --source-type file \
  --email admin@smarttraffic.dev \
  --password ChangeMe@Jaipur2026
```

### 4. Run Flutter Mobile & Flutter Web Admin
```bash
cd "/Users/mohinkhan/Documents/Projects/SMART TRAFFIC AI/flutter_mobile"
flutter pub get && flutter analyze && flutter test

cd "/Users/mohinkhan/Documents/Projects/SMART TRAFFIC AI/flutter_admin"
flutter pub get && flutter analyze && flutter test
flutter run -d chrome --web-port 8080
```

---

## Documentation
- [API Reference](docs/API_REFERENCE.md)
- [Government Pilot & Compliance Architecture](docs/GOVERNMENT_PILOT_AND_COMPLIANCE.md)
- [Apple Silicon M2 Optimization Guide](docs/APPLE_SILICON_OPTIMIZATION.md)
- [Future Production Infrastructure](infrastructure/README.md)

---

## Implementation Status

- [x] **Phase 1:** Root structure, PostgreSQL 16 + Alembic (17 core tables + RBAC + token revocation), JWT Auth, RBAC, and Flutter Mobile/Web skeletons
- [x] **Phase 2:** Camera abstraction (`ai_engine/camera/`), RTSP/video frame extraction, ring buffer, encrypted camera CRUD, ROI regions & `/test-connection` probe
- [x] **Phase 3:** Vehicle detection (`mps`/CPU), ANPR/OCR with confidence gating & ByteTrack vehicle tracking + Vehicle/ANPR APIs
- [x] **Phase 4:** Helmet detection, seatbelt detection & tamper-evident SHA-256 evidence generation + SSD retention
- [x] **Phase 5:** Traffic signal state detection, red-light crossing & zebra-crossing violation analysis + unified AI pipeline
- [x] **Phase 6:** Backend violation/evidence/dashboard/reports/notifications/audit/settings/WebSocket APIs + Flutter Mobile & Web Admin screens
- [x] **Phase 7:** Local AI camera worker script, backup script, security hardening tests & full pytest verification
- [x] **Phase 8:** API documentation, Apple Silicon guide, government compliance & commercial licensing roadmap
