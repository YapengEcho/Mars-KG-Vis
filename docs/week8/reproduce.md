# 第 8 周：干净检出复现

第 8 周的验收要求「从干净检出用公开样例复现」。这一页记录我实际做的那一遍：全新 clone、切到本分支、按文档跑完五项检查，命令与输出原样贴出。

## 环境

| 项 | 值 |
| --- | --- |
| 系统 | Windows 11（中文） |
| 仓库 | `git clone <local> D:\python_project\.tmp\repro-week8`，`git checkout feat-week8-freeze`（提交 `3614fa5`） |
| Python | 3.14.5（虚拟环境 `D:\python_project\.venv-api`，装有 `api/requirements.txt`） |
| Node / npm | 24.22.0 / 11.19.1（`npm ci` 使用本机缓存 `D:\python_project\.npm-cache`） |
| 网络 | 检查本身不需要联网；`npm ci` 需要缓存或 registry |

## 命令与结果

### 1. 冻结是否漂移

```text
$ python scripts/freeze_release.py --check
冻结未变：文件、导出、版本、案例与引用都与清单一致。
```

### 2. 检索索引与页面内容

```text
$ python scripts/check_week8_retrieval.py --out output\week8
pass index.version              索引版本 atlas-20261115-v3，页面内容版本 atlas-20261115-v3
pass index.doc_counts           类型说明 4、案例 12、对比 2（预期 {'type_intro': 4, 'case': 12, 'compare': 2}）
pass index.unique_ids           18 个唯一 doc_id
pass index.doc_versions         逐条版本 {'atlas-20261115-v3'}
pass index.types                四类说明与页面标题、要点、案例编号一致
pass index.cases                12 个案例的标题、编号、类型与观察要点一致
pass index.comparisons          两组对比的标题与维度都进了索引
pass index.no_coordinates       索引只放文案，不带记录坐标
pass index.public_scope         12 个案例文档里 8 个能对上公开目录（预期 8）

核对通过：9 条检查全部通过。
```

### 3. 公开边界

```text
$ python scripts/check_public_assets.py
Publication boundary passed: 423 tracked files; 8 metadata samples and 8 approved 224px previews; no full data/model assets
```

### 4. 脚本单测（本周新增 22 个）

```text
$ python -m unittest scripts.test_freeze_release scripts.test_check_week8_retrieval
Ran 22 tests in 0.279s
OK
```

### 5. 服务端与移动端

```text
$ python -m pytest api/tests -q
189 passed, 1 warning in 22.90s

$ npm ci            # 干净 install
$ npm test
 Test Files  22 passed (22)
      Tests  130 passed (130)

$ npm run build     # 退出码 0
```

## 复现时容易踩的三个坑

1. **`npm` 找不到 `node`**：本机 Node 是解压版、没进系统 PATH。先把 `D:\python_project\github\tools\node` 加进 `PATH`，再跑 `npm test`，否则 vitest 子进程报 `'"node"' 不是内部或外部命令`。
2. **`TEMP` 指向被沙箱限制的目录**：`npm`、`pytest` 与临时目录导出都要写 temp；把 `TEMP`/`TMP` 指到仓库外的可写目录（例如 `D:\python_project\.tmp`）再跑。
3. **`scripts/` 下的脚本用同目录导入**：单测要用 `python -m unittest scripts.test_xxx`（从仓库根跑），直接跑 `python scripts/test_xxx.py` 也行，但别在 `scripts` 目录里跑 `python -m unittest test_xxx`。

## 这一遍覆盖了什么、没覆盖什么

覆盖：冻结清单、检索索引、公开边界、22 个本周单测、189 个服务端测试、130 个移动端测试、前端构建。

没覆盖（属于其他条目或需要外部资源）：

- 真机与网络环境（梁先楷、崔亚鹏的条目）；
- 火星球 CTX 在线瓦片与 493/505 近景对照——本机访问不到 `astro.arcgis.com`，第 7 周已记录，交给能访问的机器；
- 助手在线回答质量：需要 DeepSeek key，周璇的第 8 周报告负责。
