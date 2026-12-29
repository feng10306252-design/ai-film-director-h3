# 合成示例 / Synthetic examples

这里的素材名、状态、画面与提示词都为纯文本模拟样例。没有上传图片、视频或音频，也没有真实生成视频或外部 API 调用。

## Quick Shot：纸船

- [h3-generation-prompt-zh.txt](quick-shot/h3-generation-prompt-zh.txt)：可读中文短镜头示例。
- [official-en.txt](quick-shot/official-en.txt)：来自本项目自测的合成英文结构。
- [handoff.json](quick-shot/handoff.json)：外部参数与显式授权记录。这里设置外部生成参数，但未授权写入提示词。
- [reject-unapproved-parameters-en.txt](quick-shot/reject-unapproved-parameters-en.txt)：故意将四个未授权的外部参数写进提示词，应返回退出码 1。

从仓库根目录：

```bash
python -B scripts/check_examples.py
```

这个程序实际运行离线校验器、解析返回 JSON，并断言合格样例通过、反例被正确拒绝。

## Ref2VA：公共定义 + 局部素材

[grouped-ref2va/public-reference-zh.txt](grouped-ref2va/public-reference-zh.txt) 与 [grouped-ref2va/shot-group-zh.txt](grouped-ref2va/shot-group-zh.txt) 来自同一份合成 FWD-15 行为契约。第一份定义全局可用参考（人物、空间、摄影机运动），第二份给出当前生成单元局部参考与动作继承关系。它们为了说明如何按最终上传顺序组装参考 Prompt，而不是承诺可以直接不带真实素材运行生成。单独的参考文本不是实际资产。

素材文件名、版本、上传顺序和权利状态应留在 [导演交接模板](../templates/H3_DIRECTOR_HANDOFF.yaml) 或单独绑定记录中；生成 Prompt 只描述模型实际需要的参考、内容及继承关系。
