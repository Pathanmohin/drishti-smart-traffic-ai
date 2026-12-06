# Future Production Infrastructure Roadmap

For the initial MacBook Air M2 prototype, the platform intentionally runs directly on local Python 3.11 + PostgreSQL 16 + Flutter without Docker/Redis overhead.

When moving to an authorized Jaipur pilot server or government cloud/on-prem data center:

1. **Containerization**: Dockerfiles & Compose/Kubernetes manifests for `backend`, `ai_engine` workers, and `flutter_admin` static bundle.
2. **TLS & Reverse Proxy**: Nginx or Envoy terminating HTTPS (TLS 1.3) and WSS (WebSockets over TLS).
3. **Queueing & Caching**: Redis for camera frame-event queuing, distributed rate-limiting, and dashboard caching.
4. **Encrypted Evidence Object Storage**: S3-compatible storage (MinIO / Govt Cloud Object Store) with server-side AES-256/KMS encryption and WORM retention policies.
5. **Observability**: Structured JSON logs shipped to centralized logging + Prometheus/Grafana alerts for camera offline events and GPU/CPU saturation.
