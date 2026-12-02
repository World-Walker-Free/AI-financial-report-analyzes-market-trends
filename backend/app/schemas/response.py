"""统一响应结构：{code, msg, data}，可附加顶层字段（如 date）。"""


def ok(data, msg: str = "success", **extra):
    payload = {"code": 0, "msg": msg, "data": data}
    payload.update(extra)
    return payload


def fail(msg: str, code: int = 1):
    return {"code": code, "msg": msg, "data": None}
