# 标准版工具接口

需 Python 3.11+，依赖在 requirements.txt。所有命令从本技能目录运行，工作文件放进独立的用户任务目录。没有工具时按规则用宿主完成，禁止声称运行过脚本。工具不自行生成学术判断、评分依据或著录文本，宿主先核对并生成 UTF-8 JSON。

## 输入与流程

运行 `python scripts/ala.py extract /任务/PDF /任务/cache --limit 10`。去掉 limit 再运行会处理剩余文件。仅直接子目录中的常规 PDF，逐文件子进程 45 秒、150 MiB、500 页上限，每页保留 30000 字符，截断和图像页必须标识。使用受限环境处理不受信任文件。progress.json 记录文件、哈希及状态，各哈希 JSON 含顺序页文本。空文本请用平台 OCR 对照，不自动上传。缓存含原文，保留在用户私有目录，不分发给其他用户。

`python scripts/sources.py --query "关键词"` 或 `--doi "已知DOI"` 默认仅预览。获准发送后加 `--send` 对 Crossref 固定域名查询一次，无自动重试。结果为候选数组，不能直接标作核验。检查 notices、更正和版本，找另一来源核对。宿主也可用获准的学术搜索。参考 [Crossref API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)。

反向查证可用 verdict 填写核对后的简短判断，三表不使用推荐名额。无观点时提供材料状态，不能把题录自动当作证据。

任务对象含 topic、target、min_english、可选 from_year/to_year、允许类型 kinds、summary 和 items 数组。可选 word 对象含 font、size_pt、spacing 倍数和 hanging_pt。正式使用 simulation=false，禁止输入模拟信息。每个 item 如下，省略无依据可选项。

- id 用 L001 等唯一编号。title 原题、authors 作者文本、author_list 逐人数组、year 整数、venue 载体、doi、volume、issue、pages、language 中文或英文、kind 为 J/M/D/R/C 等。source 对象是独立来源另行读取的同名题录字段，含 url、checked 日期 YYYY-MM-DD、provider 和可选 retracted。工具只能检查录入值是否一致，绝不复制输入充当另一来源。链接与原文实际核验由宿主完成。
- translated_title、abstract、translation、summary、quality、quality_basis、access、scope（题录/摘要/部分正文/全文）。points 按评价规范填写五个 0–4 整数，reason 给每个分值的依据及限制，group 是同主题组，硬条件不符写 exclude。note 是个人批注，adopted 是“是”或“否”。
- file 仅文件名。attachment 填缓存 sha256，核对后填 attachment_checked=true 和 attachment_basis。details 数组每项含 dimension、value、origin、printed、page、location。claims 数组每项含 statement、relation、kind（直引/转述/二手/判断）、quote、translation、page（整数）、可选 end_page、printed、print_checked、section、limits、context_checked、example。后两项核对标记必须由宿主依实际材料判定。短摘与附件页文本不符时示范被抑制。
- citation 是宿主按指定样式完成的整条著录文本，另填 style 和 citation_checked=true。用参考文献表实际顺序核对编号。无完整著录时待补。附带 examples/public.json 示范两条独立公开题录的最小输入，不含用户材料。

## 导出与更新

```
python scripts/ala.py render /任务/study.json /任务/研究结果.xlsx --cache /任务/cache
python scripts/ala.py render /任务/study.json /任务/论点.xlsx --cache /任务/cache --reverse
python scripts/ala.py restore /任务/研究结果.xlsx /任务/恢复.json
python scripts/ala.py merge /任务/恢复.json /任务/新增.json /任务/新版.json
python scripts/ala.py render /任务/新版.json /任务/新版.xlsx --cache /任务/cache
```

完整五表把恢复信息放在总览隐藏列，可能包含分析文本和来源字段，分享前检查。恢复时使用存档、个人批注列及是否采用列，不推断其他单元格的手工修改。三表为展示版不作恢复输入。旧版五表按“文献编号”导入，旧内容保留为历史记录，先检查题目与核验依据。文件名必须新建。

新增 JSON 同样包含 items。用新 id 与 replaces 指向旧编号，旧条目保留。对同一文献更新需提供完整新条目及 update=true，批注和采用状态沿用。冲突停下处理。局部替换后检查未变的入选集合。JSON 与缓存分别留存，需要原文复核时必须同时提供。使用 --subset recommended / adopted / all 控制参考文献范围。输出后缀可换 .ris/.bib/.csv/.docx，Word 为基础参考文献列表。

## 2.1 对读与证据字段

- 用 abstract_summary 存储概括。abstract 只放实际见到且允许保留的原文，translation 只放译文。reading_tip 可指定先读位置。reserve_reason 仅用于本次保留作备选的合格记录，硬性不符仍用 exclude。queries 是可选检索式字符串数组。
- 图表证据写 evidence_type 为“表格”“图像”或“OCR”，在 cell 写明表号、行列或区域，查看原页后才设 visual_checked=true。quote 仅填连续短摘。纯图片没有可匹配文本时，先保留详细分析，不生成引用示范。
- 选择数字引文映射时给条目分配唯一正整数 citation_no，citation 不带序号，示范在引用位置填字面量 {ref}。脚本按映射插入编号，参考文献范围不含该条时隐藏示范。阅读排序不重排映射。旧版手写编号请核对并迁移。无顺序编号的作者年份样式仍由宿主提供完整示范。
- 顶层 comparisons 数组由宿主读完正文后写入。每组包含 question、relation、finding、boundary 四个必填文本，可选 next_step，以及 refs 数组。观点按“文献编号-两位起的观点序号”从 01 顺次生成。如下仅演示字段，不能用作真实结论。

```json
{"comparisons":[{"question":"两项研究中的完成率可以直接比较吗？","refs":["L001-02","L004-01"],"relation":"不可直接比较","finding":"两项研究采用不同分母。","boundary":"一个包含全部报名者，另一个只含实际参加者。","next_step":"先核对退出人数，再统一分母。"}]}
```

完整工作簿在详细分析表开头展示对读。任一观点失效、仅有同一篇论文、图表未核对或无缓存时，暂缓显示该组结论。更新或替换会标记受影响的对读过期。重新核对后在补丁中提供完整 comparisons 数组，包含需要保留的其他组。如需清空传入空数组。脚本检查定位与标记，研究是否真正独立、语义是否支持结论仍由宿主判断。所有内部跳转均指向生成时的行，建议用筛选查看。手工排序后请回读再生成，更新导航。
