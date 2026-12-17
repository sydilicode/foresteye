# Changelog

## 未发布

- 安全依赖升级：后端升级 FastAPI、uvicorn、SQLAlchemy、alembic、pydantic-settings、PyJWT、bcrypt、python-multipart、pypdf、pytest 等至已修复版本；前端升级 Vite 至 7.3.8、Vitest / coverage 至 5.1.2（移除存在告警的 tinypool 传递依赖），并通过 pnpm overrides 将 cross-spawn、qs、semver、terser 固定至修复版本。
- 前端 `dev` 脚本默认监听 `127.0.0.1`（不再默认暴露到局域网），与 Windows 启动脚本保持一致。
- `docker-compose.yml` 的 `5173` / `8000` 端口改为仅绑定 `127.0.0.1`，避免在校园网、公司内网或公共 Wi-Fi 下被同网段设备访问；数据库口令、密钥、演示口令改为支持通过环境变量 / 根目录 `.env` 覆盖。
- 新增 `revoked_tokens` 表（迁移 `c3d4e5f6a7b8`）：刷新令牌携带 `jti`，`/api/auth/logout` 在服务端吊销刷新令牌，`/api/auth/refresh` 会拒绝已吊销令牌，登出时顺带清理过期记录。
- `.gitignore` 新增 `*.pem`、`*.key`、`*.crt`、`*.p12`、`*.pfx`、`*.csr`，避免误提交本地证书或私钥。

## 1.0.0 - 2026-12-16

首个公开开源版本（基于内部 0.9.0 精简与清理）。

- 移除全部真实单位、真实项目、真实人员与实测数据，演示数据改为虚构示例（`backend/app/seed.py`）。
- 新增 `sample-data/` 虚构示例文件（单木观测 CSV / XLSX 模板）。
- 地图底图合规调整：移除 Google / Bing 瓦片，移除后端 OSM 瓦片代理与磁盘缓存；仅保留带署名的 Esri 与 OpenStreetMap 底图，由浏览器直连官方服务。
- 移除 `docs/`、旧示例数据、实测测试文件、使用说明文档与历史数据库/上传件。
- 补充 MIT 许可证、开源 `.gitignore`、底图与第三方服务声明。
- 登录页不再预填口令；演示账号初始口令支持 `FORESTRY_DEMO_PASSWORD` 覆盖。
- 容器启动时仅在 `FORESTRY_SEED_DEMO=true` 时写入演示数据；`FORESTRY_ENVIRONMENT=production` 时默认关闭 `/api/docs` 与 `/api/openapi.json`。
- 登录限流窗口增加过期键清理，避免长时间运行内存持续增长。
- 新增 GitHub Actions CI、Dependabot、pre-commit 配置、`.dockerignore`、`.editorconfig`、`.gitattributes` 及贡献指南 / 行为准则 / 安全策略 / issue 与 PR 模板。
- 版本号统一为 1.0.0，补充英文 README 与路线图。
- 新增 `docs/screenshots/` 实际运行界面截图，并在中英文 README 中展示。
- 优化中英文 README：补齐技术栈徽章、提醒块与目录；界面预览改为定宽 HTML 表格并按纵横比配对（其余收入折叠块）；本地开发 / 测试命令拆分为 macOS / Linux 与 Windows 折叠块；功能按业务闭环分组；演示账号表补充权限与体验引导；统一 `Shapefile`、`Issue` 等专有名词大小写。
- 新增 `Release Bundle` 工作流：推送 `v*` 标签时自动构建前端并打包开箱即用部署包 `foresteye-<version>-bundle.zip`（含 `docker-compose.yml`、前后端源码、示例数据与 `start-docker.cmd` / `stop-docker.cmd` / `QUICKSTART.txt`）及纯静态前端包 `foresteye-<version>-frontend-dist.zip`，自动创建 / 更新 GitHub Release 并附带更新日志。

## 0.9.0 及更早

内部开发版本（未随本仓库发布），主要能力包括：单木录入与历史对比、四级实时质检引擎、Excel/CSV 导入、PDF/图片识别适配、异常工作台与审核流转、材积公式中心、基础林业指标计算、遥感影像叠加与无人机外业记录。
