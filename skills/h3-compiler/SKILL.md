---
name: h3-compiler
description: 将已批准的 MiniMax H3 导演交接编译为中文视频提示词，按需生成英文技术稿并校验媒体绑定。
license: MIT
metadata:
  version: "2.5.0"
---

# H3 Compiler compatibility route

1. Read [AI Film Director H3 v2](../../SKILL.md), [H3 编译](../../references/h3-compilation.md), and, for Sequence/Full Project public-parameter delivery, [总制作书与 Prompt 拼接](../../references/construction-manual-composition.md).
2. Run the read-only dependency check, then dynamically read the current `$h3-prompt-writing` guide for the selected mode.
3. Require a complete [H3_DIRECTOR_HANDOFF](../../templates/H3_DIRECTOR_HANDOFF.yaml); unresolved anchor, rights, reference-role, asset-name, upload-order, UI-slot, H3-label, or video-audio binding conflicts remain `NEEDS_DECISION/BLOCKED`.
4. Require the current asset scope to pass `ASSET_READY_GATE`. Keep file names, stable asset IDs, versions, hashes, rights, and upload metadata in the Handoff/audit tables. In the model-facing reference definitions, pair every actual `<Picture N>`, `<Video N>`, and `<Audio N>` with a substantive description of what the uploaded media visibly/audibly contains, what reference role it provides, what must be preserved, and what must not be inherited. Never derive asset type, quantity, PUBLIC/GROUP, or capacity from a screenshot/example.
5. For public-prefix delivery, write one clean, directly model-facing `public_reference_prompt_zh` beginning with `subject_definitions:`. It must contain only actual PUBLIC media/Subject semantic definitions—never a project overview, upload list, asset table, file name, stable ID, version, hash, rights status, or delivery note. A following group block must not repeat public definitions; with a public prefix it omits the second `subject_definitions:` heading, places any actual GROUP semantic definitions before `summary:`, and uses per-media `public_count + group_local_order` labels. Without a public prefix, emit a standalone complete prompt. Compose and validate before calling the result complete.
6. Produce the complete Chinese `h3_generation_prompt_zh` first; in public-prefix mode it is the mechanical composition of the public block and current group block. If the user asks for only the prompt, return only the applicable Chinese block or complete composed Chinese prompt required by the target.
7. Treat video aspect ratio, total frame count, frame rate, and total duration as external construction parameters. Their presence in the request, Handoff, project state, or workflow does not authorize copying them into `asset_generation_prompt_zh`, `h3_generation_prompt_zh`, `official_structured_en`, or a node prompt. Include a specific item only when the user explicitly asks to write that item into a specific prompt profile; authorization for one profile never expands to another.
8. Only when the current official protocol, actual node, or validator requires it, compile the semantically identical `official_structured_en` and validate that adapter. If FL2VA or L2VA would expose total duration in the mandatory official last-frame alignment but the user has not explicitly authorized total duration in the prompt, keep `official_structured_en` `BLOCKED`; do not omit, invent, or import that value from external settings.
9. Map the confirmed target node to the Chinese prompt or official adapter; never create a third creative version.

Do not start ComfyUI, queue, render, edit workflow JSON, or report video quality. Structural success is at most `READY_FOR_GENERATION`.
