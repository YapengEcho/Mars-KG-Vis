# 跨端内容版本核对：怎么跑、看什么

本周的分工是「查跨端内容版本」（`分工.md` 第 6 周 11/23—11/29「统一部署与整体联调」）。图鉴的文案、案例列表和引用位置不只出现在一处：页面读打包进 App 的 `mobile/src/content/atlas.json`，导出、SQLite 导入、`/api/atlas` 和 Agent 检索用的文本都从它派生。只要有一处还停在旧版本，就会出现「页面写 v3、库里是 v2、助手答的是旧文案」这类问题，而且很难在演示时当场看出来。

核对脚本只**读**各端现有的状态：数据库用 `mode=ro` 打开，不先导入新版再查（那样旧库也会被报成新版）。要更新库请先跑 `scripts/import_atlas_sqlite.py --publish`，再跑核对。

本周做的事：把这五端读一遍，比对版本号、类型/案例/对比的数量、案例清单摘要，并扫一遍文档里的版本号引用，产出一份可重复运行的报告。

## 一、交付物

| 文件 | 作用 |
| --- | --- |
| `scripts/check_content_version.py` | 核对脚本：内容 / 导出 / SQLite / HTTP API / Agent 检索 + 文档版本引用 |
| `scripts/export_atlas_content.py` | 导出脚本（本周新增 `atlas-retrieval.json`，即 Agent 能直接加载的格式） |
| `scripts/test_check_content_version.py` | 核对脚本的单测（7 个） |
| `scripts/test_export_atlas_content.py` | 导出单测（9 个，含新增的 Agent 格式测试） |
| `docs/week6/content-version.md` | 核对结论、证据与边界 |
| `docs/week6/README.md` | 本文件 |

## 二、五端是什么

| 端 | 读什么 | 版本从哪来 |
| --- | --- | --- |
| 内容 | `mobile/src/content/atlas.json` | 顶层 `version` |
| 导出 | `scripts/export_atlas_content.py` 的六+一个文件 | `atlas-export-summary.json.version` |
| SQLite | 库里现有的 `metadata.atlasContentVersion`（不重新导入） | 库里记录的 `atlasImport` |
| HTTP API | `GET /api/atlas` 的 `contentVersion`（注意不是 `version`，那是目录版本） | `metadata.atlasContentVersion` |
| Agent | `api/agent/retrieval.load_docs` 读 `atlas-retrieval.json` | 文件里的 `version` 与每条 `content_version` |

## 三、怎么跑

```bash
# 只查内容 + 导出 + Agent 文本 + 文档引用（不需要私有数据）
python scripts/check_content_version.py --out output/content-version

# 连 SQLite 一起查（需要一个已经导入过内容的库，只读打开）
python scripts/check_content_version.py \
  --db <已导入内容的库> --out output/content-version

# 再加 HTTP API 端（需要一个已发布的 ready 库，staging 库会被拒）
python scripts/check_content_version.py \
  --db <已导入内容的库> --ready-db <内容库> --out output/content-version
```

命令输出每个端一行，末行是结论；同时写 `content-version.md`（人看）和 `content-version.json`（机器看），有任何不一致就返回退出码 1。

## 四、本周结论

- 内容版本 `atlas-20261115-v3`，五端一致：内容 / 导出 / SQLite / API / Agent 都报到同一个版本。
- 反例也验过：把一个库的 `metadata.atlasContentVersion` 手工改成一个更早的版本号（见交付包索引里的实测输出），核对立刻报「版本不一致」并以退出码 1 结束，不会因为先导入而变绿。
- 数量一致：4 类、12 例、2 组对比；导出 31 条引用、18 个检索片段；Agent 侧 18 条文档（4 `type_intro` + 12 `case` + 2 `compare`）。
- 修掉两处跨端问题：
  1. Agent 端原先加载不了我们的检索文本——`atlas-search.jsonl` 是 `id/kind/title/text`，而 `api/agent/retrieval.load_docs` 要 `{"docs": [{doc_id, doc_type, …}]}`。现在导出多写一份 `atlas-retrieval.json`，两边同一份文本、同一个版本号，不再需要第二套解析。
  2. `docs/week3/atlas.md` 里还写着 `atlas-20261108-v1`，容易让人以为现行版本是 v1；已在该行标注「第 4 周起为 `atlas-20261115-v3`」。
- 文档引用扫描：`docs/` 与 `contracts/` 中共 6 处版本号引用，全部含当前版本；「v1 → v3」这种变更记录不会被误判为过期。

## 五、这一周没做的

- 没有开 PR、没有发邮件（按本周要求）。
- API 端的核对需要已发布目录库；仓库里只有公开的 8 条子集，所以这一步在本机用私有 ready 库跑，报告中把来源写在命令行里，不把库放进仓库。
- 跨端核对只覆盖文本与版本，不覆盖目录坐标（那是第 2 周的准入报告）与影像（那是第 4 周的图文核对表）。
- 真机上的断网/联网边界属于梁先楷与崔亚鹏的条目，这里只保证文本在各端一致。
