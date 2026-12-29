# Visual Bible、资产与连续性

## Visual Bible 是项目协议

只记录会改变制作判断的内容：媒介与风格规则、世界/场景、角色、产品或道具、色彩/光/声音、画幅与渠道、可变与不可变属性、禁止项和参考来源。不要把抽象形容词堆成百科。

每条内容标注信息层和批准来源。`DIRECTOR INTERPRETATION`、`VISUAL DESIGN` 与 `PRODUCTION SOLUTION` 不得伪装成 `SCRIPT FACT`。

Visual Bible 中的画幅与渠道规则只约束构图、版本和交付；比例、总帧数、帧率和总时长仍是外部生成参数，不自动进入资产或 H3 Prompt。

## 资产清单与状态

角色、场景、产品、道具、首帧、尾帧、声音、字体、标识和参考素材统一使用：

`PENDING / GENERATING / REVIEW / REDO / LOCKED / BLOCKED / N/A`

- `PENDING`：尚未开始或等待输入。
- `GENERATING`：真实任务正在执行。
- `REVIEW`：文件存在，等待内容/权利/技术审查。
- `REDO`：已审查且需要重做。
- `LOCKED`：内容、用途、版本和必要权利均已批准。
- `BLOCKED`：已有阻断证据，不能继续使用。
- `N/A`：项目明确不需要。

文件存在、哈希稳定或生成完成都不能单独把资产变为 `LOCKED`。

资产类型、数量和媒体组合由 Gate 2 实际清单与 Gate 3 分镜依赖决定；界面截图、空槽位和示例项目不提供任何默认数量、容量或 PUBLIC/GROUP 比例。所有需要生成的资产 `asset_generation_prompt_zh` 在执行版总制作书的 `ASSET_GENERATION_PROMPT_PACK` 中按施工依赖集中交付；外部取得且无需生成的资产写明来源与准备动作，生成提示词为 `N/A`。后续分镜章节不得再散落另一份资产生成提示词。

## 稳定资产身份与命名

项目资产与 H3 上传槽位分两层管理：

1. **稳定资产身份**：`asset_id + asset_name_zh + asset_version + media_type + sha256`，跨镜头保持不变。
2. **生成单元执行绑定**：`upload_scope + upload_group_id + upload_order + ui_slot_name + h3_label + roles`，只对当前 Handoff 有效。
3. **模型参考语义**：`model_reference_zh.content + provides + preserve + excludes + source_layer`，描述实际素材中可见/可听的内容及使用边界。

`asset_name_zh` 使用能辨认主体、状态或用途的中文描述性名称，例如 `林婉｜深海军蓝礼服｜身份服装标准板`、`林婉｜右手举杯｜动作参考`、`林婉｜轻声祝酒词｜音色参考`；不得只命名为“图片1”“视频1”或“音频1”。`asset_id` 建议使用项目内唯一且不随文件改名变化的 ASCII ID。已锁内容、用途或文件发生实质变化时升 `asset_version`，不要覆盖旧版本。

稳定身份与执行绑定是 Prompt 外的审计层。它们用于核对真实文件和槽位，但不得把文件名、ID、版本、哈希、路径、权利或上传字段复制进 H3 Prompt。模型 Prompt 只使用最终 H3 引用标签和已审查的模型参考语义；角色名、产品名或场景名只有在它本身属于画面/声音内容时才自然写入，不以文件名身份出现。

`图片N/视频N/音频N` 是目标界面的本次槽位名，分别映射为 `<Picture N>/<Video N>/<Audio N>`。三种媒体各自从 1 独立编号；公共素材按本类别实际上传顺序先占位，组内素材按 `public_count[media_type] + group_local_order` 接续。例：只有当当前项目已锁定三张公共图片时，本组第一张图片才是 `图片4 / <Picture 4>`；公共视频和公共音频的偏移分别另算。编号以目标节点最终实际排列为准，不能按文件名、创建时间、资产 ID 或截图推断，也不能把示例数量与容量上限固化为规则。

公共或组内素材一旦被插入、删除或重排，受影响的 `h3_label` 绑定立即失效，必须重建 Handoff 并重新编译 Prompt；资产自身的 ID、中文名和版本不随槽位改变。

`PUBLIC` 与 `GROUP` 是 Gate 4 执行分类，不是资产固有类型。PUBLIC 必须确实上传到目标界面的公共区域并由多个既定组共享；GROUP 只在当前生成单元中生效。分类、公共前缀和组块组织方式见[总制作书与 Prompt 拼接](construction-manual-composition.md)。

## 人物身份/服装资产固定模板

凡资产角色为人物身份或服装身份，唯一标准交付物是[人物角色服装身份标准通用参考板](../templates/CHARACTER_COSTUME_IDENTITY_BOARD.md)。一个参考板只绑定一个 `character_id + costume_id + required_accessory_state`；服装或必要佩戴配件状态变化时建立新板，不在同一板混合多套造型。

参考板在同一张图内只呈现同一角色的四个固定视图：近景面部特写、正面全身、右前 3/4 侧面全身、背面全身。它的 H3 角色只能是 `character_identity` 与 `costume_identity`，不是首帧、尾帧、场景、动作或摄影机参考。缺少已批准的身份、当前服装或必要配件状态时为 `NEEDS_DECISION`；生成文件只能先进入 `REVIEW`，逐项 QC 通过后才能 `LOCKED`。

## 参考资产角色

每项参考至少记录：

- `asset_id`、`asset_name_zh`、`asset_version`、媒体类型、文件 SHA-256 和锁定状态；
- 当前生成单元的 `PUBLIC/GROUP` 范围、组 ID、最终有效上传顺序、界面槽位名和精确 H3 标签；
- 目标主体/场景；
- 角色：首帧、尾帧、身份、服装、产品外观、空间、动作、摄影机、风格、声音、编辑源或延续源；
- `model_reference_zh`：素材实际可见/可听内容、提供的模型参考、必须保持项、禁止误继承项及其 `OBSERVED RESULT` 来源层；
- 要保留与允许变化的属性；
- 权利状态、依据、地域/平台范围和到期信息（适用时）；
- 冲突解决或优先级。

`<Subject N>` 是目标视频中可复用的可见内容，不是上传资产或槽位。一个 Subject 可以由多项资产共同定义，一项资产也可以提供多个 Subject；使用 `subject_bindings` 在 Prompt 外明确每个 Subject 的全局唯一 `subject_order`、`definition_scope`、`definition_owner`，以及从哪些 `asset_id + h3_label` 获得身份、服装、动作、场景或其他属性，并在 Prompt 内用实际标签和模型语义表达。图片只提供人物或风格时，在 Subject 定义内引用，不伪造独立 Picture 用途。视频里的可见人物、物体、场景、动作、表情、姿态或效果同样定义为 Subject；只有整段编辑、延续、运镜、剪辑、节奏或时序结构才单独定义 Video。

拆分 Ref2VA 中，公共 Subject 只由 `PUBLIC_PREFIX` 定义一次，组块只使用它；组内可见动作等局部内容建立新的 `SHOT_GROUP` Subject，并通过属性转移作用于公共 Subject。若同一 Subject 必须不可分地合并 PUBLIC 与 GROUP 来源，改走 `STANDALONE` 或经批准把来源升为 PUBLIC；不得输出重复定义。

两个资产对同一目标和同一排他角色给出不同命令而没有优先级/合并规则时，状态是 `NEEDS_DECISION`。图片只提供人物或风格时不要误当关键帧；视频只提供动作或人物时不要误当整段编辑源。普通参考视频不会因为文件有声就自动产生 `<Audio N>`；只有音轨被明确启用、形成独立 Audio 资产并绑定实际音频槽位后，才可在 Prompt 中引用。

## 首尾帧拓扑

- I2VA：首帧是 0 秒真实起始状态，Prompt 不重新设计身份、构图或场景关系。
- FL2VA：首尾两帧必须存在连续、可观察的物理或媒介内路径。
- L2VA：前置状态必须能够逐步收敛到给定尾帧。
- Ref2VA：具体关键帧锚点与抽象 Subject 角色必须区分。

空间、物体数量、人物位置、姿态、镜头轴或媒介规则发生不可连续跨越的变化时，不能靠文字掩盖。回到关键帧或镜头拆分，状态为 `BLOCKED`，直到拓扑问题解决。

## 连续性层级

按项目需要跟踪：

1. 身份/产品：脸、体态、比例、标识、包装、核心外观。
2. 服装/表面：款式、颜色、穿法、湿度、污损、材质或动画线条。
3. 道具/部件：数量、左右手、开启/损坏/移动状态。
4. 场景/图形拓扑：门窗、家具、建筑轴、背景层、UI 或画面规则。
5. 光/色/媒介：光源、色温、阴影、渲染/笔触/定格质感。
6. 故事状态：人物知道什么、关系如何、不可逆事件已发生什么。
7. 声音：说话者、声线、空间声场、音乐/节拍的延续状态。

把每镜最后可观察状态写成下一镜起始事实。只列 3–8 个最易漂移且会破坏镜头的锚点，不写“保持一致”这类空指令。

## Gate 2、ASSET_READY_GATE 与 Gate 4

Gate 2 锁 Visual Bible、风格系统和关键资产设计；Gate 3 把资产需要落实到正式分镜；随后 `ASSET_READY_GATE` 生成/取得并核实当前编译范围的实际文件均已审查并 `LOCKED`；Gate 4 再用这些锁定文件确认首尾帧、多参考角色、PUBLIC/GROUP、最终上传顺序、权利与冲突解决。Gate 2 的概念批准、文件存在或生成完成都不能代替真实审查，`ASSET_READY_GATE` 也不能代替 Gate 4 的实际绑定。
