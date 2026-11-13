# ADR-001: Preserve Modular Monolith Over Microservices or Distributed Workers

- **Status:** Accepted (2026-11-12)
- **Context:** SKILLORA V6 comprises a FastAPI backend, PostgreSQL 16 + `pgvector` database with Row-Level Security, local CPU `all-MiniLM-L6-v2` embeddings, an in-process 10-agent orchestrator, and a Next.js 15 frontend. As part of Phase 5 productization, introducing Celery/RabbitMQ/Kafka or split microservices was evaluated.
- **Decision:** Keep the modular FastAPI + Next.js + PostgreSQL 16 monolith and harden service boundaries (`asyncio.to_thread` for CPU-bound encoding, persisted `AgentRun`/`AgentRunEvent` traces, in-process rate limiting, and structured request logging) instead of adding Redis/Celery/Kubernetes orchestration.
- **Consequences:**
  - Zero new broker failure modes, zero paid infrastructure dependencies, and deterministic single-host deployment (`docker compose up`).
  - Trade-off: Single-process in-memory rate limits and live WebSocket pub/sub do not span multiple API replicas; multi-worker horizontal scaling would later require shared Redis pub/sub and rate-limit storage.

