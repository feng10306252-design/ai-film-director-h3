# H3 总制作书（执行版）

本文件把已批准的 Gate 1–4 规划重排为真实施工顺序。截图或界面示例只说明公共参数与素材组的输入关系；资产类型、数量、`PUBLIC/GROUP` 分类、组数和槽位容量全部以本项目 Gate 2 资产清单、Gate 3 正式分镜和 Gate 4 实际绑定为准。

## 0. 执行封面与 Source of Truth

- 项目名：
- 入口：Sequence / Full Project / Commercial
- Source of Truth、版本、SHA-256 与检查时间：
- Gate 2/3/4 批准记录：
- 当前执行范围与状态：
- 视频比例/画幅、分辨率、总帧数、帧率、总时长等外部生成/交付参数：

以上数值只作为施工元数据。默认不得复制进资产提示词、H3 中文提示词、官方英文适配稿或节点兼容稿。

## 1. ASSET_GENERATION_PROMPT_PACK — 全部资产生成提示词

这是总制作书第一个实质施工章节。按资产依赖和实际生产顺序集中列出所有需要生成的资产；不得把局部资产提示词散落到后续分镜。资产类型和条数为动态值，不按示例补齐。

每项生成资产固定交付完整中文 `asset_generation_prompt_zh`；外部取得且无需生成的资产才可标记 `N/A`。

### 资产生产索引

| 生产顺序 | Asset ID | 中文资产名 | 版本 | 实际类型 | Gate 2 用途 | Gate 3 依赖镜头/组 | 生成/外部取得 | Prompt 状态 | 资产状态 |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |

### 资产提示词卡（按上表逐项展开）

#### [生产顺序] [Asset ID]｜[中文资产名]

- 版本：
- 实际类型与用途：
- 来源层/批准证据：
- 依赖资产与施工前置：
- 权利/来源状态：
- `asset_generation_prompt_zh` 状态：`DRAFT / NEEDS_DECISION / READY / BLOCKED`
- 资产状态：`PENDING / GENERATING / REVIEW / REDO / LOCKED / BLOCKED / N/A`

```text
[完整中文 asset_generation_prompt_zh；外部取得且无需生成时写 N/A，并记录准备动作]
```

人物身份/服装资产必须使用[人物角色服装身份标准通用参考板](CHARACTER_COSTUME_IDENTITY_BOARD.md)，并记录 `character_id + costume_id + required_accessory_state`；不得用单张肖像、动作造型图或剧情关键帧替代。

## 2. ASSET_READY_GATE — 资产生成、审查与锁定

| Asset ID | 中文资产名 | 最终版本 | 文件/SHA-256 | 内容/技术 QC | 权利状态 | 审查证据 | 状态 | 下一动作 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

- Gate 范围：全片 / 明确的批次或生成单元：
- 必需资产总数（来自批准清单）：
- `LOCKED` 数：
- 未完成或阻断项：
- Gate 结论：`READY / NEEDS_DECISION / BLOCKED`
- 批准记录：

文件存在或生成结束只能进入 `REVIEW`。当前范围内每项必需资产完成内容、技术、连续性和适用权利审查，最终文件/版本/SHA-256 锁定且状态均为 `LOCKED` 后，才允许使用这些真实文件完成 Gate 4 上传与角色绑定，再进入视频 Prompt。局部批次通过不得写成全片资产完成。

## 3. PUBLIC_ASSET_PROMPT — 直接喂给 H3 的全片公共前置段

本节只出现一次，并只用于 Ref2VA。当前为 Ref2VA 且确有公共参考资产时，代码块本身就是 `public_reference_prompt_zh`；Base 模式或没有公共资产时写 `N/A`。PUBLIC 的资产类别、数量、顺序与标签来自 Gate 4 实际公共上传快照；不得按界面截图或示例创建空占位、固定数量或固定媒体组合。

目标界面若使用绿色真实引用对象，粘贴正文后必须通过界面插入或保留对应图片/视频/音频引用块；普通文字 `<Picture N>/<Video N>/<Audio N>` 或“图片N”不能代替真实上传素材对象。

```text
subject_definitions:
[只按实际 PUBLIC 上传素材逐项展开。每项使用精确 <Subject N>/<Picture N>/<Video N>/<Audio N>，完整说明素材中可见/可听的内容、提供的参考作用、必须保持项和禁止误继承项。]
```

- Prompt SHA-256：
- 状态：`DRAFT / NEEDS_DECISION / READY / BLOCKED / N/A`

代码块内不得出现项目简介、故事梗概、全片风格/摄影/声音总则、上传计划、资产表、上传文件名、稳定资产名、Asset ID、版本、SHA-256、路径、权利/审核状态或施工说明。视频比例、总帧数、帧率、总时长未取得对应 Prompt profile 的逐项用户原话授权时一律省略。公共上传快照和标签—文件映射只放在附录 D；它们不属于 Prompt，也不喂给 H3。

## 4. SHOT_GROUP_PROMPTS — 分镜/素材组视频提示词

按 Gate 3 正式顺序逐组展开。公共资产在这里只读引用，不重复定义；局部资产在当前组内直接定义。具体拆分和拼接规则见[总制作书与 Prompt 拼接](../references/construction-manual-composition.md)。

### [组顺序] [Shot ID / Group ID]｜[镜头功能]

#### `shot_group_prompt_zh` — 直接喂给 H3

只保留当前实际模式对应的一个代码块，删除其他分支说明。任何分支都不得混入文件名、稳定资产名、Asset ID、版本、哈希、路径、权利或上传元数据。

**Ref2VA + 已有公共前缀：**本块不再写 `subject_definitions:`；有局部资产则先用实际标签完整说明局部素材内容、参考作用、保持项和禁止误继承项，再从 `summary:` 开始；无局部资产则直接从 `summary:` 开始。

```text
[当前组局部定义，仅当实际存在]

summary:
[中文任务摘要，只引用已定义的精确标签]

retention_analysis:
[中文保留与允许变化]

detailed_description:
[中文详细画面、动作、摄影机、声音与参考生效点]

overall_soundscape:
[中文整体声场]

non_diegetic_music:
[中文非画内音乐；无则写“无”]
```

**Ref2VA standalone（无公共前缀且当前组有参考资产）：**本块必须从完整 `subject_definitions:` 开始，随后按当前官方 Ref2VA 顺序写完其余五节。

```text
subject_definitions:
[当前组全部实际参考素材与 Subject 的完整模型语义定义]

summary:
[中文任务摘要]

retention_analysis:
[中文保留与允许变化]

detailed_description:
[中文详细画面、动作、摄影机、声音与参考生效点]

overall_soundscape:
[中文整体声场]

non_diegetic_music:
[中文非画内音乐；无则写“无”]
```

**T2VA / I2VA / FL2VA / L2VA：**按当前 `$h3-prompt-writing` 对应 Base 模式和同一 Handoff 编译完整中文稿，不创建 `subject_definitions:` 或公共前缀。

```text
[当前 Base 模式的完整中文 h3_generation_prompt_zh]
```

- 本组 Prompt/拼接 SHA-256：
- Prompt 状态：`DRAFT / NEEDS_DECISION / READY / BLOCKED`
- 当前最高结论：`READY_FOR_GENERATION`（未观察真实可播放输出时不得升级）
- Handoff、绑定、参数授权、官方适配与验证记录：见附录 D，不插入本 Prompt 区。

总制作书只展示一次公共前缀和各组块，不为每镜复制公共定义。提交给不支持分栏的节点时机械拼接，并对拼接后的完整稿验证；孤立组块不能单独宣称完整结构 PASS。

`prompt_parameter_inclusion` 的规范审计键为 `aspect_ratio / frame_count / frame_rate_fps / total_duration`；每项都必须记录 `authorized / source_layer / profiles / evidence`。默认 `authorized: false`；只有用户明确要求把具体参数写入具体 Prompt profile，且其余证据字段完整时才可放行。

## 5. 生成记录与最小返修

| Attempt ID | Shot/Group ID | 输入版本/完整 Prompt SHA-256 | 输出/证据 | OBSERVED RESULT | 根因 | 最小修复 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |

## 6. Gate 5 — 成片、后期与交付

| 版本 | 文件/校验 | 播放检查 | 画面/声音/连续性 | 字幕/CTA/安全区 | 权利/平台 | 结论 |
| --- | --- | --- | --- | --- | --- | --- |

- 剪辑与画面后期：
- 对白/声效/音乐/混音：
- 字幕与可见文字：
- 母版和渠道变体：
- 归档与可恢复性：

## 附录 A — 信息层与商业/权利预检

| ID | 信息 | 层级 | 来源/证据 | 状态 |
| --- | --- | --- | --- | --- |

允许层级：`SCRIPT FACT / USER DECISION / DIRECTOR INTERPRETATION / VISUAL DESIGN / PRODUCTION SOLUTION / H3 IMPLEMENTATION / OBSERVED RESULT`。

| 商业/权利项目 | 已确认事实 | 来源/授权 | 检查时间 | 状态/阻断 |
| --- | --- | --- | --- | --- |

## 附录 B — Gate 1 导演方向与批准记录

记录三个差异明确方向的命题、观众体验、视觉/表演/声音语法、资产/H3 代价、风险、推荐及用户批准。已批准后不得在编译阶段暗中重新导演。

## 附录 C — Gate 2 Visual Bible 与资产清单

- 媒介与风格规则：
- 构图/视线流量：
- 色彩/光/材质或图形规则：
- 表演、动作与声音：
- 允许变化与禁止项：

| Asset ID | 中文资产名 | 版本 | 实际类型 | 用途/生成方式 | 状态 | 权利 | SHA-256/路径 | 下一动作 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

## 附录 D — Gate 3 正式分镜与 Gate 4 绑定批准

### 公共上传快照（审计数据，不属于 Prompt）

- snapshot_id / SHA-256：
- 目标界面/适配 profile：
- 锁定时间与批准人：

| 媒体类别 | 该类别实际公共顺序 | Asset ID | 中文资产名 | 版本/SHA-256 | 界面槽位 | H3 标签 | Subject/角色 | 状态 |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- |

不同媒体类别分别从 1 独立编号。顺序以实际公共区域最终上传排列为准，不从文件名、资产 ID 或截图推断。本表只证明实际文件与 H3 标签的绑定，不得复制进 `public_reference_prompt_zh`。

### 正式分镜与逐组绑定

| Shot ID | 功能 | 外部施工参数 | 开始→结束状态 | 构图/表演/摄影机/声音 | H3 模式 | 实际资产依赖 | 状态 |
| --- | --- | --- | --- | --- | --- | --- | --- |

| Shot/Group ID | Asset ID/中文名/版本 | PUBLIC/GROUP | 媒体类别内实际顺序 | 界面槽位 | H3 标签 | Subject/角色 | 权利/冲突 | 绑定状态 |
| --- | --- | --- | ---: | --- | --- | --- | --- | --- | --- |

| Shot/Group ID | Subject 标签/顺序 | PUBLIC/GROUP | 定义所有者 | 来源 H3 标签 | 提供属性 | 冲突/合并策略 |
| --- | --- | --- | --- | --- | --- | --- |

#### [Shot/Group ID] Handoff、适配与验证记录

- 模式、开始→结束状态、首尾帧锚点：
- 动作、摄影机、声音、连续性锁与禁止变化：
- 公共快照 ID/SHA-256：
- `prompt_parameter_inclusion` 审计：
- `target_node_prompt` 映射：
- 公共前缀/组块/完整拼接 SHA-256：
- 依赖检查、拼接结构、Prompt 校验结果：

视频素材还需记录 `audio_track_binding.enabled`。只有启用并通过 `audio_track_binding.audio_asset_id` 指向一项独立 Audio 资产时，才允许该音轨产生 `<Audio N>`；对应 Audio 资产用 `source_asset_id` 回指源视频。
