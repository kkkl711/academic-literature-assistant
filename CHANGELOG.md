# 版本记录与工作日志

[项目首页](README.md) · [安装与下载](https://github.com/kkkl711/academic-literature-assistant/releases/tag/v2.1.0) · [验证范围](VALIDATION.md)

| 日期 | 版本与工作日志 | 状态 | 这次解决的问题 |
| --- | --- | --- | --- |
| 2026-12-26 | [v2.1.0 · 文献对读与发布](docs/worklog/v2.1.0.md) | 正式发布，已同步主分支 | 从一个问题追到多篇论文的依据，更新材料后撤下失效结论。修复一键安装仍取到旧版的问题。 |
| 2026-12-26 | [v2.0.0 · 检索、筛选与批量处理](docs/worklog/v2.0.0.md) | 本地构建与验证 | 只有题目也能开始。说明推荐理由、阅读顺序和来源缺口，支持从旧表继续。 |
| 2026-12-22 | [v1.0.0 · 初版与原版审查](docs/worklog/v1.0.0.md) | 正式发布 | 把已有论文、观点、出处和筛选意见关联到同一份 Excel。 |

日期按北京时间记录。v2.0.0 使用构建日期，GitHub 上没有单独的 v2.0.0 Release。各篇日志依据对应版本的文件、测试记录和发布历史回顾整理。

## v2.1.0 下载提示

推荐按 [README](README.md) 安装，或下载 [Release](https://github.com/kkkl711/academic-literature-assistant/releases/tag/v2.1.0) 中以 `ALA-` 开头的附件。需要查看本版完整源码，可打开 [主分支同步时的快照](https://github.com/kkkl711/academic-literature-assistant/tree/01b75f4216974efb3c7a2076b8a07356d53ae372)。历史标签早于主分支同步，GitHub 自动生成的 Source code 压缩包仍保留当时的旧内容。

## 如何看测试记录

初版审查记录了 37 项检查。v2.0.0 和 v2.1.0 分别运行了 26 和 40 项自动化测试，后者包含前一版的回归场景。三组数字不累加，也不能用来估计学术检索准确率。各版本日志下方附有对应的检查明细。
