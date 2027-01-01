# AGENTS.md — 给 AI 协作者的使用说明

本仓库是对 [banto6/haier](https://github.com/banto6/haier)（Apache-2.0）的二次开发。
任何 AI/自动化工具在阅读或修改本仓库前，请先看这里和 `docs/PROTOCOL.md`。

## 仓库结构

```
custom_components/haier/     集成源码（入口 __init__.py）
  core/attribute.py          设备属性 → HA 实体（含程序 Select 的生成）
  core/client.py             海尔云端接口与签名
  core/device_gateway.py     网关 WebSocket 与批量命令
  select.py                  各种 Select 实体（程序选择、启动/暂停等）
docs/PROTOCOL.md             协议实测笔记（改代码前必读）
examples/scripts.yaml        洗衣机/干衣机启动脚本示例
NOTICE / LICENSE             许可与署名（Apache-2.0，必须保留）
```

## 修改前的硬性约束

1. **不要提交任何凭据/账号/令牌/内网 IP/真实设备 ID/SSH 指纹**。
2. **不要删除或修改 `LICENSE`、`NOTICE`、README 中的原作者署名**。
3. 保持 `domain` 为 `haier`（否则用户配置项与实体 ID 会全部失效）。
4. 修改协议行为前，先读 `docs/PROTOCOL.md`；不要重新引入 `targetLaundryProcedure` 启动。
5. 程序编号必须从设备 `valueRange` 动态解析，不要硬编码到某台设备。

## 如何安全地测试

- 优先只读：读取传感器/属性，不启动设备。
- 需要启动时：先 `onOffStatus=true`，确认 `cyclePhase` 为待机，再写程序、回读校验、最后 `runningMode=1`。
- 启动后 10–20 秒内检查 `cyclePhase` 是否符合预期，异常立即 `onOffStatus=false` 停止。
- 干衣机测试会加热，空桶不建议长时间运行。

## 常见改动入口

| 需求 | 改动位置 |
|---|---|
| 新增/隐藏某型号程序 | `select.py`（`HaierSelect.__init__`）或 `core/attribute.py` 的 `_control_attrs` |
| 新增服务 | `__init__.py` 的 `async_setup_entry` 中注册 |
| 调整启动流程 | `select.py::_async_start_program` 或 `haier.start_program` 服务 |
| 增加日志观测点 | `entity.py` / `core/device_gateway.py` 的 `_trace_debug` / `_LOGGER` |

## 提交前检查

- [ ] `python -m py_compile` 通过（或 HA 启动无 import 错误）
- [ ] 没有个人数据（用 `grep` 搜索内网 IP、设备 ID、token）
- [ ] 变更已写入 `CHANGELOG.md`
- [ ] 涉及协议的行为已更新 `docs/PROTOCOL.md`
