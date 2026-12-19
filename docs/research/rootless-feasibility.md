# Android 免 Root 可行性突破研究（假设 H1–H8 独立评估）

> **研究原则**：严格遵循正常应用权限与公开兼容机制；不使用漏洞、系统注入、永久 Root、刷机或身份凭据获取。不预设“必须 Root”，也不预设“免 Root 必然完全等效苹果原生”。

---

## 1. 假设 H1–H8 逐项评估矩阵

### H1：双设备连接必须依赖 Apple Vendor ID（`0x004C`）

- **理论依据**：AirPods 在经典蓝牙建链后通过 SDP 查询主机的 Device ID Profile（PnP Information, `0x1200`）属性 `0x0201`（VendorID）与 `0x0205`（VendorIDSource）。苹果主机宣告 `0x004C` / `0x0001`，而普通 Android 主机宣告 OEM 厂商 ID（如 OPPO `0x079A`、三星 `0x0075`）。普通免 Root Android 应用无权修改 `com.android.bluetooth` 内的全局 SDP DID 记录。
- **支持证据**：
  1. `librepods-org/librepods`、`madeitdisfar/podsd`、`HanreichC/MyPods`、`zackb/tether` 均报告未宣告 `0x004C` 时 AirPods 往往限制多点切换或关闭 `0x10`/`0x11` Smart Routing 转发。
  2. OPPO ColorOS 16 `op5e8el1` 原厂固件 `bt_did.conf` 实证 `vendorId = 0x079A`，原厂 `AirPodsManager` 仅实现单机控制、未实现与 iPhone 多点切换。
  3. `SM-X810`（未 Root，`X810ZCS6EZK1`）在 `ROOTLESS_RESEARCH.md` 23:13/23:25/23:42 实测中，平板连接 A2DP 后 iPhone 失去音频且须平板同步释放 `A2DP + HFP` 后 iPhone 才能恢复。
- **反例 / 待隔离现象**：
  - `ROOTLESS_RESEARCH.md` 23:01 实测记录到：`SM-X810`（未 Root、日志 `ready=false`、无 AAP 握手、无 VendorID 伪装）与 iPhone **同时处于已连接态**，且按播放即可在两台设备间单次双向切换听感。但当时未记录该双链态最初是如何建立的（不排除先前历史状态、AirPods Pro 3 新固件特定连接顺序或双 ACL 缓存）。
- **验证方法**：在获得设备操作授权后，在干净重启蓝牙且未运行任何 Root 桥接的 `SM-X810` + iPhone + AirPods Pro 3 上，抓取 `btsnoop` + Mac/iPhone `PacketLogger`，按不同建链顺序（先 iPhone 后平板 vs 先平板后 iPhone）核对双方 ACL 句柄、SDP DID 响应包与 `0x2E` 列表。
- **实验结果**：离线仿真已分别建模 `require_apple_vid_for_multipoint=True`（Fallback 10,000 轮）与 `False`（Hybrid 10,000 轮）；真机对照尚待授权。
- **当前可信度**：**中高（约 75%）**——对“完整 AACP Smart Routing 转发”高度成立；对“AirPods Pro 3 能否在特定条件下容忍非 `0x004C` 双 A2DP 共存”仍需排除 23:01 反例。
- **下一步**：执行受控 H1/H3 建链顺序抓包对照实验。

---

### H2：AACP 控制连接（`PSM 0x1001`）与双设备音频连接可以独立存在

- **理论依据**：AACP 控制通道是独立于 AVDTP/A2DP（PSM `0x0019`）与 RFCOMM/HFP 的 L2CAP 逻辑信道（PSM `0x1001`）。只要底层 BR/EDR ACL 存在且协议栈未阻塞 L2CAP 扩展流控（AOSP `#371713238`），应用即可独立建立或断开 `0x1001` 而不改动 A2DP。
- **支持证据**：
  1. OPPO ColorOS 16（`vendorId=0x079A`）与 LibrePods Android 在 ColorOS 16 / OxygenOS 16 / realme UI 7.0 上免 Root 建立 `0x1001` 控制通道，实现单机降噪与电量控制。
  2. LinkPods `CONTROL_ONLY` 与 `AUTO_HANDOFF` 共享单一 `ControlSession`，在让出断开 A2DP 后仍保持 `0x1001` 在线监听 `0x2E`/`0x0E`/`0x11`（主机与仿真 `S10`、`S16` 全部通过）。
- **反例 / 限制**：
  - 在未修复 AOSP `#371713238` 的旧版 Android / One UI 蓝牙栈（如 `SM-X810` `X810ZCS6EZK1` 22:33 实测 4/4 次 20 s 超时）上，`0x1001` 仍无法免 Root 握手；另据 LibrePods Issue `#921`，仅断 A2DP 保留 `0x1001` 时部分固件会在 ~40 s 后主动触发被动 A2DP 重连（须压制）。
- **验证方法**：在已合入 AOSP `#371713238` 的 Android 16 QPR3 / ColorOS 16 / Android 17 真机上单独开启 `CONTROL_ONLY`，验证无 `0x004C` 下 `0x1001` 是否能握手以及是否收到 `0x2E`/`0x0E`。
- **实验结果**：OPPO 固件静态反编译已实证单机可行；离线仿真 100% 覆盖 `CONTROL_ONLY` 隔离与 40 s 被动重连压制。
- **当前可信度**：**高（90%）**——单机独立存在已获原厂实证；但“无 `0x004C` 时 `0x1001` 与另一台 iPhone 的双端 ACL 长期共存”仍受 H1 约束。
- **下一步**：在授权真机抓包中确认 `SM-X810` `0x1001` 20 s 超时具体卡在 L2CAP `Config Req/Rsp` 还是无响应。

---

### H3：不同连接顺序可能影响双设备共存状态

- **理论依据**：蓝牙连接发起方（Peripheral 主动回连 vs Host 主动发起）与 A2DP/HFP/ACL 建链顺序会影响 AirPods 固件内部的连接槽分配与主从角色切换（Role Switch）。
- **支持证据**：`ROOTLESS_RESEARCH.md` 23:01 观测到平板已连且 iPhone 在播时双端共存，而 23:13/23:25 从平板 `before=0` 主动拉起 A2DP 则出现单端独占并需双 Profile 释放。
- **反例**：23:01 实验未控制前置条件（原版 `lp.pods` 与实验版 `lp.pods.lab` 同时运行，且连接状态在实验开始前已存在），尚不能排除其他变量。
- **验证方法**：设计 2×2 真机顺序矩阵（① iPhone 先连再平板手动连；② 平板先连再 iPhone 选耳机；③ 耳机开盖自动回连两者；④ 仅连 A2DP vs A2DP+HFP），每组记录 ACL/A2DP/HFP 状态与双方听感。
- **实验结果**：尚待真机授权验证。
- **当前可信度**：**中（50%，待实证）**。
- **下一步**：纳入下一轮授权真机对照清单（单变量隔离，关闭原版并发）。

---

### H4：完整的能力声明和初始化流程可能影响路由功能开放

- **理论依据**：AirPods 在 `0x1001` 握手后依据 `0x4D`（Feature Flags）、`0x0F`（Notifications）、`0x10` `announce`（`newTipi=true`）以及新固件 `0x4F` 查询决定开放哪些通知与能力。
- **支持证据**：
  1. ColorOS 16 发送 `0x4D=0xFF`（比 LibrePods 的 `0xD7` 更宽）以及 `0x17` 扩展配置包。
  2. `madeitdisfar/podsd` 实证 LibrePods 的 `mediaInformation` 3 字节 OPACK 错误导致 iPhone 根本无法解析，从而收不到对端播放状态；修复编码后协同明显改善。
  3. 本轮审计发现 LinkPods `SmartRouting.java` 缺少 `0xEF`/`0xDF`/`0x36`/`0x70..0x94` 解码，会在 iOS 发送扩展 OPACK 字段时整包丢弃（本轮已修复）。
  4. LibrePods Issue `#782` 记录 fw `9442752` 未应答 `0x4F` 会导致 ~40 s 踢断。
- **反例**：若底层 L2CAP `0x1001` 握手本身超时（如 `SM-X810` 无 Root 时）或固件在 SDP 阶段已按非 `0x004C` 拦截 `0x10` 中继，则再完整的上层初始化包也无法生效。
- **验证方法**：在 `0x1001` 可握手的设备上，对比 `0x4D=0xD7` vs `0xFF`、是否发送 `announce`、`0x14` Priority List 与响应 `0x4F` 后耳机下发的 `0x2E`/`0x0E`/`0x11` 差异。
- **实验结果**：仿真验证了合法 OPACK 与 `ShowNearbyUI + Hijackv2` 双帧序列在 2% 丢包下将交接成功率由 99.839%（单帧 `minimal_no_ui`）提升至 100.0%（`linkpods_301`）。
- **当前可信度**：**高（85%，在 `0x1001` 已握手前提下）**。
- **下一步**：待取得真实 Mac `.pklg` 抓包后，逐字节对照 Mac 发送的 `0x4D`、`0x17`、`0x14` 与 `0x4F` 响应。

---

### H5：AirPods 自身可能具备无需持续 AACP 控制的音源仲裁能力

- **理论依据**：AirPods H2/H3 芯片在固件内维护两路音频流状态机；若双设备 A2DP 链路已同时建立，当其中一路 AVDTP 从 `OPEN` 进入 `STREAMING`（发送 `AVDTP_START`）时，固件可能直接切换解码器输入并向另一路发 AVRCP `PAUSE`。
- **支持证据**：`ROOTLESS_RESEARCH.md` 23:01 实测中，平板与 iPhone 日志均无 AAP 握手、无 `ROOTLESS connect/release`、无 Smart Routing 接管指令，但平板发声后 AirPods 直接出声且 iPhone 播放器被暂停，随后在 iPhone 点播放又直接恢复耳机出声。
- **反例**：一旦平板独占链路且 iPhone A2DP 未保持连接（23:13/23:42），AirPods 不会替未连 A2DP 的 iPhone 抢回音频；此时必须由 Android 主动断开 `A2DP + HFP`。
- **验证方法**：通过 `btsnoop` 检查 23:01 类共存场景下 Android 播放时是否仅发送了 `AVDTP_START`（无任何 AACP 包），以及 iPhone 侧是否收到 `AVRCP PAUSE` 或 `AVDTP_SUSPEND`。
- **实验结果**：仿真 `S17_hybrid_coexistence_preserve` 与 10,000 轮 `hybrid` 策略验证了：若此固件能力成立且双链已存在，Hybrid 策略不主动断链可实现 **0 次无效断连、~40 ms 模拟切换延迟、100% 模拟交接率**。
- **当前可信度**：**中（60%，已有单次真机现象支撑，但前置建链条件未可控复现）**。
- **下一步**：保留 Hybrid“绝不主动断开非本应用建立的已有 A2DP 连接”原则，并通过授权抓包确认双 A2DP 共存触发条件。

---

### H6：Android 系统原生蓝牙服务可能已经支持部分相关能力

- **理论依据**：Android 15/16/17 持续推进蓝牙栈现代化：AOSP `#371713238` 修复了 Fluoride L2CAP 扩展流控阻塞；Android 17 新增面向 `CompanionDeviceManager` 关联设备的公开 `BluetoothDevice.connect()` / `disconnect()` API；部分 OEM（OPPO/小米）在系统进程内集成了原生 AirPods 控制。
- **支持证据**：
  1. ColorOS 16 / OxygenOS 16 / realme UI 7.0 与 Android 16 QPR3 已包含 AOSP `#371713238` 修复，支持免 Root 建立 Classic L2CAP `0x1001`。
  2. `SM-X810` API 36 上 `BluetoothA2dp.connect()/disconnect()` 与 `BluetoothHeadset.disconnect()` 在授权普通应用下返回 `true` 并实机生效（23:25 实测 < 1 s 路由命中）。
  3. Android 17 `CompanionDeviceManager` 公开 API 已用 `javap` 核对并写入 `CompanionLink.java`。
- **反例 / 平台硬限制**：
  1. Android **没有任何公开 API** 允许普通应用修改本机 SDP Device ID (`VendorID=0x004C`)。
  2. 小米与 OPPO 的原生 AirPods 引擎均锁定系统签名/包名白名单，无公开第三方 SDK，且两家均未实现与 iPhone 的双向自动交接。
  3. `SM-X810` One UI 8.5 当前固件（`X810ZCS6EZK1`）尚未合入使 `0x1001` 免 Root 握手的栈修复。
- **验证方法**：核对 AOSP 提交记录、Android 17 SDK 公开签名与 OEM 固件静态反编译（已完成）。
- **实验结果**：已形成明确平台兼容分层结论。
- **当前可信度**：**高（95%，文档与静态反编译完全确认）**。
- **下一步**：保持直连优先；API 37 设备到位后实测 `CompanionLink` 公开路径。

---

### H7：保持现有连接并控制播放状态可能减少重新建链需求

- **理论依据**：冷建 BR/EDR ACL + A2DP 协商耗时 0.86–3.58 s（`SM-X810` 实测），而维持既有连接并仅切换音频状态可将延迟降至 `< 100 ms`（Native/Hybrid 仿真 p50 40–63 ms）。
- **支持证据**：
  1. `SM-X810` 23:01 已连接态实测：从静音 PCM 起播到 `AudioTrack` 命中目标路由仅 **26 ms**（对比 23:13 冷建 ACL **3583 ms**、23:25 热重连 **858 ms**）。
  2. 仿真 30,000 轮对比：Native p50 63 ms / Hybrid p50 40 ms vs Fallback p50 1386 ms。
- **反例 / 代价**：
  - 在**无 AACP 且非双链共存**的免 Root 场景下（23:13 实测），**保持连接反而会阻塞 iPhone 回连**（单断 A2DP 而滞留 HFP 导致 iPhone 93 秒无法回到 AirPods！）。因此“保持连接”仅在 Native（双端 AACP 在线）或已确认的 Hybrid（双端 A2DP 共存）下成立；在单端独占的 Fallback 模式下，空闲时必须彻底同步释放 `A2DP + HFP`。
- **验证方法**：已在 `SM-X810` 23:01 / 23:13 / 23:25 对比实测，并在仿真 `S17` vs `S18` 对比验证。
- **当前可信度**：**高（90%，附严格适用前提）**。
- **下一步**：严格区分“双链共存态（保持）”与“单端独占 Fallback 态（空闲双 Profile 释放）”。

---

### H8：iPhone 播放器恢复与蓝牙音频归属属于两个独立问题

- **理论依据**：蓝牙音频归属（AirPods 当前接收哪台主机的 A2DP/HFP 流）由蓝牙协议栈与 AirPods 固件管理；而 iOS 媒体播放器（Apple Music、Spotify、B站等）的 `PLAYING`/`PAUSED` 状态由 iOS `MediaRemote` / `AVAudioSession` 管理。当 iOS 失去音频路由时系统通常会暂停播放器，但当路由重新可用时，iOS 出于防止意外外放/打扰的设计，默认**不会**自动恢复已被暂停的媒体播放（除非用户手动点播、按耳机柄播放键发 AVRCP Play，或 iOS 侧有显式控制逻辑）。
- **支持证据**：
  1. `ROOTLESS_RESEARCH.md` 23:01 与 23:25 两次真机实测均一致确认：平板暂停并释放后，iPhone 保持暂停态不会自动续播；用户轻点一次 iPhone 播放键，声音立即回到 AirPods。
  2. 即使在纯苹果生态（Mac + iPhone + AirPods）中，Mac 停止播放后 iPhone 此前被暂停的音乐通常也不会自动重新播放，需手动按播放或捏耳机柄。
- **反例**：无；仅当用户主动按 AirPods 耳机柄播放键（AVRCP）或手动点 iPhone 播放时恢复。
- **验证方法**：已在 `SM-X810` + iPhone 真机确认（n=2 独立场景），后续可在 Mac + iPhone A 组对照中再次确认苹果原生一致表现。
- **当前可信度**：**极高（95%）**。
- **下一步**：将“音频归属干净交还（用户一键播放即可有声）”作为验收核心目标，不强求无 iPhone App 下的自动续播，更绝不为此破坏已有连接。

---

## 2. 免 Root 平台硬边界与最优工程路线结论

基于 H1–H8 的综合技术证据，当前免 Root Android 面临**两层明确平台边界**：

1. **边界一（蓝牙协议栈 L2CAP 阻塞，随系统演进逐步解除）**：Android 12–15 及未合入 AOSP `#371713238` 的 OEM 固件（含当前 `SM-X810` `X810ZCS6EZK1`）阻塞免 Root `PSM 0x1001` 握手；但 ColorOS 16 / OxygenOS 16 / Android 16 QPR3 / Android 17 已原生修复。
2. **边界二（SDP Device ID `VendorID = 0x004C` 权限壁垒，目前免 Root 不可突破）**：Android 无公开 API 修改本地 SDP PnP `0x1200` 记录。在 AirPods 固件以 `0x004C` 门控多点与 `0x10`/`0x11` Smart Routing 转发的限制下，**未 Root 且不装 iPhone App 的 Android 无法在平板独占播放时实时收到 iPhone 的“开始播放”控制信令并自动暂停平板**。

### 最优三层渐进架构（Native → Hybrid → Fallback）

1. **Native 层（最高体验）**：直连 `0x1001` 就绪（或用户显式授权的已有 Root 桥接就绪）且发现对端时，走完整 AACP Smart Routing（支持双向实时反抢、40 s 被动重连压制、通话最高优先级、完整 OPACK 解析）。
2. **Hybrid 层（零成本保护）**：无 AACP 但系统已存在双端 A2DP 连接时，绝不主动断开非本应用建立的连接，直接保留低延迟路由。
3. **Fallback 层（当前免 Root 最佳实用方案）**：无 AACP 且 A2DP 断开时，采用 150 ms 去抖 + `isMusicActive()` 过滤静音幽灵 Session、按播放自动拉起 A2DP、空闲 1–15 s 可调（或通知栏一键让出）同步释放 `A2DP + HFP`，保障不依赖 iPhone App 与 Mac 的日常双向可用体验。
