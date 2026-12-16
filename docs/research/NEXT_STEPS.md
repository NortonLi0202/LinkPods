# LinkPods 交接 · 2026-12-16

## 接手先看

用户目标为免 Root、日常脱离电脑、无需 iPhone 额外应用的双向自动切换。用户希望直接用 USB ADB 自动测试，无需逐项确认。保留现有 Java、AAP、播放监听和入耳策略。不 Root、不注入、不刷机、不取消配对、不清数据、不推送。通话、用户操作和音频活动时停止干扰性测试。确需系统授权或物理听感时合并询问。

- 工作目录 C:/Users/ghost/Documents/ChatGPT/LinkPods，feat/rootless-handoff 是独立 Git 副本。来源 D:/WorkSpace/Tool/LinkPods 的 feat/ear-detection-media-policy @ 6ae2b59，本会话对原目录只读。改动含未跟踪文件，勿 reset/clean。先读 AGENTS.md、docs/agents/domain.md、docs/research/ROOTLESS_RESEARCH.md 和 git status。
- D:/AndroidDevTools/android-sdk/platform-tools/adb.exe -d devices -l。先核对 SM-X810，再运行 python tools/rootless_lab.py probe。USB 已可用，之前偶发 Windows 低完整性环境 Error 5，勿要求反复授权。无需无线调试。
- Python 测试前把 TEMP 和 TMP 指向可写 .local/tmp。python tools/project.py check 与 python tools/project.py test。Git Bash 在沙箱可能报 NtCreateDirectoryObject 0xC0000022，基线已出现。正式构建缺原生输入，使用 python tools/rootless_lab.py build 或 install。实验签名位于 .local/rootless，保留，不提交。依赖原机 apps/android/lib/hiddenapibypass-6.2.jar。
- 实机原版 lp.pods 1.2，另装 lp.pods.lab。实验版界面已标注 1.4，按包名及 versionName 区分。切勿把原版日志算入实验版。详见研究文档。当前 API 36，CDM 37 代码无法运行。新旧应用均未建立 AAP，实验版两轮 4 次各 20 秒，未进入握手。系统固件变化与 Vendor ID 因果关系未证实。

## 最新断点

已完成 L4 直接控制（断开 106 ms，恢复 1035 ms）和 L5 真实静音音轨测试，详见 ROOTLESS_RESEARCH.md。用户已开启 LinkPods Lab 通知使用权。已安装实验包，工具在每轮暂时打开实验开关并在结束后恢复，结束后服务停止。日常使用需要在 Lab 设置中单独开启免 Root 交接实验并启用自动交接，原版避免同时运行。媒体用户权限、应用进程和蓝牙状态先自动检查。

1. 已完成一次已连接态双向听感确认（23:01，日志未见接管指令，不能归功于应用）。
2. 已完成未连接起点（`before=0`）`remote` 跨设备实测与 HFP 滞留修复（23:13 → 23:25，见 `ROOTLESS_RESEARCH.md` 末两节）：
   - 23:13 发现单断 A2DP 会导致系统自动补连的 `HeadsetService`（HFP）滞留平板 93 秒，致使 iPhone 掉回扬声器且手动点播放也无法回到 AirPods。
   - 已在 `HandoffService.submitFallback(false)` 增加非通话状态下同步断开 `BluetoothHeadset`（HFP），主机 5 项定向单测通过并已安装到 `lp.pods.lab`。
   - 23:23 / 23:25 两轮复测平板侧均达到 `route-and-release`（`routeMs=868 ms / 858 ms`，< 1s；`A2DP` 与 `HFP` 均干净归 `0`）；23:25 干净对照确认耳机听到平板提示音、15s 释放后 iPhone 停在暂停态、直接点一下 iPhone 播放即回到 AirPods（**`before=0` 双向按播放切换 L6 首次成立**）。
3. **已完成 A+B 双路协同与免 Root 优化（23:52，已安装到 `lp.pods.lab`）**：
   - 路线 B（直连 AAP 或按需准备的已有 Root 桥接，不预先检测 Root）就绪时自动接管双向实时反抢并压制路线 A；无 Root / AAP 未就绪时自动走路线 A。
   - 路线 A 已优化为：**1s–15s 可调空闲双 Profile（A2DP+HFP）同步释放滑块（默认 5s，设置页即时生效）**、**2s 防抖冷却**、通知栏/首页一键 **「让出音频」**，以及 **150 ms 持续播放去抖 + `AudioManager.isMusicActive()` 真实音频流校验**（过滤 B站多 Token 静音预览/僵尸 `state=3` 且减少切入等待）。主机 6 项测试全部通过，已覆盖安装 `lp.pods.lab`（`.local/rootless/snapshot-1797437552244707700.json`）。00:17 用户实机复测确认当前版本可用（“还可以，就这样吧”）。
4. **下一轮待测与后续**：
   - 实机验证新版 `lp.pods.lab`：5s 自动释放回 iPhone、2s 后快速续播、锁屏播放与通知栏一键「让出音频」（建议先关闭原版 `lp.pods` 的自动交接，避免并发重试 `0x1001`）。
   - 如需在 `SM-X810`（`X810ZCS6EZK1`）上进一步跑通路线 B，需具备 Root 环境并为新蓝牙模块哈希（`0618d2e8...`）适配 `compatibility/adapters.json`；或另行评估免 Root BLE 侧信道可行性。
   - 全部实机回归通过后，再规划 L7 连续多轮验收及合并回 `d:\WorkSpace\Tool\LinkPods`。
4. python tools/rootless_lab.py media --rounds 3 在本机空闲、已连唯一 AirPods 时做静音回归，会暂时断开音频。参数上限 100，首个失败即止，间隔 12 秒。禁止在用户正在听音乐或通话时持续跑。单端循环无法替代跨设备验收。每轮 JSON 位于 .local/rootless，probe 的事件日志只查实验 UID。手动收集日志也要区分原版和实验版。不要把密钥、原始日志或 APK 提交进 Git。
5. 目标 2 秒内、成功率至少 99%、100 次真实交接，无反抢与已连接无声。L3 请求接受、L4 Profile、L5 路由、L6 双向听感、L7 连续验收。单端路由 L5，双端已有连接时一次按播放切换 L6。不要因权限受限转而修改系统身份。系统重启、刷机和 Root 不在授权内。
