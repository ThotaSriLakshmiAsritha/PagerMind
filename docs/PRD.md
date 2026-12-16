# Product Requirements Document

## Goal
Show how persistent Hindsight memory can make a safe incident triage assistant more context-aware over repeated fictional payment-service incidents.

## Users
On-call engineers and SREs investigating a payment-service alert.

## Scope
Seeded alerts, custom alert input, baseline versus Hindsight response, evidence trail, uncertainty, escalation, human approval, synthetic resolution retention, an auto post-mortem review queue, per-service mental models, a live synthetic alert stream, and a reproducible 24-case, three-system evaluation plus a 20-incident sequential curve on fresh Hindsight banks.

## Requirements
1. Both modes use the same alert, Groq model, structured decision schema and safety policy. Each card identifies Groq, rules fallback or a safety escalation.
2. Hindsight status is visible and memory-enabled mode cannot silently fall back.
3. Recommendations are ranked, safe, non-executing, and approval-gated.
4. At least one failed historical fix is visible in evidence.
5. Users can retain a fictional resolution for later runs.

## Acceptance criteria
The seeded demo shows a generic baseline, a memory response citing prior incidents, a failed-fix warning, and an approval-required state in under 60 seconds. An insufficient-evidence alert escalates. Tests cover validation, both modes, escalation, and metrics.

## Non-goals
Production integrations, real logs, automatic remediation, paging, credentials, real MTTR claims, or autonomous operational decisions.
