# 第 8 周：冻结案例、图鉴与引用

[课程验收报告](leader-report.md) · [部署与复验](deployment.md) · [助手问答](assistant-acceptance.md) · [真机记录](#移动端候选包与真机回归)

本页记录图鉴、案例、引用的冻结版本，以及 Android 候选包的实测范围。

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

---

## Android 交付包

12 月 14 日重新运行[主分支 Android 构建](https://github.com/YapengEcho/Mars-KG-Vis/actions/runs/49087205010)，下载并核对了 `mars-atlas-debug`。前一次因 Maven 返回 HTTP 429 中断，重跑成功，未更改客户端代码。

| 核对项 | 交付包 |
| --- | --- |
| 源码 | `c95b5ea`，包含合入的图鉴修订 |
| APK | 调试版，5,476,696 字节，包名 `io.marskgvis.atlas`，版本 0.1.0 |
| SHA-256 | `a03b32df3cd03f8da1d20d417259841c9642e45067c18570da55f88a3ec98a38` |
| 检查 | GitHub 压缩包摘要、APK 文件完整性、v2 签名、8 张样例预览、线上 API 地址均已核对 |

下方真机测试使用较早的候选包，两份 APK 的哈希不同。交付包只做了文件核查，未在真机上重新安装测试。不同环境生成的调试签名可能不同，覆盖安装前请先保留原设备的测试记录。

## 移动端候选包与真机回归

以下真机记录来自梁先楷的 [PR #37](https://github.com/YapengEcho/Mars-KG-Vis/pull/37)（`bd085dd`）。本页只收录文字。12 月 14 日的线上服务复查见[部署与复验](deployment.md)。

日期：2026-12-13｜分支：`feat-week8`｜候选提交：`561871a`（合并最新 `main`，含 PR #35 的凭据修复）

### 1. 干净检出复现

从 `561871a` 新建独立 worktree，不复制 `node_modules` 和构建产物：

| 检查 | 结果 |
| --- | --- |
| `npm ci` | 通过 |
| 移动端测试 | 22 个文件、134 项通过 |
| 生产构建 | 通过 |
| API 测试 | 189 项通过（`python -m pytest api/tests -q`） |
| Android 构建 | `assembleDebug` 通过（JDK 21、Gradle 8.14.3） |

### 2. 原真机候选 APK

| 项 | 值 |
| --- | --- |
| 路径 | `mobile/android/app/build/outputs/apk/debug/app-debug.apk` |
| 大小 | 5,476,740 字节 |
| SHA-256 | `A1018EFF4FEE25BE36DABE525D258DB96112C3B8A9FF5DE0E56381A9F0E5761F` |
| 版本 | `versionCode 1` / `versionName 0.1.0` |
| API 地址 | `https://alanspace.cn/mars`（构建时通过 `VITE_API_BASE_URL` 注入） |
| 后端版本 | API `geomars-reference-20261120`；分类模型 `dinov2-lora-full-seed20261015-epoch8`；公开数据 `public-reference-20261110` |

### 3. 真机环境

| 项 | 值 |
| --- | --- |
| 设备 | vivo `V2307A` |
| 系统 | Android 16（SDK 36） |
| 屏幕 | 1260×2800，560 dpi |
| 连接 | USB，`adb devices` 状态 `device` |
| 安装 | `adb install -r` 成功 |

### 4. 回归结果

| 项目 | 结果 | 证据 |
| --- | --- | --- |
| 五个入口 | 通过 | 探索、图鉴、识别、助手、我的均可打开；图鉴显示 12 个案例，助手显示「内置助手已连接」 |
| 真实单图分类 | 通过 | 493 样例返回「疑似滑坡 · 待复核」，SL 44.4%、SP 2.1%、FL 15.6%、CL 37.9%，16:01:43 保存 |
| 识别历史 | 通过 | 「我的」显示 8 条记录，最新一条为本次 493 任务 |
| 重开后凭据与记录 | 通过 | `am force-stop` 后重新启动，仍显示 8 条记录，未提示会话失效 |
| 地图缩放按钮 | 通过 | 探索页连续点「+」后球体放大，比例尺保持可读 |
| 双指缩放 | 未自动验证 | `adb input` 无法注入双指手势，需人工在屏幕上补测 |
| CTX 裁图检测 | 当时未开放 | 页面提示「本站暂未开放实时检测」，部署服务 `detection.available=false` |
| 断网与重连 | 通过（人工） | 梁先楷手动验证断网提示与恢复后的重连，结果通过 |

### 5. 录屏

两段录屏由测试人单独交付。

- `week8-classify.mp4`：选择 SL 493 → 开始识别 → 结果分数 → 进入「我的」查看记录。
- `week8-reopen.mp4`：强制停止应用 → 重新启动 → 进入「我的」确认记录仍在。

### 6. 待办

1. 12 月 14 日已确认公网服务可用，仍需在真机从相册选图，补测 CTX 裁图检测的候选框、逐框分类与检测历史。
2. 人工补测双指缩放，并记录失败项（如厂商手势冲突）。
3. 如需复现原真机候选包，可按第 7 节重建。构建环境和调试签名会影响 APK 哈希。

### 7. 复现命令

```powershell
# 在独立克隆目录复现原候选包，使用 JDK 21 和 Android SDK 36
git fetch origin pull/37/head
git switch --detach 561871a
cd mobile
npm ci
npm test
$env:VITE_API_BASE_URL = 'https://alanspace.cn/mars'
npm run android:sync
cd android
.\gradlew.bat assembleDebug
```
