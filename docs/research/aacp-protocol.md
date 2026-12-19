# Apple AACP / OPACK 与 Smart Routing 协议规格与状态机

> **性质说明**：本文整理自公开开源实现、公开反编译参考与 LinkPods 源码。**第三方逆向实现不等于苹果官方公开规范**；每一字段均标注证据来源与可信度（`高` = 多项目一致且经公开固件/抓包交叉验证，`中` = 开源社区一致但缺苹果官方文档，`低/实验` = 单一项目观察或待真机抓取验证）。

---

## 1. 传输层与帧头格式

- **底层承载**：Bluetooth Classic (BR/EDR) L2CAP，**PSM = `0x1001` (4097)**。
  - SDP Service UUID：`74ec2172-0bad-4d01-8f77-997b2be0722a`（主 AAP UUID）、`4715650b-5e9d-4ac2-b898-a4fc0aa5df78`（备选）。
  - 注意：Android 公开 API `BluetoothDevice.createL2capChannel(int)` 仅面向 **BLE L2CAP CoC**，不能用于 Classic `PSM 0x1001`。Classic L2CAP 需通过 `createL2capSocket` / `createInsecureL2capSocket`（或 `BluetoothSocket` `TYPE_L2CAP = 3` 隐藏构造器）。
- **基础帧结构**：
  - 握手请求：`00 00 04 00 01 00 02 00 00 00 00 00 00 00 00 00`（16 字节，`type=0x0000`）。
  - 握手回应：`01 00 04 00 ...`（`type=0x0001`，典型长度 16 字节）。
  - 常规数据帧：`[04 00 04 00]`（4 字节固定前缀，`type=0x0004`）+ `[opcode: uint16 LE]`（2 字节）+ `[payload]`。
  - **重复帧头现象**：部分 AirPods 固件会在前部叠加多个 `04 00 04 00`；解析前须循环剥离（见 `AapPackets.normalize()` 与 `aacp.normalize_header()`）。

---

## 2. AACP 协议字段表

| Opcode | 名称 | 收发方向 | 字段结构与数据类型 | 数据长度 | 编码格式 | 触发条件 | 预期响应 | 超时与重试 | 证据来源 | 可信度 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `type=0x0000` | `HANDSHAKE` | Host → Buds | `00 00 04 00 01 00 02 00` + 8×`0x00` | 16 B | 固定 LE 帧 | L2CAP `0x1001` 建链后立即发送 | `type=0x0001` 握手 ACK + `0x1D` | LinkPods：`0/200/6000 ms`，总窗 20 s | `LibrePods`、`ColorOS 16 op5e8el1`、`AapPackets.java` | 高 |
| `type=0x0001` | `HANDSHAKE_ACK` | Buds → Host | `01 00 04 00 ...` | 16 B（典型） | 固定 LE 帧 | 收到 `HANDSHAKE` | 标记控制会话 `ready` | — | `LibrePods`、`AapProbe.java` | 高 |
| `0x004D` | `SET_FEATURE_FLAGS` | Host → Buds | `mask: uint64 LE`（LibrePods/LinkPods: `0xD7`；ColorOS 16: `0xFF`） | 14 B（含 6B 头） | LE uint64 | 握手后声明主机支持的特性集 | 耳机开放高级状态通知/能力 | LinkPods：`0/400/6000 ms` | `LibrePods`、`ColorOS 16 op5e8el1`、`AapPackets.java` | 高 |
| `0x000F` | `REQUEST_NOTIFICATIONS` | Host → Buds | `mask: uint32 LE`（`0xFFFFFFFF` 全订阅） | 10 B | LE uint32 | 握手及设置写入后刷新 | 耳机推送 `0x04`/`0x06`/`0x09`/`0x0E`/`0x2E` | LinkPods：`0/600/6000 ms`；设置写入后 300 ms 补发 | `LibrePods`、`ColorOS 16 op5e8el1`、`AapProbe.java` | 高 |
| `0x001D` | `INFORMATION` | Buds → Host | 二进制前缀 + `0x00` 分隔 ASCII 串（prefix, name, model `A####`, mfg, serial, v1, v2, ...） | 变长 | NUL-delimited ASCII | 握手完成后耳机主动推送 | 更新型号与固件版本（丢弃 serial） | 无重试（被动接收） | `LibrePods`、`AirPodsInformation.java` | 高 |
| `0x0004` | `BATTERY_INFO` | Buds → Host | `count: u8` + `count × [comp, 0x01, pct, charging, 0x01]`（`0x02`=右, `0x04`=左, `0x08`=盒） | `7 + 5*count` B | 二进制 LE | 订阅后及电量变化时 | 更新组件电量（`charging==4` 表示断开） | 被动接收 | `LibrePods`、`EarbudCommands.java` | 高 |
| `0x0006` | `EAR_DETECTION` | Buds → Host | `primary: u8`, `secondary: u8`（`0`=入耳, `1`=离耳, `2`=在盒, `3`=离盒/断开） | 8 B | 2×u8 | 佩戴状态变化 | 触发可选入耳暂停/60 s 续播 | 被动接收 | `LibrePods`、`EarDetectionPolicy.java` | 高 |
| `0x0009` | `CONTROL_COMMAND` | Host ↔ Buds | `id: u8`, `v1: u8`, `v2: u8`, `v3: u8`, `v4: u8`（标量帧 `v2=v3=v4=0`） | 11 B | 5B 标量 | 设置读写与所有权切换：`id=0x06` `OWNS_CONNECTION` (`1`=持有, `0`=释放)；`0x0D` 聆听模式；`0x34` 允许关闭降噪 (`1`=允许, `2`=禁用) | 耳机回传同 `id` 确认帧；`id=0x06` 变化时通知另一端失权 | 普通设置 5 s 确认超时；所有权写入配合 5 s 宽限期 | `LibrePods`、`podsd`、`MyPods`、`ColorOS 16`、`RoutingPackets.java` | 高 |
| `0x000E` | `AUDIO_SOURCE` | Buds → Host | `mac: 6B 逆序 MAC` + `sourceType: u8`（`0`=无, `1`=通话 HFP, `2`=媒体 A2DP） | 13 B | 逆序 MAC + u8 | 当前实际出声设备/流类型变化 | 识别本机/对端真实出声；`type=1` 具通话最高优先级 | 被动接收 | `LibrePods`、`MyPods`、`HandoffService.java` | 高 |
| `0x002E` | `CONNECTED_DEVICES` | Buds → Host | `meta: 2B` + `count: u8` + `count × [6B 正序 MAC + flagA + flagB]` | `9 + 8*count` B | **正序 MAC** + 2B 标志 | 连接主机列表增减或订阅后 | 发现合法对端，禁止多机盲猜 | 被动接收 | `LibrePods`、`podsd`、`RoutingPackets.java` | 高 |
| `0x0010` | `SMART_ROUTING_SEND` | Host → Buds | `targetMac: 6B 逆序` + `bodyLen: u16 LE` + `0x01` + `OPACK Dict` | `15 + opackLen` B | 逆序 MAC + u16 + OPACK | 宣告自身、同步媒体状态、发起 `ShowNearbyUI`/`Hijackv2`/`ManualRoute`/`ReverseBannerTapped` | 耳机改写为 `0x0011`（源 MAC）转发给目标主机 | 无原生 ACK，依赖 `0x09 id=6` / `0x0E` / 5 s 宽限期校验 | `LibrePods`、`podsd`、`MyPods`、`OPAirPods`、`RoutingPackets.java` | 高 |
| `0x0011` | `SMART_ROUTING_RECV` | Buds → Host | `senderMac: 6B 逆序` + `bodyLen: u16 LE` + `0x01` + `OPACK Dict` | `15 + opackLen` B | 逆序 MAC + u16 + OPACK | 对端发出 `0x0010` 经耳机中继 | `PeerRoutingPolicy` 判定媒体上升沿、通话或显式反向切换 | 被动接收；畸形/截断静默丢弃 | `LibrePods`、`podsd`、`SmartRouting.java`、`PeerRoutingTest.java` | 高 |
| `0x0014` | `CONNECT_PRIORITY_LIST` | Host → Buds | `count: u8` + `count × 6B 逆序 MAC`（首位为最高优先级） | `7 + 6*count` B | u8 + 逆序 MAC 列表 | 接管后向耳机声明主机优先序 | 防止主耳切换或重连时被踢出多点 | 仅在 `smart_routing_lab` 建模（生产默认关闭） | `madeitdisfar/podsd` (`src/bluetooth/aacp.rs`) | 中 |
| `0x0017` | `EXTENDED_FEATURE` | Host ↔ Buds | 子头 + Protobuf / 头部追踪数据 | 变长 | Protobuf / 二进制 | 头部追踪与扩展特征配置 | 不应触发路由让出 | — | `ColorOS 16 op5e8el1`、`RoutingTest.java` | 中 |
| `0x004F` | `ATTRIBUTE_QUERY` | Buds → Host | 固件属性查询载荷 | 变长 | 私有二进制 | fw `9442752`+ 对 `VendorID=0x004C` 主机发出 | 未应答可能导致 ~40 s 踢断（Issue `#782`） | 待实机抓包定型 | `librepods` Issue `#782` | 低/实验 |

---

## 3. OPACK 编码格式与 Smart Routing 字典键表

### 3.1 Apple OPACK 标签空间（CoreUtils / `opack.py` / `SmartRouting.java`）

| 标签范围 | 类型 | 编码规则 | 入对象表（支持后向引用） |
| --- | --- | --- | --- |
| `0x01` / `0x02` / `0x04` | `true` / `false` / `null` | 单字节无负载 | 否 |
| `0x03` | 终止符 | 结束 `0xDF` 无限数组或 `0xEF` 无限字典 | 否 |
| `0x05` / `0x06` | UUID / Mach Date | 16 B Big-Endian UUID / 8 B LE Date | 是 |
| `0x08..0x2F` | 内联小整数 | 值 = `tag - 0x08`（`0..39`） | 否 |
| `0x30..0x33` | 多字节整数 | 长度 `1 << (tag - 0x30)`（1/2/4/8 B LE）；如 `100`=`30 64`，`301`=`31 2D 01` | 是 |
| `0x35` / `0x36` | Float32 / Float64 | IEEE-754 4 B / 8 B LE | 是 |
| `0x40..0x60` / `0x61..0x64` | UTF-8 字符串 | 短串 `len = tag - 0x40`（0..32 B）；长串前缀长度 `1 << (tag - 0x61)` B LE | 是 |
| `0x70..0x90` / `0x91..0x94` | 原始字节串 | 短字节 `len = tag - 0x70`（0..32 B）；长字节前缀长度 `1 << (tag - 0x91)` B LE | 是 |
| `0xA0..0xC0` / `0xC1..0xC4` | 对象表后向引用 | 短索引 `idx = tag - 0xA0`；扩展索引 `1 << (tag - 0xC1)` B LE | — |
| `0xD0..0xDE` / `0xDF` | 固定/无限数组 | 元素数 `tag - 0xD0`，或 `0xDF ... 0x03` | 否 |
| `0xE0..0xEE` / `0xEF` | 固定/无限字典 | 键值对数 `tag - 0xE0`，或 `0xEF ... 0x03` | 否 |

> **本轮生产代码修复**：原 `SmartRouting.java` 在长串长度计算时误用 `integer(tag - 0x60)`（对 `0x63`/`0x64` 错读 3/4 字节而非 4/8 字节），且未支持 `0xEF`/`0xDF`/`0x35`/`0x36`/`0x70..0x94`/`0x05`/`0x06`/`0xC1..0xC4`，一旦 iOS 新版发送含扩展字段的 `0x11` 消息会导致整包静默丢弃。本轮已在 `SmartRouting.java` 完整补齐并通过 `PeerRoutingTest.java` 与 `test_protocol.py` 回归验证。

### 3.2 Smart Routing OPACK 键表

| OPACK 键名 | 类型 | 典型值 | 出现消息 | 语义与仲裁作用 | 证据来源 | 可信度 |
| --- | --- | --- | --- | --- | --- | --- |
| `idleTime` | int / float | `0` (`0x08`) | `announce` | 主机空闲时长 | `LibrePods`、`RoutingPackets.java` | 高 |
| `newTipi` | bool | `true` (`0x01`) | `announce` | 声明新 Tipi 路由参与者上线 | `audioaccessoryd`、`LibrePods` | 高 |
| `btAddress` | string | `"AA:BB:CC:DD:EE:01"` | `announce` / `mediaInformation` | 发送方经典蓝牙 MAC（17B ASCII） | `LibrePods`、`podsd`、`RoutingPackets.java` | 高 |
| `btName` | string | `"Android"` / `"iPhone"` | `announce` / `mediaInformation` | 主机显示名（用于 iOS 横幅展示） | `LibrePods`、`podsd` | 高 |
| `nearbyAudioScore` | int | `6` (`0x0E`) | `announce` | 邻近音频初始评分 | `LibrePods`、`RoutingPackets.java` | 中 |
| `playingApp` | string | `"com.google.ios.youtube"` / `"NA"` / `"Unknown"` | `mediaInformation` | 活跃播放包名或 `"NA"`（空闲） | `podsd`、`OPAirPods`、`RoutingPackets.java` | 高 |
| `hostStreamingState` | string | `"YES"` / `"NO"` | `mediaInformation` | 宿主是否在播放（必须与 `otherDeviceAudioCategory > 100` 联判） | `podsd`、`PeerRoutingPolicy.java` | 高 |
| `otherDeviceAudioCategory` | int | `100`（空闲/路由杂包）、`301`（媒体）、`501`（通话/高优） | `mediaInformation` | 对端音频类别；`<=100` 严禁武装或清除播放边沿 | `audioaccessoryd`、`PeerRoutingPolicy.java` | 高 |
| `SmartRoutingKeyShowNearbyUI` | bool | `true` (`0x01`) | `ShowNearbyUI` | 请求对端展示“已移至/移回”横幅 | `audioaccessoryd`、`podsd`、`PeerRoutingTest.java` | 高 |
| `audioRoutingShowReverseUI` | bool | `true` (`0x01`) | `ReverseBannerTapped` | 指示由对端点击反向切换横幅触发 | `LibrePods`、`OPAirPods` | 中 |
| `audioRoutingSetOwnershipToFalse` | bool | `true` (`0x01`) | `ShowNearbyUI` / `Hijackv2` / `ManualRoute` / `ReverseBannerTapped` | 要求接收方释放音频所有权 | 全开源项目 + `audioaccessoryd` | 高 |
| `reason` | string | `"Hijackv2"` / `"hijackv2"` / `"ManualRoute"` / `"ReverseBannerTapped"` | 路由请求 | 区分自动抢占、显式手动路由与横幅回切 | `audioaccessoryd`、`PeerRoutingPolicy.java` | 高 |
| `localscore` | int | `100`（开源常见）或 `301`（`ShowNearbyUI` / LinkPods） | 路由请求 | 本端路由评分 | `audioaccessoryd`、`podsd`、`RoutingPackets.java` | 高 |
| `audioRoutingScore` | int | `301`（媒体） / `501`（通话） | 路由请求 | 本次请求目标音频评分 | `audioaccessoryd`、`podsd` | 高 |
| `remotescore` | int | `301`（常用 `0xA2`/`0xA5` 后向引用） | 路由请求 | 评估时的对端评分 | `audioaccessoryd`、`PeerRoutingTest.java` | 高 |

---

## 4. Smart Routing 双向状态机

```mermaid
stateDiagram-v2
    [*] --> Disconnected
    Disconnected --> DirectConnecting: "L2CAP PSM 0x1001"
    DirectConnecting --> ControlReady: "HANDSHAKE_ACK (0x0001)"
    DirectConnecting --> FallbackRootless: "无 AAP 且用户开启降级"

    state ControlReady {
        [*] --> Observing
        Observing --> ClaimGrace: "本地有效新播放 / 手动切换\n发 0x09(1)+ShowNearbyUI+Hijackv2"
        ClaimGrace --> LocalOwned: "收到 0x09(1) & AUDIO_SOURCE=local"
        ClaimGrace --> GraceRetry: "5s 宽限期内失权且本地仍在播\n单次重试 Reclaim"
        GraceRetry --> LocalOwned: "重试成功"
        GraceRetry --> Yielded: "再次失权 / 停止播放"
        LocalOwned --> Yielded: "对端新播放上升沿(>100)\n或通话(>=501)或 ManualRoute/ReverseBanner"
        LocalOwned --> LocalOwned: "keepLocal=true 拦截媒体让出\n(远端通话 sourceType=1 例外不反抢)"
        Yielded --> Yielded: "4s 防反弹冷却 & 压制 40s 被动 A2DP 重连"
        Yielded --> ClaimGrace: "手动切换 或 冷却期外有效新播放"
    }

    state FallbackRootless {
        [*] --> IdleDisconnected
        IdleDisconnected --> Debounce150ms: "本地 PLAYING 边沿"
        Debounce150ms --> FallbackConnected: "150ms 后仍在播且 isMusicActive()==true\n提交 A2DP.connect()"
        Debounce150ms --> IdleDisconnected: "静音/幽灵 Session 或 <150ms 瞬态"
        FallbackConnected --> IdleDisconnected: "空闲 1–15s 或一键让出\n同步断开 A2DP + HFP (非通话)"
    }
```

### 关键行为差异与机制总结

1. **自动切换（`Hijackv2`）vs 手动切换（`ManualRoute`）**：在 `audioaccessoryd` 中，`Hijackv2` 走 `_evaluatorRunTipiElection` 评分比较与 `hijackBackoffTicks` 退避，因此 iPhone 直播维持 `301` 活跃会话时仍可能反抢；`ManualRoute`（`SendManualRouteInfoToWx`）代表用户显式切换，LinkPods 在手动切换时跳过 5 s 宽限并直接发 `ManualRoute`。
2. **重复抢占抑制**：`RoutingPolicy` 仅响应非播放→播放上升沿（忽略 `0/4/5/6/8` 缓冲与抖动）；`PeerRoutingPolicy` 忽略 `category <= 100` 的路由杂包并要求明确 `NO → YES` 上升沿（或 `301 → 501` 通话跃升）；让出后开启 4 s `yieldCooldown` 屏蔽被暂停播放器的自动回弹；宽限期最多复核重试 1 次，杜绝无限乒乓。
3. **40 s 被动 A2DP 重连抑制**：让出后 `AudioLinkPolicy` 进入 `YIELDED`，任何 `A2DP CONNECTING/CONNECTED`（包括固件 ~40 s `ACP:1` 主动重连）一律立即 `disconnect()`，同时保持 L2CAP `0x1001` 控制通道在线。
4. **通话优先级与恢复**：本机通话（`MODE_IN_CALL`/`MODE_IN_COMMUNICATION`）禁止让出并自动连接 HFP；对端通话（`category >= 501` 或 `0x0E sourceType == 1`）无条件高于媒体，本轮新增即使在 `keepLocal` 模式下也禁止对远端 `sourceType == 1` 发起反抢。
5. **iPhone 自动暂停 vs 不自动续播**：收到 `SetOwnershipToFalse` 或失去所有权时，iOS 原生音乐播放器通常自动暂停；但当 Android 随后停止播放并让出音频后，iOS **不会**自动触发续播（音频归属恢复与播放器播放控制属于两个独立问题）。
6. **PacketLogger (`.pklg`) 与 Android `btsnoop` 容器格式**：
   - `.pklg`：无全局文件头，连续大端记录 `[u32 length][u32 tv_sec][u32 tv_usec][u8 type][payload]`（`length = 13 + len(payload)`；`0x00`=CMD、`0x01`=EVT、`0x02`=ACL TX、`0x03`=ACL RX）。
   - `btsnoop`（RFC 1761）：16 B 文件头（`btsnoop\0` + version 1 + datalink 1002 H4）+ 24 B 大端记录头 + H4 载荷。
   - L2CAP 重组器跟踪信令通道 `CID 0x0001` 的 `Connection Request (0x02)` / `Response (0x03)` 将动态 `CID` 绑定至 `PSM 0x1001`，并按 `PB` 标志位拼接分片 ACL 帧。
