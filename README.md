# LinkPods

简体中文 | [English](README.en.md)

**LinkPods** 是面向 Android 的 AirPods 伴侣应用，重点适配三星 Galaxy 与 One UI。它通过 AACP 控制耳机，并可根据播放状态尝试与其他设备交接音频。

> **当前状态**：当前源码为 **v1.3 / build104（`lp.pods`）开发版**，尚未发布。[v1.3 变更说明](docs/release/v1.3.md)列出新增功能。v1.2 预发布 APK 与校验文件见 [GitHub Release](https://github.com/NortonLi0202/LinkPods/releases/tag/v1.2)。Git 仅收录源码及必要构建资源，不收录旧实验历史、APK、私钥或设备日志。独立控制会话（`CONTROL_ONLY`）、路由副作用隔离、双向智能路由让出闭环与多代型号能力门控已完成源码实现与主机测试；耳机实际听感、双向音频与跨设备稳定性真机验收（以 `SM-X810` 为首轮基线）仍在进行中。详见 [v1.2 说明](docs/release/v1.2.md) 与 [已知问题](docs/issues/README.md)。

## 第一次使用

先在系统蓝牙中配对 AirPods，确认耳机实际有声。授予 LinkPods“附近设备”权限，核对目标耳机，点“连接耳机（仅控制）”。普通连接无需预先 Root。需要自动交接时再授予通知使用权。

**系统能播放、应用能控制耳机、两台设备能切换音频需要分别确认。** 如果看到“直连握手未完成”，请先查看[连接诊断](docs/adapters.md)。这条提示无法单独说明失败原因。

[新设备免 Root 上手与系统共存方案](docs/design/rootless-airpods.md)区分了已发布功能、开发中的改动和后续提案。独立 BLE 电量读取和厂商接口复用仍在规划中。

## 核心特性

- **自适应原生界面**：随窗口宽度在平板分栏与手机单列间切换，支持浅色／深色主题、自绘可拖动降噪胶囊、椭圆开关以及当前 Android 媒体音量控制，并将**耳机控制**、**系统音频**与**自动交接**状态分开展示。
- **控制与交接解耦**：`CONTROL_ONLY` 与 `AUTO_HANDOFF` 共享单一 AACP 会话。即使不授予媒体通知权限或关闭自动交接，仍可连接耳机、读取状态并切换降噪；切换或降级模式不会主动暂停媒体或断开已有 A2DP 连接。
- **直连优先，按需桥接**：默认直接连接耳机，直连可用时不检测或请求 Root。仅在确认缺少系统兼容能力或用户手动准备桥接时，才按精确注册表匹配系统适配并优先复用已有 Root；临时 Root 始终需单独确认。
- **AACP 协议级型号与状态读取**：基于 AACP `INFORMATION` 专用型号字段识别固定注册表中的多代 AirPods（不依赖蓝牙显示名称），按型号能力开放对应控制项；未知型号（含尚未纳入上游注册表的 AirPods Max）保留通用的报告驱动控制，电量与设置严格区分“尚未读取”“待确认”与“不可用”。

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

- [v1.3 开发版说明](docs/release/v1.3.md) — 保持在本机、通知操作和握手诊断
- [v1.2 版本说明](docs/release/v1.2.md) — 更新内容、安装说明与已知限制
- [已知问题与验收矩阵](docs/issues/README.md) — 待验证场景与 `SM-X810` 测试矩阵
- [多代型号说明](docs/airpods-models.md) — AACP 型号注册表与能力门控规则
- [架构及适配说明](docs/adapters.md) — 直连决策、桥接匹配与适配扩展方式
- [构建与贡献指南](CONTRIBUTING.md) — 本地依赖准备、签名与提交流程

## 许可与致谢

应用许可证见 [apps/android/LICENSE](apps/android/LICENSE)；第三方组件来源与分发审查范围见 [THIRD_PARTY.md](THIRD_PARTY.md)。
