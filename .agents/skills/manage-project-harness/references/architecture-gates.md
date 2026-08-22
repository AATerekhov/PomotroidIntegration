# Architecture Gates

## Impact classes

- `review-required`: temporary default; blocks Approved status.
- `none`: no architecture source changes are expected.
- `ard`: the implementation state or non-consequential current architecture
  changes, but no new decision is needed.
- `adr`: a consequential choice requires one or more governing ADR records.

Classify a track with `set-architecture` after inspecting its SPEC and the
repository ARD/ADRs.

## ADR threshold

Create or supersede an ADR when changing component ownership or dependency
direction, cross-process contracts, persistence technology or ownership,
delivery/acknowledgement guarantees, authentication/security boundaries,
dependency injection strategy, supported deployment topology, or another
costly-to-reverse system decision.

Update only the ARD when recording implementation status or a detail already
governed by Accepted decisions. Use `none` when neither source changes.

## Approval gate

Before Approved status:

1. Architecture impact is not `review-required`.
2. Every `adr` record path exists in the repository.
3. Every governing ADR has `Accepted` in its `## Status` section.
4. The SPEC does not contradict an Accepted ADR.

A Proposed ADR may accompany Draft or Research work but does not authorize
production implementation. Supersede an Accepted record rather than editing
away its historical decision.
