---
name: continuity
description: MiniMax H3 跨镜头连续性、人物服装参考板和素材绑定核对。
license: MIT
metadata:
  version: "2.5.0"
---

# Continuity compatibility route

1. Read [AI Film Director H3 v2](../../SKILL.md).
2. Read [Visual Bible/资产/连续性](../../references/visual-bible-assets-continuity.md).
3. For character or costume identity assets, enforce the [fixed four-view character board](../../templates/CHARACTER_COSTUME_IDENTITY_BOARD.md) and output its complete Chinese `asset_generation_prompt_zh` first.
4. Keep video aspect ratio, total frame count, frame rate, and total duration outside every asset prompt. External parameter values, including values already present in the request or Handoff, are not prompt authorization; include a specific item only when the user explicitly asks to write it into that asset-prompt profile.
5. Register every asset with stable `asset_id + asset_name_zh + asset_version + sha256`; keep per-shot `Picture/Video/Audio` upload order and H3 labels only in the current Handoff, not in the permanent asset name.
6. Derive asset types/counts and PUBLIC/GROUP from Gate 2/3/4 facts, never from screenshots or example slots. Centralize all actual asset-generation prompts at the front of the production book and require the needed files to pass `ASSET_READY_GATE` before video prompt compilation.
7. Keep PUBLIC definitions in the one locked public prefix. The prefix is H3 input, so it uses actual H3 references plus complete visible/audible content, reference role, preservation, and non-inheritance semantics; file names, IDs, versions, hashes, rights, and upload metadata stay outside it. Shot/group blocks reference PUBLIC labels without redefining them and define only their own actual GROUP assets by the same semantic rule; each media category calculates its own public offset.
8. Update only observable end states, approved locks, asset status, failures, prompt-package hashes, and the next action in [PROJECT_STATE.yaml](../../templates/PROJECT_STATE.yaml).
9. Keep `SCRIPT FACT`, interpretation, design, implementation, and observed result separate.

Do not label a file `LOCKED` merely because it exists.
