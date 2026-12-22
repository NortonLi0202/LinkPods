# Architecture

本文说明 LinkPods 当前源码的模块职责、依赖边界与核心数据流。可见行为与验收边界见 [SPEC.md](SPEC.md)，领域术语见 [GLOSSARY.md](GLOSSARY.md)，维护约束见 [AGENTS.md](AGENTS.md)，架构决策记录见 `docs/adr/`。

在 `AUTO_HANDOFF` 下，`CompanionLink` 保存按耳机启用的 Smart Router 偏好。`HandoffService` 将播放及侧边栏动作交给蓝牙音频连接策略，`RootlessPolicy` 管理冷却和空闲释放资格。AACP 就绪不会切换策略。模式切换会取消排队操作并使旧路由报文失效。原生交接让出后控制通道断开时进入待机，待播放、手动切回或通话唤醒。

## 1. 模块与目录边界

| 路径 | 职责与边界 |
| --- | --- |
| `apps/android` | Android 主应用源码、原生控件、UI 资源、构建脚本与主机测试 |
| `native/bluetooth` | 原生蓝牙桥接模板、适配配置（profile）及主机测试 |
| `compatibility` | 精确匹配条件（`adapters.json`、`targets.json`、`payloads.json`）与离线能力分类 |
| `third_party/sources` | 构建所需的第三方源码、补丁与固定上游来源 |
| `third_party/payloads` | 本地二进制输入的 SHA-256 清单（二进制本身不入 Git） |
| `tools` | 项目校验、主机测试入口、归档与构建输入准备脚本（`tools/project.py`） |
| `docs` | 专题说明、版本说明、问题台账、计划/调研、ADR、Agent 配置与 PR 审核模板 |

## 2. 分层与数据流

公共协议、播放/交接策略与系统适配相互解耦：

- 公共协议与策略层（`ConnectionPolicy`、`RoutingPackets`、`RoutingPolicy`、`PeerRoutingPolicy`、`EarbudCommands`）保持与机型偏移无关。
- `ConnectionPolicy` 驱动 `HandoffService` 执行连接、重连、请求桥接或上报缺少能力。
- 仅在明确需要兼容桥接时，才进入精确适配匹配与 Root/桥接准备链路。

```mermaid
flowchart TD
    UI["apps/android: UI / 自适应界面"] --> Service["HandoffService & ConnectionPolicy"]
    Service --> AACP["AACP 公共协议与型号能力门控"]
    Service --> Routing["RoutingPolicy / PeerRoutingPolicy"]
    Service -->|"直连可用（默认）"| Direct["直接蓝牙连接"]
    Service -->|"协议不支持 / 手动准备桥接"| Compat["compatibility/adapters.json 精确匹配"]
    Compat -->|"命中适配 + 已有/授权 Root"| Bridge["native/bluetooth 兼容桥接"]
```

### 从现象定位源码

下表中的类位于 [Android 源码目录](apps/android/src/local/airpods/handoffprobe/)。先按问题定位入口，再查相应的[主机模拟测试](tools/tests/)和[策略测试](apps/android/tests/)。

| 现象 | 调用路径与关键判断 | 回归入口 |
| --- | --- | --- |
| 全新安装找不到耳机 | `MainActivity` 读取已配对列表，`DeviceConfig.create` 要求目标地址有效，允许本机与对端地址为空 | `test_main_activity.py`、`DeviceConfigTest.java` |
| 已配对但握手失败 | `AapProbe` 尝试通道并等待回应 → `ControlSession` 丢弃旧会话回调 → `ConnectionPolicy.ended` 决策 → `HandoffService.applyConnection` 执行 | `test_aap_probe.py`、`test_control_session.py`、`ConnectionPolicyTest.java` |
| 控制就绪但交接不生效 | `PlaybackWatch` 报告播放变化，`RoutingPolicy` 记录待处理 TAKE，`HandoffService.finishPendingTake` 检查通道、对端与目标输出 | `test_playback_watch.py`、`RoutingTest.java` |
| 直播被暂停或媒体断开 | `HandoffService.receive` 处理所有权、对端消息和音源，`release` 决定是否让出，`AudioLinkPolicy` 决定 A2DP 动作。另查冷却期的播放器回调 | `test_handoff_service.py`、`AudioLinkTest.java` |

**身份依赖**　`MainActivity` 可复用保存的本机地址，`RootEnvironment` 在明确检查环境或准备桥接时有读取地址的路径。控制通道可以在本机地址为空时启动，但 `DeviceConfig.choosePeer`、`announcePeers` 和 `mediaInformation` 各有身份条件。首次安装与保留数据的覆盖安装应分开验证。

[免 Root 上手与系统共存方案](docs/design/rootless-airpods.md)中的前台 BLE 电量降级层（`BleBatteryParser` / `BleBatteryPolicy` / `BleBatteryScanner`）已作为与 AACP 控制通道解耦的只读 UI 补充接入 `MainActivity` 与 `LinkPodsUi`（默认关闭，不参与控制与路由）；厂商接口复用尚未接入。

## 3. 适配与安全边界

- **精确匹配优先**：运行时先按模块路径 + SHA-256 + BuildID 匹配 `exact` 适配；仅在未命中时允许回退到同一模块至多一个实验性 `prologue` 适配。绝不默认采用第一项或按 Android 大版本猜测。
- **临时 Root 隔离**：临时 Root 的机型/固件白名单（`compatibility/targets.json`）与 payload 目录（`compatibility/payloads.json`）独立于蓝牙适配注册表；新增蓝牙适配不会扩大临时 Root 适用范围。
- **详细机制与扩展流程**：见 [docs/adapters.md](docs/adapters.md) 与 [docs/payload-import.md](docs/payload-import.md)。

## 4. 构建与产物边界

- macOS 的 `tools/project.py build-app` 仅编译应用层，未签名输出位于 `build/app-only`，与 Windows 的 `build/release` 隔离。
- 源码仓库不收录私钥、密码、APK/JAR/原生二进制、固件与原始设备数据。
- 构建脚本校验 `third_party/payloads/manifest.json`、`third_party/dependencies.json` 与适配器身份一致性，不隐式下载或接受哈希不符的替代文件。
- 关键架构决策记录见 [docs/adr/0001-galaxy-initiated-audio-handoff.md](docs/adr/0001-galaxy-initiated-audio-handoff.md) 与 [docs/adr/0002-bidirectional-handoff-and-yielded-link.md](docs/adr/0002-bidirectional-handoff-and-yielded-link.md)。
