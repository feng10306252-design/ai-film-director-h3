# H3 编译与公共接口

## 权威与依赖

编译前运行只读检查。下面的 PowerShell 示例使用本机已安装的 Python 3，`$skillRoot` 取当前导演技能所在目录。如技能来自其他位置，以本会话实际发现的路径为准。只有检查脚本找不到已安装的 `h3-prompt-writing` 时才需将它的实际目录作为位置参数传入。

为避免 YAML 降级解析遗漏嵌套信息，使用 YAML 交接文件时选择已带 PyYAML 的 Python 环境，或使用等价的 JSON 交接文件。

```powershell
$codexRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
$skillRoot = Join-Path $codexRoot 'skills\ai-film-director-h3'
python -X utf8 (Join-Path $skillRoot 'scripts\check_h3_dependency.py')
```

随后读取检查所定位的当前 `$h3-prompt-writing` `SKILL.md`，并按模式读取它当前引用的 guide。技术权威顺序：

1. 当前安装并通过协议检查的官方 Skill 与参考文件；
2. 当前 MiniMax 官方文档；
3. 本技能的 `H3_DIRECTOR_HANDOFF` 和制作约束。

依赖缺失、UTF-8 失败或当前协议无法识别时，官方编译状态为 `BLOCKED`。不得使用本包旧缓存、复制字段或凭记忆补齐。

## 模式选择

- T2VA：没有关键帧输入，从文本建立时间线。
- I2VA：首帧在 0 秒，向前发展。
- FL2VA：首尾帧均已知，描述可达路径。
- L2VA：尾帧已知，构造合理前置状态并收敛。
- Ref2VA：图像、视频、音频或编辑/延续关系需要完整参考角色系统。

五种是 Prompt/任务模式，不要在施工书中写成五个独立模型。实际运行模型、节点和工作流由目标环境另行记录。

## H3_DIRECTOR_HANDOFF

使用 [H3_DIRECTOR_HANDOFF.yaml](../templates/H3_DIRECTOR_HANDOFF.yaml)，固定包含：

- 模式、外部有效时长、目标平台/画幅/版本，以及外部总帧数和帧率（适用时）；
- `prompt_parameter_inclusion`：比例、总帧数、帧率、总时长四项独立的 Prompt 写入授权、信息层与用户原话证据；
- 首帧与尾帧锚点；
- 每个参考资产的稳定 ID、中文名、版本、文件校验、公共/组内范围、最终上传顺序、界面槽位、H3 标签、角色、目标和权利状态，以及供模型使用但不含审计元数据的 `model_reference_zh.content / provides / preserve / excludes / source_layer`；
- 每个 `<Subject N>` 与实际图片/视频资产的来源绑定；
- 时间线、主要动作、摄影机、声音；
- 连续性锁和禁止变化；
- Prompt 状态与输出 profile。

Sequence/Full Project 还必须记录 Gate 2 资产清单版本、Gate 3 分镜版本、Gate 4 公共绑定快照、`ASSET_READY_GATE` 状态，以及 `STANDALONE` 或 `PUBLIC_PREFIX_PLUS_SHOT_GROUP` 的 `composition_mode`。资产类型、数量和 PUBLIC/GROUP 只能来自这些实际批准记录；截图与示例不能提供默认数量或分类。

`model_reference_zh.source_layer` 只有在实际查看并审查当前锁定素材后才填 `OBSERVED RESULT`，模板空值不是默认观察结论。Base 模式的首尾帧语义以对应 `frame_anchors.*.model_reference_zh` 为权威；Ref2VA 参考语义以 `reference_assets[].model_reference_zh` 为权威。若同一文件在 Ref2VA 同时承担关键帧角色，`frame_anchors` 只引用其 `asset_id/h3_label`，不得复制第二份模型语义。

有效时长、比例、总帧数与帧率保留在施工/工作流参数层。它们可以参与可达性判断、节点设置和结构校验，但不得因此自动进入 Prompt。长项目总时长不得冒充单个生成单元时长。

## 生成参数隔离

以下四项统一视为外部生成参数：视频比例/画幅值、总帧数、帧率、总时长。默认从 `asset_generation_prompt_zh`、`h3_generation_prompt_zh`、`official_structured_en`、`target_node_prompt`、`comfyui_plain` 及其他兼容稿中全部省略。

- 外部参数已有值、用户在生成界面设置过值、平台有固定规格、Handoff/施工书记录了值，均不等于获准写入 Prompt。
- 只有用户明确要求“把某一具体参数写进某类提示词”，才能把对应 `prompt_parameter_inclusion.<parameter>.authorized` 设为 `true`；同时必须记录 `source_layer: USER DECISION`、非空 `profiles` 和非空 `evidence` 用户原话。四项按参数和 Prompt profile 逐项授权；只授权 `official_structured_en` 不得顺带放行 `h3_generation_prompt_zh`、资产稿或节点兼容稿。
- 不得从平台、默认工作流、文件元数据或 Agent 推断数值；不得用“时长 × 帧率”自动计算并补写总帧数。
- 旧 Handoff 缺少 `prompt_parameter_inclusion` 时，四项一律按未授权处理。任何 Prompt 输出前先做统一过滤；中文稿、英文官方适配稿和节点兼容稿使用同一权限结果。
- 用户要求把某项写进 Prompt 时，Prompt 值必须与已确认的外部值一致，且只能出现在 `profiles` 明列的稿件中；授权证据、profile、外部值缺失或两者冲突时状态为 `NEEDS_DECISION/BLOCKED`。

官方协议坐标与生成参数不是同一概念：

| 模式 | 默认处理 |
| --- | --- |
| T2VA | 不需要在 Prompt 声明总时长；外部时长只用于施工和验证。 |
| I2VA | 官方固定 `0.00` 首帧原点可以保留；它不是总时长声明。后续 `[Shot N] At MM:SS.mmm` 只作为必要切点，不扩写为总时长。 |
| FL2VA / L2VA | 官方首行的末帧 `S.SS` 直接披露总时长。没有用户明确的“把总时长写进提示词”授权时，中文主稿仍按“首帧/尾帧/结束时”表达，但 `official_structured_en` 必须 `BLOCKED`；不得删必填行、留占位符或从外部工作流偷填。 |
| Ref2VA | 仅在镜头结构确实需要时保留事件/切点坐标；默认不写比例、总帧数、帧率或泛化总时长。 |

若用户明确禁止所有数值时间坐标，则不能输出依赖这些坐标的官方 I2VA/FL2VA/L2VA 格式，也不能静默切换模式；应报告该技术适配稿 `BLOCKED`。这不影响不含数值生成参数的中文主稿按可用状态交付。

## 资产命名与执行绑定

编译前先区分三件事：

- `asset_id + asset_name_zh + asset_version + media_type + sha256` 是项目级稳定资产身份；
- `upload_scope + upload_group_id + upload_order + ui_slot_name + h3_label + roles` 是目标界面本次生成单元的上传绑定；
- `<Picture N>/<Video N>/<Audio N>` 是 H3 对相应槽位的精确标签；`<Subject N>` 是由一项或多项媒体资产抽象出的可见内容，不是上传槽位。

每种媒体独立按最终有效上传顺序 1-based 编号：

```text
image + N  -> 图片N -> <Picture N>
video + N  -> 视频N -> <Video N>
audio + N  -> 音频N -> <Audio N>
```

在会把引用渲染为绿色“图片N / 视频N / 音频N”块的目标界面中，必须插入或保留真实的引用对象；它在协议层分别对应 `<Picture N>/<Video N>/<Audio N>`。不得只键入同名普通文字，更不得用上传文件名或内部 Asset ID 代替引用对象。

公共素材在本类别按实际上传顺序先占位，组内素材从其后接续：`GROUP 最终序号 = public_count[media_type] + group_local_order`。例如只有在当前项目实际锁定三张公共图片时，本组第一张图片才绑定为 `图片4 / <Picture 4>`；公共视频和公共音频的偏移分别独立计算。该拼接顺序是目标节点适配事实，不是官方 H3 通用字段，也不固化截图中的素材类型、示例数量或容量上限。

只有 `upload_scope`、组 ID、最终 `upload_order` 和目标节点实际顺序已经核对并锁定，Prompt 才能进入 `READY`。插入、删除或重排素材后，旧 Handoff、标签和 Prompt 立即降为 `DRAFT/BLOCKED` 并重新编译；稳定资产名和版本不随槽位变化。

拆分 Ref2VA 中，`definition_owner` 只允许 `PUBLIC_PREFIX`（PUBLIC 资产）或 `SHOT_GROUP`（当前 GROUP 资产）；`STANDALONE` 时按完整单稿所有权处理，不伪造公共前缀。

这三层信息必须隔离：

```text
审计层：asset_id + asset_name_zh + asset_version + sha256 + source_file + rights
绑定层：upload_scope + upload_order + ui_slot_name + h3_label + roles
模型层：精确 H3 引用 + 实际可见/可听内容 + 提供角色 + 保持项 + 禁止误继承项
```

`subject_definitions` 是直接喂给 H3 的模型层，禁止把文件名、路径、`asset_id`、`asset_version`、SHA-256、`source_file`、权利状态、上传顺序或 `ui_slot_name` 当普通文字/审计说明写入。目标界面要求的绿色真实引用对象必须保留；Handoff/上传表在 Prompt 外负责证明该对象对应哪个文件，Prompt 内则用其协议标签准确说明素材里是什么、提供什么和不提供什么。后续各节以已定义标签为权威，禁止使用“上图”“这个视频”“参考音频”等无法追溯的代称。视频内嵌音轨默认不产生 `<Audio N>`；只有 `audio_track_binding.enabled: true`、独立 Audio 资产与实际音频槽位三者均成立时才能引用，对应 Audio 资产用 `source_asset_id` 回指源视频。Video 与 Audio 分别编号，不得因为来自同一文件而机械复用相同数字。

参考视频中的人物、物体、场景、动作、表情、姿态或视觉效果都是可见内容，必须定义为 `<Subject N>`，并在该 Subject 定义中引用来源 `<Video N>`。只有整段视频本身提供编辑源、尾部延续、全视频运镜、剪辑、节奏或时序结构且需要被后续独立分析时，才单独定义 `<Video N>`。

## 中文输出契约

`H3_DIRECTOR_HANDOFF` 是唯一语义源。按以下顺序编译和交付：

1. `h3_generation_prompt_zh`：用户可见、可直接复制的完整中文 H3 视频生成提示词，必须最先输出。公共前缀模式下它是 `public_reference_prompt_zh + shot_group_prompt_zh` 的机械拼接结果；总制作书只展示一次公共前缀和各组块，不逐镜复制前缀。
2. `official_structured_en`：仅在当前官方 Skill、实际节点或结构验证要求时生成的英文技术适配稿。
3. `target_node_prompt`：根据实际节点明确映射为上面两者之一，不另写第三套创意稿。

`official_structured` 与 `official_prompt` 只是旧调用对 `official_structured_en` 的兼容别名。中文稿不是英文稿的摘要；它必须完整保留模式、关键帧关系、参考标签、动作顺序、摄影机、声音、连续性锁和禁止变化。这里的语义完整不要求复制外部生成参数。英文适配稿也不得增删中文稿没有批准的创意信息；官方协议必需坐标按上一节单独处理，发生其他差异时返回 handoff 修复，不允许两稿分叉。

用户可见的说明、资产定义和镜头正文使用中文；只有目标界面拼接协议确实要求时，保留 `subject_definitions / summary / retention_analysis / detailed_description / overall_soundscape / non_diegetic_music` 这些不可翻译的技术结构键。技术键不把中文主稿变成英文稿。`official_structured_en` 的各节正文仍按当前官方 Skill 使用英文。

### Base 模式中文稿

T2VA、I2VA、FL2VA、L2VA 的 `h3_generation_prompt_zh` 使用以下中文结构；不适用的关键帧对齐段省略：

```text
【模式】T2VA / I2VA / FL2VA / L2VA
【关键帧关系】首帧/尾帧的精确 H3 标签、画面内容及其与目标镜头的关系；默认不回显审计元数据和数值生成参数
【画面与动作顺序】按镜头和动作阶段写完整构图、主体、环境、动作、摄影机、状态终点与禁止变化
【整体声场】对白、动作声、环境声和空间关系
【非画内音乐】具体音乐设计；无配乐时写“无”
```

I2VA、FL2VA、L2VA 不得只写“首帧”“尾帧”或“图1”。中文稿必须通过实际引用对象和画面语义建立模型可理解的关系，例如：`首帧使用 <Picture 1> 作为起始画面锚点，锁定露台栏杆、人物位置、视线方向和既有光线关系；后续运动从该画面自然发展`。文件名、稳定资产 ID、版本与路径只在 Handoff/审计表核对，不进入中文稿或技术适配稿。

### Ref2VA 中文稿

Ref2VA 保留 `<Subject N>`、`<Picture N>`、`<Video N>`、`<Audio N>` 原标签，使用：

```text
【模式】Ref2VA
【参考资产定义】每个实际引用标签对应的可见/可听内容、提供角色、保持项、禁止误继承项，以及每个 Subject 的媒体来源
【任务摘要】生成、编辑、延续、关键帧或音频任务
【保留与允许变化】逐标签说明必须保持和可以变化的属性
【详细画面与动作顺序】按镜头和动作阶段写构图、动作、摄影机、声音与参考出现点；默认不回显数值生成参数
【整体声场】对白、动作声、环境声、复用音频与空间关系
【非画内音乐】具体音乐设计；无配乐时写“无”
```

所有用户可见外层标题、说明和正文使用中文；原始对白、歌词和可见文字保持其原语言，H3 固定标签保持原样。目标界面要求公共/组内分栏时允许保留上一节所列技术结构键。用户明确“只要提示词”时，只返回上述中文提示词代码块。

中文 Ref2VA 的模型定义写法示例。以下仅示范语义和引用方式，资产数量与类型必须按当前实际上传动态展开：

```text
【参考资产定义】
<Subject 1> 是 <Picture 1> 中的林婉。该图片为同一角色的身份与当前服装四视图参考板；锁定她的脸部特征、发型、身材比例、整套礼服、鞋履及必要配件。只继承角色身份和服装结构，不复制四视图排版、中灰棚拍背景或中性站姿，也不得把四个视图生成为四名角色。
<Subject 2> 是从 <Video 1> 抽象出的右手举杯动作，只提供手臂路径、动作幅度、停顿和节奏；不提供人物身份、服装、场景外观、原剧情或原剪辑。目标中的 <Subject 1> 只转移该动作，不继承源视频人物外观。
<Audio 1> 是 <Subject 1> 的声音参考，只参考音色、语速、气息和克制表达；不复制原台词、背景声、音乐或原始音频信号。
```

### Ref2VA 六节引用矩阵

| 节 | 引用要求 |
| --- | --- |
| `subject_definitions` / `【参考资产定义】` | 唯一模型语义入口；用实际 H3 引用说明素材内容、提供角色、保持项和禁止误继承项。审计/上传元数据不进入。图片仅作为 Subject 来源时写入 Subject 定义，不伪造独立 Picture 用途。 |
| `summary` / `【任务摘要】` | 只复用已经定义的标签，概括生成、编辑、延续、关键帧或音频关系；不得引入新标签。 |
| `retention_analysis` / `【保留与允许变化】` | 对每个独立定义项说明保留、复制或参考关系；仅作为 Subject 来源的图片不必另建独立 retention 条目。 |
| `detailed_description` / `【详细画面与时间线】` | Subject 首次出现时引用；Picture 在关键帧/构图锚点实际生效处引用；可见动作引用从视频抽象出的 Subject，仅作为该 Subject 来源的 Video 不再单独追踪；standalone Video 只在整段编辑、延续、全视频运镜/剪辑/节奏/时序结构生效处引用；Audio 在声音实际生效处引用。 |
| `overall_soundscape` / `【整体声场】` | 只有 Audio 提供环境声、动作声或物理声层时引用；对白仍放在详细时间线。 |
| `non_diegetic_music` / `【非画内音乐】` | 只有 Audio 提供观众可听的配乐时引用；无配乐写“无”/`N/A`。 |

`official_structured_en` 继续服从官方六节英文协议，并与中文模型语义等义。H3 标签保持原样；文件名、稳定资产名/ID/版本、哈希、路径、权利和上传元数据仍不得进入。中文稿与实际上传槽位的逐项核对通过 Handoff 在 Prompt 外完成。

## 公共前缀与分镜/素材组拼接

Sequence/Full Project 在目标界面支持“公共参数 + 素材组”时按[总制作书与 Prompt 拼接](construction-manual-composition.md)输出：

1. 总制作书先完成全部资产提示词和 `ASSET_READY_GATE`；资产未全部锁定时不编译当前范围的视频 Prompt。
2. `public_reference_prompt_zh` 只出现一次，并以 `subject_definitions:` 开始，只定义 Gate 4 实际 PUBLIC 媒体及其 Subject 的模型语义。它是直接 H3 输入，不得写成项目简介、上传计划或审计表。
3. 后续 `shot_group_prompt_zh` 不重复公共定义。存在公共前缀时，组块不再写 `subject_definitions:` 标题；本组有 GROUP 资产时先追加局部定义，随后从 `summary:` 开始；没有 GROUP 资产时直接从 `summary:` 开始。
4. 没有 PUBLIC 资产而当前组有参考资产时，组块自行输出一次完整 `subject_definitions:`；没有任何参考资产时按实际 Base 模式处理。
5. 公共和局部数量均动态计算。每种媒体独立排序，GROUP 标签按 `public_count[media_type] + group_local_order` 生成；不得用截图数字、空槽位或另一个素材组的数量补齐。
6. `h3_generation_prompt_zh` 与 `official_structured_en` 都只在各自公共前缀和当前组块拼接后成为完整稿。它们来自同一 Handoff，区别只在语言和目标技术 profile。

`<Subject N>` 不是上传槽位，使用完整拼接稿内的全局唯一顺序。`subject_bindings` 必须记录 `subject_order / definition_scope / definition_owner`；PUBLIC Subject 由 `PUBLIC_PREFIX` 定义，GROUP 新 Subject 由 `SHOT_GROUP` 定义，组块可以使用但不得重定义公共 Subject。

当公共 Picture 锁定人物身份、组内 Video 只提供可见动作/表情/姿态时，把组内来源抽象为新的 GROUP Subject，并在 `retention_analysis`/正文中把该属性转移给公共人物 Subject；不要把动作视频伪装成 standalone `<Video N>`，也不要重写公共人物定义。若多个跨作用域来源必须不可分地合成同一个 Subject、无法表示为独立属性 Subject，则 `PUBLIC_PREFIX_PLUS_SHOT_GROUP` 不能直接机械拼接：应在批准后把来源升为 PUBLIC，或把当前组改为 `STANDALONE` 并在一条 Subject 定义中合并所有来源；目标不支持时状态为 `BLOCKED`，不得输出重复/残缺 Subject 定义。

总制作书展示一次公共前缀和各组块，并在 Prompt 外记录公共块、组块与完整拼接结果的 SHA-256；不为每镜复制公共定义。提交给不支持分栏的节点时由适配层机械拼接。验证只对拼接后的完整稿作结论：每份 Ref2VA 完整稿必须恰好一个 `subject_definitions:`，六节顺序正确，所有标签都有实质语义定义，公共定义未重复，局部定义没有跨组泄漏，且没有审计元数据泄漏。孤立组块故意不完整，不能单独宣称结构 PASS。

## 编译规则

1. 只编译已经批准的导演方案，不在编译时重新导演。
2. 从 handoff 建立短时间线，确保动作、摄影机、声音和状态终点可观察。
3. 将首帧视为事实，将尾帧视为必须到达的终点；拓扑不可达则返回 Gate 4。
4. 参考标签的语义、定义、引用和声音角色保持一致；冲突未解决则阻断。
5. 在 Prompt 外对照最终上传顺序锁定每项资产的稳定身份与 `h3_label`，并解析所有 Subject 来源；在 Prompt 内从 `model_reference_zh` 编译标签对应的真实素材内容、提供角色、保持项和禁止误继承项。任何标签/槽位错位、模型定义缺失/空泛、审计元数据泄漏或隐式音轨引用均阻断。
6. 读取 `prompt_parameter_inclusion` 并执行统一过滤；比例、总帧数、帧率和总时长未取得逐项用户原话授权时，禁止出现在任何 Prompt。参数值存在或用于结构验证不构成授权。
7. 先生成完整中文 `h3_generation_prompt_zh`；原始对白、歌词和可见文字保持原语言，固定参考标签不翻译。中文主稿默认用动作阶段及首帧/尾帧语义，不回显外部参数数值。
8. 只有当前官方协议、实际节点或结构校验要求时，才从同一 handoff 编译英文 `official_structured_en`，其字段、顺序、标签和 rewrite sections 服从当前 `$h3-prompt-writing`。FL2VA/L2VA 若没有总时长 Prompt 写入授权，适配稿为 `BLOCKED`，不得输出缺字段的伪合法稿。
9. 公共前缀模式先分别生成公共块和当前组块，再机械拼接为完整中文稿；官方英文适配同理。公共定义只在前缀出现一次，GROUP 定义只在当前组出现，并对完整拼接结果验证。
10. 目标节点接收中文普通文本时直接映射 `target_node_prompt = h3_generation_prompt_zh`；要求官方结构时映射 `target_node_prompt = official_structured_en`。`comfyui_plain` 只作为旧节点兼容别名，不能成为第三个创意版本。

## 结构验证

当前结构验证器只验证纯英文技术适配稿 `official_structured_en`；不要把中文主稿或其他施工说明混入：

```powershell
python -X utf8 (Join-Path $skillRoot 'scripts\validate_h3_prompt.py') `
  '<prompt-file>' --mode I2VA --duration '<external-duration-seconds>' `
  --handoff '<handoff-file>' `
  --user-prompt-zh '<h3_generation_prompt_zh-file>'
```

`--duration` 是用户在工作流/施工层设置的外部验证参数，不授予 Prompt 写入权限。只有已核实用户明确要求把某项写进 Prompt 时，才可由 Handoff 的 `prompt_parameter_inclusion` 按 `profiles` 授权；无 Handoff 的独立测试可重复添加 `--allow-prompt-parameter total_duration` 等逐项授权标记，该 CLI 标记只放行主输入 `official_structured_en`，不得放行可选中文稿，也不得把它当默认参数。

验证器检查当前可确定的字段顺序、模式、外部时长 4–15 秒范围、镜头时间、关键帧对齐、四类生成参数是否未经授权泄漏、Ref2VA 标签与上传绑定、模型定义是否实质且归属正确、审计元数据是否泄漏、视频音轨绑定、对白标签和 handoff 参考角色冲突。FL2VA/L2VA 的强制末帧时长行也必须取得总时长 Prompt 写入授权；未授权时结构适配状态为 `BLOCKED`，不得为通过校验自行补值。另需人工/语义 QC 确认 `h3_generation_prompt_zh` 与 `official_structured_en` 的全部创意语义一致。结构 PASS 只代表 `READY_FOR_GENERATION`，不能证明运动、表演、声音或画质已经通过。

公共前缀模式把主位置参数作为当前组块，并同时传入两种语言各自的公共前缀；验证器先按 profile 拼接，再检查完整稿：

```powershell
python -X utf8 (Join-Path $skillRoot 'scripts\validate_h3_prompt.py') `
  '<official-shot-group-file>' --public-prompt '<official-public-prefix-file>' `
  --mode Ref2VA --duration '<external-duration-seconds>' `
  --handoff '<handoff-file>' `
  --user-prompt-zh '<shot-group-prompt-zh-file>' `
  --public-user-prompt-zh '<public-reference-prompt-zh-file>'
```

`--public-prompt` 只与主输入拼接为 `official_structured_en`，`--public-user-prompt-zh` 只与 `--user-prompt-zh` 拼接为 `h3_generation_prompt_zh`；两者不得跨语言混用或借此生成第三套创意稿。没有公共前缀时省略这两个参数并验证 standalone 完整稿。

## ComfyUI 边界

本技能不启动 ComfyUI、不排队、不渲染。若任务涉及 UI workflow JSON、节点/连线、提示词生效链、reference mapping 或工作流结构，先确认独立的工作流维护工具是否可用；可选使用 [Comfy Workflow Check](https://github.com/feng10306252-design/comfy-workflow-check) 进行离线静态预检。缺失时按授权范围用现有工具单独排查，保留已确认的导演决策。不得宣称已调用缺失工具。即使工作流结构通过，也不能在未播放输出时报告成片 PASS。
