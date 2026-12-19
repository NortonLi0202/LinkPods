# Smart Routing 自动化实验平台与离线实验报告

> **严格指标边界**：本报告中 `tools/smart_routing_lab/` 产出的全部统计数据均为 **`[离线仿真指标 / SIMULATED_OFFLINE_ONLY]`**，用于验证编解码正确性（L1）、状态机无死锁/无误让出/无异常退化（L2）及脱敏样本回放（L3）。**不得将模拟器响应视作真实苹果设备或 AirPods 固件兼容性的证明（L4–L8 必须经授权真机实测）**。

---

## 1. 实验平台架构（`tools/smart_routing_lab/`）

```text
tools/smart_routing_lab/
├── cli.py                       # 统一 CLI：scenarios / monte-carlo / full-report / parse-capture
├── protocol/
│   ├── opack.py                 # 完整 Apple OPACK 编解码（含 0xEF/0xDF/0x35/0x36/0x70..0x94/0xA0..0xC4）
│   ├── aacp.py                  # 全 AACP 帧编解码（Handshake/0x04/0x06/0x09/0x0E/0x0F/0x10/0x11/0x14/0x1D/0x2E/0x4D/0x4F）
│   ├── SmartRoutingBridge.java  # 零依赖主机 JVM 桥接器，直接调用 LinkPods 生产 Java 类
│   └── java_bridge.py           # 持久 JVM 子进程封装（AapPackets/RoutingPackets/SmartRouting/Policies）
├── transport/
│   ├── clock.py                 # 确定性离散事件虚拟时钟（ms 精度）
│   └── channel.py               # 可重复随机故障注入传输（延迟、抖动、丢包、乱序、重复、截断、篡改）
├── simulator/
│   ├── models.py                # Native / Hybrid / Fallback 策略与固件/评分配置
│   ├── airpods.py               # 虚拟 AirPods Pro 3 固件（双 ACL、VID 门控、0x10→0x11 中继、40s 被动重连、6s HFP 跟随）
│   ├── iphone.py                # 虚拟 iPhone audioaccessoryd（普通媒体、301 粘性直播、501 通话、100 通知杂包、不自动续播）
│   ├── android.py               # 虚拟 Android LinkPods（可直连 JavaBridge 或 1:1 校验的快速镜像）
│   └── world.py                 # 多设备世界编排（支持第 3 台设备 VirtualMac）
├── replay/
│   ├── capture.py               # 零依赖 Apple PacketLogger (.pklg) 与 Android btsnoop_hci.log 解析 + L2CAP 分片重组
│   ├── redact.py                # 确定性 MAC / 序列号 / 设备名 / 密钥脱敏器
│   ├── logs.py                  # macOS 统一日志 + Android logcat 解析与时钟偏移对齐
│   └── samples.py               # 公开来源标注的脱敏协议样本与合成 .pklg/.btsnoop 夹具
├── scenarios/suite.py           # 18 个确定性场景 + 10,000+ 轮随机种子蒙特卡洛生成器
├── analysis/
│   ├── metrics.py               # 8 项核心指标聚合与最小失败复现序列记录
│   └── report.py                # Markdown / JSON 自动化实验报告生成
└── tests/                       # L1–L3 自动化单元测试（已接入 python tools/project.py test）
```

---

## 2. 确定性场景验证结果（L2 · 直连 LinkPods 真实 Java 字节码）

以下 18 个确定性场景**同时**在“直连 LinkPods 真实 Java 字节码（`LinkPodsJavaBridge`）”与“快速镜像”下运行并断言 100% 一致：

| 编号 | 场景 | 验证要点 | 仿真结果 |
| --- | --- | --- | --- |
| `S01` | 正常双向切换 | iPhone 音乐 → Android 视频 → iPhone 恢复，0 次误乒乓 | **PASS** |
| `S02` | 连续播放与缓冲抖动 | `state=6/0/8/4` 缓冲与空态恢复不重复发送 `TAKE` | **PASS** |
| `S03` | 快速暂停与恢复 | 4 s 让出冷却内拦截反弹；冷却后显式重播成功切回 | **PASS** |
| `S04` | 双直播竞争 | iPhone B站直播（`301`）1.6 s 反抢 → 5 s 宽限单次复核，无无限循环（`takes <= 2`） | **PASS** |
| `S05` | 通知音干扰 | 对端 `category=100` 路由杂包零误让出 | **PASS** |
| `S06` | 静音/幽灵媒体会话 | Fallback 150 ms 去抖 + `isMusicActive()` 拦截 B站静音 Session 与 `<150 ms` 瞬态 | **PASS** |
| `S07` | 入耳与摘下 | 摘下自动暂停，60 s 内戴回自动恢复；`CONTROL_ONLY` 下永不暂停 | **PASS** |
| `S08` | 来电抢占与挂断恢复 | iPhone 来电（`501` / HFP）优先抢占媒体，挂断后 Android 正常恢复 | **PASS** |
| `S09` | 控制通道断开 | L2CAP `0x1001` 突断后清理旧态并自动重连恢复交接 | **PASS** |
| `S10` | 40 s 被动 A2DP 重连 | 让出后 40 s 固件发起 `ACP:1` 重连被 `AudioLinkPolicy` 100% 压制 | **PASS** |
| `S11` | 三设备同时在线 | Mac + iPhone + Android 共存，收到 Mac `0x0E` 后精准切换对端目标 | **PASS** |
| `S12` | 超时、丢包、乱序与重复 | 10% 丢包 + 20% 乱序 + 15% 重复下无崩溃、无抢占风暴 | **PASS** |
| `S13` | 异常协议数据 | 空帧、截断、非法 OPACK 标签、超长 count、重复 `04 00 04 00` 帧头均安全处理 | **PASS** |
| `S14` | 长时间空闲（10 分钟） | 0 次无效重连或异常触发 | **PASS** |
| `S15` | 服务重启 | 重启后被动回种播放器不误抢，后续显式新播放正常接管 | **PASS** |
| `S16` | `CONTROL_ONLY` 隔离 | 0 次 `TAKE`、0 次 `RELEASE`、0 次断开 A2DP、不暂停正在播放媒体 | **PASS** |
| `S17` | Hybrid 双链共存保持 | 无 AAP 双 A2DP 共存时不主动断链，保留低延迟双向听感 | **PASS** |
| `S18` | Fallback 双 Profile 释放 | `before=0` 拉起 A2DP + 6 s 自动 HFP 后，5 s 空闲同步释放 `A2DP + HFP`，iPhone 恢复 | **PASS** |
| 附加回归 | `keepLocal` 远端通话保护 | `keepLocal=true` 时收到对端 `sourceType=1` / `category=501` 不触发 `retryKeepLocal` | **PASS** |

- 汇总：**18 / 18 通过（100.0%）**，模拟交接成功率 **16 / 16（100.0%）**，无效连接 **0**，错误让出 **0**，异常状态 **0**，自动恢复 **4 / 4（100.0%）**。

---

## 3. 30,000 轮随机种子蒙特卡洛实验（每策略 10,000 轮）

实验种子基准：`base_seed = 20261219`（`native` 启用延迟/抖动 + 周期性 2% 丢包 / 5% 乱序 / 4% 重复故障注入；`hybrid` 与 `fallback` 按各自免 Root 链路模型运行）。

| 策略 | 仿真轮数 | 轮次通过率 | 模拟交接成功率 | 决策延迟 p50/p95 (ms) | 模拟切换延迟 p50/p95 (ms) | 重复抢占 (样本窗口) | 无效连接 | 错误让出 | 异常状态 | 自动恢复率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `native` | 10,000 | 99.89% | 99.906% (3201/3204) | 21 / 34 | 63 / 102 | 11 | 11 | 0 | 0 | 100.0% (1105/1105) |
| `hybrid` | 10,000 | 100.0% | 100.0% (3308/3308) | 150 / 150 | 40 / 40 | 0 | 0 | 0 | 0 | N/A |
| `fallback` | 10,000 | 100.0% | 100.0% (3174/3174) | 150 / 150 | 1386 / 1757 | 0 | 0 | 0 | 0 | N/A |

### 关键失败根因分析（种子可复现）

1. **`native` 11/10,000 失败样本（如 `mc_870_passive_40s`, `seed=20262089`、`mc_2305_passive_40s`, `seed=20263524`）**：
   - **根因**：全部出现在启用 `drop_prob=0.02` 的轮次中——iPhone 发出 `ReverseBannerTapped`（`0x11`）恰好被随机丢弃，而此时 Android 尚处于 5 秒 `TAKEOVER_GRACE_MS` 窗口内，仅收到 `0x09 ownership=false` 后推迟并在 5 秒后触发了一次 `RECLAIM`，导致 Android 未进入 `YIELDED` 状态。
   - **直接工程启示**：在真实设备上，`0x11` 消息虽运行在 L2CAP 可靠信道上不易丢包，但**若 `SmartRouting.java` 因遇到不支持的扩展 OPACK 标签而解码失败返回 `null`，就会产生完全等价于“丢弃 `ReverseBannerTapped`”的故障！** 本轮扩展 `SmartRouting.java` 完整 Apple OPACK 解码器正是针对该根因的预防性修复。

### 评分模型对比（每组 2,000 轮，含 2% 故障注入）

| 评分配置 | 仿真轮数 | 模拟交接成功率 | 异常状态 | 说明 |
| --- | ---: | ---: | ---: | --- |
| `linkpods_301`（`ShowNearbyUI` + `Hijackv2 301`） | 2,000 | **100.0% (620/620)** | 0 | 双 `0x10` 帧天然具备抗单帧丢失冗余 |
| `oss_100`（`ShowNearbyUI 301` + `Hijackv2 100`） | 2,000 | **100.0% (620/620)** | 0 | 与 `linkpods_301` 在普通媒体下一致 |
| `minimal_no_ui`（仅单帧 `Hijackv2 100`） | 2,000 | **99.839% (619/620)** | 0 | 缺少 `ShowNearbyUI`，单帧丢失即错失交接 |
| `priority_0x14`（`linkpods_301` + `0x14`） | 2,000 | **100.0% (620/620)** | 0 | 仅作离线实验保留，生产默认关闭 |

---

## 4. 公开样本与抓包回放验证（L3）

- **公开脱敏 Wire 样本**：**7 / 7 全部通过**（涵盖 `PeerRoutingTest.java` iOS `0x11` 后向引用 `0xA2`、`OPPO ColorOS 16 op5e8el1` 握手/`0x4D=0xFF`/`0x34=2`、`podsd` 修正 `ShowNearbyUI`、`librepods@89356c08` 缺陷 `mediaInformation` 严格拒收、以及扩展 `0xEF`/`0x36`/`0xD0`/`0x70` OPACK 样本直连 Java `SmartRouting.decode()` 通过）。
- **PacketLogger (`.pklg`) 与 `btsnoop` 解析**：成功完成 L2CAP 信令 `CID 0x0001` → `PSM 0x1001` 动态 CID 绑定、分片 ACL 重组，提取 **14 / 14** 合法 AACP 双向交接帧；脱敏器验证确定性替换真实 MAC/序列号/密钥且零泄露；macOS 统一日志与 Android logcat 时间线偏移对齐通过单元测试。

---

## 5. 与真机实测数据对比（严格区分）

| 指标 | 离线仿真（本平台） | 已有真机实测（`SM-X810` + AirPods Pro 3，见 `ROOTLESS_RESEARCH.md`） |
| --- | --- | --- |
| Fallback 冷建 ACL + 路由延迟 | p50 1386 ms / p95 1757 ms | 23:13 首次冷建 3583 ms；23:23/23:25 连续唤醒 858–868 ms（n=3） |
| Hybrid 已连接态路由延迟 | 40 ms | 23:01 `AudioTrack` 目标路由命中 26 ms（非听感总延迟，n=1） |
| Fallback 双向交接 | 10,000 轮 100% 模拟通过 | 23:25 `before=0` 双 Profile 同步释放单次双向听感通过（L6，n=1；尚无 L7 100 轮） |
| Native AACP 免 Root 握手 | 依赖 `aacp_stack_patched=True` | `SM-X810` `X810ZCS6EZK1` 免 Root 4/4 次 20 s 超时（L4 未达） |

---

## 6. 可复现命令

```sh
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export PATH="$JAVA_HOME/bin:$(brew --prefix python@3.13)/libexec/bin:$(brew --prefix node@24)/bin:$PATH"

# 1. 全量仓库静态检查与全部主机回归测试（含 Smart Routing Lab L1–L3 测试）
python tools/project.py check
python tools/project.py test

# 2. 单独运行 18 个确定性场景（直连 LinkPods 真实 Java 类）
python -m tools.smart_routing_lab.cli scenarios --java

# 3. 运行 30,000 轮蒙特卡洛仿真 + 评分对比 + 样本回放完整报告
python -m tools.smart_routing_lab.cli full-report --rounds 10000

# 4. 解析并自动脱敏本地 .pklg 或 btsnoop 抓包文件（需授权采集后再用于本地离线分析）
python -m tools.smart_routing_lab.cli parse-capture /path/to/capture.pklg
```
