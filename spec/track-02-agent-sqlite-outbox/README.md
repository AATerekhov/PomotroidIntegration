# Track 02: Agent SQLite Durable Outbox Processing

<!-- manage-spec-workflow:v1 -->

Define the durable local outbox required for at-least-once delivery from the
Windows Agent. Read [SPEC.md](SPEC.md) before adding or implementing tasks.

<!-- workflow-status -->
Track status: **Draft**.

## Tasks

<!-- workflow-task-list -->

No implementation tasks may be added while this specification is Draft.

## Execution Notes

This track depends on a settled shared event contract and a concrete Server
acknowledgement contract. It changes the current planned persistence boundary
by introducing EF Core only for the Agent's delivery buffer; it must not turn
the Agent into a business-data store or move Server responsibilities locally.
