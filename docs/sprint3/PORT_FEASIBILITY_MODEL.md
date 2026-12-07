# Sprint 3 Port Feasibility Model

## Scope

`evaluate_candidate_feasibility()` enumerates candidate vessel/port/berth
combinations and returns a structured `FeasibilityResult` for each. If a port
requires tide data, the result also identifies the applicable date-matched tide
window. This is deterministic screening only: it does not calculate rates,
costs, expected demurrage, transfers, or an optimal plan.

## Required reference values

- An effective port draft limit, or an explicitly required, effective tide
  window with allowable draft.
- An identified berth with maximum LOA, maximum beam and explicit commodity
  permissions. A berth type is required when the cargo request specifies one.
- Candidate vessel DWT, usable cargo capacity, LOA, beam, light/laden draft and
  speed.
- Source reference, status/tag, verification state and applicable dates on all
  physical reference records.

The Phase 2.5 port TOML's published design draft, present depth and reference
draft are retained as reference values only. They are never mapped to
`allowable_draft_m`. An empty commodity permission set means no listed
commodity is permitted; `None` means permission is unknown.

## Evaluation behavior

The evaluator checks:

1. Source eligibility and effective dates for vessel, port, berth and tide
   inputs.
2. Cargo mass in WMT against usable capacity and the draft-derived intake.
3. Allowable draft against light draft and loaded draft.
4. Vessel LOA and beam against explicit berth limits.
5. Vessel DWT against an explicit port DWT limit, when that limit applies.
6. Exact commodity permission, optional vessel-class compatibility and any
   cargo-required berth type.

A tide-required port without an applicable tide window returns
`INSUFFICIENT_DATA`; it does not fall back to a static draft or assume an
unrestricted call. Effective dates are inclusive. Current tide filtering checks
the date overlap; arrival-time/laycan feasibility and selection among tide
slots are deferred to a later solver phase.

## Status semantics

| Status | Meaning |
|---|---|
| `FEASIBLE` | Every mandatory input is eligible and every evaluated hard limit passes. |
| `INFEASIBLE` | At least one known hard physical limit fails. |
| `INSUFFICIENT_DATA` | A mandatory value, permission, date or applicable tide window is absent or not effective. |
| `UNSUPPORTED` | Reference provenance is not eligible for the selected mode (for example, review-stage data used as operational input). |

When multiple checks apply, a known physical violation takes precedence in the
overall result; individual missing-data checks remain in the result details.
Unsupported references are rejected before their physical numbers are used.
Every rejection includes the failed constraint and, where available, source
provenance and allowed/actual values.

## Development vs operational mode

Development mode accepts explicitly synthetic fixture records, or fully
verified records. Operational mode accepts only records tagged/statused
`verified`, with explicit effective dates. It also rejects incomplete vessel
and berth particulars. The shipped operational TOML templates remain
research-stage or empty and therefore cannot yield operationally eligible
combinations.

All values under `tests/sprint3/fixtures/` are synthetic test-only examples,
including Haldia, Paradip, Visakhapatnam and Dhamra dimensions and the Haldia
neap window. They demonstrate rejection logic and are not statements about
real port or vessel limits. The physical result does not imply a matching
Sprint 2 forecast; in particular, no Capesize-Haldia forecast is generated.
