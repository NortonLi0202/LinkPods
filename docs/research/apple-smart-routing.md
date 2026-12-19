# Apple Smart Routing 原生协议兼容性研究总览

> **文档状态与边界**：本报告基于 LinkPods `v2.0 / build200`（研究分支 `research/apple-smart-routing`，当前基线 `main` @ `d3093a4`，L0 初始审计起于 `6fde298`）源码、公开开源实现、公开反编译资料与离线仿真实验撰写。**离线仿真与源码审计不等于真机兼容性证明**；当前可见行为以 [SPEC.md](../../SPEC.md) 为准，真机验收状态以 [docs/issues/README.md](../issues/README.md) 为准。

---

## 1. LinkPods 当前实现能力矩阵（第一阶段审计）

| 能力域 | 已实现且真机验证 | 已实现但仅主机测试 | 已有实验现象（未定因/n=1） | 尚未验证的假设 | 尚未实现的能力 |
| --- | --- | --- | --- | --- | --- |
| **AACP 通道建立（L2CAP PSM `0x1001`）** | 历史上配合精确 Root 桥接（旧固件 `SM-X810`）完成过握手与点播切换 | 直连优先 + `BluetoothSocket` 5 签名隐藏构造器兜底 + 800 ms 自启退避 + 5 s 瞬态重试（`AapProbe`、`ConnectionPolicy`） | `SM-X810` 更新至 `X810ZCS6EZK1`（API 36 / One UI 8.5）后免 Root 直连 4/4 次在 20 s 超时，无握手响应 | 区分 One UI 8.5 `0x1001` 超时根因（Fluoride FCR 阻塞 vs 固件拒绝 vs 系统服务占用） | ColorOS 16 / Android 16 QPR3 / Android 17 免 Root 直连实测对照 |
| **OPACK / Smart Routing 编解码** | — | `RoutingPackets`（`0x09 id=6`、`0x10` `Hijackv2`/`ManualRoute`/`ShowNearbyUI`/`announce`/`mediaInformation`、`0x0E`、`0x2E`）；本次已扩展 `SmartRouting.java` 支持 `0xEF`/`0xDF`/`0x35`/`0x36`/`0x70..0x94`/`0x05`/`0x06`/`0xC1..0xC4` | 公开样本与 `PeerRoutingTest` 脱敏 iOS `0x11` 帧回放通过（L3） | iOS 18/26 与 AirPods Pro 3 实机抓包中是否出现新增私有键或 `0x4F` 强制查询 | `0x14` Connect Priority List（仅实验平台已建模，生产默认关闭）、`0x4F` 属性应答 |
| **双向自动交接（Native AACP）** | 历史上旧固件 Root 桥接下点播双向切换出现过 `Move to iPhone` 横幅 | `RoutingPolicy` + `PeerRoutingPolicy` + `AudioLinkPolicy` + `HandoffService`（5 s 宽限期单次复核、4 s 让出冷却、40 s 被动 A2DP 重连压制、多设备按 `0x2E`/`0x0E` 选对端、`keepLocal` 远端通话保护） | iPhone `tv.danmaku.bilianime` 直播在 `Hijackv2` 后 ~2 s 反抢（`localscore=301`） | `ShowNearbyUI` + `301` + 5 s 宽限期在实机直播与锁屏下的长期成功率 | iPhone 侧自动续播（无 iPhone App 时属平台边界，见 H8） |
| **免 Root 降级交接（Fallback）** | `SM-X810` `before=0` 单次实测（`lp.pods.lab`）：`< 1 s` 拉起 A2DP + 听感确认 + 5 s/15 s 空闲同步释放 `A2DP + HFP` 后 iPhone 一键播放恢复（L6，n=1）；150 ms 去抖 + `isMusicActive()` 过滤 B站静音 Session | `RootlessPolicy`（2 s 冷却 / 6 s 归属窗）、`CompanionLink`（API 37 `BluetoothDevice.connect/disconnect` + SM-X810 API 36 双 Profile 释放）、1–15 s 空闲让出滑块、一键让出 | 23:01 观测到无 AAP（`ready=false`）且双端 A2DP 已并存时按播放直接切换听感（未隔离前置建链条件） | API 37 + CDM 在真机上的实际连接/断连表现；双端无 AAP 共存的复现前置条件（H1/H3/H5） | 无 Root 且平板在播时直接接收 iPhone 播放信号立即反抢（无 AAP 通道时不可达） |
| **耳机基础控制与解耦** | —（v2.0 源码版待逐项真机验收） | `CONTROL_ONLY` 独立控制会话、多代型号注册表与 `0x1D` 解析、`0x34` 关闭降噪解锁、`0x06` 入耳自动暂停/60 s 续播、前台 BLE 广播电量（默认关闭） | — | 各代真机 `0x1D` 布局与 `0x34` 解锁帧在实机固件的确认回报 | 对话感知应用层音量平滑、AirPods Max 实机布局验证 |

---

## 2. 公开资料与开源项目核对清单

| 项目 / 来源 | 平台 / 语言 | 核对版本 / 提交 | 关键文件与核心发现 |
| --- | --- | --- | --- |
| `librepods-org/librepods` | Android Kotlin / Linux Rust | `89356c08` / `672e65ad` | `AACPManager.kt`、`AirPodsService.kt`、`aacp.rs`；最早逆向出 `0x10`/`0x11` Smart Routing 与 `0x4D` 标志；Issue `#446`（键名大小写）、`#782`（fw 9442752/9A348 `0x4F` 与 HFP 40 s 断连）、`#921`（40 s 被动 A2DP 重连）。存在 `mediaInformation` 3 字节 OPACK 编码缺陷。 |
| `madeitdisfar/podsd` | Linux / Rust | `acf5fcea` | `src/bluetooth/relay.rs`、`src/switching.rs`、`src/bluetooth/aacp.rs`；严格 OPACK 编解码测试修正 LibrePods 编码缺陷；首创在开源中实现 `0x14` Connect Priority List；区分 `LOST_GRACE=3s` 与 `RECLAIM_WINDOW=3s`。 |
| `HanreichC/MyPods` | Linux / C++ | `e8756b09` | `AapAudioSwitchCapability.cpp`、`docs/airpods-switching.md`；在真实 AirPods Pro 3 + iPhone 复现 ~1 s 反抢并设计 3 s 宽限期单次二次认领；对端 `sourceType==1`（通话）时禁止自动抢占；通过 PulseAudio/PipeWire card `"off"` 保持 ACL+AAP 在线。 |
| `zackb/tether` | Linux / C++ | `00344ae4` | `src/core/src/bluetooth/airpods.cpp`、`docs/BLUETOOTH.md`；严格握手节拍（200/600/1500 ms）、`CLAIM_SETTLE_MS=5000`、`peer_taking_over` 并发门控。 |
| `Weverses/OPAirPods` | Android / Java | `599ca981` | `Routing.java`、`BluetoothBackend.java`；独立 OPACK 编码器、串行 `claim` 阶段机、`ReverseBannerTapped` 与对端通话保护。 |
| `hugo2006alm/airpods-switch` | Windows / C# | `7f402055` | `AacpProtocol.cs`、`docs/AACP_SWITCHING.md`；强调 L2CAP SDU 边界读取；极简实验序列（仅 `Hijackv2`，未发 `mediaInformation`/`ShowNearbyUI`）。 |
| `sidnvy/OpenPodsMax` | Linux / C | `806c98ce` | `linux/backend/src/smart_routing.c`；C 语言构包参考，未含完整状态机与 A2DP 链路压制。 |
| Apple `audioaccessoryd` 公开反编译参考 | iOS / ObjC++ | `90aa0cfe` / `e26ed456` | `audioaccessoryd_14.mm`、`BTSmartRoutingWxDevice.m`；揭示 `_evaluatorRunTipiElection:nearbyInfoDevicesMap:localScore:`、`hijackBackoffTicks` 与 `ManualRoute`（`SendManualRouteInfoToWx`）两条独立路径。 |
| Apple 官方文档 | iOS / macOS | 公开文档 | **AirPods Automatic Switching**（支持同 Apple Account 设备自动切换）；**`AVAudioRoutingArbiter`**（macOS 应用向系统声明音频路由意图与非混音优先级，供跨设备仲裁）；**`AudioAccessoryKit`** + **`AccessorySetupKit`**（面向第三方配件厂商向 iOS/iPadOS 上报佩戴与连接状态，不向普通第三方 Android 主机开放 AirPods 协议）；**Core Bluetooth**（仅 BLE GATT/L2CAP CoC，不含 Classic BR/EDR L2CAP `PSM 0x1001`）；**Bluetooth PacketLogger**（Xcode Additional Tools，`.pklg` HCI 抓包）。 |
| OPPO ColorOS 16 / 小米 HyperOS 3.1 原厂调研 | Android 16 | `op5e8el1` / `fuxi` / `dada` | 详见 [xiaomi-oppo-airpods.md](xiaomi-oppo-airpods.md)：OPPO `bt_did.conf` 为 `vendorId=0x079A` 仍能免 Root 建链 `0x1001` 做单机控制，但**零 Smart Routing 代码**；AOSP `#371713238` 修复已进入 Android 16 QPR3 / ColorOS 16 / OxygenOS 16。 |

---

## 3. 十个核心协议问题结论

1. **苹果如何建立双设备连接？**
   AirPods 并非通用蓝牙多点（Generic Multipoint）耳机。在苹果生态内，多台设备通过同一 Apple Account 的 `cloudpaird` 同步配对链路密钥（Magic/Cloud Pairing），随后各主机在蓝牙 SDP Device ID（PnP `0x1200`）中宣告 Apple Vendor ID `0x004C`（Source `0x0001`）。AirPods 识别到 Apple 主机后，允许两台主机同时维持 BR/EDR ACL + L2CAP `PSM 0x1001` 控制链路（以及按需挂起的 A2DP 链路），并通过 `0x002E` 向各主机广播当前在线设备列表。
2. **Smart Routing 的完整初始化流程是什么？**
   Classic ACL 建链 → L2CAP `PSM 0x1001` 建链（要求正确协商 ERTM/流控，避开 AOSP `#371713238` 阻塞）→ 发送 `HANDSHAKE`（16B）并等待 `type=0x0001` 响应 → 发送 `SET_FEATURE_FLAGS`（`0x4D`）与 `REQUEST_NOTIFICATIONS`（`0x0F`, `FF FF FF FF`）→ 接收耳机推送 `INFORMATION`（`0x1D`）、`CONNECTED_DEVICES`（`0x2E`）、`AUDIO_SOURCE`（`0x0E`）、`EAR_DETECTION`（`0x06`）与设置回报 → 发现对端后发送 `0x10` `announce`（`newTipi=true`）与当前 `mediaInformation`（播放/空闲状态）。
3. **哪些功能依赖 Apple Account 或 iCloud？**
   跨设备自动免配对（Magic Pairing / 共享 Link Key）、未建链空闲设备间的 BLE Continuity/Nearby Info 预发现与“远端拉起”依赖 Apple Account/iCloud。
4. **哪些功能仅依赖本地蓝牙协议？**
   一旦两台设备已分别完成蓝牙配对并同时接入耳机 `0x1001` 控制通道，**设备列表同步（`0x2E`）、活跃音源回报（`0x0E`）、所有权声明（`0x09 id=6`）、主机间 OPACK 路由消息转发（`0x10` → `0x11`）、佩戴检测（`0x06`）与降噪/电量控制均完全走本地蓝牙 L2CAP，不依赖 Apple Account 或互联网**。
5. **AACP 如何实现设备之间的消息转发？**
   主机 A 发送 opcode `0x0010`（携带目标主机 B 的 6 字节逆序 MAC + 长度 + `0x01` + OPACK 字典）至 AirPods；AirPods 固件作为 L2 中继，将 opcode 改写为 `0x0011`，将 6 字节地址替换为发送方 A 的逆序 MAC，原样转发 OPACK 负载至主机 B。
6. **AirPods 在路由仲裁中承担什么角色？**
   AirPods 既是**权威数据面仲裁者**（决定当前音频实际接收哪条 A2DP/HFP 链路、发出 `0x0E AUDIO_SOURCE` 与 `0x09 id=6` 所有权事件、硬件级保护 HFP 通话），又是**控制面中继器**（转发 `0x10` → `0x11` OPACK 协商）。
7. **音源归属由耳机还是主机决定？**
   **协同决策、耳机落锤**：主机通过 `0x10` OPACK（`mediaInformation`、`ShowNearbyUI`、`Hijackv2`/`ManualRoute`/`ReverseBannerTapped`）相互协商并暂停/让出本地播放器（iOS `audioaccessoryd` 决定是否暂停本机音乐并交出所有权），最终由主机向耳机写入 `0x09 id=6`（`OWNS_CONNECTION`）并配合 A2DP/HFP 状态，由 AirPods 固件切换实际音频混合/输出源并通过 `0x0E` 广播结果。
8. **Vendor ID（`0x004C`）对多设备连接究竟有什么影响？**
   - **单机 AACP 控制**：不需要 `0x004C`（OPPO ColorOS 16 `0x079A` 原厂实证）。
   - **多设备共存与 Smart Routing 转发**：社区源码（`LibrePods`、`podsd`、`MyPods`、`tether`）普遍实证 AirPods 固件以 SDP DID `VendorID=0x004C` 作为门控决定是否允许双 Apple 主机并存并开放 `0x2E`/`0x0E`/`0x10`/`0x11`；同时在新固件（如 `9442752`）上伪装 `0x004C` 会触发耳机发送 `0x4F` 等苹果专属查询，未妥善应答反而可能引起 40 s 断连。
   - **待隔离反例**：`SM-X810` 23:01 曾观测到未伪装 `0x004C` 且无 AAP 时双端已连接并切音的现象，详见 [rootless-feasibility.md](rootless-feasibility.md) H1/H3/H5。
9. **哪些条件属于必要条件，哪些只是现有实现选择？**
   - **必要条件**：(a) L2CAP `PSM 0x1001` 建链不被蓝牙栈 FCR 校验阻塞（AOSP `#371713238` 修复或桥接）；(b) 严格合法的 OPACK 编码（避免 LibrePods 3 字节编码错误导致 iPhone 丢包）；(c) 让出后压制被动 40 s A2DP 重连；(d) 无 AACP 降级释放时同步断开 A2DP 与 HFP，防止 HFP 滞留阻塞 iPhone。
   - **实现选择**：`Hijackv2` `localscore` 用 `301` 还是 `100`、是否发送 `0x14` Priority List、宽限期选 3 s 还是 5 s、是否启用 `keepLocal`、降级空闲释放选 1–15 s 等均属于可调策略。
10. **Android 免 Root 环境下有哪些公开、可行的兼容路径？**
    - **路径 A（系统栈已修复机型，如 Android 16 QPR3 / ColorOS 16 / OxygenOS 16 / Android 17）**：免 Root 直连 L2CAP `0x1001` 获取单机完整 AACP 控制与入耳检测；但仍受限于无权修改本地 SDP DID `0x004C`，多点与 iPhone 实时反向抢占取决于 AirPods 固件放行情况。
    - **路径 B（Android 17+ `CompanionDeviceManager` + 公开 `BluetoothDevice.connect()/disconnect()`）**：无需隐藏反射即可按播放连接与空闲释放整机链路（已在 `CompanionLink.java` 预埋，待 API 37 实机验证）。
    - **路径 C（API 36 已有实证的免 Root 双 Profile 降级，当前 SM-X810 实验项）**：通过 150 ms 去抖 + `isMusicActive()` 真音频流校验按播放拉起 A2DP，空闲 1–15 s（或通知栏一键让出）同步断开 `A2DP + HFP`，实现不依赖 iPhone App 的单向抢入 + 空闲还回（已达 L6 n=1）。
    - **路径 D（Hybrid 共存保持）**：当检测到外部已存在双设备 A2DP 共存且未发生 AAP 握手时，不主动撕毁已有连接（遵循 23:01 实测经验）。

---

## 4. 第五阶段：macOS 原生行为对照实验设计（离线就绪，待授权采集）

本机（Mac mini, Apple Silicon, macOS 27.3）已核查具备 `/usr/bin/log` 与 `/usr/sbin/system_profiler`；未安装 `PacketLogger.app` / `tshark`，离线解析已由 `tools/smart_routing_lab/replay/` 零依赖承载。

### 对照组设计

- **对照组 A（苹果原生基线）**：Mac + iPhone + AirPods Pro 3
  - 采集方式（需单独授权后再执行）：
    1. 统一日志流：`/usr/bin/log stream --predicate 'process == "audioaccessoryd" OR subsystem == "com.apple.audio.CoreAudio"' --style syslog`
    2. 蓝牙 HCI 抓包：安装 Apple *Additional Tools for Xcode* 中的 `PacketLogger.app`（或 Bluetooth Diagnostic Profile），导出 `.pklg`
    3. 离线解析与脱敏：`python -m tools.smart_routing_lab.cli parse-capture <capture.pklg>`
- **对照组 B（Android 目标组）**：Galaxy Tab S9 (`SM-X810`) + iPhone + AirPods Pro 3
  - 采集方式（需单独授权后再执行）：
    1. Android 蓝牙 HCI 抓包（开发者选项 `Bluetooth HCI snoop log` → `btsnoop_hci.log`）
    2. Android 日志：`adb logcat -v threadtime -s AirPodsAutoHandoff A2dpService HeadsetService`
    3. 离线时间线对齐：`tools/smart_routing_lab/replay/logs.py`（`parse_macos_unified_log` + `parse_android_log` + `merge_and_align_timelines`，按已知 NTP/人工标记偏移 `clock_offsets_ms` 对齐）

### 核心对照维度（10 项）

| 维度 | A 组（Mac + iPhone）预期观察点 | B 组（Android + iPhone）对照观察点 | 离线解析器支持 |
| --- | --- | --- | --- |
| 连接建立顺序 | ACL → SDP DID (`0x004C`) → L2CAP `0x1001` → A2DP | ACL → SDP DID (`0x0075`) → `0x1001` 尝试/超时 → A2DP (+6 s HFP) | `.pklg` / `btsnoop` |
| AACP 初始化帧 | `HANDSHAKE` → `0x4D` → `0x0F` → `0x1D`/`0x2E`/`0x0E` | `AapPackets.initialization()` 或超时无应答 | `capture.extract_aacp_frames` |
| 设备能力声明 | `0x4D` 掩码、是否应答 `0x4F`、`0x14` 优先级列表 | `0x4D=0xD7`（ColorOS `0xFF`）、无 `0x14` | `aacp.decode_packet` |
| 双设备连接状态 | `0x2E` 含两台 MAC，双 ACL 持续在线 | 无 `0x004C` 时是否被固件踢出或仅单端在线 | `aacp.Opcode.CONNECTED_DEVICES` |
| 媒体状态变化 | `0x10` `mediaInformation`（`hostStreamingState`, `301`/`100`） | `PlaybackWatch` + `isMusicActive()` + `mediaInformation` | `logs.py` + `aacp.py` |
| 接管请求 | `ShowNearbyUI` + `Hijackv2` / `ManualRoute` + `0x09 id=6=1` | Native 同左；Fallback 直接 `A2dp.connect()` | `aacp.py` / `logs.py` |
| 所有权变化 | `0x09 id=6`（`1`/`0`）与 `0x0E` 同步延迟 | `OWNERSHIP` / `AUDIO_SOURCE` 与宽限期处理 | `logs.py` |
| 音频链路变化 | CoreAudio default output 切换（A2DP 保持或瞬切） | `A2dpService` / `HeadsetService` 建链与双 Profile 断开 | `logs.py` |
| 切换等待时间 | 预期 `< 300 ms`（免重建 ACL） | Native 仿真 p50 63 ms；Fallback 冷建 ACL 实测 858–3583 ms | `metrics.py` |
| 被打断播放器状态 | iPhone 自动暂停；Mac 停播后 iPhone 通常不自动续播 | 同左，直播（`301`）除外 | 人工+日志确认 |

---

## 5. 三种交接策略集成评估（第七阶段）

| 策略 | 适用前提 | 优点 | 已知边界 | LinkPods 当前状态 |
| --- | --- | --- | --- | --- |
| **Native（原生 AACP Smart Routing）** | `controlSession.isReady()` 且存在对端（`0x2E`/`0x0E` 发现） | 免重连 ACL，仿真切换延迟 p50 ~63 ms；支持 iPhone 点播/来电实时反抢并暂停平板 | 依赖 `0x1001` 握手与多点中继（目前非修复栈/无 `0x004C` 设备受限） | 已实现于 `HandoffService`；本轮已增强 `SmartRouting.java` 完整 OPACK 解码与 `keepLocal` 远端通话保护 |
| **Hybrid（双链共存优先保持）** | 无 AACP 握手，但系统已存在双端 A2DP 连接（如 23:01 现象） | 不主动断开用户已有连接，避免误毁双链状态；仿真切换延迟 ~40 ms | 首次建立双链的前置条件尚未定位，不可依赖其普适成立 | `HandoffService.tryFallback()` 仅在 `A2DP == DISCONNECTED` 时触发，天然保留已有连接 |
| **Fallback（免 Root 双 Profile 降级）** | 无 AAP、A2DP 明确断开、用户显式开启实验项且通过 150 ms 去抖与 `isMusicActive()` 校验 | 不需 Root、不需 iPhone App、不需常驻 Mac；实测 `before=0` 双向 L6（n=1）成立 | 平板播放中无法感知 iPhone 点击播放；冷建 ACL 首次可能 >2 s；依赖 1–15 s 空闲释放或手动一键让出 | 已集成于 `HandoffService` + `RootlessPolicy` + `CompanionLink`（默认关闭，按耳机显式开启） |

## 6. A 组采集与离线比对操作单

请在获得设备与日志采集授权后操作。原始文件留在仓库外的私有目录，不上传原始抓包、日志或个人标识。Mac 侧记录仅反映本机所见，无法证明 iPhone 内部播放器状态或耳机实际出声。

1. 从 [Apple Developer Downloads](https://developer.apple.com/download/all/?q=Additional%20Tools%20for%20Xcode) 的 Additional Tools for Xcode 打开 Hardware/PacketLogger.app。选择本机蓝牙控制器，在开盖前开始录制，保留 L2CAP 建链过程。
2. 同步在终端执行下列命令。记下终端输出的目录，把 PacketLogger 文件保存到该目录的 `group-a.pklg`。场景结束后停止 PacketLogger 并按 Ctrl-C 停止日志。避免覆盖此前采集。

```sh
A_DIR=$(mktemp -d /tmp/linkpods-group-a.XXXXXXXX) || exit 1
echo "$A_DIR"
/usr/bin/log stream --style syslog \
  --predicate 'process == "audioaccessoryd" OR subsystem == "com.apple.audio.CoreAudio"' \
  > "$A_DIR/mac.log"
```

按顺序记录每段开始、结束时间（含时区）、主动操作、两端播放状态和耳机实际听到的声音。缺失的场景标为未测。

| 场景 | 操作与观察 |
| --- | --- |
| A1 建链 | 开盖，等待连接，保留至少 60 秒，记录意外断开或重连 |
| A2 普通点播 | iPhone → Mac → iPhone，记录切换耗时、暂停、是否需要点横幅 |
| A3 双直播 | iPhone 直播持续时在 Mac 起播，观察 2 秒、5 秒、40 秒及 60 秒的归属 |
| A4 锁屏 | 分别记录 iPhone 锁屏、亮屏时刻和两端播放状态，不把熄屏直接当作暂停 |
| A5 手动切回 | 记录点击横幅或选择系统输出的时刻，区分自动选择和用户操作 |
| A6 通话 | 在同意测试的通话中记录接听、挂断和媒体恢复，不记录号码或谈话内容 |

从研究工作树执行。已有文件也可直接替换这两个路径。只有抓包时省略 `--mac-log` 及其参数。

```sh
python -m tools.smart_routing_lab.cli parse-capture "$A_DIR/group-a.pklg" \
  --group-a --mac-log "$A_DIR/mac.log" > "$A_DIR/comparison.json"
```

- `ms` 相对两路最早事件，日志只输出分类。缺少已确认通道的有效帧或所给日志时间区间不重合时返回 2。区间重合不证明事件存在因果关系。中途开始的启发式帧标为 `psm_confirmed=false`。当前按基本 L2CAP SDU 解析，未实现 ERTM 控制字段、分段与 FCS 解封，异常帧须先核实传输模式。
- `0x4D` 对照 Java 初始化帧，偏移从规范化帧头的 0 开始。`0x14` 保留顺序与匿名地址，按实验格式检查长度。`0x4F` 只列长度和同句柄、方向、CID 上相邻载荷的变化偏移（从载荷 0 开始），跨重连需另行分段，不推断请求与响应。未观察到某帧时，先确认采集完整性。
- 发出的 `0x10` 按消息类型与 Java 模板比较已知键和非身份值，未知键只计数。收到的 `0x11` 单独记录。原始身份字段、应用名、未知载荷和日志正文不进入报告。报告也应在人工复核后再分享。
- PacketLogger 记录长度不包含长度字段本身，参考 [Wireshark 读取器](https://github.com/wireshark/wireshark/blob/master/wiretap/packetlogger.c)。旧实验工具生成的非标准合成文件应重新生成，原始文件保持不动。
