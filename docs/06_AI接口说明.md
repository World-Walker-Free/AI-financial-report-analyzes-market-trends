# AI 接口说明文档

## 接口地址

POST https://swarm.wenhua.com.cn/aiservice/api/ShiXi/GetContent

## 请求参数

```json
{
    "content": "翻译一下： hello world!"
}
```

## 响应数据结构

```json
// 仅列出需要解析的字段
{
    "choices": [
        {
            "delta": {
                "content": "你好" // 返回的答案内容
            },
            "finish_reason": null // 结束原因，"stop"表示结束
        }
    ]
}
```

## 补充说明

- 接口采用流式响应(SSE)，请确保客户端正确处理分块数据
- 数据是否返回完全通过 finish_reason 是否为 "stop" 来判断
