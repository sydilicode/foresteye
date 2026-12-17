# 智林经纬 · ForestEye（林业调查数据录入与质检平台）

[![CI](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml/badge.svg)](https://github.com/sydilicode/foresteye/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-2ea44f.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](#技术架构)
[![Backend: FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](#技术架构)
[![Frontend: Vue 3](https://img.shields.io/badge/Frontend-Vue%203-4FC08D?logo=vuedotjs&logoColor=white)](#技术架构)
[![Node.js 22+](https://img.shields.io/badge/Node.js-22%2B-5FA04E?logo=nodedotjs&logoColor=white)](#快速开始)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](#方式一docker-compose)

简体中文 | [English](README.en.md)

面向林场、调查队、科研单位和森林资源管理人员的可运行 Web 应用。系统围绕“正常数据快速通过、明显错误立即拦截、可疑数据明确提示、关键修正必须由人确认”设计，支持单木连续录入、历史对比、实时质检、Excel/CSV 导入、PDF/图片调查表识别、异常集中处理、审核与审计追踪。

> [!NOTE]
> 本仓库中的演示数据、单位名、项目名、人员名与坐标**全部为虚构示例**，不代表任何真实机构、真实样地或真实调查成果。

## 目录

- [界面预览](#界面预览)
- [主要功能](#主要功能)
- [技术架构](#技术架构)
- [环境要求](#环境要求)
- [快速开始](#快速开始)
- [默认演示账号](#默认演示账号)
- [示例数据](#示例数据)
- [测试与质量命令](#测试与质量命令)
- [项目结构](#项目结构)
- [地图底图与第三方服务声明](#地图底图与第三方服务声明)
- [安全与部署说明](#安全与部署说明)
- [路线图](#路线图)
- [参与贡献与社区](#参与贡献与社区)
- [许可证](#许可证)

## 界面预览

以下截图均由本项目实际运行界面截取，图中项目、人员、样地、单木、公式与遥感/无人机记录均为虚构演示数据（截图时在本地额外加载了一组展示用虚构数据，未改动仓库内 `seed.py`）。

<table align="center">
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/03-entry.png" alt="单木连续录入与实时质检" width="100%">
      <br><sub>单木连续录入与实时质检</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/06-plot-map.png" alt="样地二维分布图" width="100%">
      <br><sub>样地二维分布图</sub>
    </td>
  </tr>
</table>

<details>
<summary><strong>更多界面截图（点击展开，共 10 张）</strong></summary>

<br>

<table align="center">
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/01-login.png" alt="登录页" width="100%">
      <br><sub>登录页</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/02-dashboard.png" alt="调查数据质量总览" width="100%">
      <br><sub>调查数据质量总览</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/04-data-ledger.png" alt="单木数据台账" width="100%">
      <br><sub>单木数据台账</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/05-issues.png" alt="异常处理工作台" width="100%">
      <br><sub>异常处理工作台</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/07-formulas.png" alt="材积公式中心" width="100%">
      <br><sub>材积公式中心</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/08-basic-calculations.png" alt="林业基础数据计算" width="100%">
      <br><sub>林业基础数据计算</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="docs/screenshots/09-drone-logs.png" alt="无人机外业记录" width="100%">
      <br><sub>无人机外业记录</sub>
    </td>
    <td align="center" width="50%">
      <img src="docs/screenshots/11-rules.png" alt="质检规则" width="100%">
      <br><sub>质检规则</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="docs/screenshots/12-projects.png" alt="项目与样地" width="62%">
      <br><sub>项目与样地</sub>
    </td>
  </tr>
  <tr>
    <td align="center" colspan="2">
      <img src="docs/screenshots/10-imports.png" alt="Excel / CSV 批量导入" width="62%">
      <br><sub>Excel / CSV 批量导入</sub>
    </td>
  </tr>
</table>

</details>

全部截图文件见 [`docs/screenshots/`](docs/screenshots/)。

## 主要功能

### 数据录入与批量导入

- **单木连续录入页**：输入停顿 300ms 自动校验、行内提示、建议值确认、历次观测对照、自动草稿恢复。
- **基础档案管理**：项目、样地、稳定单木档案与历次观测记录的增删改查。
- **Excel / CSV 批量导入**：字段映射、项目级模板、单位标准化、逐行校验、批量审计与事务提交。
- **PDF / 图片调查表识别**：文本型 PDF 本地表格提取；扫描件 / 照片可配置外部 OCR HTTP 服务（通过 `.env.example` 中的 `FORESTRY_OCR_SERVICE_URL`、`FORESTRY_OCR_SERVICE_API_KEY`、`FORESTRY_OCR_SERVICE_TIMEOUT_SECONDS` 配置）。

### 实时质检与异常处理

- **独立 Validation Engine**：物理 / 必填规则、历史倒退、按实际间隔折算年增长、树种变化、单位 / 小数点建议、安全结构化规则表达式；`ERROR` / `HIGH_RISK` / `WARNING` / `INFO` 四级提示。
- **异常工作台与规则管理**：按风险等级集中复核、批量处理、审核状态流转、修改日志与质量统计。
- **材积公式中心**：版本化管理、安全表达式试算、审批流与匹配计算。

### 林业测算与空间可视化

- **林业基础指标计算**：断面积、林分密度、疏密度、材积估算、树高曲线、覆盖率、造林成活率等。
- **遥感影像与地图**：GeoTIFF / Shapefile 上传叠加、投影换算、样地分布、标点测距测面积、样方网格导出 GeoJSON。
- **无人机外业记录**：航次、机型、传感器、航高 / 速度 / GSD、重叠率、面积、起降坐标，支持 Excel 批量导入。

### 多角色权限与审计

- **认证与会话**：JWT 登录、httpOnly 刷新令牌。
- **角色与项目隔离**：管理员、导师、学生、调查人员、审核人员、林业专家等角色，按角色与项目成员关系隔离数据。
- **审计追踪**：关键修改记录前后值、操作人与原因，支持审计日志查询。

## 技术架构

- 前端：Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router、Axios、Leaflet、Vitest。
- 后端：Python 3.11+、FastAPI、SQLAlchemy 2、Alembic、Pydantic、PyJWT。
- 数据库：生产使用 PostgreSQL 16；测试和本地演示可使用 SQLite。
- 部署：Docker Compose（PostgreSQL、FastAPI、Nginx 静态前端）。
- 组织方式：功能优先的模块化单体；路由、服务、仓储、规则引擎、导入引擎分离。

## 环境要求

- Docker Desktop + Docker Compose（推荐）；或
- Python 3.11+、Node.js 22+、pnpm 11+、PostgreSQL 16（本地开发也可改用 SQLite）。

## 快速开始

推荐优先使用 Docker Compose，无需在本机安装 Python / Node.js；需要本地开发或调试时再使用方式二。

### 开箱即用成品包（Release 附件）

不熟悉源码构建的话，可以直接到 [Releases](https://github.com/sydilicode/foresteye/releases/latest) 下载成品压缩包：

- `foresteye-<version>-bundle.zip`：**开箱即用部署包**（需要本机安装 Docker Desktop）。解压后进入 `foresteye-<version>` 目录，Windows 双击 `start-docker.cmd`，或执行 `docker compose up --build -d`，随后浏览器打开 <http://localhost:5173>，初始账号 `admin` / `Forestry@2026`。包内附 `QUICKSTART.txt` 中文使用说明。
- `foresteye-<version>-frontend-dist.zip`：仅编译后的前端静态文件，适用于自建 Nginx 或已有后端。

推送 `v*` 标签时，[`Release Bundle`](https://github.com/sydilicode/foresteye/actions/workflows/release-bundle.yml) 工作流会自动构建前端、打包上述附件并创建 / 更新对应的 GitHub Release。

### 方式一：Docker Compose

```bash
docker compose up --build
```

启动后访问：

| 入口 | 地址 | 说明 |
| --- | --- | --- |
| 前端界面 | <http://localhost:5173> | 容器内由 Nginx 提供构建后的静态前端，映射到宿主机 5173 端口 |
| API 文档 | <http://localhost:8000/api/docs> | 非 production 环境开放；`FORESTRY_ENVIRONMENT=production` 时默认关闭 |
| 健康检查 | <http://localhost:8000/health> | 存活检查；`/ready` 同时检查数据库连接 |

> [!NOTE]
> 两种启动方式的浏览器访问地址一致：Docker Compose 下 `5173` 端口是 Nginx 静态前端，本地开发下 `5173` 端口是 Vite 开发服务器；API 均由 <http://localhost:8000/api> 提供。
>
> Docker Compose 默认只把 `5173` 与 `8000` 绑定在 `127.0.0.1`（仅本机可访问），校园网、公司内网或公共 Wi-Fi 下的其他设备无法访问；如确需局域网访问，请显式修改 `docker-compose.yml` 的 `ports` 并自行评估风险。

> [!WARNING]
> Compose 中的数据库密码、`FORESTRY_SECRET_KEY` 与默认演示账号仅用于本地演示。系统支持通过同名环境变量或项目根目录 `.env` 覆盖 `FORESTRY_SECRET_KEY`、`FORESTRY_DB_PASSWORD`、`FORESTRY_DEMO_PASSWORD`、`FORESTRY_SEED_DEMO`；正式部署前必须全部替换并关闭演示数据自动写入（设置 `FORESTRY_SEED_DEMO=false` 或不设置）。

### 方式二：本地开发

<details>
<summary><strong>macOS / Linux（bash / zsh）</strong></summary>

<br>

```bash
# 1. 安装后端依赖
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt

# 2. 配置环境变量（按需修改数据库连接）
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env

# 3. 数据库迁移与演示数据
cd backend
../.venv/bin/alembic upgrade head
../.venv/bin/python -m app.seed
../.venv/bin/python -m uvicorn app.main:app --reload

# 4. 前端（新终端）
cd frontend
pnpm install
pnpm dev
```

</details>

<details>
<summary><strong>Windows（PowerShell）</strong></summary>

<br>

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

</details>

本地开发启动后同样访问 <http://localhost:5173>（Vite 开发服务器）与 <http://localhost:8000/api/docs>。Windows 下也可以先完成上面第 1、2、4 步的依赖安装，然后双击 `启动智林经纬.cmd` 一键启动（`停止智林经纬.cmd` 停止；`创建桌面图标.cmd` 重建桌面快捷方式）。

> [!TIP]
> - `backend/.env.example` 默认连接 PostgreSQL；如暂无 PostgreSQL，可把 `backend/.env` 中的 `FORESTRY_DATABASE_URL` 改为 `sqlite+pysqlite:///./data/forestry.db` 用于本地演示。
> - `frontend/.env` 中的 `VITE_API_BASE_URL` 建议与浏览器访问的主机名保持一致（统一使用 `localhost` 或 `127.0.0.1`），并与 `backend/.env` 的 `FORESTRY_CORS_ORIGINS` 对应，避免跨域或刷新令牌 Cookie 不生效。
> - 外部 OCR 服务在 `backend/.env` 中配置：`FORESTRY_OCR_SERVICE_URL`、`FORESTRY_OCR_SERVICE_API_KEY`、`FORESTRY_OCR_SERVICE_TIMEOUT_SECONDS`（默认 `60`）。

## 默认演示账号

所有账号密码均为 `Forestry@2026`（**仅用于本地演示，公开部署前请修改或删除**）。执行 `python -m app.seed` 时可通过环境变量 `FORESTRY_DEMO_PASSWORD` 覆盖初始口令：

| 用户名 | 角色 | 核心权限 / 推荐体验场景 |
| --- | --- | --- |
| `admin` | 系统管理员 | 全部项目与审计日志；可管理质检规则、材积公式并审核记录。推荐先看质量总览、异常工作台与规则 / 公式管理 |
| `tutor` | 导师 | 可查看全部项目与审计日志。推荐体验导师视角的项目总览与审计追踪 |
| `student` | 学生 | 仅能看到自己参与的项目（`DEMO-2025`、`DEMO-2026`）。推荐体验受限视图与单木连续录入 |
| `surveyor` | 调查人员 | 仅参与项目（`DEMO-2025`）的数据录入。推荐体验现场连续录入、草稿提交与批量导入 |
| `reviewer` | 审核人员 | 全部项目、异常复核与记录审核、审计日志。推荐体验异常工作台批量处理与审核流转 |
| `expert` | 林业专家 | 全部项目；质检规则与材积公式的创建 / 审批。推荐体验规则配置与公式审批流 |

`backend/app/seed.py` 会自动创建两个虚构演示项目（`DEMO-2025` 与 `DEMO-2026`）及对应样地、单木和观测记录。

## 示例数据

`sample-data/` 提供虚构的导入模板示例，可直接用于体验 Excel/CSV 导入流程：

- `single-tree-observations.csv`
- `single-tree-observations.xlsx`

## 测试与质量命令

<details>
<summary><strong>macOS / Linux（bash / zsh）</strong></summary>

<br>

```bash
# 后端（在仓库根目录执行）
cd backend
../.venv/bin/python -m ruff check app tests
../.venv/bin/python -m pytest --cov=app --cov-fail-under=80

# 前端
cd ../frontend
pnpm typecheck
pnpm test
pnpm lint
pnpm build
```

</details>

<details>
<summary><strong>Windows（PowerShell）</strong></summary>

<br>

```powershell
# 后端（在仓库根目录执行）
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

</details>

以上命令与 CI（`.github/workflows/ci.yml`）保持一致：后端执行 `ruff` 与 `pytest`（覆盖率阈值 80%），前端执行 `typecheck`、`vitest`、`eslint` 与 `build`。

## 项目结构

```text
.github/                    CI、依赖更新与 Issue / PR 模板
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
docs/screenshots/          中英文 README 使用的界面截图
sample-data/               虚构的导入模板示例
```

## 地图底图与第三方服务声明

- 遥感影像页的底图使用 **Esri World Imagery / World Street Map / World Topo Map** 与 **OpenStreetMap** 的公开瓦片服务，由浏览器直接请求官方服务；本仓库**不包含**任何底图瓦片、代理或缓存逻辑。
- 使用上述底图须遵守各自服务条款与署名要求；Esri、OpenStreetMap 等名称与标识归其各自权利人所有。
- 公开或生产部署时，建议替换为自建瓦片服务或已获得正式授权的底图服务（例如商用地图服务或政务地图服务），并保留完整署名。
- OCR、地图底图等外部服务均为可配置项，本仓库不附带任何第三方服务的密钥或账号。

## 安全与部署说明

> [!WARNING]
> 本项目默认配置面向本地演示，**请勿直接暴露到公网**。公开部署前请逐条核对以下事项：
>
> - 请勿将 `.env`、数据库文件（`*.db` / `*.sqlite*`）、上传目录（`backend/data/`）提交到版本库。
> - 生产环境必须替换 `FORESTRY_SECRET_KEY` 与数据库口令，开启 HTTPS、CORS 白名单、备份与日志监控。
> - 演示账号与默认密码仅用于本地体验，公开部署前请修改。Docker 容器仅在 `FORESTRY_SEED_DEMO=true` 时写入演示数据；`docker-compose.yml` 默认开启，正式部署请移除或设为 `false`。演示初始口令可在 seed 时通过 `FORESTRY_DEMO_PASSWORD` 覆盖。
> - 设置 `FORESTRY_ENVIRONMENT=production` 后，`/api/docs` 与 `/api/openapi.json` 默认关闭；确需开放可显式设置 `FORESTRY_DOCS_ENABLED=true`。
> - Docker Compose 默认只把 `5173` 与 `8000` 绑定在 `127.0.0.1`，不会暴露到局域网；对外提供服务应通过反向代理与 HTTPS，不要直接把端口改为 `0.0.0.0` 暴露在公共网络。
> - 登出接口会将刷新令牌的 `jti` 写入数据库 `revoked_tokens` 表并拒绝再次使用（多进程部署共享同一数据库时同样生效）；访问令牌默认有效期 30 分钟，登出后不会立即失效。
> - 登录限流为单进程内存实现（已做过期键清理），多进程或多实例部署请在网关 / 反向代理层补充限流。
> - 系统不内置任何未经确认的林业材积公式；正式计算前应由专业人员依据受控来源配置并批准。
> - 超大文件导入当前为请求内同步处理，大批量场景建议接入队列与对象存储。

## 路线图

- 大批量导入与识别改为异步任务队列 + 对象存储，避免请求内同步处理。
- OCR 识别任务队列化与更多调查表格式适配。
- 登录限流迁移到 Redis 等共享存储，支持多实例水平扩展；刷新令牌黑名单增加定期清理任务。
- 更多坐标系统与样地成果导出模板。
- 持续改进无障碍与移动端外业录入体验。

欢迎在 Issue 区讨论或直接提交 PR，具体流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 参与贡献与社区

- 贡献指南：[CONTRIBUTING.md](CONTRIBUTING.md)
- 行为准则：[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)
- 安全策略与漏洞报告：[SECURITY.md](SECURITY.md)
- 问题反馈与功能建议：使用仓库 Issue 模板
- 可选本地检查：`pip install pre-commit && pre-commit install`

## 许可证

本项目采用 [MIT License](LICENSE) 开源。
