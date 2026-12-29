# AI Film Director H3

[English README](README.en.md) · MIT License · MiniMax H3 独立导演工具

**先做导演判断，再写模型提示词。让参考素材、镜头设计与审片返修保持可追溯。**

本项目将一套实际使用的 MiniMax H3 导演工作流整理成可独立复用的 Codex Skill 与离线校验工具。它不是生成模型、自动剪辑器或 ComfyUI 节点，也不会自行下载模型、上传素材、调用生成 API 或渲染影片。

## 五个工作入口

| 工作入口 | 适用任务 |
| --- | --- |
| Quick Shot | 已有明确画面需求的单镜头、首尾帧、独立 H3 Prompt |
| Sequence | 多镜头剧本、短片段、广告、预告片的分镜与连续性 |
| Full Project | 剧本、视觉方案、资产制作、分组生视频、审片与交付 |
| Commercial | 商业创意、产品和品牌的预检与镜头规划 |
| Review / Repair | 审查已有资产、提示词和实际生成结果，定向返修 |

从导演简报、分镜、素材归档，到角色服装一致性、参考素材的独立编号、H3 提示词编译和质量审查。既提供完整生产流程，也允许一个条件充分的单镜头直接交付，而不强制走所有步骤。

## 安装与开始

本仓库遵循 Agent Skill 目录结构。需要支持 Agent Skills 的客户端；Codex 的安装说明可见 [官方文档](https://developers.openai.com/codex/skills)。在客户端支持的技能目录中克隆整个项目，例如：

```bash
git clone https://github.com/feng10306252-design/ai-film-director-h3 "$HOME/.agents/skills/ai-film-director-h3"
```

若使用源码 ZIP 解包，请确认技能根目录名称为 ai-film-director-h3（与 SKILL.md 中的 name 一致）。已有同名技能时，先保留原版本，使用独立副本核对变化后再迁移。部分较早安装还会使用 `~/.codex/skills/`；请按实际客户端文档和配置选择目录。

在 Codex 输入：

```text
$ai-film-director-h3
为一个虚构的纸船短镜头设计 MiniMax H3 中文视频生成提示词。固定机位，纸船轻轻漂过静水，仅有水声，无配乐。只写提示词，不生成视频。
```

如只需要中文版 H3 生成提示词，直接交付中文稿。如当前生成端要求官方英文结构，请独立取得 MiniMax 官方 [h3-prompt-writing](https://github.com/MiniMax-AI/MiniMax-H3/tree/main/skills/h3-prompt-writing) 技能并按其现行条款使用。本仓库不附带该技能、模型权重或任何真实项目参考素材。依赖路径可手动核验：

```bash
python -B scripts/check_h3_dependency.py /path/to/h3-prompt-writing --json
```

## 离线校验

Python 3.10+；核心校验与 JSON handoff 不需要第三方依赖。用 YAML handoff 时可使用客户端已有的 YAML 支持或安装 PyYAML，具体见脚本说明。从仓库根目录运行（Windows 可使用 `py -3`）：

```bash
python -B scripts/build_manifest.py --check
python -B scripts/validate_package.py
python -B scripts/validate_h3_prompt.py --self-test
python -B scripts/check_examples.py
```

单独检查公开合成样例：

```bash
python -B scripts/validate_h3_prompt.py examples/quick-shot/official-en.txt --handoff examples/quick-shot/handoff.json --user-prompt-zh examples/quick-shot/h3-generation-prompt-zh.txt
```

实测例子包含一个合格纸船镜头、一个错误地把未获明确授权的画幅/帧数/帧率/时长写入 Prompt 的反例，以及公共参考素材和镜头组的文本拼装示例。参阅 [示例说明](examples/README.md)。

## 仓库结构

- [SKILL.md](SKILL.md)：五种导演工作入口和共享生产契约。
- [references/](references/)：八个导演、素材、连续性、编译、质量与流程参考章节。
- [skills/](skills/)：八个可按需调用的轻量子技能。
- [templates/](templates/)：制作书、项目状态、导演交接和角色服装身份板。
- [rules/](rules/)：可选项目偏好，不附带个人预设。
- [scripts/](scripts/)：资源清单、依赖校验、Prompt 结构与包校验。
- [tests/forward_cases.json](tests/forward_cases.json)：17 个独立模拟请求/预期行为契约，不是生成样片。
- [examples/](examples/)：纯文本合成样例与复现命令。

## 校验边界

结构校验包含字段、引用标签、资产状态、公共/组内素材关系、元数据隔离与生成参数的显式授权；具体规则会根据视频模式而变化。提示词通过不代表模型一定严格执行，也不代表素材或成片质量已验收。真人、参考素材、音频与模型的授权须另行确认。未进行实际生成或观看的结果不能标为成片通过。

本项目为独立社区工具，与 MiniMax 或 OpenAI 无官方从属关系。公开版本基于本地 v2.5.0 的真实实现，未包含私人项目或其媒体资源；公开发布历史从本次发布开始。代码与文档依 [MIT](LICENSE) 授权，外部依赖另见 [ATTRIBUTION.md](ATTRIBUTION.md)。
