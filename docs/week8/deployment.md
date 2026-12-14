# 真实 CTX 检测部署与复验

2026-12-14 复查 · [项目验收报告](leader-report.md) · [接口约定](../../contracts/detection.md) · [运行说明](../../api/README.md)

## Android 联调

用 `VITE_API_BASE_URL=https://alanspace.cn/mars`，不追加 `/api`。安装包若已使用此地址，重新进入识别页即可获取最新能力。先看[服务状态](https://alanspace.cn/mars/api/capabilities)，应有 `detection.available=true`。

1. 下载[482 号 832×832 原图](https://alanspace.cn/mars/detection-example/ctx-0482-814f1d92f67a.png)到相册。来源为 NASA/JPL/MSSS/The Murray Lab。不要使用带框截图。
2. 进入「滑坡识别 → CTX 裁图检测」，从相册选图，点「开始检测」。网页也可点「使用这张图检测」再提交。以新任务返回的结果为准。
3. 本轮公网实测 1 个 CL 候选，原图像素框 [159,71,667,669]。检测分约 0.376，类型分约 0.75，均不等于准确率。点选候选，核对放大后框与影像仍对齐。
4. 在「我的」打开检测历史，查看原图、问助手、返回原任务。关闭应用再打开，核对记录仍在。随后做断网恢复和双指缩放。记录机型、系统、APK 提交号和结果，不记录设备序列号与授权令牌。
5. 用 493 号做单图对照。检测与单图是两个入口，单图先过二分类，检测直接找框再逐框分类。若出现 429，暂停连续提交，先核对历史中是否已存在任务。

## 部署基线

| 项目 | 版本或运行条件 |
| --- | --- |
| 后端 | Git 84765ba，Ubuntu，Python 3.14，PyTorch 2.11.0 CPU，单进程、两线程 |
| 目录 | geomars-reference-20261120，MySQL，Redis 图表缓存 |
| 初筛 | convnext-tiny-lora-rbf-320-fusion-20261119 |
| 四分类 | dinov2-lora-full-seed20261015-epoch8，gray-letterbox224-roiarea-v1 |
| 检测 | ultralytics 8.4.160，yolov8n-quality-fold0-20261028，ctx-tiles1024-stride768-nms50-roi15-v1 |
| 限制 | PNG/JPEG，8 MiB，最长边 2048 像素。1024 像素窗口、最大步长 768，最多 9 个窗口，最多保留 12 框。 |

## 复现与回退

1. 检出同一版本，运行 `python scripts/check_public_assets.py`。依次安装 api 下的 requirements.txt、requirements-classifier.txt 和 requirements-detector.txt，服务器选匹配的 CPU 版 torch 与 torchvision。无桌面服务器可使用 headless OpenCV，避免同时安装两种 cv2。
2. 按 API 运行说明准备仓库外的分类清单、初筛清单和检测权重。设置 `MARS_CLASSIFIER_MANIFEST`、`MARS_BINARY_SCREEN_MANIFEST`、`MARS_DETECTOR_WEIGHTS`、`MARS_DETECTOR_SHA256`、`MARS_DETECTOR_VERSION` 和 `MARS_DETECTOR_DEVICE=cpu`。哈希由私有交接清单核实。离线启动，禁止自动下载权重。
3. 预演用独立 SQLite 任务库和回环地址。生产使用 `MARS_MYSQL_CATALOG_URL`、`MARS_MYSQL_RECOGNITION_URL`、`MARS_REDIS_URL`。保留原本地助手配置。用 `python -m uvicorn api.main:app --host 127.0.0.1 --port 3011 --workers 1` 启动，同一任务库只运行一个工作进程。
4. 等队列空闲，备份识别库、systemd 和 Nginx 配置。检测使用与单图相同的上传限制、并发限制及代理策略。仅为检测增加 POST/OPTIONS 入口，转发至 `/api/landslide/detect`。保留 Android 来源 https://localhost。拒绝公网几何请求。
5. 验证配置后重启 API，确认目录计数、初筛、分类、检测和助手均正常，再平滑重载 Nginx。核验未授权提交、跨设备读取、预览、历史和删除。若切换失败，恢复旧代理配置和服务工作目录并重启。保留任务库现有记录，只有确认数据损坏才安排数据库恢复。

公网首轮短时间连续请求触发限流，间隔后完整通过。482 号两次单独提交分别用时约 1.73 秒和 1.87 秒，含轮询。该结果不代表多人并发性能。真实裁图和模型只通过授权渠道交接，仓库内不存放部署密钥、私有影像或人工边界。
