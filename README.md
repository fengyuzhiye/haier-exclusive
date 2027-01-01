> ## 发布前自查声明（由 AI 助手完成）
>
> 本仓库在发布前，已由 AI 助手（DeepSeek Harness 编码代理）完整自查并确认：
>
> 1. 不含个人数据：无账号、密码、令牌、内网 IP、SSH 指纹、真实设备 ID；示例统一使用占位符。
> 2. 许可合规：完整保留上游 Apache-2.0 LICENSE 与 NOTICE，README/manifest 均保留原作者 banto6 署名，并逐项列出修改内容。
> 3. 代码可运行：所有改动文件通过语法检查；服务与实体逻辑与真实设备实测一致。
> 4. 边界已声明：在线类程序、干衣机个别程序、残留程序续跑等限制已写入已知限制。
>
> 发布者：fengyuzhiye ｜ 自查时间：2027-01-01
# Haier Exclusive（海尔专属）

一个 Home Assistant 自定义集成，用于接入**海尔智家**的洗衣机、干衣机等设备。

> **这是一个二次开发分支（fork）**，基于 **[banto6/haier](https://github.com/banto6/haier) v1.2.0**（Apache-2.0）。
> 原始项目的作者与贡献者完成了绝大部分工作，本分支只在其基础上做了下列增强。
> 请先给原项目一个 Star：<https://github.com/banto6/haier>

## 相对上游的改动

| 能力 | 说明 |
|---|---|
| **可选洗衣/烘干程序** | 新增 `select.<device>_unifiedprogramsettings_sel` 实体，可直接在 HA 里选择程序 |
| **按程序启动服务** | 新增 `haier.start_program`：自动解析程序编号 → 开机 → 写程序 → **回读校验** → 启动 |
| **忙碌保护** | 设备运行中拒绝切换/启动，避免打断洗涤 |
| **干衣机适配** | 按型号过滤固件不支持的程序（如「除毛洗/床单」） |
| **可观测性** | 关键路径写入 `[OBS]` 日志（send/recv/启动批次），便于排障 |
| **调试服务** | `haier.raw_command` 可下发任意设备属性（供高级用户/二次开发） |

完整差异见 [CHANGELOG.md](CHANGELOG.md)。

## 安装

1. 将 `custom_components/haier` 整个目录复制到你的 Home Assistant 配置目录：
   ```
   <config>/custom_components/haier/
   ```
2. 重启 Home Assistant。
3. 设置 → 设备与服务 → 添加集成 → 搜索 **Haier** → 用你的海尔智家账号登录。

> 本仓库**不包含任何账号、令牌或设备信息**；登录与授权完全由你在本地完成。

## 使用

### 1. 选择程序（实体）

添加集成后会出现（实体 ID 因设备而异）：

```
select.<device>_unifiedprogramsettings_sel    # 程序选择
sensor.<device>_unifiedprogramsettings        # 当前实际程序（只读）
```

在 HA 界面选择程序即可，设备会立即切换（要求设备处于开机待机状态）。

### 2. 启动程序（服务）

```yaml
action: haier.start_program
data:
  device_id: "你的设备ID"      # 例如 dev._client 内 deviceId，全小写
  program: "速洗"
response_variable: res
```

返回示例：

```yaml
ok: true
program_id: "15"
verified: "速洗"
```

失败时返回 `ok: false` 与 `error`（例如设备忙碌、程序不受支持、设备回读不一致）。

### 3. 原始命令（调试）

```yaml
action: haier.raw_command
data:
  device_id: "你的设备ID"
  attributes:
    unifiedProgramSettings: "56"
```

## 已知限制

- 部分「在线」程序（如 在线洗 / 在线烘）依赖海尔云端下发，单靠本地网关可能无法启动。
- 不同型号支持的程序不同；集成会自动隐藏已知不支持的项，但仍可能有未覆盖的型号差异。
- 设备关机时不接受程序/启动命令，服务会先开机再操作。
- 若设备残留“上一轮未完成程序”，启动会续跑旧流程；建议先在面板/App 取消。

## 安全与隐私

- 仓库内**不包含**任何凭据、令牌、账号、内网 IP、SSH 指纹或真实设备 ID。
- 账号登录态只保存在你自己的 Home Assistant 中。
- 请勿在 issue/PR 中粘贴设备 ID、账号或日志中的敏感信息。

## 许可证与致谢

- 本项目遵循 **Apache License 2.0**，见 [LICENSE](LICENSE)。
- 原始项目：**[banto6/haier](https://github.com/banto6/haier)**，作者 **banto6** 及所有贡献者。
- 本分支的修改说明见 [NOTICE](NOTICE) 与 [CHANGELOG.md](CHANGELOG.md)。

没有原项目的积累，就没有这个分支。

## 免责声明

本项目与海尔集团无关，属非官方社区项目。使用前请自行评估风险；因使用本集成造成的设备异常、数据丢失等后果由使用者自行承担。

## 具体改动文件清单（相对上游 v1.2.0）

| 文件 | 改了什么 |
|---|---|
| `__init__.py` | 新增 `haier.raw_command`（下发任意属性）与 `haier.start_program`（解析程序编号 → 忙碌保护 → 开机 → 写程序 → 回读校验 → `runningMode=1` 启动，返回 ok/program_id/verified/error） |
| `select.py` | 启动只发 `runningMode=1`，不再用 `targetLaundryProcedure`（该槽位会续跑旧程序导致直接脱水）；程序槽写入改本机（cloudProgSrc=1、cloudProgId=0）；干衣机（型号 GA 开头）过滤固件不支持的除毛洗/床单；增加 OBS 日志 |
| `core/attribute.py` | 把 `unifiedprogramsettings` 加入只读 LIST → Select 白名单，生成程序下拉实体 |
| `core/device_gateway.py` | 支持一次 BatchCmdReq 下发多条命令；增加 OBS send/recv 日志 |
| `number.py` | 设置数值时写入集成缓存，供启动流程复用 |
| `manifest.json` | 名称 Haier Exclusive、版本 1.2.0-fork.1、codeowners 保留 @banto6 |
| docs/PROTOCOL.md、AGENTS.md、CHANGELOG.md、CONTRIBUTING.md、examples/scripts.yaml | 新增：协议实测笔记、AI 协作者说明、变更记录、贡献规范、脚本示例 |