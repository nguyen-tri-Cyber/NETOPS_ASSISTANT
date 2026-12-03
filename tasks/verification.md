# Product consolidation verification — 2026-12-03

- Python regression suite: 183 passed. JavaScript portal suite: 6 passed.
- Secret scan passed; git diff whitespace check and documentation link validation passed.
- Default Compose build and startup succeeded; eight product services are running.
- Live portal, authentication, CSRF rejection, logout and Zoho AI SSE response passed.
- Authenticated monitoring MCP get_metrics call passed.
- Image runs as UID 10001, without .env, tests, contracts, labs or retired frontend.
- Database volume remains netops-product_monitor_pgdata: 3 devices, 1 user and 6915 check results at final verification (history continues growing).
- Backup: backups/pre-cleanup-20261203.dump, SHA-256 53aa86ebd64721236c6659390351dde2395845ee5b6fbf78026285fb070e66ec.
- Removed 4 old containers, 35 old image tags, 3 trial volumes and one obsolete network.
- Only netops-product:latest and postgres:17-alpine remain. Other projects' volumes and external VMware/VirtualBox VMs were not modified.
- Current deployment is local Docker Compose at http://localhost:8010. Cloud deployment has not been performed.
