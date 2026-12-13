# 第 8 周：冻结案例、图鉴与引用

第 8 周我的条目（`分工.md`）是「冻结案例、图鉴与引用，交数据来源与版本表，和周核对检索索引与页面内容」。本周不新增功能，目标是把已经做完的东西**钉死**：内容、公开样例、目录子集、导出产物各自是什么版本、什么哈希、从哪来，之后任何人改动都能被检查出来。

## 本周交付

| 交付 | 位置 | 说明 |
| --- | --- | --- |
| 冻结清单（机器可读） | [`freeze.json`](freeze.json) | 12 个文件、7 个导出、12 个案例、31 条引用位置的 SHA-256 与版本 |
| 数据来源与版本表 | [`data-freeze.md`](data-freeze.md) | 每份资产的来源、版本、授权与边界；冻结与解冻流程 |
| 检索索引核对 | [`retrieval-index.md`](retrieval-index.md) | 页面文本与助手索引是否同一句话，9 项检查 |
| 干净检出复现 | [`reproduce.md`](reproduce.md) | 从 clone 到五项检查全部跑通的实际命令与输出 |
| 检查脚本 | `scripts/freeze_release.py`、`scripts/check_week8_retrieval.py` | 冻结与核对各一条命令 |
| 测试 | `scripts/test_freeze_release.py`、`scripts/test_check_week8_retrieval.py` | 12 + 10 个用例 |

## 一句话结论

- 冻结基线：内容 `atlas-20261115-v3`、目录子集 `real-subset-20261024`、公开样例 `public-samples-20261110`，7 个导出产物逐字节一致。
- 页面与助手读的是同一份文本：18 条检索文档（4 类说明 + 12 案例 + 2 组对比），版本、标题、编号、类型、观察要点全部对得上。
- 跨平台：文本按 LF 归一后算哈希、二进制按原字节，Windows 与 Linux 得到同一个结果；CI 的 `api` job 跑冻结与检索检查。
- 冻结前的两处修正：一处案例观察要点里的纬度数值（索引不放坐标）、导出里检索文件的版本键名（补 `content_version`）。

## 怎么跑

```bash
python scripts/freeze_release.py --check     # 冻结是否漂移
python scripts/check_week8_retrieval.py --out output/week8   # 索引与页面是否同源
python -m unittest scripts/test_freeze_release.py scripts/test_check_week8_retrieval.py
```

内容确实要改时：改完先跑导出与两条检查，再 `python scripts/freeze_release.py --write` 重建清单，把 `freeze.json` 一起提交。忘了重建也没关系，`test_committed_freeze_matches_working_tree` 会失败。

## 边界

- 冻结的是**文本与索引**，不含影像、模型和私有目录库；影像可用性见第 4 周的核对表，模型结果见周璇与崔亚鹏的报告。
- 冻结保证「这份文件没变」，不保证「这份内容是对的」；内容正确性由第 2—7 周的核对与本文件里的修订记录承担。
- 引用仍是 PDF 物理页码，期刊正式版若换版需整表替换并保留 DOI。
