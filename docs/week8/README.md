# 第 8 周移动端交付记录

日期：2026-12-13｜分支：`feat-week8`｜候选提交：`561871a`（合并最新 `main`，含 PR #35 的凭据修复）

## 1. 干净检出复现

从 `561871a` 新建独立 worktree，不复制 `node_modules` 和构建产物：

| 检查 | 结果 |
| --- | --- |
| `npm ci` | 通过 |
| 移动端测试 | 22 个文件、134 项通过 |
| 生产构建 | 通过 |
| API 测试 | 189 项通过（`python -m pytest api/tests -q`） |
| Android 构建 | `assembleDebug` 通过（JDK 21、Gradle 8.14.3） |

## 2. 候选 APK

| 项 | 值 |
| --- | --- |
| 路径 | `mobile/android/app/build/outputs/apk/debug/app-debug.apk` |
| 大小 | 5,476,740 字节 |
| SHA-256 | `A1018EFF4FEE25BE36DABE525D258DB96112C3B8A9FF5DE0E56381A9F0E5761F` |
| 版本 | `versionCode 1` / `versionName 0.1.0` |
| API 地址 | `https://alanspace.cn/mars`（构建时通过 `VITE_API_BASE_URL` 注入） |
| 后端版本 | API `geomars-reference-20261120`；分类模型 `dinov2-lora-full-seed20261015-epoch8`；公开数据 `public-reference-20261110` |

## 3. 真机环境

| 项 | 值 |
| --- | --- |
| 设备 | vivo `V2307A`（`10AE5P3YFS004BE`） |
| 系统 | Android 16（SDK 36） |
| 屏幕 | 1260×2800，560 dpi |
| 连接 | USB，`adb devices` 状态 `device` |
| 安装 | `adb install -r` 成功 |

## 4. 回归结果

| 项目 | 结果 | 证据 |
| --- | --- | --- |
| 五个入口 | 通过 | 探索、图鉴、识别、助手、我的均可打开；图鉴显示 12 个案例，助手显示「内置助手已连接」 |
| 真实单图分类 | 通过 | 493 样例返回「疑似滑坡 · 待复核」，SL 44.4%、SP 2.1%、FL 15.6%、CL 37.9%，16:01:43 保存（[结果截图](media/result-scores.png)） |
| 识别历史 | 通过 | 「我的」显示 8 条记录，最新一条为本次 493 任务 |
| 重开后凭据与记录 | 通过 | `am force-stop` 后重新启动，仍显示 8 条记录，未提示会话失效（[重开截图](media/reopened-history.png)） |
| 地图缩放按钮 | 通过 | 探索页连续点「+」后球体放大，比例尺保持可读 |
| 双指缩放 | 未自动验证 | `adb input` 无法注入双指手势，需人工在屏幕上补测 |
| CTX 裁图检测 | 待服务 | 页面提示「本站暂未开放实时检测」，部署服务 `detection.available=false`（[截图](media/detection-unavailable.png)） |
| 断网与重连 | 未测 | 按本轮要求跳过 |

## 5. 录屏

- [单图识别与历史](media/week8-classify.mp4)：选择 SL 493 → 开始识别 → 结果分数 → 进入「我的」查看记录。
- [杀进程重开与凭据](media/week8-reopen.mp4)：强制停止应用 → 重新启动 → 进入「我的」确认记录仍在。

## 6. 待办

1. 崔亚鹏提供可用检测服务后，补测 CTX 裁图检测的候选框、逐框分类与检测历史。
2. 人工补测双指缩放，并记录失败项（如厂商手势冲突）。
3. 如需断网验收，后续单独执行并记录提示与恢复过程。
4. 候选 APK 未提交到仓库；需要安装包时按第 1 节重新构建，或向梁先楷索取。

## 7. 复现命令

```powershell
git worktree add <clean-dir> 561871a --detach
cd <clean-dir>/mobile
npm ci
npm test
$env:VITE_API_BASE_URL = 'https://alanspace.cn/mars'
npm run android:sync
cd android
$env:JAVA_HOME = 'C:\dev\jdk21'
.\gradlew.bat assembleDebug
```
