# 第 8 周：数据来源与版本表

这份表回答三个问题：**每份资产从哪来、现在是什么版本、改动后谁会发现**。最后一列是保障——没有保障的「版本号」只是字符串。

## 一、版本一览

| 资产 | 位置 | 版本 | SHA-256（前 16 位） | 大小 | 来源与授权 |
| --- | --- | --- | --- | --- | --- |
| 图鉴内容 | `mobile/src/content/atlas.json` | `atlas-20261115-v3` | `fcf1042956c5ca89` | 18,516 B | 第 3—4 周编写；文本依据论文，不含编目数值 |
| 公开目录子集 | `examples/catalog.real-subset.json` | `real-subset-20261024` | `fcac33028ac7571f` | 4,059 B | 老师提供的编目（2971 条）中经审核的 8 条；仓库不含整库 |
| 公开识别样例 | `examples/recognition.samples.json` | `public-samples-20261110` | `eaf4ef8a5db10096` | 5,009 B | 交接包 `03_images/train224` 的公开样本清单 |
| 公开预览图（8 张） | `mobile/public/samples/ls_0*.png` | — | 见下表 | 30 KB 左右/张 | 同上，224×224，已与交接包索引逐一核过哈希 |
| 引用说明底稿 | `docs/week3/atlas.md` | — | `9030a50b094a52f3` | 3,957 B | 图鉴引用位置与 DOI 的说明来源 |

公开预览图的逐张哈希：

| 文件 | SHA-256（前 16 位） | 字节 |
| --- | --- | --- |
| `ls_0482.png` | `3beb028bfd8be3c3` | 30,562 |
| `ls_0483.png` | `4c4d687bdb1dfb4a` | 29,787 |
| `ls_0493.png` | `918cba78b469909a` | 30,684 |
| `ls_0505.png` | `8105fa1255d6dc62` | 32,709 |
| `ls_0528.png` | `86b5be259fcb5c8c` | 33,027 |
| `ls_0529.png` | `54af8497e957bb2b` | 32,229 |
| `ls_0533.png` | `9b7fd8baeede446c` | 29,942 |
| `ls_0597.png` | `b9f857507d423fc8` | 29,898 |

## 二、导出产物（由 `scripts/export_atlas_content.py` 从上面三份资产生成）

| 产物 | SHA-256（前 16 位） | 字节 | 用途 |
| --- | --- | --- | --- |
| `atlas-content.json` | `77e7958143ee243b` | 23,908 | 四类说明 + 12 案例 + 2 组对比的结构化副本 |
| `atlas-cases.csv` | `ec335f598f57f163` | 2,914 | 案例清单（编号、类型、标题、区域、图幅、比例） |
| `atlas-citations.csv` | `a84a75c3269e34fa` | 2,435 | 31 条引用位置 |
| `atlas-search.jsonl` | `8b573867d74add0a` | 13,169 | 18 条检索块（页面搜索用） |
| `atlas-retrieval.json` | `01e98f047c021d73` | 18,896 | 助手 `load_docs` 读的 18 条文档 |
| `atlas-limits.md` | `bd9919ebbfcb9044` | 1,092 | 判读限制清单 |
| `atlas-export-summary.json` | `ec338131443a7310` | 305 | 导出摘要（条数与版本） |

导出是确定性的：同样的输入跑两次，7 个文件逐字节相同（`scripts/freeze_release.py` 每次都在临时目录重跑一遍导出再比哈希，不信任磁盘上的旧产物）。

## 三、冻结了什么、没冻结什么

冻结（`docs/week8/freeze.json`）：

- 上面 4 份源资产 + 8 张预览图；
- 7 个导出产物；
- 12 个案例编号与顺序、可关联公开目录的案例数（8）、引用位置数（31）。

**没**冻结，也不进仓库：

- 老师提供的 2971 条完整编目、边界矢量、CTX 瓦片与私有影像；
- 识别模型权重与测验集；
- 运行期数据库（`*.db` 已被 `.gitignore` 排除）。

这些资产的可用性由第 1、4 周的交接清单与核对表记录；本表只负责仓库里这份公开文本的一致性。

## 四、改动之后谁会发现

| 改动 | 谁报错 | 报什么 |
| --- | --- | --- |
| 改了 `atlas.json` 但没重建冻结 | `test_freeze_release.py::test_committed_freeze_matches_working_tree` | 文件哈希不一致 |
| 改了导出脚本导致产物变化 | `freeze_release.py --check` | 7 个导出里哪个哈希变了 |
| 改了文案但忘了更新索引 | `check_week8_retrieval.py` | 标题 / 编号 / 观察要点对不上 |
| 在索引里写了记录坐标 | `check_week8_retrieval.py` 的 `index.no_coordinates` | 哪条文档带了坐标数值 |
| 内容版本与索引版本分叉 | `check_week8_retrieval.py` 的 `index.version` / `index.doc_versions` | 两边版本号 |

## 五、跨平台一致性

同一个提交在 Windows 和 Linux 上检出，文本的换行符不一样：仓库开了 `core.autocrlf=true`，Windows 工作区是 CRLF，Linux 工作区是 LF（git blob 里存的也是 LF）。如果直接对工作区字节算 SHA-256，内容一个字没改也会报漂移。

所以冻结与核对统一按下面的规则算哈希：

| 文件类型 | 规则 | 例子 |
| --- | --- | --- |
| 文本（`.json`、`.md`、`.py`、`.csv`、`.jsonl`） | 先把 `\\r\\n` 归一成 `\\n` 再算 SHA-256 | `atlas.json`、`atlas-content.json` |
| 二进制（`.png` 等） | 按原始字节，不做任何改写 | 8 张公开预览、PNG 样例 |

归一后的文本哈希**等于 git blob 的 SHA-256**（blob 本身就是 LF），这一点由 `test_frozen_text_hash_matches_git_blob` 守着；`test_text_hash_ignores_crlf` 与 `test_binary_hash_keeps_raw_bytes` 分别守两个方向。

检出侧再用 `.gitattributes` 把冻结相关的文本钉成 `eol=lf`，Windows 上也不会再产生 CRLF 工作区副本：

```gitattributes
mobile/src/content/atlas.json text eol=lf
examples/catalog.real-subset.json text eol=lf
examples/recognition.samples.json text eol=lf
docs/week3/atlas.md text eol=lf
docs/week8/* text eol=lf
*.png binary
```

CI 里同时跑冻结、检索与两组单测（`.github/workflows/checks.yml` 的 `api` job）：

```yaml
- run: python scripts/freeze_release.py --check
- run: python scripts/check_week8_retrieval.py
- run: python -m unittest discover -s scripts -p test_freeze_release.py
- run: python -m unittest discover -s scripts -p test_check_week8_retrieval.py
```

这样「有人改了内容忘了重建冻结」「索引与页面分叉」「换行符差异」三类问题都会在 PR 上直接红，而不是等到合并后或答辩现场。

## 六、流程

1. 改内容（`atlas.json`）或样例；
2. `python scripts/export_atlas_content.py --out <dir>` 看导出是否正常；
3. `python scripts/check_week8_retrieval.py` 核对页面与索引；
4. `python scripts/freeze_release.py --write` 重建冻结清单；
5. 把 `freeze.json` 与内容改动一起提交。

反过来，如果只改代码不动内容，冻结应当**不变**；`--check` 会告诉你这一点。

## 七、本次冻结的修订记录

| 日期 | 改动 | 原因 | 版本号 |
| --- | --- | --- | --- |
| 2026-12-13 | `case-ls-0688` 的一条观察要点删去「（约 0.7°S）」 | 索引与页面文本不放坐标数值（第 4 周定的规则），保留「纬度接近赤道」的表述 | 不变（`v3`） |
| 2026-12-13 | 冻结与核对改为按 LF 归一后算文本哈希，二进制保持原字节；`.gitattributes` 把冻结文本钉成 `eol=lf`，CI 增加冻结/检索检查 | Windows 检出是 CRLF、Linux 是 LF，按字节算会误报漂移 | 不变（`v3`） |
| 2026-12-13 | `atlas-retrieval.json` 顶层补 `content_version` | 只写 `version` 容易被当成目录版本（第 6 周的教训），与每条文档的 `content_version` 对齐 | 不变 |

`v3` 一直是第 4 周以来的工作版本，本周才第一次冻结；上面的两处修订都发生在冻结之前，冻结基线即修订后的文本。第 6 周报告里记录的导入哈希对应修订前的文本，差异已在第 6 周报告与本节同时留痕。

## 八、引用与授权

- 论文：火星全球滑坡编目及分类初探，DOI [10.13203/j.whugis20250300](https://doi.org/10.13203/j.whugis20250300)。仓库只记引用位置（PDF 物理页码），不再分发 PDF 或裁片。
- CTX 底图：ArcGIS 在线服务 `OnMars/CTX1`（Murray Lab V01 瓦片），运行时加载，不随仓库分发。
- 公开预览：来自交接包 `03_images/train224`，8 张，已与 `examples/recognition.samples.json` 和交接包 `image_index.json` 双向核过哈希。
