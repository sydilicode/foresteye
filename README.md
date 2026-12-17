# 智林经纬 · ForestEye（林业调查数据录入与质检平台）

[![CI](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml/badge.svg)](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml)

简体中文 | [English](README.en.md)

面向林场、调查队、科研单位和森林资源管理人员的可运行 Web 应用。系统围绕“正常数据快速通过、明显错误立即拦截、可疑数据明确提示、关键修正必须由人确认”设计，支持单木连续录入、历史对比、实时质检、Excel/CSV 导入、PDF/图片调查表识别、异常集中处理、审核与审计追踪。

> 本仓库中的演示数据、单位名、项目名、人员名与坐标**全部为虚构示例**，不代表任何真实机构、真实样地或真实调查成果。

## 界面预览

以下截图均由本项目实际运行界面截取，图中项目、人员、样地、单木、公式与遥感/无人机记录均为虚构演示数据（截图时在本地额外加载了一组展示用虚构数据，未改动仓库内 `seed.py`）。

| 登录页 | 调查数据质量总览 |
| --- | --- |
| ![登录页](docs/screenshots/01-login.png) | ![调查数据质量总览](docs/screenshots/02-dashboard.png) |
| 单木连续录入与实时质检 | 异常处理工作台 |
| ![单木连续录入](docs/screenshots/03-entry.png) | ![异常处理工作台](docs/screenshots/05-issues.png) |
| 样地二维分布图 | Excel / CSV 批量导入 |
| ![样地二维分布图](docs/screenshots/06-plot-map.png) | ![Excel / CSV 批量导入](docs/screenshots/10-imports.png) |

更多截图见 [`docs/screenshots/`](docs/screenshots/)：单木数据台账、材积公式中心、林业基础数据计算、无人机外业记录、质检规则、项目与样地。

## 主要功能

- JWT 登录、httpOnly 刷新令牌、六类角色与项目级数据隔离。
- 项目、样地、稳定单木档案、历次观测记录 CRUD。
- 独立 Validation Engine：物理/必填规则、历史倒退、按实际间隔折算年增长、树种变化、单位/小数点建议、安全结构化规则表达式；ERROR / HIGH_RISK / WARNING / INFO 四级提示。
- 单木连续录入页：300ms 防抖、行内提示、建议值确认、历史数据、自动草稿恢复。
- Excel/CSV 导入：字段映射、项目级模板、单位标准化、逐行校验、批量审计与事务提交。
- PDF/图片识别：文本型 PDF 本地表格提取，扫描件/照片可配置外部 OCR HTTP 服务。
- 异常工作台、规则管理、审核状态流转、修改日志与质量统计。
- 材积公式中心：版本化管理、安全表达式试算、审批流与匹配计算。
- 林业基础指标计算（断面积、林分密度、疏密度、材积估算、树高曲线、覆盖率、造林成活率等）。
- 遥感影像与地图：GeoTIFF / shapefile 上传叠加、投影换算、样地分布、标点测距测面积、样方网格导出 GeoJSON。
- 无人机外业记录：航次、机型、传感器、航高/速度/GSD、重叠率、面积、起降坐标，支持 Excel 批量导入。

## 技术架构

- 前端：Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router、Axios、Leaflet、Vitest。
- 后端：Python 3.11+、FastAPI、SQLAlchemy 2、Alembic、Pydantic、PyJWT。
- 数据库：生产使用 PostgreSQL 16；测试和本地演示可使用 SQLite。
- 部署：Docker Compose（PostgreSQL、FastAPI、Nginx 静态前端）。
- 组织方式：功能优先的模块化单体；路由、服务、仓储、规则引擎、导入引擎分离。

## 环境要求

- Docker Desktop + Docker Compose（推荐）；或
- Python 3.11+、Node.js 22+、pnpm 11+、PostgreSQL 16。

## 快速开始

### 方式一：Docker Compose

```bash
docker compose up --build
```

启动后访问：

- 前端：http://localhost:5173
- API 文档：http://localhost:8000/api/docs
- 健康检查：http://localhost:8000/health

> Compose 中的数据库密码与密钥仅用于本地演示，正式部署前必须替换。

### 方式二：本地开发

```powershell
# 1. 安装后端依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt

# 2. 配置环境变量（按需修改数据库连接）
Copy-Item .\backend\.env.example .\backend\.env
Copy-Item .\frontend\.env.example .\frontend\.env

# 3. 数据库迁移与演示数据
Set-Location .\backend
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\python.exe -m app.seed
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload

# 4. 前端（新终端）
Set-Location .\frontend
pnpm install
pnpm dev
```

Windows 下也可以先完成上面第 1、2、4 步的依赖安装，然后双击 `启动智林经纬.cmd` 一键启动（`停止智林经纬.cmd` 停止；`创建桌面图标.cmd` 重建桌面快捷方式）。

## 默认演示账号

所有账号密码均为 `Forestry@2026`（**仅用于本地演示，公开部署前请修改或删除**）。执行 `python -m app.seed` 时可通过环境变量 `FORESTRY_DEMO_PASSWORD` 覆盖初始口令：

| 用户名 | 角色 |
| --- | --- |
| `admin` | 系统管理员 |
| `tutor` | 导师（可查看全部项目与审计日志） |
| `student` | 学生（仅能看到自己参与的项目） |
| `surveyor` | 调查人员 |
| `reviewer` | 审核人员 |
| `expert` | 林业专家 |

`backend/app/seed.py` 会自动创建两个虚构演示项目（`DEMO-2025` 与 `DEMO-2026`）及对应样地、单木和观测记录。

## 示例数据

`sample-data/` 提供虚构的导入模板示例，可直接用于体验 Excel/CSV 导入流程：

- `single-tree-observations.csv`
- `single-tree-observations.xlsx`

## 测试与质量命令

```powershell
# 后端
Set-Location .\backend
..\.venv\Scripts\python.exe -m ruff check app tests
..\.venv\Scripts\python.exe -m pytest --cov=app --cov-fail-under=80

# 前端
Set-Location ..\frontend
pnpm typecheck
pnpm test
pnpm lint
pnpm build
```

## 项目结构

```text
.github/                    CI、依赖更新与 issue / PR 模板
backend/
  app/api/                 REST 路由和认证依赖
  app/core/                配置、数据库、安全、错误
  app/models/              SQLAlchemy 数据模型
  app/repositories/        数据访问与项目隔离
  app/services/            业务流程、审核、审计
  app/validation_engine/   实时质检引擎
  app/import_engine/       Excel/CSV 解析与事务导入
  app/recognition_engine/  PDF/图片解析、OCR 适配与识别任务
  app/formula_engine/      安全公式解释器、审核匹配与计算服务
  app/basic_calculations/  林业基础指标公式与计算服务
  app/geo_engine/          遥感影像/矢量上传、校验与预览
  alembic/                 数据库迁移
  tests/                   单元与 API 集成测试
frontend/
  src/views/               业务工作区页面
  src/components/          外壳、状态、行内提示组件
  src/api/                 Axios 与刷新令牌处理
  src/stores/              Pinia 会话状态
sample-data/               虚构的导入模板示例
```

## 地图底图与第三方服务声明

- 遥感影像页的底图使用 **Esri World Imagery / World Street Map / World Topo Map** 与 **OpenStreetMap** 的公开瓦片服务，由浏览器直接请求官方服务；本仓库**不包含**任何底图瓦片、代理或缓存逻辑。
- 使用上述底图须遵守各自服务条款与署名要求；Esri、OpenStreetMap 等名称与标识归其各自权利人所有。
- 公开或生产部署时，建议替换为自建瓦片服务或已获得正式授权的底图服务（例如商用地图服务或政务地图服务），并保留完整署名。
- OCR、地图底图等外部服务均为可配置项，本仓库不附带任何第三方服务的密钥或账号。

## 安全与部署说明

- 请勿将 `.env`、数据库文件（`*.db` / `*.sqlite*`）、上传目录（`backend/data/`）提交到版本库。
- 生产环境必须替换 `FORESTRY_SECRET_KEY` 与数据库口令，开启 HTTPS、CORS 白名单、备份与日志监控。
- 演示账号与默认密码仅用于本地体验，公开部署前请修改。Docker 容器仅在 `FORESTRY_SEED_DEMO=true` 时写入演示数据；`docker-compose.yml` 默认开启，正式部署请移除或设为 `false`。演示初始口令可在 seed 时通过 `FORESTRY_DEMO_PASSWORD` 覆盖。
- 设置 `FORESTRY_ENVIRONMENT=production` 后，`/api/docs` 与 `/api/openapi.json` 默认关闭；确需开放可显式设置 `FORESTRY_DOCS_ENABLED=true`。
- 登录限流为单进程内存实现（已做过期键清理），多进程或多实例部署请在网关/反向代理层补充限流。
- 系统不内置任何未经确认的林业材积公式；正式计算前应由专业人员依据受控来源配置并批准。
- 超大文件导入当前为请求内同步处理，大批量场景建议接入队列与对象存储。

## 路线图

- 大批量导入与识别改为异步任务队列 + 对象存储，避免请求内同步处理。
- OCR 识别任务队列化与更多调查表格式适配。
- 限流与刷新令牌状态迁移到 Redis 等共享存储，支持多实例水平扩展。
- 更多坐标系统与样地成果导出模板。
- 持续改进无障碍与移动端外业录入体验。

欢迎在 issue 区讨论或直接提交 PR，具体流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 参与贡献与社区

- 贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)
- 行为准则：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- 安全策略与漏洞报告：[SECURITY.md](SECURITY.md)
- 问题反馈与功能建议：使用仓库 issue 模板
- 可选本地检查：`pip install pre-commit && pre-commit install`

## 许可证

本项目采用 [MIT License](LICENSE) 开源。
