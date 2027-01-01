# 海尔云端 / 网关协议笔记（实测）

> 本文记录的是 2027-01 在一台海尔洗烘设备上的实测结论，供二次开发和 AI 排障使用。
> 不同型号/固件可能存在差异，请以实际设备回读为准。

## 1. 云端接口（只读为主）

| 用途 | 地址 |
|---|---|
| 刷新令牌 | `https://zj.haier.net/api-gw/oauthserver/account/v1/refreshToken` |
| 用户信息 | `https://account-api.haier.net/v2/haier/userinfo` |
| 设备列表 | `https://uws.haier.net/uds/v1/protected/deviceinfos` |
| 数字模型 | `https://uws.haier.net/shadow/v1/devdigitalmodels` |
| 网关分配 | `https://uws.haier.net/gmsWS/wsag/assign` |

通用请求头：

```
accessToken, appId, appKey, clientId, sequenceId, timestamp, timezone(+8), language(zh-CN)
sign = sha256(path + body(去空白) + appId + appKey + timestamp)
```

## 2. 控制通道

设备控制走网关 WebSocket（由 `wsag/assign` 返回的 `agAddr`），消息格式：

```json
{
  "agClientId": "...",
  "topic": "BatchCmdReq",
  "content": {
    "trace": "...",
    "sn": "...",
    "data": [
      {"sn":"...","index":0,"delaySeconds":0,"subSn":"...:0",
       "deviceId":"<deviceId>","cmdArgs":{"onOffStatus":true}}
    ]
  }
}
```

`data` 支持一次下发多条命令（批量）。

## 3. 程序控制（关键）

| 字段 | 含义 | 实测行为 |
|---|---|---|
| `unifiedProgramSettings` | 统一程序设定（真正的程序） | 模型标记 `writable=false`，但**实际可写**；仅在设备开机待机时生效 |
| `runningMode` | 运行状态（1 启动 / 2 暂停） | 可写 `1` 启动当前已设程序 |
| `targetLaundryProcedure` | 程序存储位置（槽位） | **不要用它启动**：会加载该槽位残留的旧程序，表现为“设了别的程序却直接脱水” |
| `unifiedClothingMaterial` | 衣物材质 | 不是程序；老脚本误当程序用 |
| `cloudProgSrc` / `cloudProgId` | 云端程序来源/编号 | App 启动时会用；网关侧写这两个通常不会生效（需云端推送） |
| `onOffStatus` | 开关机 | 关机时其他属性命令全部被忽略 |
| `startProgram` | 收到组命令是否启动 | 实测设 `false` 也拦不住启动 |

推荐启动序列：

1. `{"onOffStatus": true}` 开机
2. 等待 `cyclePhase` 进入待机
3. `{"unifiedProgramSettings": "<程序编号>"}`
4. 回读 `sensor.*_unifiedprogramsettings` 校验
5. `{"runningMode": "1"}` 启动

## 4. 程序编号（同一账号下的常见映射）

洗衣机：1 棉麻、2 化纤、3 羽绒、6 衬衣、8 轻柔、10 羊毛、11 牛仔、14 内衣、15 速洗、17 大物、19 摇篮柔洗、20 爱婴洗、21 即时洗、27 漂+脱、28 单脱水、40 顽渍洗、45 在线洗、52 冲锋衣、56 一键智洗、61 除菌螨、86 混合。

干衣机：1 棉麻、2 化纤、3 羽绒、5 混合、6 衬衣、7 童装、8 超柔、10 羊毛、11 牛仔、12 空气洗、14 内衣、15 速烘、17 大物、18 运动服、22 丝绸、26 毛巾、30 除毛洗（部分型号不支持）、31 床单（部分型号不支持）、32 户外、33 夜间烘、34 静筒烘、43 定时烘、45 在线烘、52 冲锋衣、54 绒毯、56 一键智烘、58 浴巾、74 校服、79 家纺、118 除菌螨、130 暖衣、131 晒被。

> 编号以设备自身的 `valueRange.dataList` 为准，集成会动态解析，不需要硬编码。

## 5. 排障提示

- 设备关机时下发程序/启动无效 → 先开机。
- 启动后直接进入“最终脱水” → 设备存在未完成的上一轮程序，需在面板/App 取消。
- 干衣机某些程序写入后被回滚 → 固件不支持，属正常。
- 云端程序（在线洗/在线烘）可能需要 App 触发云端下发。
