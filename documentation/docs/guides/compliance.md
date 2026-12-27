# Compliance Mapping

OrmAI is a library that helps you build auditable, policy-controlled database access for AI agents. It is **not itself certified** for SOC 2, ISO 27001 or GDPR; this page maps the features it provides to the controls they support, and what remains your responsibility.

| Control | OrmAI feature | Where / how to enable | Your responsibility |
|---------|---------------|-----------------------|---------------------|
| SOC 2 CC6.1 (logical access) | Tenant-scoped principals and policy checks before every tool call (`Policy`, `Principal` in `RunContext`) | Provide a `Policy` and authenticate callers (e.g. MCP `auth`) | Identity provider, authn, network controls |
| SOC 2 CC6.3 (least privilege) | Per-model policies (`allow_read`/writes, row policies, field rules) and tool allow-lists | `Policy(models={...})`, views with masked/hashed fields | Defining roles that match your access model |
| SOC 2 CC7.2 (monitoring) | Append-only `AuditRecord` per tool call (inputs/outputs sanitised, policy decisions, row counts) plus optional `LogAuditStore`/`MultiAuditStore` sinks | Audit store (`JsonlAuditStore`, SQL stores); `ormai.store.log_sink` | Central log pipeline (SIEM), alerting |
| SOC 2 CC8.1 (change management) | Write policies with before/after snapshots and audit records | `WritePolicy`, `before_snapshot`/`after_snapshot` on `AuditRecord` | Change review process, CI and deployments |
| ISO 27001 A.8.15 (logging) | `AuditRecord` fields include timestamp, principal, tenant, tool, inputs, outputs, policy decisions, error | All audit stores | Log retention infrastructure and monitoring |
| ISO 27001 A.8.10 (information deletion) | `RetentionPolicy` and `RetentionManager.run_cleanup()` delete records older than `max_age`; `delete_before` on SQL/JSONL stores | `ormai.store.retention` | Scheduling and verification in your environment |
| GDPR Art. 5(1)(c) (minimisation) | `sanitize` removes/redacts configured sensitive fields before records are stored; views mask fields | `ormai.store.sanitize`, view field rules | Choosing what is personal data for your domain |
| GDPR Art. 17 (erasure) | `delete_before(cutoff)` and `RetentionManager` can delete records by age | `ormai.store.retention` | Handling targeted erasure requests beyond age-based retention |
| GDPR Art. 30 (records of processing) | Audit records capture processing operations, principals and tenants | Audit stores | Producing and maintaining the formal record |

## Notes

- Audit records are written after each tool call; stored inputs and outputs are sanitised according to the store's sanitisation rules.
- Retention deletes by age only; per-subject deletion needs your own calls to the store.
- Field masking and policy checks apply to reads through OrmAI tools; direct database access is outside the library's control.

See [Audit Logging](../concepts/audit-logging.md), [Policies](../concepts/policies.md), and [Views](../concepts/views.md).
