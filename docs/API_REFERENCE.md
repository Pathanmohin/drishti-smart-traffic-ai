# Smart Traffic AI — REST & WebSocket API Reference (`/api/v1`)

Base URL (local): `http://127.0.0.1:8000/api/v1`  
Interactive Swagger UI: `http://127.0.0.1:8000/docs`

All endpoints except `/health`, `/auth/login`, and `/auth/refresh` require:
`Authorization: Bearer <access_token>`

---

## 1. Authentication (`/auth`)

- `POST /api/v1/auth/login`
  - Request: `{"email": "admin@smarttraffic.dev", "password": "ChangeMe@Jaipur2026"}`
  - Response (`200`): `{"access_token": "...", "refresh_token": "...", "token_type": "bearer", "expires_in_seconds": 1800, "user": {...}}`
- `POST /api/v1/auth/refresh`
  - Request: `{"refresh_token": "..."}`
  - Response (`200`): Rotated `TokenPairResponse` (single-use refresh tokens).
- `POST /api/v1/auth/logout`
  - Request (optional): `{"refresh_token": "..."}`
  - Response (`200`): `{"message": "Logged out successfully."}`
- `GET /api/v1/auth/me`
  - Response (`200`): Authenticated `UserProfileResponse` with `roles` and `permissions`.

---

## 2. Cameras & Detection Regions (`/cameras`)

- `GET /api/v1/cameras?page=1&page_size=20&search=&status=&city=` (`cameras:read`)
- `POST /api/v1/cameras` (`cameras:write`) — Encrypts `rtsp_url` at rest with Fernet; returns `stream_source_masked`.
- `GET /api/v1/cameras/{id}` (`cameras:read`) — Returns camera details + `regions`.
- `PUT /api/v1/cameras/{id}` (`cameras:write`)
- `DELETE /api/v1/cameras/{id}` (`cameras:write`) — Soft-deactivates camera (`is_active=false`).
- `POST /api/v1/cameras/{id}/test-connection` (`cameras:control`) — Probes stream via OpenCV & updates heartbeat.
- `GET/POST/DELETE /api/v1/cameras/{id}/regions` — Manage `stop_line`, `zebra_crossing`, `traffic_signal_roi`, `detection_roi`.

---

## 3. Vehicles & ANPR (`/vehicles`)

- `GET /api/v1/vehicles?page=1&vehicle_type=&registration_number=` (`vehicles:read`)
- `GET /api/v1/vehicles/search?registration_number=RJ14` (`vehicles:read`)
- `GET /api/v1/vehicles/{id}` (`vehicles:read`) — Includes ANPR `plates` observation history.
- `POST /api/v1/vehicles/detections` (`cameras:control`) — Deduplicates by `(camera_id, tracking_id)`.

---

## 4. Violations, Officer Review & Evidence (`/violations`, `/evidence`)

- `GET /api/v1/violations?registration_number=&camera_id=&violation_type=&review_status=&date_from=&date_to=` (`violations:read`)
- `GET /api/v1/violations/statistics` (`violations:read`)
- `POST /api/v1/violations` (`cameras:control`) — Stores violation + evidence checksum, notifies officers, broadcasts WebSocket alert.
- `GET /api/v1/violations/{id}` (`violations:read`) — Full details, evidence, review history, and mock VAHAN preview.
- `POST /api/v1/violations/{id}/review` (`violations:review`)
  - Request: `{"action": "approved", "remarks": "Verified clear plate and no-helmet rider"}`
  - Actions: `approved` | `rejected` | `manual_verification_required`
- `POST /api/v1/violations/{id}/appeal` (`violations:review`)
- `GET /api/v1/evidence/{id}` & `GET /api/v1/violations/{id}/evidence` (`evidence:read`)
- `GET /api/v1/evidence/{id}/media/{artifact}` (`original|annotated|vehicle|plate|clip`, `evidence:read`)
- `GET /api/v1/evidence/{id}/verify` (`evidence:read`) — Verifies local SHA-256 hashes against `manifest.json`.

---

## 5. Dashboard, Notifications, Reports, Admin & WebSockets

- `GET /api/v1/dashboard/summary`
- `GET /api/v1/dashboard/trends?days=14`
- `GET /api/v1/dashboard/camera-status`
- `GET /api/v1/notifications?unread_only=false` & `POST /api/v1/notifications/{id}/read`
- `GET /api/v1/reports/daily`, `GET /api/v1/reports/monthly`, `GET /api/v1/reports/export?format=csv|pdf`
- `GET /api/v1/users`, `POST /api/v1/users`, `PUT /api/v1/users/{id}`, `GET /api/v1/roles`
- `GET /api/v1/audit-logs`, `GET /api/v1/settings`, `PUT /api/v1/settings/{key}`
- `WS /api/v1/ws/alerts?token=<access_token>`
