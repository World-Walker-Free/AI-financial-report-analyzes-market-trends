"""环境配置：全部从环境变量读取，本地默认 SQLite。"""
import os

# 本地开发默认 SQLite（零配置）；上线改成 MySQL，例如：
# mysql+pymysql://nailong:woshinailong@10.5.106.226:3306/project_8?charset=utf8mb4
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

APP_NAME = "AI 期货研报观点分析"
API_PREFIX = "/api/v1"
