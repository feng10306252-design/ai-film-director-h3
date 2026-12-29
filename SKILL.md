---
name: ai-film-director-h3
description: MiniMax H3 导演工作流。用于单镜头、分镜、广告、资产连续性、中文生成提示词与审片返修。编译英文技术稿时按需调用 h3-prompt-writing。工作流 JSON 和运行环境维护另行处理。
license: MIT
metadata:
  version: "2.5.0"
  updated: "2026-08-29"
  language: "zh-CN"
---

# AI Film Director H3 v2.5

把导演、资产、H3 编译、审片与交付放在同一条可审计生产链上。先读取用户已有决定和项目状态，再选择最短但完整的入口；不要让完整流程拖慢一个信息充分的单镜头请求。

## 交付范围

按用户要求交付当前阶段。只问构图或分镜时停在设计，只写提示词时不启动生成。当前入口负责制作规划与审查，实际渲染由另行授权的生成工具执行。已知事实足够就直接做，缺失信息仅阻断依赖它的部分。先交付可独立完成的内容，标明剩余缺口。不要擅自换模型、改媒介或用制作计划代替成片。

## 五种入口

| 入口 | 何时使用 | 按需读取 |
| --- | --- | --- |
| Quick Shot | 用户只要一个镜头、一个首帧或一个 H3 Prompt，且信息足够 | [H3 编译](references/h3-compilation.md)；需要设计时再读[导演与序列](references/directing-and-sequence.md) |
| Sequence | 多镜头、预告片、MV、广告或短片段 | [导演与序列](references/directing-and-sequence.md)、[Visual Bible/资产/连续性](references/visual-bible-assets-continuity.md)；需要公共参数/素材组交付时再读[总制作书与 Prompt 拼接](references/construction-manual-composition.md) |
| Full Project | 剧本、长片、短片或从开发到正式施工书 | [全流程 Gate](references/workflow-gates.md)，随后只加载当前阶段对应参考 |
| Commercial | 品牌、产品、企业、平台内容或渠道变体 | 先读[商业预检](references/commercial-preflight.md)，再进入 Quick Shot、Sequence 或 Full Project |
| Review/Repair | 审查已有 Prompt、关键帧、参考资产或用户提供的生成结果 | [QC/返修/后期交付](references/qc-repair-delivery.md)；技术问题再读[H3 编译](references/h3-compilation.md) |

信息模糊且会改变创作方向时进入 Gate 1；信息充分的 Quick Shot 直接交付，不强制展示内部分析或走完五个 Gate。

## 共享生产契约

- 剧本和用户已批准决定优先。不要把推断升级成事实。
- 在制作记录中按来源标注关键信息，纯提示词交付不附审计标签。来源分类为：`SCRIPT FACT / USER DECISION / DIRECTOR INTERPRETATION / VISUAL DESIGN / PRODUCTION SOLUTION / H3 IMPLEMENTATION / OBSERVED RESULT`。
- 资产状态只用：`PENDING / GENERATING / REVIEW / REDO / LOCKED / BLOCKED / N/A`。
- Prompt 与阶段状态只用：`DRAFT / NEEDS_DECISION / READY / BLOCKED`。
- 用户可见的资产生成提示词固定输出为完整中文 `asset_generation_prompt_zh`；用户可见的 H3 视频生成提示词固定输出为完整中文 `h3_generation_prompt_zh`。两者都必须先于任何技术适配稿展示。
- 视频比例/画幅值、总帧数、帧率和总时长是外部生成参数，默认不得写入 `asset_generation_prompt_zh`、`h3_generation_prompt_zh`、`official_structured_en`、`target_node_prompt`、`comfyui_plain` 或任何其他提示词。只有用户在当前请求中明确要求“把某一具体参数写进某类提示词”时，才可按参数和 Prompt profile 逐项放行；用户只是在界面、工作流、施工参数或项目状态中设置/提供数值，不构成 Prompt 写入授权，对官方稿的授权也不得顺带扩展到中文稿或资产稿。
- 外部生成参数可以记录在施工书、项目状态和 Handoff 中，用于节点设置、可达性判断与结构验证，但禁止因为“已经知道”就自动复制到 Prompt。不得补写用户没有给出的比例、帧数、帧率或时长。
- 尚无文件的资产登记名称与计划版本，按实际进度标记状态，不编造哈希。实际文件到位后用稳定的 `asset_id + asset_name_zh + asset_version + sha256` 登记；`图片N/视频N/音频N` 与 `<Picture N>/<Video N>/<Audio N>` 只是某个生成单元按最终上传顺序形成的执行绑定，禁止作为永久资产名。
- H3 编译前必须锁定本次公共/组内 `upload_order`。`asset_id / asset_name_zh / asset_version / sha256 / source_file / rights / upload_order` 等只留在 Handoff、上传绑定表和审计记录中；喂给 H3 的 Prompt 只用实际 `<Picture N>/<Video N>/<Audio N>/<Subject N>` 引用，把素材中可见或可听的内容、提供的参考角色、必须保持项和禁止误继承项说明清楚。不得用文件名、资产 ID、版本或上传计划代替素材语义定义。
- `public_reference_prompt_zh` 是直接喂给 H3 的公共 `subject_definitions:`，不是给人看的项目简介、资产目录或映射表。它只能定义当前实际 PUBLIC 素材；故事梗概、全片风格宣言、摄影总则、后期计划和审计元数据都不得混入。GROUP 素材在当前组块的 `summary:` 前按相同模型语义规则定义。
- 资产数量、资产类型、`PUBLIC/GROUP` 分类和每组引用关系只能来自已批准的 Gate 2 资产清单、Gate 3 正式分镜与 Gate 4 实际绑定。界面截图、示例数字和示例素材仅用于理解交互，不得被复制成固定模板、容量、默认数量或默认媒体组合。
- Sequence/Full Project 的执行版总制作书先集中列出项目全部实际 `asset_generation_prompt_zh`；Gate 3 分镜锁定后通过资产生成、审查与 `LOCKED` 的 `ASSET_READY_GATE`，再由 Gate 4 锁定真实文件的上传与角色绑定，才进入视频 Prompt。公共资产定义只写一次；后续分镜/素材组块只引用公共标签，并在当前组内直接定义实际局部资产。
- 凡独立生成或审查人物身份/服装资产，必须使用唯一固定的[人物角色服装身份标准通用参考板](templates/CHARACTER_COSTUME_IDENTITY_BOARD.md)；不得用单张肖像、动作造型图或剧情关键帧替代。
- 文件存在、Prompt 合法或任务入队都不等于成片通过。未审看实际输出时，成片标记为 `UNVERIFIED`。仅当适用的生成前检查通过后，最高结论才是 `READY_FOR_GENERATION`。
- “电影级”是制作完成度：导演意图、视觉语法、风格一致性、时序运动、表演、声音、连续性、H3 可执行性和交付完成度；不等同于写实、胶片、颗粒或宽银幕。
- 风格、媒介、动作速度与商业语气服从用户和项目。画幅及其他生成参数服从已确认的外部设置，但不自动进入提示词。如需记录项目专属偏好，仅将已确认的决定按[可选项目偏好规则](rules/PROJECT_PREFERENCES.md)保存在项目自己的状态或私有配置中；本公开版本不预设个人风格。

## 动态 H3 依赖

进入 H3 编译时先按[编译指南](references/h3-compilation.md)检查依赖，再读取当前安装的 `$h3-prompt-writing` 及其当前模式参考。官方字段、顺序、标签和时间对齐拥有最高技术权威；本技能只提供导演交接、资产权利、连续性、风险与本地节点适配。不要复制或凭记忆重建官方字段。

- `H3_DIRECTOR_HANDOFF` 是中文稿和技术适配稿唯一共同语义源；参考资产的模型语义使用 `model_reference_zh.content / provides / preserve / excludes / source_layer`，与审计元数据分开记录，禁止两稿各自重新创作。
- 资产提示词与 H3 视频生成提示词以中文完整表达画面、时间线、动作、摄影机、声音、连续性锁和禁止变化；对白、歌词和可见文字保持原语言。
- H3 固定的首帧 `0.00` 锚点和后续镜头切点属于官方协议坐标，不是总时长声明；只在官方结构确实要求时保留，不扩写成泛化生成参数。FL2VA/L2VA 的末帧 `S.SS` 会直接披露总时长：若用户没有明确要求把总时长写进提示词，只保留外部参数并将 `official_structured_en` 标为 `BLOCKED`；不得删掉官方必填行、用占位符伪装合法，或从工作流设置偷填。中文主稿默认使用首帧、尾帧和动作阶段关系，不回显数值生成参数。
- Ref2VA 的 `<Subject N>` 是由一个或多个媒体资产抽象出的可见内容，不等于 `<Picture N>`；视频中的人物、物体、场景、动作、表情、姿态和效果也属于 Subject，standalone `<Video N>` 只用于整段编辑、延续、全视频运镜/剪辑/节奏/时序结构。`<Video N>` 与 `<Audio N>` 不按相同序号推断配对；普通有声视频只有在音轨被明确启用并建立独立 Audio 资产/槽位时才可产生 `<Audio N>`。
- 当前官方 Skill 要求 rewrite sections 使用英文，因此只在实际节点、工作流或结构校验需要时编译 `official_structured_en`。`official_structured`/`official_prompt` 仅作为旧调用兼容别名，不再是用户可见主稿。
- 用户说“只要提示词”时，只交付可直接复制的中文稿，不附英文适配稿、分析或重复说明。目标节点接收中文普通文本时直接使用 `h3_generation_prompt_zh`；目标节点要求官方结构时才使用等义的 `official_structured_en`，不得再生成第三套创意版本。

## 长项目交付

长项目只维护两个主交付物：

1. 按施工顺序组织的一份总制作书，使用 [PRODUCTION_BOOK.md](templates/PRODUCTION_BOOK.md)。
2. 一份精简状态文件，使用 [PROJECT_STATE.yaml](templates/PROJECT_STATE.yaml)。

镜头进入 H3 编译前生成固定公共接口 [H3_DIRECTOR_HANDOFF.yaml](templates/H3_DIRECTOR_HANDOFF.yaml)。Gate、状态迁移见[全流程 Gate](references/workflow-gates.md)；执行版总制作书的资产优先顺序、公共前缀和分镜/素材组拼接规则见[总制作书与 Prompt 拼接](references/construction-manual-composition.md)。Quick Shot 可继续输出一份 standalone 完整 Prompt，不强制拆分公共前缀。

## 兼容入口

`director-brief`、`sequence`、`shot-design`、`first-frame`、`h3-compiler`、`continuity`、`qc`、`troubleshoot` 保持可调用，但只作为本技能相应参考层的轻量路由，不维护第二套规则。
