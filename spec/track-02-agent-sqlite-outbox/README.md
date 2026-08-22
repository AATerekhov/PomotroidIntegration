# Track 02: Agent SQLite Durable Outbox Processing

<!-- manage-project-harness:v2 -->

Define the durable local outbox required for at-least-once delivery from the
Windows Agent. Read [SPEC.md](SPEC.md) before adding or implementing tasks.

<!-- workflow-status -->
Track status: **Draft**.

## Tasks

<!-- workflow-task-list -->

No tasks may be added while this specification is Draft.

## Execution Plan

<!-- harness-execution-plan:start -->
Planning is unavailable until tasks exist.
<!-- harness-execution-plan:end -->

## Execution Notes

This track formally depends on implemented lifecycle and shared event contracts
from [Track 03](../track-03-lifecycle-events-contracts/SPEC.md), plus a concrete
Server acknowledgement contract that remains unresolved. It changes the
current planned persistence boundary by introducing EF Core only for the
Agent's delivery buffer; it must not turn the Agent into a business-data store
or move Server responsibilities locally.
