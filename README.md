# AI 研报观点分析 · 期货市场走势看板

从期货研报中抽取结构化观点，按品种/日期聚合成一致性预期指数，并通过前端看板展示 KPI、当日观点、历史趋势和品种排行。

## 效果展示

![看板页面](页面图片.png)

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

## 项目文档

| 文档                                            | 内容                                   |
| ----------------------------------------------- | -------------------------------------- |
| [01\_技术方案与分工](docs/01_技术方案与分工.md) | 技术栈、系统架构、代码结构、分工与协作 |
| [02\_数据库设计](docs/02_数据库设计.md)         | 表结构、字段口径、索引                 |
| [03_API 接口说明](docs/03_API接口说明.md)       | `/api/v1` 全部接口定义                 |
| [04\_测试说明](docs/04_测试说明.md)             | 测试用例与结果                         |
| [05\_观点交付格式](docs/05_观点交付格式.md)     | 观点 JSON 入库契约                     |
| [06_AI 接口说明](docs/06_AI接口说明.md)         | 企业 AI 接口调用约定                   |
| [07\_标准化数据字典](docs/07_标准化数据字典.md) | 标准化 JSON 字段定义                   |
| [08\_数据交付说明](docs/08_数据交付说明.md)     | 数据集目录、读取与对接                 |
| [09\_数据质量验收](docs/09_数据质量验收.md)     | 数据处理流程与质量检查                 |
| [10\_分工与技术栈](docs/10_分工与技术栈.md)     | 任务书级方案与排期                     |
| [11\_后端分工与契约](docs/11_后端分工与契约.md) | 后端三人分工与接口契约                 |
| [12\_开发完成记录](docs/12_开发完成记录.md)     | 后端开发台账                           |
