# LinkPods

简体中文 | [English](README.en.md)

**LinkPods** 是面向 Android 的 AirPods 伴侣应用，重点适配三星 Galaxy 与 One UI。它通过 AACP 控制耳机，并可根据播放状态尝试与其他设备交接音频。

> **当前状态**：当前开发包为 **v2.0 / build218（`lp.pods`，未发布）**，基于 build200，保留 EZK1 精确适配与让出后重连修复。完整版可在「开发者选项 → 兼容桥接」打开「模拟无 Root」，再重新连接耳机。原版见 [v2.0 版本说明](docs/release/v2.0.md) 与 [GitHub Release](https://github.com/NortonLi0202/LinkPods/releases/tag/v2.0)。Git 仅收录源码及必要构建资源，不收录旧实验历史、APK、私钥或设备日志。独立控制会话（`CONTROL_ONLY`）、路由副作用隔离、双向智能路由与多设备对端切换、Halo 界面与 3D 展示、三星 OHO+ 快捷方式/小组件、入耳检测与前台 BLE 电量补充等均已完成源码实现与主机测试；耳机实际听感、多设备长稳、通话恢复及逐型号/逐固件真机验收（以 `SM-X810` 为首轮基线）仍有未闭环项，详见 [已知问题与验收矩阵](docs/issues/README.md)。

## 第一次使用

先在系统蓝牙中配对 AirPods，确认耳机实际有声。打开 LinkPods 按首页两步引导授予“附近设备”权限并选择目标耳机（支持按 Apple AAP UUID 优先识别已改名 AirPods）。普通连接无需预先 Root。需要随播放自动交接时，再授予通知使用权并开启自动切换设备。

**系统能播放、应用能控制耳机、两台设备能切换音频需要分别确认。** 如果看到“直连握手未完成”，请先查看[连接诊断](docs/adapters.md)或前往应用内「设置 → 关于 → 开发者选项」。这条提示无法单独说明失败原因。

[新设备免 Root 上手与系统共存方案](docs/design/rootless-airpods.md)记录了免 Root 分层设计与后续提案（厂商接口复用与对话感知音量平滑仍在规划中）。

## 核心特性

- **Halo 消费者界面与原生 3D 展示**：采用“首页 → 耳机设置 / 设置 → 开发者选项”四屏极简结构，自适应平板双栏/右侧抽屉与手机单列折叠，支持浅色/深色主题、声场光晕（Aura）、OpenGL ES 2.0 可拖动 3D 耳机/充电盒展示、三格环形电量表、自绘可拖动降噪胶囊与内置使用指南；协议诊断、兼容桥接、实验功能与日志统一收口至开发者选项。
- **控制与交接解耦、多设备智能路由**：`CONTROL_ONLY` 与 `AUTO_HANDOFF` 共享单一 AACP 会话；支持根据耳机连接列表与活跃音源在多台对端设备间自动切换、“保持在本机”开关、展开常驻通知快捷操作、可选入耳检测自动暂停/60 秒防误触续播，以及**Smart Router 模式**。在「设置 → 关于 → 开发者选项 → 音频交接」开启，再启用首页「自动切换设备」。无论 AACP 是否就绪，本机播放时尝试连接，空闲后让出（默认 5 秒），支持侧边栏「切到本机」和「让出音频」。开启「锁定在本机」后暂停不再自动让出，手动让出会解除锁定。若暂停与耳机音源切换紧邻，锁定时尝试续播一次，并在音源可核实时请求切回。若仍被抢占，最多补发两次，SM-X810 / API 36 可再重连一次媒体音频。
- **三星 One Hand Operation+ 快捷方式与弹出小组件**：提供系统快捷方式与桌面/弹出小组件，可在不打断当前应用的情况下查看电量、切换降噪/通透模式、切到本机或让出音频。
- **直连优先，按需桥接**：默认直接连接耳机并在首轮遇普通 I/O 失败时提供阶段提示与有限重试，直连可用时不检测或请求 Root；仅在确认缺少系统兼容能力或手动准备桥接时按精确注册表匹配适配并优先复用已有 Root，临时 Root 始终需单独确认。
- **AACP 协议级型号识别与诚实状态展示**：基于 AACP `INFORMATION` 专用型号字段识别固定注册表中的多代 AirPods（不依赖蓝牙名称）并按型号能力门控；支持 `0x34` 关闭降噪解锁与可选前台 BLE 广播电量补充（10% 估算参考，默认关闭）；电量与设置严格区分实时值、待确认、估算值与不可用。

## 运行要求

- **系统与架构**：Android 12L (API 32)+，ARM64
- **兼容性边界**　注册表包含 SM-X810 的历史精确配置和实验性匹配配置。系统版本、品牌或 Root 状态都不能单独证明适配成功。详见[适配说明](docs/adapters.md)。

## 构建与检查

主机源码校验与测试无需连接设备：

```powershell
python tools/project.py check
python tools/project.py test
```

macOS 可运行 `python tools/project.py build-app` 编译 Java、DEX 和资源，生成仅供检查的未签名应用层 APK。环境和依赖准备见 [macOS 应用层开发](CONTRIBUTING.md#macos-应用层开发)。

Windows 完整构建 APK 另需 Android SDK/NDK/JDK、固定版本的本地二进制依赖及本地签名配置（这些文件不纳入 Git，也不会隐式下载），完整步骤见 [CONTRIBUTING.md](CONTRIBUTING.md)：

```powershell
python tools/project.py check --with-local-inputs
& .\apps\android\build.ps1
```

## 目录结构

| 路径 | 说明 |
| --- | --- |
| `apps/android` | Android 主应用源码、原生控件、资源与测试 |
| `native/bluetooth` | 原生桥接模板、适配配置及主机测试 |
| `compatibility` | 精确匹配条件与离线能力分类 |
| `third_party/sources` | 构建所需的第三方源码、补丁与固定来源 |
| `third_party/payloads` | 本地二进制输入的 SHA-256 清单（二进制本身不上传） |
| `tools` | 项目检查、归档与构建输入准备脚本 |
| `docs` | 版本说明、架构设计、型号边界与已知问题 |

## 文档导航

- [v2.0 版本说明](docs/release/v2.0.md) — Halo 界面与 3D 展示、多设备切换、三星 OHO+ 快捷方式/小组件与免 Root 增强
- [v1.2 版本说明](docs/release/v1.2.md) — 历史预发布说明
- [已知问题与验收矩阵](docs/issues/README.md) — 待验证场景与 `SM-X810` 测试矩阵
- [多代型号说明](docs/airpods-models.md) — AACP 型号注册表与能力门控规则
- [架构及适配说明](docs/adapters.md) — 直连决策、桥接匹配与适配扩展方式
- [构建与贡献指南](CONTRIBUTING.md) — 本地依赖准备、签名与提交流程

## 许可与致谢

应用许可证见 [apps/android/LICENSE](apps/android/LICENSE)；第三方组件来源与分发审查范围见 [THIRD_PARTY.md](THIRD_PARTY.md)。
