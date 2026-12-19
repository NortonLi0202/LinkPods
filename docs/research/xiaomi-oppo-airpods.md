# 小米 HyperOS 与 OPPO ColorOS 原生 AirPods 实现调研及可复用方案

> 本文保留调研时的实证与判断（核对日期：2026-12-15）。文中“可复用方案”属于待排期评估的工程建议，**不等于已在 LinkPods 源码实现或通过真机验收**；当前源码行为以 [SPEC.md](../../SPEC.md) 为准，真机验收状态以 [问题台账](../issues/README.md) 为准，免 Root 上手与共存设计见 [rootless-airpods.md](../design/rootless-airpods.md)。
>
> 证据分级说明：
> - **`[原厂固件静态反编译]`**：直接提取公开固件库中的原厂 APK / JAR / 配置文件并经 `dexdump` 反汇编核对。
> - **`[一手社区源码与Issue]`**：直接核对开源项目源码（`LibrePods`、`Chloeyayo/airpods-off-fix`、`YeFeng233/HyperPods-X`、`Mo-SeTian/HyperPods`、`CAPod`）及官方 Issue Tracker。
> - **`[官方文档]`**：来自 Apple、Android、OPPO 开放平台、小米开发者平台的公开文档。
> - **`[待真机验证]`**：尚未在本项目目标设备上完成实机抓包或听感确认的结论。

---

## 1. 核心结论总览

AirPods 的协议解析与控制逻辑**不在 Linux 内核中**，而位于 Android 用户态三层：蓝牙协议栈原生库（`libbluetooth_jni.so` / `libbluetooth_qti.so`）、系统蓝牙服务进程（`com.android.bluetooth`）与厂商特权配件组件。

小米与 OPPO 均未获得苹果专属私有授权通道，底层与 LinkPods 使用同一套 **Apple BLE `0x004C` 广播 + 经典蓝牙 L2CAP `PSM 0x1001`（4097，AAP/AACP）** 协议。两家体验优势来自系统签名特权、蓝牙栈修复与系统级进程集成，且**均未实现与 iPhone 的 AACP Smart Routing 双向自动音频交接**。

| 维度 | 小米 HyperOS 3.1 / 4（国行） | OPPO / 一加 ColorOS 16（国行） | 对 LinkPods 的直接意义 |
| --- | --- | --- | --- |
| **控制通道与进程** | `com.xiaomi.bluetooth` 内 `AirCore` / `airlibrary`，经典 L2CAP `PSM 0x1001` (`BluetoothSocket`) | `com.android.bluetooth` 内 `com.oplus.bluetooth.feature.airpods.AirPodsManager`，直接调用 `createL2capSocket(4097)` | 与 LinkPods [AapProbe.java](../../apps/android/src/local/airpods/handoffprobe/AapProbe.java) 同协议同通道 |
| **BLE 弹窗与发现** | `com.android.bluetooth` 扫描到 `0x004C` 广播后直推 `MiuiBluetoothContentProvider.call("onAppleScanResult")` | `com.heytap.accessory` 负责周边发现与弹窗；`com.heytap.mydevices` 负责设备页 UI | 第三方无系统直推权限，前台 BLE 电量只能走标准 `BluetoothLeScanner` 降级 |
| **AOSP `#371713238` L2CAP 栈修复** | HyperOS 3 / 3.1 尚未进入 LibrePods 免 Root 栈白名单；部分机型仍遇 L2CAP 协商拒连或超时 | ColorOS 16 / OxygenOS 16 / realme UI 7.0 已包含 L2CAP 阻塞修复，无通道冲突时可免 Root 直连 | 印证 LinkPods“直连优先、按需桥接”路线正确；新系统直连更顺，旧栈仍需桥接 |
| **与第三方 App 共存** | 国行 `com.xiaomi.bluetooth` 占用唯一 `0x1001` 通道，与第三方 AACP 应用冲突 | 国行 `AirPodsManager` 占用 `0x1001` 并在建链时主动写入 AAP 设置帧；高频抢链会触发断连 | 握手失败不能直接归因于缺 Root，必须区分系统服务占用与底层协议不支持 |
| **SDP VendorID `0x004C` / Smart Routing** | 未对第三方放开，官方未宣称与 iPhone 的 AirPods 无缝自动交接 | `[原厂固件静态反编译]` `bt_did.conf` 明确为 `vendorId = 0x079A`；`AirPodsManager` 零 Smart Routing 代码 | **与 iPhone 双向自动音频交接仍是 LinkPods 相对两家原厂的独立价值** |
| **公开第三方 API / SDK** | 无（`MiuiBluetoothContentProvider` 校验 Provider 权限与系统签名） | 无（OPPO 开放平台无 AirPods 状态/控制接口） | 排除直接复用厂商私有接口的方案 |

---

## 2. OPPO ColorOS 16 一手实证

### 2.1 原厂固件静态反编译实证（`op5e8el1`）

核对对象为公开固件库 `dumps.tadiphone.dev` 中的 OPPO 国行 Android 16 / ColorOS 16 固件 `dumps/oppo/op5e8el1`（`sys_mssi_64_64only_cn_armv82-user 16 BP2A.250605.015`）`[原厂固件静态反编译]`：

1. **SDP Device ID 配置（`system/system/etc/bluetooth/bt_did.conf`）**：
   - 主记录 `[DID1]` 明确配置为 `vendorId = 0x079A`（GuangDong Oppo Mobile Telecommunications Corp., Ltd.）、`productId = 0x1200`、`version = 0x1436`，未全局伪装 Apple VendorID `0x004C`。
2. **核心未混淆类（`system_ext/framework/oplus_bluetooth_common_ext.jar`）**：
   - `com.oplus.bluetooth.feature.airpods.AirPodsManager`（运行在 `com.android.bluetooth` 进程内，83 个方法）：
     - **设备识别（`isAirPodsDevice`）**：不依赖蓝牙显示名称，而是通过 `BluetoothDevice.getUuids()` 检查 Apple AAP UUID `74ec2172-0bad-4d01-8f77-997b2be0722a` 与 `4715650b-5e9d-4ac2-b898-a4fc0aa5df78`。
     - **型号映射表（`MODEL_MAP`）**：涵盖 `A1523`–`A3184`，包含 AirPods 1/2/3/4/4 (ANC)、AirPods Pro 1/2/3（`A3063`/`A3064`/`A3065`）及 AirPods Max（Lightning `A2096`、USB-C `A3184`）。
     - **通道建立（`lambda$connectToAirPodsSocket$2`）**：直接调用隐藏方法 `BluetoothDevice.createL2capSocket(4097)`（`0x1001`，`secure=true`），随后 `socket.connect()` 并进入 `handleAirPodsSocket()`。
     - **Smart Routing 核查**：全部 83 个方法中**无** `0x10` OPACK 路由请求、`0x09 id=6` ownership 切换或跨设备音频交接逻辑，纯单机控制。
   - `com.oplus.bluetooth.feature.airpods.AirPodsMediaController`：
     - 处理入耳检测自动暂停/恢复：记录 `mIPausedTheMedia`（仅恢复由自身暂停的媒体）与 `AUTO_PLAY_THRESHOLD`（摘下超时后戴回不自动续播）。
     - 处理对话感知（`CA_LEVEL_SPEAKING_START` / `CA_LEVEL_SPEAKING_STOP`）：在蓝牙进程内通过 `AvrcpTargetService` / `AvrcpVolumeManager` 线性压低并在停止说话后恢复音量。
3. **建链初始化字节帧（`AirPodsManager.handleAirPodsSocket`，`classes.dex` 偏移 `0x0b8dd8`–`0x0b8ea4`）**：

| 字节帧（HEX） | 长度 | 协议含义 |
| --- | --- | --- |
| `00 00 04 00 01 00 02 00 00 00 00 00 00 00 00 00` | 16 B | AACP `HANDSHAKE` |
| `04 00 04 00 4d 00 ff 00 00 00 00 00 00 00` | 14 B | `SET_FEATURE_FLAGS`（`0x4D`，`0xFF`） |
| `04 00 04 00 0f 00 ff ff ff ff` | 10 B | `REQUEST_NOTIFICATIONS`（`0x0F`） |
| `04 00 04 00 17 00 00 00 10 00 10 00 08 a1 02 42 0b 08 0e 10 02 1a 05 01 40 9c 00 00` | 28 B | `0x17` 扩展特征配置包（Protobuf） |
| `04 00 04 00 17 00 00 00 10 00 11 00 08 7e 10 02 42 0b 08 4e 10 02 1a 05 01 00 00 00 00` | 29 B | `0x17` 扩展特征配置包（Protobuf） |
| `04 00 04 00 09 00 28 01 00 00 00` | 11 B | `settingId=0x28`（对话感知初始化） |
| `04 00 04 00 09 00 0a 02 00 00 00` | 11 B | `settingId=0x0A`（入耳检测） |
| `04 00 04 00 09 00 26 02 00 00 00` | 11 B | `settingId=0x26`（个性化音量关闭） |
| `04 00 04 00 09 00 34 02 00 00 00` | 11 B | `settingId=0x34`（禁用“关闭降噪”模式，与 `Chloeyayo/airpods-off-fix` 拦截帧逐字节一致） |

### 2.2 协议栈修复、地区差异与共存边界

- **AOSP Issue `#371713238` 修复**：Google Issue Tracker `#371713238`（*"L2CAP extended flow control packet blocks socket"*）记录了旧版 Fluoride 栈在 `l2c_fcr_chk_chan_modes` 校验扩展流控导致 AirPods 经典 L2CAP 建链阻塞或被拒的问题；上游在 Android 16 QPR3 / 2026 年 3 月合入修复 `[官方文档]`。LibrePods 官方文档明确将 **ColorOS 16、OxygenOS 16、realme UI 7.0** 列入免 Root 栈白名单，但同时注明依赖 VendorID `0x004C` 的多点切换/助听器等高级特性仍需 Root `[一手社区源码与Issue]`。
- **国行 vs 海外版及通道竞争**：国行 ColorOS 16 由 `com.android.bluetooth`（`AirPodsManager`）+ `com.heytap.accessory` + `com.heytap.mydevices`（`AirpodsBluetoothManager` / `AirpodsSettingActivity`）协同提供原生弹窗与控制；海外版 OxygenOS 16 共享底层栈修复但通常不带完整国行 AirPods 控制面板 `[一手社区源码与Issue]`。
  - LibrePods Issue `#726`（OPPO Find X9 初始握手失败）与 `Chloeyayo/airpods-off-fix` 的无 Root 守护进程 `BtHold.java` 共同印证：在国行 ColorOS 16 上，系统进程会占用 `PSM 0x1001` 并下发设置帧，第三方高频重开 socket 会直接触发通道竞争并踢断蓝牙连接；在系统刚连上蓝牙的瞬间立刻开 `0x1001` 还可能吞掉 AirPods 入耳连接提示音 `[一手社区源码与Issue]`。

---

## 3. 小米 HyperOS 3.1 / 4 一手实证

### 3.1 国际版裁剪实证与国行架构

1. **国际版固件静态反编译（`fuxi OS3.0.303.0.WMCMIXM`）**：
   - 从 `dumps.tadiphone.dev` 提取小米 13 国际版 HyperOS 3.1 的 `system_ext/app/BluetoothExtension/BluetoothExtension.apk`（27.1 MB，5 个 DEX）并经 `dexdump` 扫描：`[原厂固件静态反编译]` 仅包含基础 `MiuiBluetoothContentProvider`，**不存在** `airlibrary` / `fastconnect.airpods` 类与 AirPods 控制字符串，实证部分国际版/老机型固件裁剪了原生 AirPods 模块。
2. **国行 HyperOS 3.1 / 4 实现链路**：
   - 交叉核对 `dumps/xiaomi/dada`（`16OS3.1.260615` 国行目录与 `privapp_allowlist_com.xiaomi.bluetooth.xml`）及 `YeFeng233/HyperPods-X`（`NativeAacpHost.java`、`NativeControlHost.java`、`LidRelayHost.java`、`NativeAirPodsDialogAdapter.java`）与 `Mo-SeTian/HyperPods` 一手 Hook 源码 `[原厂固件静态反编译]` `[一手社区源码与Issue]`：
     - **BLE 零额外扫描直推**：`com.android.bluetooth`（`UID = BLUETOOTH_UID`）将扫描到的 Apple `0x004C`（`0x07 0x19`）广播直接通过 `MiuiBluetoothContentProvider.call("onAppleScanResult", ...)` 推送至 `com.xiaomi.bluetooth`，驱动 `MiuiAirPodsFastConnectController` 弹窗与 `MiuiBluetoothNotification.showConnectToastForAirPods` 超级岛提示。
     - **L2CAP `0x1001` 控制引擎（`AirCore` / `airlibrary`）**：由 `com.xiaomi.bluetooth.modules.airlibrary.db.AirLocalStorage.isFeatureSupport(ctx, device, "ConnectL2cap")` 结合云控与型号（缓存于 `SharedPreferences("AirpodsModel")`）放行后，通过标准 `BluetoothSocket`（`TYPE_L2CAP`, `PSM 0x1001`）维持唯一 AACP 会话，承载电量、降噪控制及 HyperOS 4 运动数据订阅。
     - **系统内部总线**：通过 `content://com.android.bluetooth.ble.app.headsetdata.provider`（`getAirpodsState`、`airpodsRepository`）和 `OfflineFindProvider` 向设置页与融合设备中心（`com.milink.service`）同步状态与下发 `air_anc` 等指令。`NativeControlHost.java` 实证该 Provider 同时校验 Provider 权限与调用方包名/系统签名策略，普通第三方应用无法调用。

### 3.2 与第三方应用的冲突与公开 API

- **通道独占与底层栈门槛**：HyperOS 3 / 3.1 尚未进入 LibrePods 的免 Root 协议栈白名单，社区在多款高通（`libbluetooth_qti.so`）与联发科小米机型上持续报告 L2CAP 超时、`W4_L2CAP_CON_RSP` 与 `PEER_CONFIG_REQ` 断连（LibrePods Issues `#335`、`#413`、`#873`、`#945`）；在搭载原生 AirPods 服务的国行固件上，`com.xiaomi.bluetooth` 还会与第三方应用争夺唯一 `0x1001` 会话 `[一手社区源码与Issue]`。
- **HyperOS BLE 硬件过滤坑**：CAPod Issue `#603` 实证 HyperOS 设备存在硬件卸载过滤（Offloaded Filtering / Batching）在蓝牙音频连接后丢弃第三方 App 的 Apple BLE 广播的问题，需关闭硬件卸载过滤改用软件过滤 `[一手社区源码与Issue]`。
- **公开 API 核查**：小米开放平台（`dev.mi.com`）仅提供面向 `MediaSession` 投射路由选择器的 `MiPlayAudioManager`（`com.mi.milink:miplay-open-sdk:1.0.0`），无任何公开 AirPods 状态读取或控制接口 `[官方文档]`。

---

## 4. 对 LinkPods 可复用的方案清单（提案，尚未实现）

以下条目按确定性与免 Root 边界分为三类；前两类可作为后续 LinkPods 迭代的候选输入，落地前均须按 [SPEC.md](../../SPEC.md) 与 [问题台账](../issues/README.md) 补齐主机测试与真机验收。

### 4.1 第一类：可直接落地的免 Root 代码改进（高确定性）

1. **`AapProbe` 增加 `BluetoothSocket` 多签名隐藏构造器兜底与建链策略优化**（`[已合入 v2.0 源码并过主机测试，待真机验证]`）
   - **已实现**：[AapProbe.java](../../apps/android/src/local/airpods/handoffprobe/AapProbe.java) 在 `createL2capSocket` / `createInsecureL2capSocket` 抛出 `NoSuchMethodException` 时，按 Android 12–16 常见 5 种签名回退调用 `BluetoothSocket` 隐藏构造器（`TYPE_L2CAP = 3`、`PSM = 0x1001`、AAP UUID），并保留原有 `COMPATIBILITY_REQUIRED` 分类与 Root 边界；主机测试见 `tools/tests/test_aap_probe.py`。OPPO 优先 `secure=true` 的顺序调整仍待真机对照验证。

2. **使用 SDP UUID 精准识别已配对 AirPods（替代按蓝牙名称猜测）**（`[已合入 v2.0 源码并过主机测试，待真机验证]`）
   - **已实现**：[MainActivity.java](../../apps/android/src/local/airpods/handoffprobe/MainActivity.java) 新增 `hasAirPodsUuid`，首次选配已配对设备时优先匹配 Apple AAP UUID（`74ec2172-0bad-4d01-8f77-997b2be0722a` / `4715650b-5e9d-4ac2-b898-a4fc0aa5df78`，共享定义于 [AapPackets.java](../../apps/android/src/local/airpods/handoffprobe/AapPackets.java)），未命中再回退名称匹配；主机测试见 `tools/tests/test_main_activity.py`。型号能力门控仍严格以 AACP `INFORMATION` 字段为准（见 [docs/airpods-models.md](../airpods-models.md)）。

3. **`EarbudCommands` 补齐 `0x34` 允许“关闭降噪（Off）”模式协议帧**（`[已合入 v2.0 源码并过主机测试，待真机验证]`）
   - **已实现**：[EarbudCommands.java](../../apps/android/src/local/airpods/handoffprobe/EarbudCommands.java)、[AirPodsModels.java](../../apps/android/src/local/airpods/handoffprobe/AirPodsModels.java) 与 [ControlSession.java](../../apps/android/src/local/airpods/handoffprobe/ControlSession.java) 已支持 `OFF_LISTENING_MODE = 0x34`；请求切 `MODE_OFF` 且当前会话尚未观察到 `0x34=1` 时自动前置发送 `04 00 04 00 09 00 34 01 00 00 00`；主机测试见 `apps/android/tests/EarbudCommandsTest.java`。

4. **入耳检测暂停/续播防误触与对话感知音量平滑思路（应用层实现）**（入耳检测暂停/续播 `[已合入 v2.0 源码并过主机测试，待真机验证]`；对话感知应用层音量平滑 `[尚未实现]`）
   - **已实现**：新增 [EarDetectionPolicy.java](../../apps/android/src/local/airpods/handoffprobe/EarDetectionPolicy.java)（解析 AACP `0x06` 报告、单耳在盒另一耳佩戴保持播放、记录自身暂停来源 + 60 秒续播阈值、首次基线不误触发），并经 [PlaybackWatch.java](../../apps/android/src/local/airpods/handoffprobe/PlaybackWatch.java)、[HandoffService.java](../../apps/android/src/local/airpods/handoffprobe/HandoffService.java) 与 [LinkPodsUi.java](../../apps/android/src/local/airpods/handoffprobe/LinkPodsUi.java) 按耳机提供默认关闭的可选开关（仅在 `AUTO_HANDOFF`、非通话、未让出且目标输出确认为当前耳机时生效，`CONTROL_ONLY` 永不主动暂停）；主机测试见 `apps/android/tests/EarDetectionPolicyTest.java` 与 `tools/tests/test_handoff_service.py`。
   - **待评估项**：对话感知（`CA_LEVEL_SPEAKING_START` / `STOP`）应用层 `AudioManager` 音量平滑压低与恢复仍待后续按需评估。

5. **型号码参考补全、自动建链轻微延迟与 OEM 通道冲突诊断**（建链延迟与 OEM 通道占用诊断 `[已合入 v2.0 源码并过主机测试，待真机验证]`；AirPods Max 型号码纳入 `[尚未实现]`）
   - **已实现**：[HandoffService.java](../../apps/android/src/local/airpods/handoffprobe/HandoffService.java) / [ControlSession.java](../../apps/android/src/local/airpods/handoffprobe/ControlSession.java) / [AapProbe.java](../../apps/android/src/local/airpods/handoffprobe/AapProbe.java) 已对蓝牙事件自动启动的直连会话增加 800 ms 退避；[ConnectionPolicy.java](../../apps/android/src/local/airpods/handoffprobe/ConnectionPolicy.java) 已在重试后仍无握手回应或连接失败时明确提示可能是系统自带耳机服务占用了控制通道（主机测试见 `ConnectionPolicyTest.java`）。
   - **待验证项**：OPPO 原厂 `MODEL_MAP` 列出的 AirPods Max Lightning（`A2096`）与 USB-C（`A3184`），纳入 [AirPodsModels.java](../../apps/android/src/local/airpods/handoffprobe/AirPodsModels.java) 前仍须完成真机 `INFORMATION` 布局与实际能力验证。

### 4.2 第二类：免 Root 降级层可借鉴方案（对应 [rootless-airpods.md](../design/rootless-airpods.md) N05，`[已合入 v2.0 源码并过主机测试，待真机验证]`）
- **已实现**：新增 [BleBatteryParser.java](../../apps/android/src/local/airpods/handoffprobe/BleBatteryParser.java)、[BleBatteryPolicy.java](../../apps/android/src/local/airpods/handoffprobe/BleBatteryPolicy.java) 与前台按需扫描器 [BleBatteryScanner.java](../../apps/android/src/local/airpods/handoffprobe/BleBatteryScanner.java)（默认关闭，设置页按需开启并申请 `BLUETOOTH_SCAN` `neverForLocation`，默认启用软件过滤避开 HyperOS CAPod `#603` 硬件卸载过滤丢包，多副同型号冲突报 `AMBIGUOUS`、30 秒过期失效、切目标清空，绝不解锁降噪或交接）；主机测试见 `apps/android/tests/BleBatteryPolicyTest.java`。

### 4.3 第三类：明确不可复用 / 不可照搬的能力边界

| 能力 | 不可复用原因 |
| --- | --- |
| 直接调用小米 `MiuiBluetoothContentProvider` 或 OPPO `AirPodsManager` | 无公开 SDK；小米 Provider 校验系统签名与调用方包名，OPPO 控制引擎内置于 `com.android.bluetooth` 进程 |
| 零额外耗电的系统蓝牙栈直推 BLE 广播（`onAppleScanResult`） | 依赖修改 `BLUETOOTH_UID` 系统蓝牙进程 |
| 借厂商方案免 Root 实现与 iPhone 的无缝双向音频交接 | 两家均未伪装 Apple VendorID `0x004C`（OPPO `bt_did.conf` 实证 `0x079A`），也未实现 AACP Smart Routing |
| 免 Root 绕过旧版 Android 12–15（含未修补机型）的 L2CAP 阻塞 | 仅 ColorOS 16 / OxygenOS 16 / realme UI 7.0 / Android 16 QPR3 / Android 17+ 包含 AOSP `#371713238` 修复；旧栈仍依赖按需兼容桥接 |

---

## 5. 一手来源与核对索引

- **原厂固件公开库（静态反编译核对，原始二进制不入 Git）**
  - OPPO 国行 Android 16 / ColorOS 16：`https://dumps.tadiphone.dev/dumps/oppo/op5e8el1/`（核对文件：`system_ext/framework/oplus_bluetooth_common_ext.jar`、`system/system/etc/bluetooth/bt_did.conf`、`system/system/etc/bluetooth/oplus_bt_stack.conf`）
  - 小米 13 国际版 HyperOS 3.1：`https://dumps.tadiphone.dev/dumps/xiaomi/fuxi/`（`OS3.0.303.0.WMCMIXM`，核对文件：`system_ext/app/BluetoothExtension/BluetoothExtension.apk`）
  - 小米 15 国行 HyperOS 3.1：`https://dumps.tadiphone.dev/dumps/xiaomi/dada/`（`16OS3.1.260615`，核对文件：`all_files.txt`、`system_ext/etc/permissions/privapp_allowlist_com.xiaomi.bluetooth.xml`）
- **官方文档与上游问题追踪**
  - Google Issue Tracker `#371713238`（*L2CAP extended flow control packet blocks socket*）：`https://issuetracker.google.com/issues/371713238`
  - Android `BluetoothDevice#createL2capChannel`（仅 LE）：`https://developer.android.com/reference/android/bluetooth/BluetoothDevice#createL2capChannel(int)`
  - Apple AirPods 自动切换条件说明：`https://support.apple.com/zh-cn/104988`
  - 小米澎湃 OS 开发者平台（含 `MiPlayAudioManager` SDK）：`https://dev.mi.com`
  - OPPO 开放平台：`https://open.oppomobile.com`
- **一手开源源码与社区 Issue**
  - `Chloeyayo/airpods-off-fix`（ColorOS 16 `AirPodsManager` 拦截与 `BtHold` 守护进程）：`https://github.com/Chloeyayo/airpods-off-fix`
  - `YeFeng233/HyperPods-X`（HyperOS 3.1/4 `NativeAacpHost`、`NativeControlHost`、`LidRelayHost`、`ClassicTransport`）：`https://github.com/YeFeng233/HyperPods-X`
  - `Mo-SeTian/HyperPods`（HyperOS `L2CAPController`、`MiBluetoothToastHook`）：`https://github.com/Mo-SeTian/HyperPods`
  - `librepods-org/librepods` 及相关 Issues（`#250`、`#335`、`#413`、`#429`、`#726`、`#873`、`#945`）：`https://github.com/librepods-org/librepods`
  - `d4rken-org/capod` 及 HyperOS 硬件过滤 Issue（`#603`、`#137`）：`https://github.com/d4rken-org/capod`
