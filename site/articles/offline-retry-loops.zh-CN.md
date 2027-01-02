# 离线识别编程 Agent 的重复失败

## 什么算重复失败

同一个模型在同一个解析任务中两次漏掉必填字段，第一次修改没有产生进展。为两次错误使用相同的简短标识，避免把请求正文写进记录。

## 从终端试跑

```
printf '%s\n' '[{"task":"parse","scope":"dev","model":"a","fingerprint":"missing","kind":"reasoning_error","progress":false},{"task":"parse","scope":"dev","model":"a","fingerprint":"missing","kind":"reasoning_error","progress":false}]' | qiming reforge route - a b --threshold 2
```

这里的 `a` 和 `b` 是示例名称。预期 `next_model` 为 `b`。炼峰只返回建议，不调用模型，也不修改账号或权限。

## 做一次反向检查

将第二个 `progress` 改成 `true` 再运行，切换建议应消失。权限不足或输入缺项要分别处理，不应标成推理失败。
