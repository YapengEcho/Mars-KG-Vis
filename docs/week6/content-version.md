# 跨端内容版本核对

- 内容版本：`atlas-20261115-v3`
- 结论：consistent
- 不一致项：0

| 端 | 版本 | 类型 | 案例 | 对比 | 状态 | 说明 |
| --- | --- | --- | --- | --- | --- | --- |
| export | atlas-20261115-v3 | 4 | 12 | 2 | ok | 检索片段 18 条，Agent 文档 18 条 |
| sqlite | atlas-20261115-v3 | 4 | 12 | 2 | ok | 库内既有内容，导入于 2026-11-29T14:07:02.269052+00:00 |
| api | atlas-20261115-v3 | 4 | 12 | 2 | ok | dataMode=catalog，限制 7 条 |
| agent | atlas-20261115-v3 | 4 | 12 | 2 | ok | 18 条，检索命中 type-SL, type-CL, type-SP |

## 文档中的版本引用

- `docs/week3/atlas.md:18` → `atlas-20261108-v1`、`atlas-20261115-v3`
- `docs/week4/atlas-asset-check.md:3` → `atlas-20261115-v3`
- `docs/week4/atlas-content.md:44` → `atlas-20261115-v3`
- `docs/week4/atlas-content.md:48` → `atlas-20261108-v1`、`atlas-20261115-v3`
- `docs/week4/atlas-content.md:53` → `atlas-20261115-v3`
- `docs/week4/atlas.md:20` → `atlas-20261115-v3`
- `docs/week6/cross-client-version.md:49` → `atlas-20261115-v3`
- `docs/week6/cross-client-version.md:54` → `atlas-20261108-v1`、`atlas-20261115-v3`
