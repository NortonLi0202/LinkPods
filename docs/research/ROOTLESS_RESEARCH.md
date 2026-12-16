# LinkPods v1.4 免 Root 交接实验

2026-12-16。基于 D 盘工作树 feat/ear-detection-media-policy 6ae2b59，实验副本 feat/rootless-handoff。原版版本号、正式签名和原工作树不变。

## 路线与兼容性

| 路径 | 证据和限制 | 本轮状态 |
|---|---|---|
| API 37 + CDM | [BluetoothDevice](https://developer.android.com/reference/android/bluetooth/BluetoothDevice#connect()) 要求已配对、BLUETOOTH_CONNECT 和关联或特权。异步操作，disconnect 影响全部已连接的 Profile。 | Java 编译 L1，策略模拟 L2。本机 API 36 无此接口 |
| AAP / Smart Routing | [CAPod #538](https://github.com/d4rken-org/capod/issues/538) 有 S25 Ultra 报告，不能外推平板。[LibrePods](https://github.com/librepods-org/librepods/blob/main/android/README.md) 和 [Androidpods](https://github.com/TimStebner/Androidpods) 供协议对照。 | 保留原直连、路由与入耳逻辑。直连可用不证明多点接管 |
| 旧系统反射 | HandoffService.profileAction 在 Profile 上调用，可能被框架拒绝 | SM-X810 API 36 新增可选 A2DP 降级，见末节 |
| Shell / Shizuku | [Bouncer](https://github.com/harvzor/android-bluetooth-bouncer/blob/master/README.md) 研究自动重连策略。策略变更无法证明实时路由。 | L0，未接入，未修改持久策略或调用 Binder |
| One UI | [Samsung Auto Switch](https://www.samsung.com/us/support/answer/ANS10002627/) 面向 Galaxy Buds | 复用 SamsungAudioMonitor，路由查询不能确认真实出声 |
| iPhone | [Apple 自动切换](https://support.apple.com/guide/airpods/switch-airpods-between-apple-devices-dev228ba3df8/web) 描述同账号 Apple 设备 | Android 释放后远端 UNKNOWN，无强制回连或来电保证 |

## 实验行为

API 37 及以上和 SM-X810 API 36 在权限页提供按设备开启的实验选项。再次点按关闭，保留系统关联。需自动交接和媒体通知使用权。只在 AAP 未就绪、本机非通话、目标 A2DP 明确断开且新播放事件到达时提交一次。10 秒冷却，6 秒内收到连接事件才记为可能由本次请求建立。空闲 15 秒后若仍满足条件且未固定本机，API 37 尝试全设备断开，SM-X810 API 36 只让出 A2DP。AAP 就绪后回到原策略。外部连接恰好落入窗口存在误归因风险，媒体自动播放也可能被视为主动播放。实验期间避免通话和其他设备切换。

## 主机实验与复现

- Windows JDK 17，SDK 36 编译，SDK 37.0 用 javap 核对公开方法。依赖原项目本地 hiddenapibypass-6.2.jar。python tools/project.py check 检查源码。
- python tools/project.py test 首轮 108 项 Python 测试有两项符号链接跳过。Git Bash 启动时 NtCreateDirectoryObject 返回 0xC0000022，运行时复用测试在改动前也失败。新增依赖引起的 MainActivity 测试模拟缺失已修复，单独复测通过。独立执行 Java 与 Node 测试通过，RootlessPolicyTest 100 轮仅覆盖策略、拒绝、迟到、冷却和释放。
- python tools/rootless_lab.py build 生成独立包 lp.pods.lab，使用本地实验密钥，不含原生 Root 载荷。Windows aapt2 在归档结束异常退出时，仅当文件集合、CRC、长度、边界全部符合时重包。不要用实验密钥发布。
- python tools/rootless_lab.py probe 将设备、授权、过滤后的音频和蓝牙日志写入 .local/rootless，原始信息保留本地。python tools/rootless_lab.py install 先构建，仅在唯一授权目标或指定 --serial 且型号匹配时安装实验包。避免原版同时运行交接。

## 下一轮

首次检查 ADB 无设备，后续 USB 复测见下文。连接后先确认 SDK、关联和通知授权，再分别测 iPhone 播放中平板开始播放、平板停播后 iPhone 恢复、双直播、锁屏、入耳和通话。记录请求、ACL、A2DP、路由、媒体、所有权、听感及时间戳。提交成功只算 L3，A2DP 为 L4，路由为 L5，双向听感为 L6。单轮通过才做 L7 连续 100 次，分方向统计未知数、失败、延迟、反抢和无声。远端与听感未知不得计成功。通话、用户干预或反复抢占时停止。尚无自动操控 iPhone 或物理听感采集。
本轮构建结果：实验包 APK v3 签名验证成功。Windows zipalign 同样异常，实验包改用 Python 将所有未压缩条目按 4 字节对齐。正式构建流程未改。


## USB 实机复测 2026-12-16

设备 SM-X810，Android 16 / API 36，ro.build.version.oneui=80500。USB ADB 授权成功。保留 lp.pods v1.2，另装 lp.pods.lab 1.4-lab，授予 BLUETOOTH_CONNECT。安装和启动成功。原版服务仍在运行，未排除并发因素。系统报告 AirPods 已连接且处于活动设备列表，此状态在实验前已存在，不能计作交接成功。

22:33:53 至 22:34:34 独立筛选实验版进程。两种 socket 工厂均可用，蓝牙栈注册 Classic PSM 0x1001。insecure 和 secure 各约 20 秒触发 AAP_SESSION_DEADLINE，均无 AAP_SOCKET_CONNECTED / AAP_HANDSHAKE_SENT，收包 0。对应 AapProbe.java 先关闭超时 socket，后报 read ret -1。不能据此推断耳机拒绝、厂商独占或必须 Root。API 37 降级路径未触发。系统 cmd bluetooth_manager 帮助未列单设备 A2DP 连接命令。

下一步优先隔离双应用并发影响，针对 API 36 评估现有 Profile 控制的权限和路由证据。未验证实际出声、iPhone 回接、自动交接延迟或成功率。首次实验硬件结果优先于主机模拟。
22:34:38 至 22:35:18 内置重试结果相同。两轮共 4 次连接，4 次超时，0 次建立 AAP 通道。
更新后固件 X810ZCS6EZK1，安全补丁 2026-10-05。蓝牙模块 SHA-256 0618d2e8d60da2082054741280c137aba8274cc140d6609a14d3eb6e21b751e6 与 compatibility/adapters.json 历史固定哈希不匹配。动态适配未验证。未观测到本机对外 SDP 身份，不能用远端设备 DeviceVendorId 代替。实验包未包含原生桥接载荷。

## 2026-12-16 后续实验，优先采用本节

SM-X810 / API 36 / X810ZCS6EZK1。实验包内 Instrumentation，应用 UID 10257，独立进程环境未使用 Root、Shizuku 或 AAP。只连接一副 AirPods，空闲且非通话。tools/ProfileProbe.java 仅经 tools/rootless_lab.py 编入独立实验 APK。

| 实验 | 结果 | 等级 |
|---|---|---|
| profile，已连接重复请求 | connect 返回 true，前后均为 2，disconnect 可见 | L3 |
| cycle，显式单次往返 | disconnect 返回 true，2 → 0，106 ms。connect 返回 true，0 → 2，1035 ms。事后系统活动设备仍为该耳机 | L4 |
| test_rootless，模拟媒体服务 | 无 AAP 时播放调用一次连接，暂停 14999 ms 未释放，第 15000 ms 释放一次 | L2 |
| 实验版重新编译安装 | APK v3 验签、USB 覆盖安装成功，复测 profile 仍返回 true。源码检查、MainActivity 一项和 speaker 两项通过 | 未做完整回归 |

100 ms 轮询，n=1，时长含 API 和轮询开销。状态是 A2DP，不保证整机 ACL 断开、远端移交、实际路由或出声。只有原先已连接设备的重新连接证据。普通 APK 运行在自 Instrumentation 下，生产服务实际调用仍需实测。无证据支持 99% 成功率。对照原始结果保存在 .local/cycle-result.txt，不提交。

API 36 降级仅对 SM-X810 开放，默认关闭，按地址存储，独立于 API 37 的 CDM 同意。CompanionLink.profileOnly、HandoffService.submitFallback 复用现有 profileAction。首次开启需点设置页实验项并运行自动交接。实验工具 profile/cycle 会重启实验应用进程，不能在自动交接场景中同时执行。cycle 会短暂断开媒体音频，仅供明确授权且空闲时的单轮测试，不能循环。未改原版 lp.pods。

## 静音媒体实机实验 · L5

SM-X810，2026-12-16 22:47。用户已给实验包授权通知使用权。python tools/rootless_lab.py media 先临时断开原 A2DP，启动真实 HandoffService 和应用内 MediaSession，并循环播放全零 PCM。探针读取 AudioTrack.getRoutedDevice() 的类型和地址，确认目标耳机。日志按实验 UID 隔离。无 AAP 时媒体 PLAYING 只提交一次 connect。327 ms 采到 A2DP 已连接，676 ms 采到 TYPE_BLUETOOTH_A2DP 且地址匹配，暂停后 15104 ms 采到 A2DP 断开。测试清理后恢复初始连接。50 ms 轮询，非精确链路时序。静音音轨与真实听感分开，未验证跨设备，样本 1。原始输出 .local/media1.log。

remote 模式支持平板 A2DP 已连接或未连接两种起点，要求唯一配对 AirPods、平板无通话无播放。确认 iPhone 正在耳机播放并同意后运行，尝试切到平板，媒体路由匹配才发两声低音量提示音，然后停止播放，观察自动让出。不会替 iPhone 强制回连。脚本退出后关闭实验服务并恢复偏好。

### 最新实验包连续静音测试

| 轮次 | A2DP ms | AudioTrack 目标路由 ms | 空闲释放 ms | 清理后 A2DP |
|---|---:|---:|---:|---|
| 1 | 566 | 845 | 15145 | 已恢复 |
| 2 | 360 | 647 | 15135 | 已恢复 |
| 3 | 523 | 857 | 15055 | 已恢复 |

3/3 在 2 秒内确认路由，均为 Android 单端自测。不能推算跨平台成功率。调用 python tools/rootless_lab.py media --rounds 3，原始结果在 .local/rounds.log 与 .local/rootless/media-*.json。每轮以新服务启动，未覆盖常驻自动交接和 iPhone 正在播放。

新版增加实验开关状态、实验版本标识、用户手动切换覆盖冷却、来电期间取消计时与挂断后重新等待。主机 test_rootless 已覆盖。最近全量 Python 回归共 109 项，106 通过、2 项符号链接因环境跳过、1 项 Git Bash 启动失败，基线可复现。之后新增报告分类用例两项均单测通过。Java 26 个测试入口和两个 Node 测试独立通过。最后修改均未推送。

### 状态与防抢占补测

同一服务实例的主机测试 test_rootless_service_loop 已通过 100 轮播放、重复播放回调、定时释放和冷却期回弹，偶数轮加入暂停后继续。仅验证服务状态机。界面提示区分了 AAP、免 Root 交接、系统目标输出和对端未知。最后一次状态展示更新后已重新验签安装，26 项 Java 入口及两个 Node 脚本、MainActivity 和两个 rootless 定向测试通过。4 次单端实机路由记录来自状态展示更新之前，不计入新包跨端验收。


## 23:01 跨设备听感确认 · 已连接场景

用户确认测试开始时，iPhone 正通过这副 AirPods 播放音乐。首次探针因平板已有 A2DP 连接而退出，未发送音频。移除这个错误的前置假设后，保留已有连接进行实验。实验版与原版的媒体监听均在运行。

| 事件 | 证据 |
|---|---|
| 平板播放前 | A2DP 已连接，连接数 1，用户听到 iPhone 音乐 |
| 平板开始播放 | 静音 PCM 开始到首次观察到目标路由为 26 ms。非切换听感延迟，提示音另等 700 ms 后发送 |
| 平板提示音 | toneRoute=true，toneFrames=41935。用户确认听到，iPhone 原播放器已暂停 |
| 平板暂停 | 18022 ms 后 A2DP 仍为 2，iPhone 音乐未自动继续 |
| 用户仅按 iPhone 播放 | 用户确认耳机恢复音乐，无需重选输出。复查平板仍显示目标活动设备 |

按播放切换音源的单次双向听感成立（仅此场景 L6），不支持宣称自动续播或 L7。Android 蓝牙连接状态无法证明独占音源。没有测量真实切换时延。原始实验记录 .local/rootless/remote-1797433302160750200.json 自动听感字段保留 UNKNOWN，以上人工确认另记。首版脚本将 existing-link-retained 以非零退出，后续分类已修正并有回归测试。

核对 23:01:24 至 23:01:47 实验进程及原版日志，均见 ready=false，没有 AAP 握手成功、ROOTLESS connect/release、A2DP 断连重连或 Smart Routing 接管指令。未证明是 LinkPods 实现了音源切换，可能由已有连接和耳机自身策略完成。首次建立双端并存状态的条件未知，不能据此断言当前或过去的 Vendor ID。保留已有通道，勿为续播而主动断开用户已有连接。暂停状态与音频路由应独立判定。

## 23:13 跨设备实测 · 未连接起点（`before=0`）与 HFP 滞留根因

基线核对（[snapshot-1797433863717605800.json](file:///C:/Users/ghost/Documents/ChatGPT/LinkPods/.local/rootless/snapshot-1797433863717605800.json)）：`SM-X810` A2DP 已断开（`mConnectionState: 0`），无通话，`lp.pods` 与 `lp.pods.lab` 的 `HandoffService` 均未运行。用户确认正佩戴 AirPods 后执行 `python tools/rootless_lab.py remote`（产物 `.local/rootless/remote-1797434036512389600.json`、事后快照 `.local/rootless/snapshot-1797434072558756100.json`）。

| 阶段 | 时间 / 耗时 | 平板侧硬证据 | 远端 / 听感 |
|---|---|---|---|
| 起点 | 23:13:40 | `before=0`，`connectedCount=0`，ACL 未连接 | 用户正佩戴 AirPods，iPhone 播放中 |
| 拉起连接 | `23:13:40.439` → `23:13:42.342`（ACL）→ `23:13:43.335`（A2DP） | `lp.pods.lab`（PID 9980）提交 `ROOTLESS connect=submitted`；冷建 ACL 约 1.9s，A2DP `profileMs=2994 ms`，路由命中 `routeMs=3583 ms`（`routeType=8`，`targetRoute=true`，`toneRoute=true`，`toneFrames=40960`）；状态判定 `route-over-2s` | 用户确认耳机**听到了两声轻提示音**（单向抢回可听成立）；同时 iPhone 音频被暂停，媒体输出退回扬声器并静音 |
| 系统自动跟连 HFP | `23:13:49.358` → `23:13:49.768` | `HeadsetService` (`HeadsetStateMachine`) 在 A2DP 连接约 6 秒后自动建立 HFP `Connected` | — |
| 15s 空闲释放 | `23:14:00.568` → `23:14:00.810`（`idleMs=15305 ms`） | `lp.pods.lab` 仅提交 `BluetoothA2dp.disconnect()`（`afterIdle=0`，`finalProfile=0`），**未断开 `BluetoothHeadset`（HFP）** | iPhone 手动点击播放仍无法回到 AirPods，停留在扬声器且静音 |
| 释放后滞留与回弹 | `23:14:00` → `23:15:33.585`（93 秒） | 事后快照确认 `A2dpService=STATE_DISCONNECTED` 但 `HeadsetService mConnectionState=2` 仍保持连接；`23:14:41.662` A2DP 一度重新连接平板，直至 `23:15:33.585` HFP 与 A2DP 才一并断开 | 双向释放失败（L6 失败） |

**根因结论**：
1. **单断 A2DP 无法把 AirPods 干净还给 iPhone**：在 One UI 8.5 / API 36 上，仅调用 `BluetoothA2dp.connect()` 后，系统会在约 6 秒后自动补连 `HeadsetService`（HFP）；空闲释放时如果只调用 `BluetoothA2dp.disconnect()`，HFP 与底层 ACL 会继续滞留平板（实测长达 93 秒并诱发 A2DP 再次回连），导致 iPhone 无法恢复到 AirPods。
2. **冷建 ACL 延迟超 2 秒**：当平板 ACL 已断开时，重连 ACL（~1.9s）+ A2DP 协商（~1.0s）+ 音频路由生效（~0.59s）合计 3.58s，超出 2 秒目标。
3. **下一步修复方向**：在 `SM-X810` API 36 免 Root 释放路径中，非通话状态下同步断开 `BluetoothA2dp` 与 `BluetoothHeadset`（HFP），验证能否彻底释放 ACL 并让 iPhone 恢复可用。

## 23:23 / 23:25 修复后复测 · 双 Profile 同步释放（`before=0` 双向 L6 成立）

修改 `HandoffService.submitFallback(false)`：在 `SM-X810` API 36 免 Root 释放路径中，当 `BluetoothA2dp.disconnect()` 提交成功且当前不在通话音频模式时，若 `BluetoothHeadset`（HFP）处于 `CONNECTED` 或 `CONNECTING`，同步提交 `BluetoothHeadset.disconnect()` 并记录 `ROOTLESS release-headset=submitted`。主机 `python tools/project.py check`（182 文件 0 错）与 5 项定向单测（含 `test_rootless` HFP 同步断开及通话保护断言）全部通过，重新编译 v3 验签并覆盖安装 `lp.pods.lab`（`.local/rootless/snapshot-1797434521610544900.json`）。

| 轮次 | 产物 | 起点 | A2DP 连接 | AudioTrack 路由 | 空闲释放 | 释放后状态 | 用户听感 / iPhone 侧 |
|---|---|---|---:|---:|---:|---|---|
| 23:23 | `remote-1797434608563215100.json` / `snapshot-1797434645370920400.json` | `before=0` | 682 ms | 868 ms | 15107 ms（`A2DP` + `HFP` 同步提交） | `A2dpService=0`，`HeadsetService=0` | 用户中途操作了 iPhone，不计本轮远端对照 |
| 23:25 | `remote-1797434737951056600.json` / `snapshot-1797434772899995600.json` | `before=0` | 524 ms | 858 ms | 15143 ms（`A2DP` + `HFP` 同步提交） | `A2dpService=0`，`HeadsetService=0` | 1. 耳机听到平板两声轻提示音；2. 15s 释放后不碰 iPhone 保持暂停态（未自动续播）；3. 直接点一下 iPhone 播放键，声音顺利回到 AirPods（不再卡在扬声器） |

**阶段结论**：
- **未连接起点（`before=0`）双向按播放切换 L6 成立（n=1，已排除未触发疑虑）**：由 `lp.pods.lab` 亲自完成 `< 1s`（858 ms）拉起与路由、可听出声、15s 空闲后同步释放 `A2DP + HFP`，释放后 iPhone 一键播放即可回到 AirPods。
- **边界说明**：不操作 iPhone 时不会自动续播（无 iPhone 侧 App 的固有边界）；冷建 ACL 首次唤醒在 23:13 轮曾出现 3.58s（超过 2s 目标），后续连续唤醒（23:23 / 23:25）均落在 0.86s 左右。尚未完成常驻服务多轮、锁屏、双直播、来电与快速暂停续播的实机验证，不构成 L7（100 轮 >= 99%）结论。

## 23:42 常驻服务真实播放器实测（`tv.danmaku.bilibilihd`）与能力边界确认

用户开启 `lp.pods.lab` 常驻自动交接（PID 13262），用真实播放器 B站 HD（`tv.danmaku.bilibilihd`）与 iPhone 交叉测试（快照 `.local/rootless/snapshot-1797435901544559700.json`）：
- **动作 A（iPhone → 平板）通过**：23:42:17（853 ms 完成 `A2DP_STATE 2`）与 23:43:17（1525 ms 完成 `A2DP_STATE 2`）均由 `lp.pods.lab` 触发连接，声音切到平板、iPhone 暂停。
- **动作 B（平板暂停 → 15s 释放 → iPhone）通过**：23:42:35 暂停后，23:42:55 `lp.pods.lab` 同步断开 `A2DP` + `HFP`（`ROOTLESS release-headset=submitted`），iPhone 点播放顺利切回 AirPods。
- **动作 C（快速/锁屏场景）未通过**，且观测到原版 `lp.pods`（PID 8000）在 `23:43:18` 被蓝牙自启广播拉起并发重试 `0x1001`。
- **用户核心诉求与免 Root 硬边界**：用户期望“平板正在播放时，立刻点 iPhone 播放就能直接把耳机抢回 iPhone 并自动暂停平板”。在当前免 Root + 无 iPhone App 条件下无法实现——因 `SM-X810` AAP `0x1001` 无法握手，平板收不到 AirPods 的 `OWNERSHIP=false / 0x11 / 0x0E` 反向事件，且在平板独占 A2DP+HFP 时 iOS 点击播放会退回本机扬声器而不主动发起经典蓝牙抢占。要实现“播着平板时点 iPhone 立刻反抢并暂停平板”，必须获得 iPhone 播放信号（AAP 通道 / Root 桥接、或 iPhone 侧协同触发、或验证 iOS/AirPods BLE 侧信道可行性）。

## 23:52 A+B 双路协同与免 Root 体验优化落地

按用户决策采用 **A+B 双路协同**（严格遵守不预先检测 Root 约束）：
- **路线 B（有 AAP / 已就绪 Root 桥接环境）**：始终优先直连 `0x1001`，直连失败需兼容桥接且具备已匹配 Root 桥接时由 `ConnectionPolicy` 按需准备桥接；一旦 `controlSession.isReady()` 为 `true`，`HandoffService` 自动走完整 AAP Smart Routing（支持 iPhone 点播放实时反抢并暂停平板），免 Root 降级自动休眠。
- **路线 A（无 Root / AAP 未就绪兜底）**：
  1. `RootlessPolicy.COOLDOWN_MS` 从 `10000 ms` 缩短为 **`2000 ms`**，防止系统回调回弹的同时不再拦住 2 秒后的快速续播。
  2. `HandoffService.IDLE_ROOTLESS_RELEASE_MS` 从 `15000 ms` 缩短为 **`5000 ms`**，平板暂停 5 秒后自动同步断开 `BluetoothA2dp` + `BluetoothHeadset`（HFP），加快切回 iPhone。
  3. 新增 `HandoffService.manualYield` / `ACTION_MANUAL_YIELD` 与 `StatusSummary.PrimaryAction.MANUAL_YIELD`（“让出音频”），免 Root 已连接态下可在通知栏或应用内一键暂停本机播放器并同步释放 `A2DP + HFP`，无需等待 5 秒。
- **验证与部署**：`python tools/project.py check`（182 文件 0 错）、7 项 Python 定向单测（`test_rootless` 含 5s 释放 / 2s 冷却 / `manualYield` 双 Profile 释放 / AAP `ready()` 压制路线 A、`test_rootless_service_loop` 100 轮、`test_notification_routing`、`test_main_activity`、`test_rootless_lab`）与 Java `RootlessPolicyTest`（100 轮）全部通过；已重新构建 v3 验签并覆盖安装 `lp.pods.lab`（`.local/rootless/snapshot-1797436331090034900.json`）。待实机复测新版 5s 释放、2s 快速续播与通知栏“让出音频”。

## 00:04 反复交接根因与防抖/真音频流校验修复

用户反馈在 B站 HD（`tv.danmaku.bilibilihd`）日常切换时偶发“反复提示音，在平板和手机里不停交接”。拉取 PID 23404 完整 logcat 与快照（`.local/rootless/snapshot-1797436887910829200.json`）实锤根因：
- B站 HD 在刷页面/切视频/静音预览时会频繁新建不同 `MediaSession$Token`（实测短时间内出现 `3abc11d`、`e7e6a0b`、`7012b38`、`a604d36`、`15c8bd9`、`fbd81f4`）并上报短暂或静音的 `state=3`（PLAYING）；
- 原 `HandoffService.tryFallback()` 收到 `state=3` 后 15 ms 内直接提交 `BluetoothA2dp.connect()`，不校验持续时长与实际音频输出，导致刚让给 iPhone 就被 B站静音/僵尸 Session 抢回平板、5 秒无播又断开、循环往复。
- **修复**：在 `HandoffService` 增加 `ROOTLESS_PLAY_DEBOUNCE_MS = 450L` 去抖复核，并在提交 `BluetoothA2dp.connect()` 前校验 `hasSyncedPlayback()` 仍为真且 `AudioManager.isMusicActive()` 为真（无真实音频输出时记 `ROOTLESS skipped silent-or-ghost-session`）；空闲/停止/手动让出/AAP 就绪时取消待执行去抖任务。
- **验证与部署**：`python tools/project.py check`（182 文件 0 错）与 `test_rootless`（新增静音幽灵 Session 不抢占、`<450 ms` 瞬态播放不抢占、持续真实播放 450 ms 后抢占断言）、`test_rootless_service_loop`、`test_rootless_lab` 全部通过；已覆盖安装新版 `lp.pods.lab`（`.local/rootless/snapshot-1797437053488250100.json`），待用户复测确认是否消除反复提示音。

## 00:12 自定义空闲让出滑块（1–15s）与切入去抖提速（150 ms）

根据用户实测体感（450 ms 去抖使切到平板体感偏慢，且希望自行决定空闲切回延迟最低 1 秒）：
- **空闲自动让出滑块**：在 `CompanionLink` 增加 `idle_release_sec` 偏好（范围 **`1s–15s`**，默认 **`5s`**），在 `LinkPodsUi` 设置页“免 Root 交接实验”下方复用 `PodControls.VolumeSlider` 渲染滑块并实时更新 `HandoffService.syncInactiveMediaState()`；`1–2s` 时提示切视频或缓冲可能短暂断开。
- **切入提速**：将 `HandoffService.ROOTLESS_PLAY_DEBOUNCE_MS` 从 `450 ms` 下调至 **`150 ms`**，保留 `AudioManager.isMusicActive()` 拦截静音预览/僵尸 Session，在防反复交接的同时减少 300 ms 等待。
- **验证与部署**：`python tools/project.py check`（182 文件 0 错）与 6 项主机测试（`test_rootless`、`test_rootless_service_loop`、`test_main_activity`、`test_rootless_lab`）全部通过；已覆盖安装 `lp.pods.lab`（`.local/rootless/snapshot-1797437552244707700.json`）。00:17 用户实机复测确认当前手感“还可以，就这样吧”，本轮调优暂告一段落。
