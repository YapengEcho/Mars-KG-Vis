# 第 6 周：助手解释识别记录的联调记录

本页记录助手侧（周璇）第 6 周的联调结果：识别任务解释、会话授权、未检出与失败状态、目录定位，以及自定义模型与任务解释的互斥处理。真机与浏览器端到端由梁先楷执行，未完成项见文末。

关联 PR：[#27](https://github.com/YapengEcho/Mars-KG-Vis/pull/27) 助手读取检测任务摘要（后端）；[#28](https://github.com/YapengEcho/Mars-KG-Vis/pull/28) 聊天接入选中识别任务（前端）。

## 已验证（代码级，可复现）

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

## 待真机确认（梁先楷）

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

## 环境与已知限制

- 本机后端未加载模型权重（`classifier`、`detection` 均为 `available=false`），真实识别需连组内已配置的服务，或按 [API 运行说明](../../api/README.md) 配置私有资源后重启
- 本机无浏览器，点击链路未执行；以上前端行为仅有类型检查与单元测试支撑
- 助手侧读取识别任务时直接返回存储结果，不调用语言模型；自然语言解释仍待接入
- 选中任务时自定义模型被禁用，因为外部模型读不到服务端任务与凭据
