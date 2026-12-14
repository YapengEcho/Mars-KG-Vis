# 第 8 周：检索索引与页面内容核对

分工里「和周核对检索索引与页面内容」这一条，落在一条链上：图鉴页面读 `mobile/src/content/atlas.json`，助手读导出后的 `atlas-retrieval.json`。两边只要不是同一份文本，就会出现「页面写 A、助手答 B」，而这种分叉在演示里几乎看不出来。

`scripts/check_week8_retrieval.py` 把这条链上的九个点变成可执行的检查：它不复用磁盘上的旧导出，而是在临时目录里真跑一遍 `export_atlas_content.export()`，再拿结果去比对页面内容。

## 结论

| 检查 | 结果 | 说明 |
| --- | --- | --- |
| `index.version` | pass | 索引 `atlas-20261115-v3` = 页面内容版本 |
| `index.doc_counts` | pass | 4 类说明 + 12 案例 + 2 组对比 = 18 条 |
| `index.unique_ids` | pass | 18 个 doc_id 唯一 |
| `index.doc_versions` | pass | 每条文档的 `content_version` 都是 `v3`，共 1 个取值 |
| `index.types` | pass | 四类文档的标题、定义、堆积特征、首条识别要点、易混类型都在正文里；`slide_ids` 与页面 `caseIds` 一致 |
| `index.cases` | pass | 12 个案例的标题、`slide_ids`、`case_type`、至少一条观察要点都对得上 |
| `index.comparisons` | pass | 两组对比的标题与全部行维度都进了正文 |
| `index.no_coordinates` | pass | 18 条文档没有记录坐标数值 |
| `index.public_scope` | pass | 12 个案例中 8 个能对上公开目录（预期 8） |

案例正文长度 239—289 字（`facts.caseTextLength`），足够助手回答「这一例有什么、像什么」，又不至于把页面上的整段话搬两遍。

## 核对中发现并修掉的三处

1. **检索文件的版本键名**：`atlas-retrieval.json` 顶层只有 `version`。第 6 周已经踩过「`version` 是目录版本、`contentVersion` 才是内容版本」的坑，这里又出现同名的模糊字段。导出时补 `content_version`（与每条文档字段同名），`version` 保留给旧调用方。
2. **一处案例正文带坐标**：`case-ls-0688` 的观察要点写了「（约 0.7°S）」。索引与页面文本不放坐标是第 4 周定的规则（数值在运行时按 `landslideId` 关联目录），已删去数值、保留「纬度接近赤道」的表述。检查同时区分「散文式描述」与「坐标数值」，前者不会误报。
3. **对比文档的 doc_id 前缀**：检查最初按 `sl-vs-sp` 找文档，实际导出是 `compare-sl-vs-sp`。这是检查脚本的错，不是导出的错，已按真实约定修正。

## 为什么不是「同文案复制两份」

页面需要结构化的四类/案例/对比对象，助手需要扁平的 `doc_id/doc_type/title/text/slide_ids`。两者字段不同，所以不能直接复用同一个 JSON；能复用也必须复用的是**文本生成本身**——`search_blocks()` 生成一次，页面侧取其中的文本，助手侧取同一条文本并加字段包装。检查里的 `index.types` / `index.cases` / `index.comparisons` 就是对「同一句话」的断言。

## 边界

- 只核对文本与编号，不评价助手回答质量；问答质量由周璇的第 8 周报告负责。
- 索引里没有经纬度与面积，案例页的数值靠 `landslideId` 关联目录；这条由 `index.no_coordinates` 守着。
- 公开范围只有 8 条目录与 8 张预览；其余 4 个案例靠文字说明存在，页面会提示「暂无公开影像」，索引里相应文档写明「公开影像：暂无」。
