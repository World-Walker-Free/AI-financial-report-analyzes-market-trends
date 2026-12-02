# AI 研报观点分析 · 期货市场走势看板

从期货研报中抽取结构化观点，按品种/日期聚合成一致性预期指数，并通过前端看板展示 KPI、当日观点、历史趋势和品种排行。

## 效果展示

![看板页面](docs/images/dashboard.png)

## 技术栈

- 后端：Python 3.13 + FastAPI + SQLAlchemy 2 + MySQL 8（`pymysql`）
- 前端：Vue 2.7 + Vue CLI 5 + Axios + ECharts 6
- 数据：本地标准化数据集（HTML/PDF 原文 + 解析 JSON），MySQL `project_8`

## 目录

```
backend/     FastAPI 应用、API、服务层、数据导入脚本、测试
frontend/    Vue 看板（api / mock / planb 三种数据源）
sql/         建表与初始化脚本
docs/        需求分析、设计、接口约定等文档
data/        品种别名等小数据
```

## 本地运行

### 1. 数据库

用 Navicat 或命令行创建 `project_8` 库，然后执行：

```bash
mysql -u<user> -p < sql/01_create_tables_in_db.sql
mysql -u<user> -p project_8 < sql/02_init_data.sql
```

### 2. 配置环境变量

复制示例文件，按需填写账号密码（这两个文件都已被 `.gitignore` 忽略）：

```bash
cp .env.example .env
cp frontend/.env.example frontend/.env.local
```

`.env` 关键项：

```
DATABASE_URL=mysql+pymysql://<user>:<password>@127.0.0.1:3306/project_8?charset=utf8mb4
REPORT_DATA_ROOT=/path/to/data      # 原始 HTML/PDF 研报所在目录
ENABLE_AI_FALLBACK=0                # 演示时可关闭 AI 兜底
```

`frontend/.env.local` 关键项：

```
VUE_APP_DATA_SOURCE=api             # api / mock / planb
VUE_APP_API_TARGET=http://127.0.0.1:8000
VUE_APP_DEV_PORT=8081
```

### 3. 启动

```bash
cd backend && pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend && npm install
npm run serve
```

打开 http://localhost:8081/ 。后端健康检查：http://127.0.0.1:8000/health 。

### 测试

```bash
cd backend && python -m pytest -q
```

## 原文溯源

`t_report.file_path` 存的是标准化 JSON 文件名（如 `xxx__html.json`），原始 HTML/PDF 位于 `REPORT_DATA_ROOT/YYYYMMDD/`。
接口 `/api/v1/reports/{id}/source` 会按文件名找出对应原文并以内联方式返回；前端「研报库 → 查看原文」直接使用该地址。本地运行修改.env 文件的 REPORT_DATA_ROOT

## 联调修改

- 修复前端 `/api` 代理误剥前缀导致所有接口 404。
- 修复看板漏调 `/views`、重复调用 `/ranking` 导致机构观点为空。
- 历史接口始终返回最近 `limit` 个交易日，趋势图与表格口径一致。
- 后端显式加载项目根目录 `.env`，新增 `python-dotenv` 依赖。
- 看空排行数值标签移到右侧，不再与品种名重叠。
- 历史表格增加内部滚动、表头吸顶。
- 精简 KPI 说明小字，移除底部日期区间/免责声明和顶部「更新于」。
- 新增研报原文查看接口，前端「查看原文」与研报库保留并可用。
- 移除顶部品牌区，精简代码注释，删除未使用的占位文件。
- 前端构建无警告。
- 文档中的数据库密码已脱敏。
