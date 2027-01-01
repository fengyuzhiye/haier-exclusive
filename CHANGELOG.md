# Changelog

## 1.2.0-fork.4 — 2027-01-02

### Changed
- `codeowners` 指向 fork 维护者 (`@fengyuzhiye`)，不再沿用上游作者。
- `iot_class` 由 `cloud_polling` 更正为 **`cloud_push`**：
  设备数据经海尔云端 WebSocket（`/userag`）推送下发，仅 60 秒心跳保活，
  不存在定时轮询（仅燃气热水器 `JSQ30-16R3BWU1` 需要定期强制刷新）。

## 1.2.0-fork.3 — 2027-01-02

### Added
- 品牌资产 `custom_components/haier/brand/`：`icon.png` (256×256)、`icon@2x.png` (512×512)、`logo.png`。
  用于 Home Assistant 本地品牌图标（HACS 默认目录审核要求）。

## 1.2.0-fork.2 — 2027-01-01

### Changed
- 程序下拉选择增加**乐观更新**：设备关机时写入会被忽略，现在界面仍保留用户选择，
  避免“选完弹回旧程序、启动时跑错程序”。

## 1.2.0-fork.1 — 2027-01-01

基于上游 **banto6/haier v1.2.0**（Apache-2.0）。

### Added
- `select.*_unifiedprogramsettings_sel`：程序选择实体（洗衣机/干衣机）。
- `haier.start_program` 服务：按程序名启动，含忙碌保护、开机、写程序、回读校验、启动。
- `haier.raw_command` 服务：下发任意设备属性（调试/二次开发）。
- `[OBS]` 结构化日志：命令下发、设备上报、启动批次。
- 洗衣机/干衣机启动脚本示例（`examples/scripts.yaml`）。

### Fixed
- 启动时不再使用 `targetLaundryProcedure`（程序槽），避免设备续跑旧程序直接进入脱水。
- 干衣机（GA 系列）隐藏固件不支持的「除毛洗 / 床单」程序。
- 程序写入增加回读校验，避免“设置成功但实际未生效”。

### Notes
- 首次使用前建议确认设备处于开机待机状态；设备关机时不接受程序命令。
- 在线类程序（在线洗/在线烘）可能仍需官方 App/云端下发。
