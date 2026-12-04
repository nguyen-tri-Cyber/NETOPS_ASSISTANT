# Network Discovery & Device Inventory

User-authorized implementation; preserve the existing SNMP and monitoring paths.

## Capability map and contract
1. Scope/job: admin-defined IPv4 CIDR inside ALLOWED_NETWORKS, non-overlapping, <=1024 addresses; one discovery job at a time; timeout/concurrency hard bounds. Scheduled scans use the existing worker. No production scope is seeded.
2. Evidence: ICMP response, PTR DNS, live SNMP IP-MIB ARP and bridge FDB; optional admin import of timestamped physical-host ARP or DHCP leases. Never consume the container neighbor cache as physical LAN evidence.
3. Identity: MAC within a scope is the durable identity; IP-only candidates remain provisional. Preserve observations/IP history, mark conflicting MAC/IP evidence, retain silent and registered assets. No vendor/hostname/type guesses.
4. Location: correlate ARP IP/MAC with FDB; exclude admin-declared and LLDP-observed uplinks; shared ports and multiple remaining locations stay uncertain. FDB alone cannot prove direct attachment.
5. Inventory/approval: paginated evidence and history; admin bulk-confirm selected assets with explicit IP/name. Atomic, idempotent registration into the existing ICMP engine; never follow an IP change automatically for registered devices.
6. UI/AI/MCP: existing portal design and authenticated saved-data queries; no live scan from AI/MCP.

## Acceptance / work order
- [x] Schema + additive migration, identity/location logic with isolated tests.
- [x] Bounded collectors + scope API + scheduled worker + import and bulk approval.
- [x] Portal discovery and inventory pages, history, configuration and approval flows (automated; browser host unavailable).
- [x] Saved evidence exposed to AI and both MCP servers; deployed transport calls verified.
- [x] Simulator integration, offline/duplicate/IP-change/approval/RBAC/scope regression.
- [x] Full Python/Node suite (398/49), Linux simulator suite (18), PostgreSQL restore/rollback/concurrency, Docker build/deploy and resource samples.
- [x] Document actual verification, changed files and remaining limitations in docs/NETWORK_DISCOVERY_VERIFICATION.md.

## Safety/limits
No physical-school acceptance needed. MAC identity is not an authenticated hardware identity; spoofing, multi-NIC, NAT and unmanaged intermediate switches remain ambiguous. Failed ICMP does not establish offline or Internet state. ARP/DHCP cache timestamps are observations, not proof of current liveness. Default no physical host integration, only explicit administrator evidence import. Preserve unrelated task plans.
