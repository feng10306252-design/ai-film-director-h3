# 总制作书、公共资产与分镜 Prompt 拼接

## 适用范围与事实来源

本协议用于 Sequence、Full Project 及需要“公共参数 + 分镜/素材组”交付的 Commercial 项目，其中 `PUBLIC_ASSET_PROMPT + SHOT_GROUP_PROMPTS` 拆分只适用于 Ref2VA。T2VA、I2VA、FL2VA、L2VA 保持当前官方 Base 结构，`PUBLIC_ASSET_PROMPT` 写 `N/A`，不得为了共享素材而伪造 `subject_definitions:`。Quick Shot 信息充分时可继续交付 standalone 完整 Prompt。

界面截图只用于说明“公共前缀与组块可以分栏输入”的交互关系，不是资产模板。不得从截图固定图片、视频、音频数量，公共/组内比例，素材组容量，角色/场景数量或示例命名。最终内容只能由以下批准事实共同决定：

1. Gate 2：实际 Visual Bible、资产清单、生成/取得方式和连续性用途；
2. Gate 3：正式分镜、生成单元及每镜真实资产依赖；
3. Gate 4：真实文件审查、`PUBLIC/GROUP` 分类、目标界面最终上传排列及 H3 绑定。

Gate 3 改镜或 Gate 4 实际文件变化时，重新计算受影响部分；不得为了保持示例版式而补齐、删减或替换资产。

## 执行版总制作书顺序

规划阶段仍按 Gate 1–4 获得批准。规划完成后，面向生产执行的总制作书按以下顺序重排；封面、Source of Truth 和当前状态可以放在最前，但不得让长篇策划说明隔开资产生产入口：

1. `ASSET_GENERATION_PROMPT_PACK`：集中放置全部实际需要生成的资产及完整中文 `asset_generation_prompt_zh`，按依赖和施工顺序排列；资产类型与条数均为动态值。
2. `ASSET_READY_GATE`：执行资产生成、内容/技术/权利审查、返工和锁定。文件存在只能进入 `REVIEW`；当前视频阶段全部必需资产均为 `LOCKED` 后才通过。
3. `PUBLIC_ASSET_PROMPT`：仅当当前编译为 Ref2VA 且 Gate 4 确有公共参考资产时，一次性给出直接喂给 H3 的公共 `subject_definitions:`。Base 模式或没有公共资产时明确写 `N/A`，不得制造公共项。
4. `SHOT_GROUP_PROMPTS`：按正式分镜/素材组顺序交付组块；只引用公共定义，不重复公共定义，并在本组直接定义局部资产。
5. 生成记录、最小返修、Gate 5、后期和交付。
6. Gate 1–4 的完整策划、Visual Bible、分镜批准记录和商业/权利证据作为“规划依据与审计附录”保留，不重复制作另一份总表。

外部取得、用户提供或已授权的资产若不需要生成，仍列入资产清单并标注来源、状态和准备动作，但 `asset_generation_prompt_zh: N/A`；不得伪造生成提示词。所有实际需要生成的资产都必须在第一部分出现，不能把局部资产提示词散落到后续分镜章节。

## ASSET_READY_GATE

这是资产生产阶段与视频 Prompt 阶段之间的执行 Gate，不新增第六个用户决策 Gate。通过条件是：

- 当前视频编译范围内每项必需资产都能回溯到 Gate 2/3 批准需求；
- 每项生成资产已经真实生成并从 `GENERATING` 进入 `REVIEW`；
- 内容、身份/服装、场景拓扑、声音、技术文件和适用权利均完成审查；
- 最终使用文件、`asset_version`、SHA-256 和批准记录已锁定；
- 无必需资产处于 `PENDING / GENERATING / REVIEW / REDO / BLOCKED`；
- Gate 4 的公共/组内分类和实际上传绑定可由这些锁定文件建立。

未通过时视频 Prompt 阶段为 `BLOCKED` 或 `NEEDS_DECISION`。某个独立生成批次只依赖已锁资产时，可以把 Gate 范围缩到该批次，但必须显式记录范围，不能把局部通过写成全片资产完成。

## PUBLIC/GROUP 分类与动态编号

`PUBLIC` 表示已批准在多个目标素材组共享、并在目标界面公共区域实际上传的资产；`GROUP` 表示只在当前分镜/素材组内上传的资产。重复出现不自动等于 `PUBLIC`，单次出现也不自动等于 `GROUP`；以 Gate 4 的目标界面实际绑定为准。

Handoff 使用 `composition_mode: PUBLIC_PREFIX_PLUS_SHOT_GROUP` 表示公共前缀拼接，使用 `composition_mode: STANDALONE` 表示无公共前缀的完整组块。`public_asset_counts` 必须来自当前锁定公共清单，并按目标支持的媒体类别记录实际值；它不是截图容量或默认配额。

每种目标媒体类别分别编号，数量没有预设值：

```text
public_count[media_type] = 该媒体类别实际 PUBLIC 资产数
PUBLIC 最终标签 = 该类别公共区域实际上传顺序 1..public_count
GROUP 最终标签 = public_count[media_type] + 当前组内该类别实际上传顺序
```

目标界面若把引用显示为绿色“图片N / 视频N / 音频N”块，提交时必须使用真实引用块；文本协议中的 `<Picture N>/<Video N>/<Audio N>` 是其对应标签。普通文字“图片1”或上传文件名都不能代替真实素材引用。

例如假设某项目实际批准并锁定两张公共图片，本组第一张局部图片才是 `<Picture 3>`；这只是公式演示，不是模板。若公共视频为零，本组第一条视频就是 `<Video 1>`；音频使用自己的公共计数，绝不跟随图片或视频序号。任何插入、删除、替换或重排都会使受影响的组块、完整 Prompt 和校验记录失效。

`<Subject N>` 不是媒体上传槽位，不套用图片/视频/音频偏移公式。它在每份完整拼接 Prompt 内使用全局唯一顺序：PUBLIC Subject 先锁定，当前组新增 Subject 从公共 Subject 最大序号后接续；组块可以使用但不得重新定义公共 Subject。`subject_bindings` 记录 `subject_order / definition_scope / definition_owner`。

每个绑定同时保留稳定身份与临时执行标签：

```text
asset_id + asset_name_zh + asset_version + sha256
+ upload_scope + upload_group_id + upload_order + ui_slot_name + h3_label + roles
```

上式是**审计/上传绑定数据**，不是模型提示词格式。它负责在人类可核对的 Handoff 和表格中证明“哪一个锁定文件被上传到了哪一个槽位”。进入 H3 Prompt 后只保留实际 H3 引用标签及模型需要理解的素材语义；不得把稳定 `asset_name_zh`、`asset_id`、`asset_version`、SHA-256、`source_file`、路径、权利状态、上传顺序或上传文件名复制进去。角色、产品或场景的自然名称只有在它本身属于内容语义时才可写，不以资产台账名出现。

## 中文公共前缀：直接喂给 H3

`public_reference_prompt_zh` 本身就是 H3 输入，不是给用户阅读的项目说明。它只定义 Gate 4 当前快照中实际存在的 PUBLIC 媒体和由其构成的 Subject，必须从技术键 `subject_definitions:` 开始，键前没有说明文字，块后没有上传表、审计备注或施工说明。

每条模型定义回答四件事：

1. 这个实际上传引用里可见或可听的内容是什么；
2. 它为目标生成提供哪一种身份、服装、物体、空间、构图、动作、运镜、剪辑、声音或音乐参考；
3. 哪些特征必须保持；
4. 哪些参考板排版、棚拍背景、临时人物、原剧情、原剪辑、原台词或其他内容不得被错误继承。

正文使用中文，H3 标签和技术 section key 保持原样。下列只是**单条定义的语法示例**，不是固定资产数量、媒体组合或项目模板；最终只按实际上传资产动态展开：

```text
subject_definitions:
<Subject N> 是 <Picture N> 中的实际人物/产品/场景。说明素材里具体可见什么、它提供什么、必须保持什么，以及不得继承什么。
<Picture N> 是当前镜头的首帧/尾帧/构图锚点。仅当图片本身承担关键帧或画面锚定作用时单独定义。
<Subject N> 是从 <Video N> 抽象出的可见人物、物体、场景、动作、表情、姿态或效果。说明该视频只为这个 Subject 提供哪些可见内容及边界。
<Video N> 是实际上传视频提供的整段编辑、尾部延续、全视频运镜、剪辑、节奏或时序结构参考。只有整段视频本身需要被后续独立分析时才单独定义。
<Audio N> 是实际上传音频提供的声音/音乐参考。说明复用或仅参考的范围，并明确不复制的台词、背景声或音乐信号。
```

图片仅作为人物、服装、场景、产品或其他可见 Subject 的来源时，把 `<Picture N>` 写进相应 `<Subject N>` 定义，不为它再造一条独立 Picture 用途。人物身份服装四视图板必须明确“四个视图是同一个人”，锁定脸、发型、身材比例、当前整套服装、鞋履及必要配件，同时禁止复制四联排版、中灰棚拍背景、中性站姿或把四个视图生成成四个人。

定义数量和媒体类型按实际绑定展开；不得保留空占位项。公共前缀不写项目梗概、全片风格宣言、摄影总则、声音总则、后期计划、分镜正文或未经逐项授权的视频比例、总帧数、帧率和总时长。实际文件名、稳定 ID、版本、SHA-256、来源路径、权利和上传计划继续保存在 Prompt 外的审计附录或绑定记录中，并明确标为“不属于 Prompt、不喂给 H3”。

## 分镜/素材组块

每个组块只包含当前分镜需要的正文和当前组真实存在的 GROUP 定义：

- **存在公共前缀**：组块不得再次输出 `subject_definitions:` 标题，也不得重写任何公共定义。若有 GROUP 资产，先逐条写局部定义/Subject 来源；随后从 `summary:` 开始。若无 GROUP 资产，组块直接从 `summary:` 开始。
- **不存在公共前缀但存在参考资产**：该组块是 standalone Ref2VA Prompt，负责输出一次完整 `subject_definitions:`，其中包含当前组全部定义，然后依次写后续五节。
- **既无公共资产也无局部参考资产**：按实际模式编译 Base Prompt，不创建空的 Ref2VA `subject_definitions:`。

带公共前缀且有局部资产的组块示意如下。字段只表示结构，内容与行数必须来自当前分镜：

```text
<Subject N> 是 <Picture N> 中的当前组人物/产品/场景。说明实际可见内容、提供角色、必须保持项和禁止误继承项。
<Subject N> 是从 <Video N> 抽象出的当前组可见动作/表情/姿态/效果。说明要转移的可见内容及不提供的身份、服装或场景外观。
<Video N> 是当前组整段编辑/延续/全视频运镜/剪辑/节奏/时序结构源。只有实际承担这种整段结构角色时才单独定义。

summary:
……

retention_analysis:
……

detailed_description:
……

overall_soundscape:
……

non_diegetic_music:
……
```

组块正文引用公共资产时只使用已锁的精确 `<Subject N>/<Picture N>/<Video N>/<Audio N>` 标签，不写“上方图片”“公共角色图”等代称。公共资产无需在每镜全部引用，只引用该镜实际使用的项。本组局部资产必须在本组按模型语义定义，不能偷放进公共前缀，也不能被另一组隐式继承。局部定义同样不得包含文件名、资产 ID、版本、哈希、路径、权利或上传元数据。

公共身份 Subject 需要采用组内参考视频的可见动作/表情/姿态时，组内视频内容定义为新的 GROUP Subject，再在 `retention_analysis` 与正文中把该属性转移给公共 Subject；不重写公共身份定义，也不把可见动作误写成独立 `<Video N>`。若跨作用域来源必须在同一 Subject 定义中不可分地合并，则本组改走 `STANDALONE` 或在批准后把来源升为 PUBLIC；无法合法合并时为 `BLOCKED`。

## 拼接与输出身份

对于公共前缀模式，完整稿只在机械拼接后成立：

```text
h3_generation_prompt_zh = public_reference_prompt_zh + shot_group_prompt_zh
official_structured_en = official_public_prefix_en + official_shot_group_en
```

中文稿的语义正文使用中文；目标界面要求时保留 `subject_definitions / summary / retention_analysis / detailed_description / overall_soundscape / non_diegetic_music` 这些结构键。英文官方适配稿仍须从同一个 `H3_DIRECTOR_HANDOFF` 动态读取当前 `$h3-prompt-writing` 编译，正文使用官方要求的英文。两者不是两套创意稿。

总制作书展示一次公共前缀和各组块，不为每镜复制一份已拼接全文；同时记录每镜的公共快照 SHA-256、组块 SHA-256、拼接结果 SHA-256 与验证状态。向不支持分栏的实际节点提交时，由适配层机械拼接出完整稿。验证必须针对拼接后的完整稿；孤立组块故意没有公共定义，不能单独宣称官方结构 PASS。

拼接后每份 Ref2VA Prompt 必须恰好只有一个 `subject_definitions:`，六节顺序正确，所有引用都有实质素材语义定义，公共定义没有在组块重复，局部定义没有越组泄漏，且模型稿不泄漏审计元数据。结构通过仍只代表 `READY_FOR_GENERATION`；未观察真实可播放结果时不得报告成片质量。
