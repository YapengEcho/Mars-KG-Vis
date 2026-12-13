# API

在仓库根目录执行：

```sh
python -m pip install -r api/requirements.txt
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

接口文档：`http://127.0.0.1:8000/docs`。

| 接口 | 功能 |
| --- | --- |
| `GET /api/health` | 服务状态与目录版本 |
| `GET /api/catalog` | 完整目录、坐标说明与版本，供客户端一次加载 |
| `GET /api/landslides` | 目录查询，支持 `q`、`type`、`page`、`pageSize` |
| `GET /api/landslides/{id}` | 记录详情 |
| `GET /api/stats` | 类型统计，支持与列表相同的 `q`、`type` |
| `GET /api/capabilities` | 分类、检测服务可用状态 |
| `POST /api/landslide/classify` | 配置筛查和类型模型后创建单图识别任务，返回 `202`。未配置所需模型时返回 `503` |
| `POST /api/landslide/detect` | 对受限 CTX 裁图检测并逐框四分类，返回 `202`，见[检测接口约定](../contracts/detection.md) |
| `POST /api/recognition/sessions` | 创建识别记录的设备凭据 |
| `GET /api/recognition/tasks`、`GET /api/recognition/tasks/{id}` | 查询当前设备的记录与结果 |
| `GET /api/recognition/tasks/{id}/image`、`DELETE /api/recognition/tasks/{id}` | 授权预览与删除已结束任务 |
| `GET /api/atlas`、`GET /api/atlas/{type}` | 已发布图鉴与类型对比 |
| `GET /api/cases`、`GET /api/cases/{id}` | 案例、目录记录、引用及资源链接 |
| `GET /api/documents`、`GET /api/documents/{id}` | 文献来源及引用说明 |
| `GET /api/assets/{id}`、`GET /api/assets/{id}/content` | 资源元数据及受限预览图 |
| `GET /api/landslides/{id}/geometry` | 已登记的单个点／面几何及坐标状态 |
| `POST /api/agent/chat`、`POST /api/agent/chat/stream` | 普通问答；带`recognitionTaskId`及原设备凭据时读取选中识别记录 |

图鉴导入、资源根目录配置与坐标状态见 [内容接口约定](../contracts/content.md)。JSON演示模式返回空内容列表；真实素材继续私下交接。

助手读取识别任务的字段、授权及周/梁的接入入口见[任务查询约定](../contracts/agent-recognition.md)。当前任务分支直接返回保存的状态与分数，不调用语言模型；自然语言解释和手机入口仍待接入。单图分类与检测两种任务都可读取：检测任务按「有候选 / 未检出 / 失败」三种情况作答，有候选一律标「待复核」。手机端传递任务编号与设备凭据、以及「打开原记录」跳转到检测模式仍待联调。普通问答不要求识别凭据，原始权重未加载时仍可读取已经完成的任务。

默认将已允许公开的8条真实记录及图片映射为`reference`目录，纬度字段为`unverified, degrees`，原值返回、不做坐标转换；8张图片可从`/samples/<id>.png`读取。参考模式不等于正式坐标已核准的目录。设置`MARS_CATALOG_PATH`可读取其他明确声明模式的本地JSON；目录在启动时校验，修改后需重启。演示数据只在显式指定`examples/catalog.demo.json`时使用。不存在的记录返回404，非法查询参数返回422。

也支持SQLite，字段和现有JSON接口保持一致：

```powershell
python scripts/import_catalog_sqlite.py --input examples/catalog.demo.json --output output/catalog_demo.sqlite3
$env:MARS_DB_PATH = (Resolve-Path output/catalog_demo.sqlite3).Path
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

`MARS_DB_PATH` 在未显式传入目录路径时优先于 JSON 环境配置。目录在启动时只读加载，数据库变更后需重启服务。目录表结构见 `api/db/schema.sql`。实际识别和检测任务由 `MARS_RECOGNITION_DB` 管理。

## MySQL 与 Redis

MySQL 存储滑坡编目、设备会话和识别任务。Redis 缓存类型环形图和纬度分布图，多个 API 进程可复用同一张图。缓存键随编目内容和图表筛选条件变化，15 分钟后过期，Redis 暂时无法连接时由 Python 直接画图。

在仓库根目录打开 PowerShell。首次启动请设置并保留这组本地密码，以便下次复用已有 MySQL 数据卷。命令示例使用字母与数字密码。

```powershell
$env:MARS_MYSQL_ROOT_PASSWORD = [guid]::NewGuid().ToString('N')
$env:MARS_MYSQL_PASSWORD = [guid]::NewGuid().ToString('N')
$env:MARS_REDIS_PASSWORD = [guid]::NewGuid().ToString('N')
docker compose up -d --wait

$env:MARS_MYSQL_CATALOG_URL = "mysql://mars:$($env:MARS_MYSQL_PASSWORD)@127.0.0.1:3307/mars_catalog"
$env:MARS_MYSQL_RECOGNITION_URL = "mysql://mars:$($env:MARS_MYSQL_PASSWORD)@127.0.0.1:3307/mars_recognition"
$env:MARS_REDIS_URL = "redis://:$($env:MARS_REDIS_PASSWORD)@127.0.0.1:6380/0"
python -m pip install -r api/requirements.txt
python -m scripts.import_catalog_mysql --input examples/catalog.demo.json
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

替换 `--input` 后的路径可导入经过校验的真实目录 JSON。已有 SQLite 编目可改用 `--sqlite 路径`，导入器读取已有的发布与坐标状态。在同一事务内更新编目，导入成功后重启 API 读取新版本。配置 `MARS_MYSQL_CATALOG_URL` 后，目录和统计使用 MySQL。图鉴、案例、文献和边界可通过 `MARS_CONTENT_DB_PATH` 读取独立的 SQLite 文件，原有 `MARS_DB_PATH` 也可继续提供这些内容。案例和资源接口按当前目录中的记录编号检查可见范围。

先用 `scripts/import_catalog_sqlite.py --input ... --output ...` 和 `scripts/import_atlas_sqlite.py --publish` 导入已审核的编目与图鉴，再将 `MARS_CONTENT_DB_PATH` 指向内容库。启动后访问 `/api/atlas` 核对 `contentVersion`、四个类型和两组对比，通过 `/api/cases` 核对可见案例数量。边界沿用资源登记与坐标核准流程。

迁移旧识别历史时，先暂停写入旧 SQLite 的 API，再用下列命令复制设备会话与任务到空的 MySQL 识别库。保留旧库文件作为备份。启用识别所需的模型配置见下节。

```powershell
python -m scripts.migrate_recognition_mysql --sqlite output/runtime/recognition.sqlite3
```

MySQL 的目录库与识别库使用独立 schema。Compose 示例用于本机联调。已有 MySQL 和 Redis 服务可直接通过上述三个变量连接，URL 中的密码若含保留字符需进行百分号编码。要验证 Redis 是否写入，可先打开目录统计页，再运行 `docker compose exec redis redis-cli --scan --pattern 'mars:catalog-chart:*'`。

识别线程运行中失去 MySQL 连接时会暂停接单，重新获得数据库锁后继续处理排队任务，并重跑刚才中断的任务。在此期间可通过 `/api/capabilities` 查看识别是否可用。

原始真实目录用`--raw`导入，状态固定为`staging`，不能直接作为APP目录发布。必须先核准火星坐标约定，再从经过校验的Catalog契约生成独立正式版本；不要仅手工改状态。当前本机原始PRJ写地球WGS84，与火星资料语义不一致，交接记录已标注。

`api/image_policy.py`提供PNG／JPEG输入检查：8MiB、4096×4096总像素上限、最长边8192像素。分类服务复用此入口，任务协议和预处理见 [识别接口约定](../contracts/recognition.md)。

## 配置滑坡筛查和四分类

使用单独推理环境，安装基本依赖后再安装 `api/requirements-classifier.txt`。`torch` 和 `torchvision` 应按成对的 CPU 或 CUDA 版本安装。配置推理只需要相应模型资源。

将私下交接的 DINOv2-base 目录、LoRA 适配参数和标准化参数放在仓库外或忽略的 `output/` 下。以下路径是占位示例：

```powershell
python scripts/configure_classifier.py --base /private/dinov2-base --adapter /private/adapter.pt --normalizer /private/normalizer.npz --version frozen-reference-v1 --output output/runtime/classifier-manifest.json
$env:MARS_CLASSIFIER_MANIFEST = (Resolve-Path output/runtime/classifier-manifest.json).Path
$env:MARS_BINARY_SCREEN_MANIFEST = (Resolve-Path output/runtime/binary-screen-manifest.json).Path
$env:MARS_RECOGNITION_DB = "$PWD/output/runtime/recognition.sqlite3"
$env:MARS_CLASSIFIER_DEVICE = 'cpu'
$env:MARS_CLASSIFIER_THREADS = '2'
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Manifest 固定模型版本、预处理和四个资源哈希，不上传 Git；资源必须由维护者从可信的私下交接包配置，HTTP 请求不能指定模型路径。设置 `MARS_CLASSIFIER_DEVICE=cuda` 可使用可用的 GPU，默认仅用 CPU 两线程。服务启动校验文件并加载模型，不联网下载。

筛查 manifest 由本机验证过的二分类部署包提供，包含训练区确定的门槛。图片先经过灰度输入检查和二分类筛查，再将通过的裁片交给四分类。两个模型都已配置时才接受新任务。

`MARS_LOCAL_CASE_IMAGES` 可指向经核对的案例预览目录，API 会在 `/case-images/` 提供该目录的静态文件。目录只应放入准备公开展示的预览图。

`MARS_RECOGNITION_DB` 必须与 `MARS_DB_PATH` 的地质目录分开。仅设置任务库而不设置模型时，可以读取历史记录；也可用于模型维护期间的查询。任务库内含上传预览和访问凭据哈希，需按私有数据备份，不放入静态文件目录或版本库。

本版设备凭据用于记录隔离，创建凭据的接口未接账号或公网配额系统。默认只绑定本机；若部署到公网，需由网关提供 HTTPS、入口鉴权和请求配额。不要把演示服务直接当成公开多用户平台。

`MARS_CORS_ORIGINS` 可设置允许访问的前端来源，多个来源用逗号分隔。默认允许本机 Vite 与 Capacitor 页面。手机浏览器联调时可将服务绑定到 `0.0.0.0`，使用电脑局域网地址，并添加实际页面来源；Android封装APP默认使用HTTPS服务，不默认放行明文请求。

## 配置 CTX 裁图检测

完成上述四分类配置后，在同一环境安装 `api/requirements-detector.txt`。使用组内交接的 YOLOv8n 单类检测权重，在服务端配置本地路径、校验值和版本。示例使用占位路径及通过可信交付记录核对的 SHA-256：

```powershell
python -m pip install -r api/requirements-detector.txt
$env:MARS_DETECTOR_WEIGHTS = 'D:/private/detector/best.pt'
$env:MARS_DETECTOR_SHA256 = '<detector-weight-sha256>'
$env:MARS_DETECTOR_VERSION = 'yolov8n-quality-fold0-20261028'
$env:MARS_DETECTOR_DEVICE = 'cpu'
New-Item -ItemType Directory -Force output/runtime/yolo-config | Out-Null
$env:YOLO_CONFIG_DIR = (Resolve-Path output/runtime/yolo-config).Path
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1
```

已有任务数据库启动时会添加任务类型字段，原记录归为 `classify`。部署前按既有备份流程保存任务库。检测器与分类器同时就绪时，`/api/capabilities` 的 `detection.available` 为 `true`。推理只使用服务端配置的本地权重；生产环境按可信来源交接 `.pt` 文件。

测试：

```sh
python -m pip install -r api/requirements-dev.txt
python -m pytest api/tests -q
```
