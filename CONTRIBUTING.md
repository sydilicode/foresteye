# 参与贡献

感谢愿意改进智林经纬（ForestEye）。无论是缺陷反馈、文档修正、测试补充还是功能实现，都欢迎。

## 开始之前

- 提交 Issue 前请先搜索是否已有相同问题；反馈缺陷请使用仓库的 Issue 模板。
- 安全漏洞**不要**公开提 Issue，请按 [SECURITY.md](SECURITY.md) 私下报告。
- 涉及真实单位、项目、人员、坐标或调查成果的数据**禁止**提交到仓库；演示与测试数据必须为虚构。
- 涉及林业材积公式、质检阈值等专业规则时，请注明可公开引用的规范、文献或标准来源。

## 本地开发

环境要求：Python 3.11+、Node.js 22+、pnpm 11+；或使用 Docker Desktop。

```bash
# 后端
cd backend
python -m venv ../.venv
../.venv/Scripts/python -m pip install -r requirements.txt   # Linux/macOS 用 ../.venv/bin/python
cp .env.example .env                                          # Windows 用 Copy-Item
../.venv/Scripts/alembic upgrade head
../.venv/Scripts/python -m app.seed
../.venv/Scripts/python -m uvicorn app.main:app --reload

# 前端（另开终端）
cd frontend
pnpm install
pnpm dev
```

浏览器打开 <http://localhost:5173>，默认演示账号 `admin`，口令默认为 `Forestry@2026`（可通过 `FORESTRY_DEMO_PASSWORD` 覆盖）。

## 修改代码

- 后端遵循 `backend/pyproject.toml` 中的 ruff 规则（行宽 110，`E/F/I/UP/B`）。
- 前端使用 TypeScript + Vue 3 组合式 API + Pinia，风格与现有 `frontend/src` 保持一致。
- 新增或修改接口、校验规则、导入/计算公式时，请同步补充 `backend/tests/` 下的测试。
- 涉及环境变量、默认口令、部署方式的改动，请同步更新 `.env.example` 与 `README.md`。
- 可选：安装 `pre-commit`（`pip install pre-commit && pre-commit install`）在提交前自动执行检查。

## 提交与 PR

1. 从 `main` 拉出分支，例如 `fix/import-empty-row`、`feat/plot-export`。
2. 提交信息建议使用 `feat:`、`fix:`、`docs:`、`test:`、`refactor:`、`chore:` 前缀，简要说明动机。
3. 提交 PR 前请在本地跑完质量命令：

   ```bash
   # 后端
   cd backend
   ruff check app tests
   pytest --cov=app --cov-fail-under=80

   # 前端
   cd frontend
   pnpm typecheck && pnpm test && pnpm lint && pnpm build
   ```

4. 按 PR 模板填写改动说明与自查清单，CI 全部通过后再合并。

## 行为准则

参与本项目即表示同意遵守 [行为准则](CODE_OF_CONDUCT.md)。
