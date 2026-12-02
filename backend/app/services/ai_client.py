"""企业 AI 接口客户端：SSE 流式解析、超时、重试。

接口契约（docs/06_AI接口说明.md）：
- POST {AI_BASE_URL}  body: {"content": "<prompt>"}
- 响应为 SSE：data: {json}
- JSON 字段：choices[0].delta.content / choices[0].finish_reason
- finish_reason == "stop" 表示结束

调用参数：超时 60s、失败重试 2 次、并发 3–5（由调用方控制并发）。
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Optional

import httpx

DEFAULT_BASE_URL = (
    os.getenv("AI_BASE_URL")
    or "https://swarm.wenhua.com.cn/aiservice/api/ShiXi/GetContent"
)
DEFAULT_TIMEOUT = float(os.getenv("AI_TIMEOUT_SECONDS", "60"))
DEFAULT_RETRIES = int(os.getenv("AI_RETRIES", "2"))


class AIClientError(Exception):
    """AI 接口调用失败。"""


class AIResponseIncomplete(AIClientError):
    """响应未收到 finish_reason=stop。"""


class AIJSONParseError(AIClientError):
    """响应内容不是合法 JSON / 无法提取 JSON。"""


@dataclass
class AIResult:
    """一次成功调用的结果。"""

    content: str
    finish_reason: Optional[str]
    elapsed_ms: int
    retries_used: int


def _extract_sse_json(line: str) -> Optional[dict]:
    """从单行 SSE data 中解析 JSON；非 data 行返回 None。"""

    line = line.strip()
    if not line.startswith("data:"):
        return None
    payload = line[5:].strip()
    if not payload or payload == "[DONE]":
        return None
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        return None


def _accumulate_content(chunks: list[dict]) -> tuple[str, Optional[str]]:
    """拼接 delta.content，返回 (全文, finish_reason)。"""

    parts: list[str] = []
    finish_reason: Optional[str] = None
    for item in chunks:
        choices = item.get("choices") or []
        if not choices:
            continue
        choice = choices[0] or {}
        delta = choice.get("delta") or {}
        content = delta.get("content")
        if isinstance(content, str) and content:
            parts.append(content)
        # 兼容非流式 content 字段
        if not content:
            msg = choice.get("message") or {}
            c2 = msg.get("content")
            if isinstance(c2, str) and c2:
                parts.append(c2)
        fr = choice.get("finish_reason")
        if fr:
            finish_reason = fr
    return "".join(parts), finish_reason


def chat_complete(
    prompt: str,
    *,
    base_url: Optional[str] = None,
    timeout: Optional[float] = None,
    retries: Optional[int] = None,
) -> AIResult:
    """同步调用企业 AI 接口并返回完整文本。

    Raises:
        AIClientError: 网络/HTTP 失败且重试耗尽
        AIResponseIncomplete: 未观察到 finish_reason=stop
    """

    url = base_url or DEFAULT_BASE_URL
    timeout_s = DEFAULT_TIMEOUT if timeout is None else timeout
    max_retries = DEFAULT_RETRIES if retries is None else retries

    if not prompt or not str(prompt).strip():
        raise AIClientError("prompt 为空")

    last_error: Optional[Exception] = None
    start = time.perf_counter()

    for attempt in range(max_retries + 1):
        try:
            content_parts: list[str] = []
            finish_reason: Optional[str] = None

            with httpx.Client(timeout=httpx.Timeout(timeout_s, connect=15.0)) as client:
                with client.stream(
                    "POST",
                    url,
                    json={"content": prompt},
                    headers={"Accept": "text/event-stream, application/json"},
                ) as response:
                    if response.status_code >= 400:
                        body = response.read().decode("utf-8", errors="replace")[:300]
                        raise AIClientError(
                            f"HTTP {response.status_code}: {body}"
                        )

                    buffer = ""
                    for raw in response.iter_lines():
                        if raw is None:
                            continue
                        if isinstance(raw, bytes):
                            line = raw.decode("utf-8", errors="replace")
                        else:
                            line = raw
                        buffer += line + "\n"
                        # 按空行拆 SSE 事件
                        if "\n\n" not in buffer:
                            continue
                        events, buffer = buffer.split("\n\n", 1)
                        for event_line in events.splitlines():
                            data = _extract_sse_json(event_line)
                            if data is None:
                                continue
                            choices = data.get("choices") or []
                            if not choices:
                                continue
                            choice = choices[0] or {}
                            delta = choice.get("delta") or {}
                            c = delta.get("content")
                            if isinstance(c, str) and c:
                                content_parts.append(c)
                            msg = choice.get("message") or {}
                            c2 = msg.get("content")
                            if isinstance(c2, str) and c2 and not c:
                                content_parts.append(c2)
                            fr = choice.get("finish_reason")
                            if fr:
                                finish_reason = fr

                    # 尾部残留事件
                    if buffer.strip():
                        for event_line in buffer.splitlines():
                            data = _extract_sse_json(event_line)
                            if not data:
                                continue
                            choices = data.get("choices") or []
                            if not choices:
                                continue
                            choice = choices[0] or {}
                            delta = choice.get("delta") or {}
                            c = delta.get("content")
                            if isinstance(c, str) and c:
                                content_parts.append(c)
                            fr = choice.get("finish_reason")
                            if fr:
                                finish_reason = fr

            content = "".join(content_parts).strip()
            elapsed_ms = int((time.perf_counter() - start) * 1000)

            if finish_reason != "stop":
                # 内容为空也视为不完整
                raise AIResponseIncomplete(
                    f"finish_reason={finish_reason!r}, content_len={len(content)}"
                )
            if not content:
                raise AIResponseIncomplete("content 为空")

            return AIResult(
                content=content,
                finish_reason=finish_reason,
                elapsed_ms=elapsed_ms,
                retries_used=attempt,
            )

        except (httpx.TimeoutException, httpx.TransportError, AIClientError,
                AIResponseIncomplete) as exc:
            last_error = exc
            if attempt < max_retries:
                # 简单退避
                time.sleep(min(2.0, 0.5 * (attempt + 1)))
                continue
            break

    if isinstance(last_error, (AIClientError, AIResponseIncomplete)):
        raise last_error
    raise AIClientError(f"AI 调用失败: {last_error}")


def extract_json_payload(text: str) -> dict:
    """从模型回复中提取 JSON 对象。

    支持：
    - 纯 JSON
    - ```json ... ``` 代码块
    - 前后夹杂说明文字
    """

    if not text or not text.strip():
        raise AIJSONParseError("内容为空")

    raw = text.strip()

    # 代码块
    if "```" in raw:
        parts = raw.split("```")
        for part in parts:
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if part.startswith("{") and part.endswith("}"):
                try:
                    return json.loads(part)
                except json.JSONDecodeError as exc:
                    raise AIJSONParseError(str(exc)) from exc

    # 直接解析
    if raw.startswith("{") and raw.endswith("}"):
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise AIJSONParseError(str(exc)) from exc

    # 截取首个 {...}
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start: end + 1])
        except json.JSONDecodeError as exc:
            raise AIJSONParseError(str(exc)) from exc

    raise AIJSONParseError("未找到 JSON 对象")
