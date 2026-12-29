---
name: sequence
description: 规划 MiniMax H3 多镜头、预告、MV 或广告的叙事顺序、连续性和生成单元。
license: MIT
metadata:
  version: "2.5.0"
---

# Sequence compatibility route

1. Read [AI Film Director H3 v2](../../SKILL.md).
2. Read [导演与序列](../../references/directing-and-sequence.md).
3. Load [Visual Bible/资产/连续性](../../references/visual-bible-assets-continuity.md) when shots share identities, spaces, products, props, keyframes, or sound.
4. Read [总制作书与 Prompt 拼接](../../references/construction-manual-composition.md) when delivering a construction manual or public-parameter/material-group prompt package.
5. Use Gate 1–4 only where an unapproved decision requires them; derive the actual asset types, counts, PUBLIC/GROUP classification, and group bindings from the approved asset list, shot plan, and real upload layout rather than any screenshot or example.
6. Keep long projects in one total production book: all actual asset-generation prompts first, then `ASSET_READY_GATE`, one public asset prompt, and shot/group blocks without repeated public definitions. The public asset prompt is directly fed to H3 and therefore contains only actual reference tokens plus complete media semantics and use boundaries; human upload/audit tables stay outside the prompt block.

Do not batch-compile video prompts before sequence decisions are ready and the required assets are reviewed and `LOCKED`.
