# Changes

## 2026-12-05

### Lab Monitoring MVP — Giám sát phòng máy

- Added rooms, expected machine counts, locations, responsible switches/uplinks, archival and audited bulk Inventory assignment.
- Added evidence-based room suggestions with administrator confirmation and stale-evidence digests.
- Added Vietnamese room overview, computer grid, measurement details, six distinct states and saved SNMP uplink rates.
- Added persistent identity fences for IP changes/conflicts, explicit administrator reconfirmation and rejection of late results across Monitoring, diagnostics and SNMP.
- Added additive migration `0010_lab_monitoring`, isolated PostgreSQL concurrency/migration verification and real-browser workflow tests without production seed data or extra containers.
- Deployment and school LAN acceptance remain separate; see `docs/LAB_MONITORING_OPERATIONS.md`.

## 2026-12-03

### Target management workspaces

- Added separate business category and kind fields, with a history-preserving migration and legacy API compatibility.
- Split management into Network Infrastructure and Services & Websites using the existing database, worker and MCP services.
- Added category-aware dashboard, filters, forms, incidents, notifications, reports and AI context.
- Verified 319 Python tests, 28 JavaScript tests, real PostgreSQL migration, HTTPS diagnostics, Zoho grounding and desktop/mobile browser flows.
- Recorded Case Study Chapter 7 alignment and remaining evidence requirements in docs/TARGET_MANAGEMENT.md.

### Earlier consolidation

- Consolidated the product into one default Compose stack, one Python image and host port 8010.
- Removed obsolete mock APIs, frontend, Docker labs, deployment variants and reports.
- Retained authenticated monitoring, durable PostgreSQL data, real MCP tools and Zoho/Gemini AI.
- Added Zoho OAuth refresh and real public-website HTTPS monitoring with exact hostname permissions.
- Backed up and preserved the production database.
- Kept only three public website targets; removed internal monitoring targets from the product inventory.
- Archived retired demo documentation, completed task notes and historical test reports under backups.

See [README](README.md), [deployment](docs/DEPLOYMENT.md) and [operational verification](docs/READINESS.md).
