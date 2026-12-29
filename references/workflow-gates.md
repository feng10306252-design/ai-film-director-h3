# 全流程 Gate 与状态迁移

五个 Gate 是用户决策点，不是每个请求都要展示的固定问卷。读取对话、源文件和 `PROJECT_STATE.yaml` 中已有批准记录；已经决定的内容不得重复询问。

## 入口与 Gate

| 入口 | 默认 Gate 行为 |
| --- | --- |
| Quick Shot | 信息充分时直达 H3 编译；只在缺少会改变结果的关键事实时停在 `NEEDS_DECISION` |
| Sequence | 未批准方向时走 Gate 1；资产、序列或关键帧需要用户选择时进入相应 Gate |
| Full Project | 依次走 Gate 1–4；只有用户提供生成结果后才进入 Gate 5 |
| Commercial | 先完成商业预检；随后按项目规模走 Quick Shot、Sequence 或 Full Project 的 Gate |
| Review/Repair | Prompt/资产审查可直接执行；真实输出审查属于 Gate 5 |

## Gate 1 — 导演方向锁

当创意模糊或存在重大分歧时，交付三种真正不同的方向。每种包含：

- 核心命题与观众体验；
- 视觉/声音/表演语法；
- H3 实现代价、资产代价和主要风险；
- 最适合的渠道或叙事目标。

给出一项明确推荐及原因，但不替用户批准。三个方向不能只是同一方案换色、换焦段或换形容词。用户选择后记录为 `USER DECISION`；未选择时当前阶段为 `NEEDS_DECISION`。

## Gate 2 — Visual Bible、风格系统与关键资产锁

提交当前项目所需而非固定格式的 Visual Bible、风格系统、角色/场景/道具/声音资产清单与测试策略。每项资产必须有可审计状态；只有经过实际审查的资产才能是 `LOCKED`。文件存在或生成完成只能进入 `REVIEW`。

资产清单的类型、数量、生成方式和用途由当前策划决定。截图、界面空槽位、示例工程或旧项目不能成为默认资产数量/媒体组合；每项资产都必须能回溯到 Visual Bible 或后续分镜的真实需要。Gate 3 细化分镜后若出现、删除或改变资产依赖，必须回写 Gate 2 清单，不能为了维持旧表数量而保留无用资产。

人物身份/服装资产必须按[人物角色服装身份标准通用参考板](../templates/CHARACTER_COSTUME_IDENTITY_BOARD.md)逐个 `character_id + costume_id + required_accessory_state` 生成和审查；不接受单张肖像、动作造型图、混合服装板或剧情关键帧代替。

批准内容写入总制作书和 `PROJECT_STATE.yaml`。未知关键资产、身份、版权或空间拓扑使后续方案不可判定时，标记 `NEEDS_DECISION` 或 `BLOCKED`。

## Gate 3 — 正式序列与分镜锁

提交按播放顺序组织的序列与镜头：镜头功能、开始/结束状态、时长、媒介、画幅、构图、表演、摄影机、声音、连接方式、H3 模式候选与风险。长片时先锁序列，再锁镜头；不要先批量编译 Prompt。

这里的时长、画幅、总帧数和帧率属于施工/工作流参数。Gate 3 批准或字段已有值不代表获准写入 Prompt；只有用户明确要求把某项写进提示词时，才在 Gate 4/Handoff 逐项记录授权与原话证据。

批准后镜头顺序与功能视为 `USER DECISION`。后续仅可做 H3 执行适配和经证据支持的最小返修，不能暗中重新导演。

同时把每镜实际依赖回写资产生产计划，并提出公共复用候选与局部组内候选；此处只是规划，最终 `PUBLIC/GROUP` 仍由 Gate 4 的真实目标界面绑定确认。

## ASSET_READY_GATE — Gate 3 到 Gate 4 的资产施工通过

这是正式分镜锁定后、实际上传绑定前的执行 Gate，不是第六个用户决策 Gate。执行版总制作书先集中交付全部实际资产的中文 `asset_generation_prompt_zh`，再生成/取得并审查资产。只有当前编译范围内所有必需资产都已完成内容、技术、连续性和适用权利审查，最终版本与 SHA-256 已登记且状态为 `LOCKED`，才可进入 Gate 4 的实际上传与角色绑定。

任一必需资产仍为 `PENDING / GENERATING / REVIEW / REDO / BLOCKED` 时，本 Gate 不通过。文件存在、生成任务完成或 Prompt `READY` 都不能替代资产锁定。允许按明确批次通过，但必须记录 Gate 范围；不得把一个批次的通过写成全片通过。完整规则见[总制作书与 Prompt 拼接](construction-manual-composition.md)。

## Gate 4 — 首帧、尾帧与多参考角色锁

为每个生成单元确认：

- 首帧/尾帧是否存在、状态和拓扑是否物理可达；
- 每个图像、视频、音频参考的稳定资产 ID、中文资产名、版本、文件校验与权利状态；
- 本次公共/组内素材的最终上传顺序，以及每项资产唯一的 `图片N/视频N/音频N` 与 `<Picture N>/<Video N>/<Audio N>` 绑定；
- `<Subject N>` 的来源资产、目标主体、角色和属性边界；
- 是否有两个参考对同一身份、服装、空间、动作、声音或风格给出冲突指令；
- `ASSET_READY_GATE` 是否已对当前范围通过，参考资产是否仍为同一已审查并 `LOCKED` 的文件版本。
- `prompt_parameter_inclusion` 是否默认关闭；任何打开项是否具有 `USER DECISION`、明确的 Prompt `profiles` 与用户明确要求写进对应稿件的原话证据。

`PUBLIC/GROUP`、每种媒体的公共数量及本组局部数量只能从当前真实绑定计算。截图中的数量、素材类别、组容量或标签编号一律不是 Gate 4 输入。PUBLIC 资产按各媒体类别在公共区域的实际上传顺序独立编号；GROUP 资产按该类别的 `public_count + group_local_order` 接续。

冲突未解决、权利关键事实未知、首尾帧拓扑不可达、上传顺序未锁或标签与实际槽位不一致时，不编译成假装可执行的 Prompt；状态为 `NEEDS_DECISION` 或 `BLOCKED`。公共/组内素材重排后必须重建映射，旧 Prompt 不得继续保持 `READY`。

## Gate 5 — 最终成片与交付审查

仅在用户提供真实可播放输出后进入。依据实际画面和声音记录 `OBSERVED RESULT`，审查叙事、风格、时序、表演、声音、连续性、H3 失败、后期和渠道交付。未看到输出时不得替代用户想象审片，最高结论为 `READY_FOR_GENERATION`。

通过 Gate 5 仍不自动证明平台审核、权利或商业投放通过；这些证据必须分别记录。

## 长项目施工顺序

批准与绑定链为 `Gate 1 → Gate 2 → Gate 3 → ASSET_READY_GATE → Gate 4`；面向实际执行的总制作书则重排为：

1. 简短执行封面与 Source of Truth；
2. `ASSET_GENERATION_PROMPT_PACK`：全部实际资产生成提示词集中在最前；
3. `ASSET_READY_GATE`：生成、审查、返工和 `LOCKED`；
4. `PUBLIC_ASSET_PROMPT`：仅 Ref2VA 且确有 PUBLIC 参考资产时，直接喂给 H3 的公共 `subject_definitions:` 只写一次，只含实际引用标签与完整素材语义；Base 模式写 `N/A`，项目简介、上传表和审计元数据不进入；
5. `SHOT_GROUP_PROMPTS`：按正式分镜顺序放置组块，只引用公共定义并就地定义局部资产；
6. 生成记录、失败记录与最小返修；
7. Gate 5 成片、后期、版本矩阵和交付证据；
8. Gate 1–4、Visual Bible、商业/权利和绑定证据作为审计附录保留。

完整中文 H3 Prompt 在公共前缀与当前组块机械拼接后形成；总制作书不为每镜重复公共前缀。没有公共资产或 Quick Shot standalone 时，不强制拆分。具体规则见[总制作书与 Prompt 拼接](construction-manual-composition.md)。

状态文件只记录 Source of Truth、已批准决定、当前 Gate、资产/镜头状态、失败记录与下一动作，不复制整份制作书。

## 结论词

- `READY_FOR_GENERATION`：制作包和 Prompt 已通过当前可做的结构/内容检查，但没有真实成片证据。
- `NEEDS_DECISION`：继续前需要用户或权利方做关键选择。
- `BLOCKED`：已有证据表明当前方案不能安全或可靠继续。
- `READY_FOR_DELIVERY`：只可在 Gate 5 与交付文件验证均通过后使用。
