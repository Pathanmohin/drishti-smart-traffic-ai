# Government Pilot Readiness & Compliance Architecture (Jaipur, Rajasthan)

## 1. Non-Negotiable Compliance Principles
- **No unauthorized feeds or scraping**: Never connect to public/government CCTV RTSP feeds or scrape VAHAN/Parivahan/e-Challan portals.
- **Human-in-the-loop enforcement**: AI detections are *proposed* violations only. Final approval/rejection is performed by an authorized traffic officer via RBAC (`violations:review`) with recorded remarks and immutable `audit_logs`.
- **No hardcoded legal assumptions**: Fine schedules, Motor Vehicles Act sections, grace periods, and amber-light rules must be configured via `system_settings` only after legal review by Rajasthan Traffic Police.
- **Dev vs. Production isolation**: Local development strictly uses `MockVahanAdapter` and `SimulatedEChallanAdapter` (`SIMULATE_CHALLAN_IN_DEV=true`, `ENABLE_REAL_VAHAN_API=false`, `ENABLE_REAL_ECHALLAN_API=false`).

## 2. Authorized Government Integration Checklist (Phase 8)
1. **VAHAN Vehicle Registry Integration**
   - Implement a production subclass of `BaseVahanAdapter` using MoRTH/NIC-approved mTLS / API Setu credentials stored in a secret manager.
   - Cache lookups strictly within authorized retention windows.
2. **Government e-Challan Integration**
   - Implement a production subclass of `BaseEChallanAdapter` submitting only officer-approved violations with verified SHA-256 evidence manifests.
3. **Traffic Signal Controller Feed**
   - Replace/augment `HSVSignalLampDetector` with an authorized `ControllerSignalFeedAdapter` connected to the Jaipur Smart City ITMS / signal controller relay for deterministic red-light phase verification.
4. **Evidence Chain of Custody & Retention**
   - Every violation bundle stores `original.jpg`, `annotated.jpg`, `vehicle_crop.jpg`, `plate_crop.jpg`, optional `clip.mp4`, and `manifest.json` with per-file + bundle SHA-256 digests.
   - Configure retention days per department SOP and enforce automated pruning (`enforce_storage_retention`).

## 3. Commercial Software Licensing Audit (Before Product Sale)
| Component | Prototype Package | License | Action Before Commercial Sale |
| :--- | :--- | :--- | :--- |
| Vehicle / Helmet / Seatbelt | `ultralytics` | **AGPL-3.0** | Purchase Ultralytics Commercial Enterprise License OR swap `BaseVehicleDetector` to Apache-2.0/MIT model (e.g., RT-DETR, YOLOX, DFINE via ONNX). |
| ANPR OCR | `rapidocr-onnxruntime` (PP-OCRv4) | **Apache-2.0** | Commercial-friendly; retain attribution notices. |
| Backend & DB | FastAPI, SQLAlchemy, PostgreSQL | MIT / PostgreSQL | Commercial-friendly. |
| Frontend | Flutter, Riverpod, Dio, GoRouter | BSD-3 / MIT | Commercial-friendly. |
