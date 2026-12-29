---
name: director-brief
description: MiniMax H3 创意方向和导演简报。只在方向未定时展开候选。
license: MIT
metadata:
  version: "2.3.1"
---

# Director Brief compatibility route

1. Read [AI Film Director H3 v2](../../SKILL.md).
2. Read [全流程 Gate](../../references/workflow-gates.md) for Gate 1 and [导演与序列](../../references/directing-and-sequence.md) for the brief.
3. If the request is already precise, do not force three directions; route it to Quick Shot or Sequence.
4. Keep medium, style, commercial intent, and approved user choices intact. Preserve video aspect ratio, total frame count, frame rate, and total duration only as external construction decisions; do not copy any of them into an asset, H3, official, or node prompt unless the user explicitly asks to write that specific item into that specific prompt profile. A known or user-set parameter value alone is not authorization.

Return the result to the root workflow; do not maintain a separate brief schema here.
