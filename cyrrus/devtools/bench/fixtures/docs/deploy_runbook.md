# Deploy Runbook — Northlight API

## Rollback
A rollback redeploys the previous artifact and typically completes in
5 minutes. Always verify the health endpoint after a rollback before
declaring the incident resolved.

## Health checks
The service exposes GET /healthz on the internal port. It returns 200
when the process is alive and 503 when a dependency is unreachable.

## Deploy window
Production deploys happen Tuesday and Thursday between 10:00 and 14:00
UTC. Emergency deploys outside the window require the duty manager's
approval.

## Artifacts
Build artifacts are pushed to the internal registry at
registry.internal/northlight. Images are tagged with the git SHA.
