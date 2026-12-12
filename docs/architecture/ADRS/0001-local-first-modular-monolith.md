# ADR 0001: Local-first modular monolith

- Status: Accepted
- Context: The initial product targets one Windows workstation and local GPU processing.
- Decision: Use a modular monolith with a separate worker process, FastAPI, Next.js, and SQLite.
- Alternatives: Distributed microservices, cloud-hosted inference, Redis-first deployment.
- Consequences: Simpler installation and debugging; the queue and storage abstractions must permit future scaling.
