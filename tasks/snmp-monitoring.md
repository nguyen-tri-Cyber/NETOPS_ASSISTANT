# SNMP Monitoring implementation

Scope: extend the existing monitoring product, without discovery, remote control,
new permanent services, simulated production inventory, or destructive migrations.
The attached user specification is the acceptance contract.

1. Collector + counter semantics (no dependencies).
   Acceptance: read-only v2c/v3 authPriv, pinned PySNMP, standard MIBs, bounded walks,
   explicit missing values; rates reject resets, ambiguous wraps and discontinuity.
   Verify: focused pytest and isolated snmpsim UDP integration.
2. Persistence + API (depends on 1).
   Acceptance: additive migration, server secret references, RBAC, CIDR validation,
   test before save, measured snapshots/history, independent polling leases.
   Verify: API, migration and scheduler tests on disposable databases.
3. Alerts + evidence (depends on 2).
   Acceptance: opt-in ports, separate SNMP/ICMP incident streams, recovery,
   existing notifications/audit; AI/MCP only read saved evidence.
   Verify: failure/recovery and redaction tests.
4. Infrastructure UI (depends on 2).
   Acceptance: current design tokens, configuration/test workflow, port map,
   bandwidth history, MAC table and empty/error/stale states.
   Verify: Node rendering tests and browser if available.
5. Delivery (depends on 1–4).
   Acceptance: regression checks, deployment instructions, actual results and limits.
   Verify: pytest, Node tests, migration, simulator, resource measurements.

## Progress
- [x] Inspect existing worker, API, models, incidents, evidence and frontend structure.
- [x] Collector and simulator verification (Windows + Linux production image).
- [x] Persistence, API, polling and migration (SQLite + restored PostgreSQL clone).
- [x] Alerts and read-only AI/MCP evidence.
- [x] Infrastructure UI; render/JS tests passed, live browser unavailable.
- [x] Regression (385 Python, 46 Node), Docker deployment and verification report.

Evidence and remaining limits: ../docs/SNMP_VERIFICATION.md.
Real-switch acceptance and visual desktop/mobile verification remain unverified;
no simulator inventory or secret was added to production.

Existing tasks/plan.md and tasks/todo.md remain intact because other work is open.
