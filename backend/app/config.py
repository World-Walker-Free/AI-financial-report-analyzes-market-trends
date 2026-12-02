"""环境配置：从环境变量 / 项目根目录 .env 读取，本地默认 SQLite。"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 显式加载项目根目录的 .env，避免从 backend/ 启动时找不到文件
ROOT_ENV = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=ROOT_ENV, override=False)

# 本地开发默认 SQLite（零配置）；连接本地 MySQL 时在根目录 .env 中配置，例如：
# DATABASE_URL=mysql+pymysql://user:password@127.0.0.1:3306/project_8?charset=utf8mb4
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./app.db")

# 前端联调地址
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")

# 一致性预期指数只统计置信度 >= 该值的观点
CONFIDENCE_THRESHOLD = float(os.getenv("CONFIDENCE_THRESHOLD", "0.6"))

# 企业 AI 接口（SSE），详见 docs/AI 接口说明文档.md
AI_BASE_URL = os.getenv(
    "AI_BASE_URL",
    "https://swarm.wenhua.com.cn/aiservice/api/ShiXi/GetContent",
)
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "60"))
AI_RETRIES = int(os.getenv("AI_RETRIES", "2"))

# 规则抽取达到该置信度则跳过 AI；ENABLE_AI_FALLBACK=0 可关闭 AI 兜底
RULE_MIN_CONFIDENCE = float(os.getenv("RULE_MIN_CONFIDENCE", "0.75"))
ENABLE_AI_FALLBACK = os.getenv("ENABLE_AI_FALLBACK", "1") not in (
    "0", "false", "False",
)
PROMPT_MAX_CHARS = int(os.getenv("PROMPT_MAX_CHARS", "6000"))

# 研报原文根目录：默认取仓库同级的 data/，可用 REPORT_DATA_ROOT 覆盖
PROJECT_ROOT = Path(__file__).resolve().parents[2]
REPORT_DATA_ROOT = os.getenv("REPORT_DATA_ROOT") or str(PROJECT_ROOT.parent / "data")
if not Path(REPORT_DATA_ROOT).exists():
    REPORT_DATA_ROOT = str(PROJECT_ROOT / "data")

APP_NAME = "AI 期货研报观点分析"
API_PREFIX = "/api/v1"
