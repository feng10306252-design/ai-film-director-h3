---
name: shot-design
description: 设计 MiniMax H3 单镜头的调度、动作、摄影、声音和连续性。
license: MIT
metadata:
  version: "2.5.0"
---

# Shot Design compatibility route

1. Read [AI Film Director H3 v2](../../SKILL.md).
2. Read the single-shot section of [导演与序列](../../references/directing-and-sequence.md) and judge it with the [风格中立质量标准](../../references/quality-standard.md).
3. Preserve the approved medium, pace, commercial language, and sequence state. Keep video aspect ratio, total frame count, frame rate, and total duration in external construction state only; their presence does not authorize adding them to an asset, H3, official, or node prompt, and a grant for one prompt profile does not apply to another.
4. Add one of those generation parameters to a prompt only when the user explicitly asks to write that specific item into the prompt.
5. Record only this shot's actual asset dependencies. Do not infer asset types, quantities, PUBLIC/GROUP, or upload slots from screenshots, examples, adjacent shots, or UI capacity; reconcile the dependencies with Gate 2 and let Gate 4 lock execution bindings. For each reviewed reference, record model-facing content, provided role, preservation, and non-inheritance semantics separately from file/audit metadata.
6. When prompt compilation is requested, hand the approved shot to `h3-compiler`; do not emit stale official field formats from this route.
