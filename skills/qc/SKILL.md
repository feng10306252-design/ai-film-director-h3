---
name: qc
description: 仅用于 MiniMax H3 制作包、提示词、关键帧和成片的分层审查。
license: MIT
metadata:
  version: "2.5.0"
---

# QC compatibility route

1. Read [AI Film Director H3 v2](../../SKILL.md).
2. Judge the selected medium with [风格中立质量标准](../../references/quality-standard.md).
3. Apply the evidence layers and Gate 5 rules in [QC/返修/后期交付](../../references/qc-repair-delivery.md).

For generation readiness or delivery, also perform the applicable checks below. A clip-only review can report timestamped observations without reconstructing unavailable production records.

4. Verify exact asset name/version, final upload slot, H3 label, Subject source, and explicit video-audio binding in the audit/Handoff layer before reporting readiness. Separately verify that the model-facing Prompt contains the correct H3 reference tokens and substantive media semantics, while excluding file names, asset IDs, versions, hashes, paths, rights status, and upload/audit instructions.
5. Verify that asset types/counts and PUBLIC/GROUP come from approved Gate 2/3/4 facts, all actual asset prompts are centralized first, and the required assets passed scoped `ASSET_READY_GATE`; never accept screenshot-derived counts or file existence as evidence.
6. In public-prefix mode, verify one clean model-facing public definition block, no project overview or audit table inside it, no repeated public definitions in groups, GROUP-only local semantic definitions, per-media public offsets, and exactly one ordered `subject_definitions` section after composition. Validate the composed complete prompt, not an isolated group block.
7. Verify that video aspect ratio, total frame count, frame rate, and total duration remain external construction parameters unless the user explicitly asked to write a specific item into a specific prompt profile. A value already present in the request, Handoff, project state, or workflow is not prompt authorization; reject unauthorized occurrences in asset, H3, official, or node prompts, including any authorization expanded from one profile to another.
8. For FL2VA/L2VA, report `official_structured_en` as `BLOCKED` when its mandatory official last-frame alignment would expose total duration without that explicit prompt authorization.
9. Report structure, readiness, observed output, rights/platform, and delivery evidence separately.

A filename or completed queue alone leaves the result `UNVERIFIED`. Report `READY_FOR_GENERATION` only after the applicable preflight checks pass. Never infer readiness from a missing clip.
