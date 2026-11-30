# 第 6 周移动端联调记录

日期：2026-11-26｜分支：`feat-week6`（基于 `origin/main` `f100945`）
范围：网站、API、Android 版本统一；检测候选框与单图历史回看；无结果、超限、断网、会话失效界面。

## 1. 版本基线

| 项 | 版本／结果 |
| --- | --- |
| 代码基线 | `origin/main` `f100945`（含 PR #25、#26、#27） |
| 移动端 | `mars-atlas-mobile` 0.1.0，Vue 3 + Vite 7 + Capacitor 8 |
| Android | `versionCode 1` / `versionName 0.1.0`，minSdk 24，target/compileSdk 36 |
| 调试包 | `mobile/android/app/build/outputs/apk/debug/app-debug.apk`，5,231,730 字节，SHA-256 `B55D0A02ABD137FBB7E9483AF05E942E54F635FD96F8048BCFC6382A19F4437E` |
| 构建工具 | Node 24.21.0、npm 11.19.0、JDK 21、Gradle 8.14.3；Windows 中文路径下需 `android.overridePathCheck=true`（已写入 `mobile/android/gradle.properties`） |
| 移动端测试 | 85 项通过（新增断网提示 1 项） |
| 生产构建 | `npm run build` 通过 |
| API 测试 | 186 项通过（`python -m pytest api/tests -q`） |
| 部署服务 | `geomars-reference-20261120`；分类可用（`dinov2-lora-full-seed20261015-epoch8`），**检测未配置** |

## 2. 网页端实测

### 2.1 检测链路（接口契约一致的本机桩服务）

本机未配置检测权重，部署服务的 `/api/capabilities` 也返回 `detection.available=false`。为验证页面与接口契约，使用 `FastAPI create_app()` 注入固定结果的桩分类器／检测器，接口、鉴权、任务库、预览图与轮询均走真实代码路径；**桩分数不代表模型效果**。

| 场景 | 操作 | 结果 | 观察耗时 |
| --- | --- | --- | --- |
| 正常检出 | 1800×1500 PNG 上传 | 2 个候选、SVG 2 个框，预览 1800×1500 与输入一致 | 提交 `202` 约 64 ms；点击到候选显示约 1.6 s |
| 候选点选 | 点「候选 1」 | 像素框 `[216, 225, 756, 720]`、检测 93%、四类分数与「查看全图」出现，缩放 `scale(3.03)` | 即时 |
| 历史回看 | 「我的」→「裁图检测」→ 打开记录 | 回到同一任务 `483ab44e…`，2 个框、1800×1500 预览 | 列表约 2 s 内返回 |
| 未检出 | 纯黑 800×600 PNG | 「未检出候选 · 待复核」+「本次没有检出的候选…」0 个框 | 约 1.1 s |
| 超限 | 2400×1200 PNG | 未提交，提示「最长边不超过 2048…」，提交按钮禁用 | 即时 |
| 会话失效 | 重建任务库后保留旧凭据刷新 | 「本次会话凭据已失效…」+「重新建立会话」 | 首次查询即返回 401 |
| 断网 | 停掉本机 API 后刷新 | 「无法连接识别服务，请检查网络后重试。」 | 即时失败 |
| 重连 | 重启 API 后点「重新建立会话」 | 提示消失，回到空记录状态 | 约 1.8 s |

### 2.2 单图分类真实任务（部署服务）

部署服务未对本地 Vite 来源返回 CORS 头，联调时用本机反向代理转发 `/api`（仅测试基础设施，不改应用代码）。三张公开样例各跑一次：

| 样例 | 任务 | 结果 | 提交到最终状态 |
| --- | --- | --- | --- |
| SL 493 | `d6eff7e5…` | 疑似滑坡 · 待复核；SL 44.4%、CL 37.9% | 约 3 s 内 |
| SP 483 | `932fe4a9…` | 疑似滑坡 · 待复核；SP 94.8% | 结果页约 1.5 s，任务约 5.5 s 内完成 |
| FL 597 | `19ef729d…` | 疑似滑坡 · 待复核；FL 92.0% | 3.2 s |

「我的」→「单图分类」可看到三条记录及类型标签；点开 `19ef729d…` 回到同一任务与相同分数。

### 2.3 本周修复

- `mobile/src/services/recognition.ts`：捕获 `fetch` 网络失败与超时，分别映射为「无法连接识别服务，请检查网络后重试。」和「请求超时，请检查网络后重试。」，不再向界面抛英文 `Failed to fetch`。
- `mobile/src/services/recognition.test.ts`：新增网络失败映射用例。
- `mobile/android/app/src/debug/AndroidManifest.xml`：仅调试包允许明文 HTTP，便于真机连局域网 API；release 仍保持 HTTPS。

## 3. 未完成项与原因

| 项 | 状态 | 原因／下一步 |
| --- | --- | --- |
| Android 真机回归 | **未完成** | 当前环境 `adb devices` 无设备，也无模拟器；需接入一台 Android 手机后按第 4 节执行 |
| 真实检测任务（候选框） | **未完成** | 本机无私有权重，部署服务未配置检测；需崔亚鹏提供检测服务地址或按 `api/README.md` 配置 `MARS_DETECTOR_*` |
| 真机断网／重开／凭据 | **未完成** | 依赖真机；网页端已覆盖对应状态 |

因此本记录只能证明：网页端检测与单图流程、异常界面和单图真实模型可用；不能宣称真机与真实检测已完成。

## 4. 真机验收步骤（待执行）

1. 启动可被手机访问的 API（同一局域网）：

   ```powershell
   $env:MARS_RECOGNITION_DB = "$PWD/output/runtime/recognition.sqlite3"
   $env:MARS_CORS_ORIGINS = "http://localhost,https://localhost,capacitor://localhost"
   python -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1
   ```

2. 用电脑局域网地址构建联调包，再安装：

   ```powershell
   cd mobile
   $env:VITE_API_BASE_URL = "http://<电脑局域网 IP>:8000"
   npm run android:sync
   cd android
   $env:JAVA_HOME = "C:\dev\jdk21"
   .\gradlew.bat assembleDebug
   adb install -r app\build\outputs\apk\debug\app-debug.apk
   ```

3. 依次记录（每条保留截图或录屏）：

   | 检查 | 预期 |
   | --- | --- |
   | 五个入口 | 探索、图鉴、识别、助手、我的均可打开 |
   | 检测上传 → 候选 | 与 2.1 相同：框、分数、点选放大、查看全图 |
   | 检测历史 | 关闭重开 APP 后同设备凭据仍可回看（若未实现需在记录中注明） |
   | 单图历史 | 分类记录与检测记录分标签，不串类 |
   | 未检出 | 显示「本次没有检出的候选」，不是失败页 |
   | 超限 | 2400×1200 在客户端被拦截，不发请求 |
   | 断网 | 飞行模式后提交／刷新，显示可重试中文提示 |
   | 会话失效 | 服务端清库或换库后，显示「重新建立会话」并可恢复 |
   | 重新连接 | 恢复网络后重试成功，不重复提交同一图片 |

4. 记录表字段：手机型号、Android 版本、APP 版本、API 地址与版本、网络类型、每步耗时、截图编号、异常码。

## 5. 复现命令

```powershell
# 网页端
cd mobile
npm test
npm run build

# API
cd ..
python -m pytest api/tests -q

# Android
cd mobile
npm run android:sync
cd android
$env:JAVA_HOME = "C:\dev\jdk21"
.\gradlew.bat assembleDebug
```

> 内容版本核对（滕佳杰，本周）：五端版本怎么查、结论与脚本说明见 `docs/week6/cross-client-version.md`，报告见 `docs/week6/content-version.md`。

## 6. 助手侧：识别任务解释与回跳

本节记录助手侧（周璇）的联调与代码级核对结果，前面的设备实测由梁先楷执行。
关联 PR：[#27](https://github.com/YapengEcho/Mars-KG-Vis/pull/27)（已合并）、[#28](https://github.com/YapengEcho/Mars-KG-Vis/pull/28)。

本页记录助手侧（周璇）第 6 周的联调结果：识别任务解释、会话授权、未检出与失败状态、目录定位，以及自定义模型与任务解释的互斥处理。真机与浏览器端到端由梁先楷执行，未完成项见文末。

关联 PR：[#27](https://github.com/YapengEcho/Mars-KG-Vis/pull/27) 助手读取检测任务摘要（后端）；[#28](https://github.com/YapengEcho/Mars-KG-Vis/pull/28) 聊天接入选中识别任务（前端）。

### 已验证（代码级，可复现）

| 能力 | 期望行为 | 用例 |
| --- | --- | --- |
| 单图分类摘要 | 类型、四类分数、待复核；排队与运行中只给状态 | `test_authorized_lookup_state_and_allowlist`（queued/running/completed/failed × 同步/流式，8 项） |
| 筛查未通过 | 说明未进入四分类，不编造类型 | `test_screened_out_recognition_can_be_read_without_inventing_a_type`（2 项） |
| 检测有候选 | 逐个候选给类型（含中文名）、四类分数、检测分，标「待复核」 | `test_detection_task_lists_candidates_and_keeps_review_required`（2 项） |
| 检测未检出 | 明确「没有找到候选框」，说明未检出不等于没有滑坡 | `test_detection_without_candidates_reports_not_detected`（2 项） |
| 检测失败 | 给 `errorCode`，不给候选，不补写类型 | `test_detection_failure_reports_error_code_without_candidates`（2 项） |
| 跨设备访问 | 一律 404 `TASK_NOT_FOUND`，不透露归属 | `test_detection_task_of_another_device_is_not_found` |
| 坏数据 | `outcome` 与 `candidates` 不一致时拒绝返回 | `test_detection_result_rejects_inconsistent_outcome` |
| 目录定位 | `locate` 动作携带 `slideId`，页面跳 `/?focus=` | 后端 `test_tools_return_consistent_results`、`test_browser_context_keeps_catalog_actions_without_calling_a_model`；前端 `lib/chatRouting.test.ts` |
| 打开原记录 | 检测任务带 `mode=detect`，单图任务不带 | `lib/chatRouting.test.ts` |
| 会话授权（前端） | 401 / 404 分别给可读提示，不笼统报服务不可用 | `services/api.test.ts` |
| 缺少设备凭据 | 不发送请求，且保留用户已输入的问题 | `lib/chatDraft.test.ts`、`stores/chat.test.ts` |
| 自定义模型 | 选中任务时提示改用内置助手 | `stores/chat.test.ts` |

当前结果：`pytest api/tests -q` → **186 passed**；`npm test` → **99 passed**；`npm run build`（含 `vue-tsc`）通过。

### 待真机确认（梁先楷）

判据要求网页和一台 Android 真机各跑一遍，并记录设备、版本、请求耗时与四种界面。

| # | 操作 | 预期 |
| --- | --- | --- |
| 1 | 检测完成后点「问助手」 | 顶部出现「正在解释选中的检测记录 · xxxxxxxx」 |
| 2 | 问「这条记录找到几个候选框」 | 候选数与「待复核」，不出现「已确认」 |
| 3 | 用 0 候选的图 | 回答未检出，不编造类型 |
| 4 | 用失败任务 | 给出错误码，无候选 |
| 5 | 点「打开任务」 | 检测任务回到检测模式（URL 带 `mode=detect`） |
| 6 | 换设备或清 `sessionStorage` | 提示凭据失效，不显示他人结果 |
| 7 | **无结果**界面 | 空候选与失败要能区分 |
| 8 | **超限**界面 | 超大图 / 超长输入被拒绝时有明确提示 |
| 9 | **断网**界面 | 请求中断后提示可重试，草稿不丢 |
| 10 | **会话失效**界面 | 凭据过期后提示重新打开识别记录 |

### 环境与已知限制

- 本机后端未加载模型权重（`classifier`、`detection` 均为 `available=false`），真实识别需连组内已配置的服务，或按 [API 运行说明](../../api/README.md) 配置私有资源后重启
- 本机无浏览器，点击链路未执行；以上前端行为仅有类型检查与单元测试支撑
- 助手侧读取识别任务时直接返回存储结果，不调用语言模型；自然语言解释仍待接入
- 选中任务时自定义模型被禁用，因为外部模型读不到服务端任务与凭据
