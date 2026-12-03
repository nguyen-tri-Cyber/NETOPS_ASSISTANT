# Product consolidation plan — 2026-12-03

Keep VMware/VirtualBox outside the repository. Remove Docker labs and legacy mock/demo implementations.
Keep production regression tests, database history and private configuration.

1. Back up PostgreSQL and record inventory counts.
2. Use compose.yaml, project netops-product, image netops-product:latest, port 8010 and one .env.
3. Remove old frontend/Agent v1/mock MCP/gateway paths and historical reports.
4. Validate real Zoho/Gemini product Agent, auth, CSRF, RBAC, MCP and network scope.
5. Document server deployment, HTTPS, backup and external VM demonstrations.
6. Build/test/start against the original production volume and verify login/chat.
7. Remove precisely inventoried obsolete NetOps Docker resources; preserve other projects.
