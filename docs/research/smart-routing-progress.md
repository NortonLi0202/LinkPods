# Apple Smart Routing 研究进度与交接账本

> **最后更新**：2026-12-19 | **研究分支**：`research/apple-smart-routing`（已隔离至独立 worktree `.worktrees/apple-smart-routing`，基于 `main` @ `d3093a4` / LinkPods `v2.0`，仅本地提交、未推送、未发布）
> **目标硬件上下文**：Mac mini (Apple Silicon, macOS 27.3) / Samsung Galaxy Tab S9 (`SM-X810`, 未 Root) / iPhone / AirPods Pro 3

---

## 1. 验收等级进度总览（L0–L8）

| 等级 | 里程碑定义 | 当前状态 | 证据 / 阻塞原因 |
| --- | --- | --- | --- |
| **L0** | 完成现有源码与公开资料审计 | **已完成** | [apple-smart-routing.md](apple-smart-routing.md) 能力矩阵 + 7 个开源项目与 Apple 框架交叉核对 |
| **L1** | 协议编码与解码通过测试 | **已完成** | `tools/smart_routing_lab/protocol/`（OPACK + AACP + `LinkPodsJavaBridge`）及 `SmartRouting.java` 扩展解码器全部通过 `test_protocol.py`、`PeerRoutingTest.java`、`RoutingTest.java` |
| **L2** | 双向路由状态机离线验证通过 | **已完成** | 18/18 确定性场景直连 LinkPods 真实 Java 字节码通过；Native / Hybrid / Fallback 各 10,000 轮（合计 30,000 轮）随机种子仿真完成 |
| **L3** | 真实苹果协议样本回放验证通过 | **已完成（公开脱敏样本）** | 7/7 公开脱敏 wire 样本 + `.pklg`/`btsnoop` L2CAP 分片重组回放 + macOS/Android 日志对齐通过（注：本机真实 AirPods Pro 3 `.pklg` 现场抓包待授权补充） |
| **L4** | 真实 AirPods 控制通道建立成功 | **待授权 / 硬件阻塞** | `SM-X810` (`X810ZCS6EZK1`) 既有实测免 Root 4/4 次 20 s 超时；本轮任务未授权真机操作与抓包 |
| **L5** | 双设备连接持续共存 | **待授权验证** | H1/H3 需真机抓包定位 23:01 双链共存前置条件及 `VendorID=0x004C` 门控边界 |
| **L6** | 双向音频流转实际有声 | **Fallback 已有 n=1，Native 待验证** | `ROOTLESS_RESEARCH.md` 23:25 已验证 Fallback `before=0` 双 Profile 释放 n=1；Native 免 Root 尚未打通 |
| **L7** | 连续 100 轮真实交接成功率 ≥ 99% | **未开始** | 依赖 L4–L6 与显式设备测试授权 |
| **L8** | 锁屏、通话、直播、异常恢复长期稳定性 | **未开始** | 依赖 L7 与多场景真机验收 |

---

## 2. 本轮已完成工作

1. **第一至三阶段（L0/L1）**：
   - 创建独立研究分支 `research/apple-smart-routing`，保留原工作区干净，未擅自提交或推送。
   - 完整审计 LinkPods 核心协议与策略源码，建立五分类能力矩阵，系统核对 `librepods`、`podsd`、`MyPods`、`tether`、`OPAirPods`、`airpods-switch`、`OpenPodsMax` 与 Apple 官方机制。
   - 产出完整字段表与状态机规范：[aacp-protocol.md](aacp-protocol.md)、[apple-smart-routing.md](apple-smart-routing.md)。
2. **第四至五阶段（L1–L3 工具链）**：
   - 建立零第三方依赖的 `tools/smart_routing_lab/` 实验平台，包含完整 Apple OPACK/AACP 编解码器、持久 JVM `LinkPodsJavaBridge`（直接复用 LinkPods 生产 Java 类）、虚拟时钟与故障注入传输层、虚拟 AirPods/iPhone/Android/Mac 仿真世界、`.pklg`/`btsnoop` 解析与 L2CAP 分片重组器、确定性脱敏器、macOS 统一日志与 Android logcat 时间线同步器。
   - 已通过 `tools/tests/test_smart_routing_lab.py` 集成至 `python tools/project.py test`。
3. **第六阶段（实验与 H1–H8 评估）**：
   - 执行 18 项确定性场景（Java 字节码直连）与 30,000 轮随机种子蒙特卡洛仿真 + 8,000 轮评分模型对比，完整记录于 [smart-routing-experiments.md](smart-routing-experiments.md)。
   - 完成 H1–H8 逐项证据、反例、置信度与下一步评估：[rootless-feasibility.md](rootless-feasibility.md)。
4. **第七阶段（安全源码改进与回归测试）**：
   - 升级 `apps/android/src/local/airpods/handoffprobe/SmartRouting.java`：支持完整 Apple OPACK 标签（`0xEF` 无限字典、`0xDF` 无限数组、`0x35`/`0x36` 浮点、`0x70..0x94` 原始字节、`0x05` UUID、`0x06` Date、`0xC1..0xC4` 扩展后向引用）并修复长串长度位宽（`1 << (tag - 0x61)`），消除新版 iOS 扩展字段导致 `0x11` 整包丢弃的风险。
   - 增强 `apps/android/src/local/airpods/handoffprobe/PeerRoutingPolicy.java` 与 `HandoffService.java`：在 `keepLocal` 模式下识别远端通话（`0x0E sourceType == 1` 或 `PeerRoutingPolicy.isCallActive()`），避免在用户接听 iPhone 电话时触发 `retryKeepLocal()` 反抢。
   - 补齐 `PeerRoutingTest.java`、`test_handoff_service.py`（`test_keep_local_remote_call` 双包序直测真实 `HandoffService`）与 `test_simulator.py` 回归测试，并修正 `opack.py` `decode()` 对显式多字节小整数（`0x30..0x33`）对象表注册一致性，确保 `CONTROL_ONLY` 与全部既有测试零破坏。

---

## 3. 新发现与已排除路线

### 新发现
- **OPACK 解码缺失等同于静默丢包**：10,000 轮蒙特卡洛仿真显示，一旦 `ReverseBannerTapped` 等 `0x11` 消息在 5 s 宽限期内丢失或解析失败，Android 会误将 `ownership=false` 推迟并在 5 s 后反抢；补齐 `SmartRouting.java` 的完整 OPACK 支持直接消除了新版 iOS 字段演进导致的同类隐患。
- **`keepLocal` 远端通话双序竞争**：当 iPhone 来电时，AirPods 同时产生 `0x0E (type=1)` 与 `0x09 (ownership=false)`；仅拦截 `0x0E` 仍会在 `release("ownership-loss")` 中触发 `retryKeepLocal()`，必须同时联动 `hasActivePeerCall()` 与 `peerPolicy.isCallActive()` 才能在任意包序下保护通话。
- **双帧接管抗丢包优势**：仿真对比证实 `ShowNearbyUI` + `Hijackv2` 双帧序列在 2% 丢包下（100.0%）优于单帧 `minimal_no_ui`（99.839%）。

### 已排除路线
- 直接调用小米 `MiuiBluetoothContentProvider` 或 OPPO `AirPodsManager`：无公开 SDK，校验系统签名与调用包名。
- 使用公开 BLE `BluetoothDevice.createL2capChannel()` 替代 Classic `PSM 0x1001`：仅面向 BLE L2CAP CoC，不承载 Classic AACP。
- 无 Root 修改 Android 本机 SDP Device ID (`VendorID=0x004C`)：Android 无公开 API。
- 在无 iPhone App 时通过主动断链强求 iPhone 自动续播（H8）：断链无法让 iOS 自动恢复已暂停的播放器，反而破坏已有连接（H7）。

---

## 4. 未解决问题与需授权的下一步任务

以下 L4–L8 关键验证**需要用户明确授权真实设备操作与抓包**后集中执行：

1. **A 组基线采集（Mac + iPhone + AirPods Pro 3）**：
   - 需授权：在 Mac mini 上运行 `/usr/bin/log stream` 录制 `audioaccessoryd`/`CoreAudio` 日志，并在安装 Apple *Additional Tools for Xcode*（`PacketLogger.app`）或 Bluetooth Diagnostic Profile 后抓取真实 `.pklg` 双向切换样本，用 `parse-capture` 离线脱敏解析，逐字节核对真机 `0x4D`/`0x14`/`0x4F` 与 OPACK 键。
2. **B 组诊断与 H1/H2/H3 隔离实验（`SM-X810` + iPhone + AirPods Pro 3）**：
   - 需授权：开启 `SM-X810` 开发者选项蓝牙 HCI snoop（`btsnoop_hci.log`）并拉取脱敏解析，确认 `0x1001` 20 s 超时具体卡在 L2CAP 哪一步；执行 2×2 连接顺序矩阵定位 23:01 双链共存前置条件。
3. **跨栈对比（若有已合入 AOSP `#371713238` 的 ColorOS 16 / Android 16 QPR3 / Android 17 真机）**：
   - 验证免 Root `0x1001` 握手后，在真实非 `0x004C` 设备上 AirPods Pro 3 是否推送 `0x2E`/`0x0E` 与放行 `0x10`/`0x11` 中继。
4. **代码审查与主线合并**：
   - 研究分支 `research/apple-smart-routing` 已隔离至独立 worktree（基于 `main` @ `d3093a4`）并按“协议/路由源码修复 → 实验平台 → 研究文档”整理为清晰本地提交，待用户审查后再决定是否推送或合并 PR。

### A 组采集准备更新（离线）

已补[六场景操作单与比对命令](apple-smart-routing.md#6-a-组采集与离线比对操作单)。修正 PacketLogger 长度、端序、通道归属与 Mac 日志时区处理。原 L3 的 PacketLogger 自生成回放存在读写器共享长度错误，不能作为真实 PacketLogger 兼容证据。独立字节样本、合成日志及 Java 对照只验证离线工具。尚无本机 A 组样本，L4–L8 状态不变，未改动生产路由、Vendor ID 或降级策略。
