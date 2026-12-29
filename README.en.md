# AI Film Director H3

[中文说明](README.md) · MIT License

An independent, director-first Agent Skill and offline validation toolkit for MiniMax H3. The project makes creative decisions, media identity, sequence design, H3 prompt compilation and quality review traceable. It is not a model, a ComfyUI custom node, a renderer, or an automatic editing service.

## Workflow

Choose Quick Shot, Sequence, Full Project, Commercial, or Review/Repair according to the requested deliverable. A fully specified single shot does not need a project-wide production plan. Larger projects can use the included production book, state, handoff, and character-costume identity-board templates. The workflow distinguishes planned references from actual assets and separates public/group model prompt definitions from upload metadata.

## Install

Use an Agent Skills directory supported by the selected client (see [Codex documentation](https://developers.openai.com/codex/skills)). For example:

```bash
git clone https://github.com/feng10306252-design/ai-film-director-h3 "$HOME/.agents/skills/ai-film-director-h3"
```

When extracting a source ZIP, name the skill root directory ai-film-director-h3 so it matches the name field in SKILL.md. Keep other installed copies unchanged until you explicitly choose to migrate. Invoke the skill from Codex with the requested creative task, for example:

```text
$ai-film-director-h3
Design a single locked-camera shot of a fictional paper boat on still water. Provide a Chinese MiniMax H3 generation prompt, with natural water sound, no music, and no video generation.
```

For official English technical rewrites, acquire the independent [MiniMax h3-prompt-writing skill](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/skills/h3-prompt-writing) under its applicable current terms. No upstream prompt guide, model weights, personal project or actual reference media are bundled.

## Test (Python 3.10+)

```bash
python -B scripts/build_manifest.py --check
python -B scripts/validate_package.py
python -B scripts/validate_h3_prompt.py --self-test
python -B scripts/check_examples.py
```

The self-tests exercise positive and negative rules. The 17 forward specifications are synthetic request/invariant contracts, not completed generations or measured output quality. See [examples](examples/README.md) for the valid and intentionally rejected sample. JSON handoffs and the core checks need no extra Python dependency; YAML inputs can optionally use PyYAML.

A static preflight can identify incorrect structure or asset bindings. It cannot prove model compliance, performance, footage quality, rights, or continuity in unobserved video. The original code and documentation are licensed under [MIT](LICENSE). See [attribution and dependency boundaries](ATTRIBUTION.md); this project is neither an official MiniMax product nor affiliated with OpenAI. This is the first public distribution of an existing local v2.5.0 implementation, not a claim of prior public adoption.
