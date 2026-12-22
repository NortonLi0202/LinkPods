# docs 目录索引

`docs/` 下的文档用于承载专题说明、设计方案、调研记录、版本记录与流程模板；**当前已实现行为与架构边界以仓库根 [SPEC.md](../SPEC.md) 和 [ARCHITECTURE.md](../ARCHITECTURE.md) 为准**。

专题方案与计划保留生成时的上下文与结论，不等于代码已实现或已通过真机验收；引用前请对照当前源码及上述两份根文档。

## 按问题选入口

| 想了解什么 | 先读 | 如何核实 |
| --- | --- | --- |
| 安装包有哪些功能 | [v2.0 说明](release/v2.0.md) | 安装包和[当前源码版本](../project.json)分开核对 |
| 新设备能否免 Root 使用，如何借鉴 OPPO 和小米 | [上手与系统共存方案](design/rootless-airpods.md) | 区分现状、推断与提案，再看[验收场景](issues/README.md) |
| 当前源码如何处理握手、播放和让出 | [行为规格](../SPEC.md)、[术语](../GLOSSARY.md) | 按[架构中的源码入口](../ARCHITECTURE.md)核对工作区代码及测试 |
| 要修改交接规则 | [ADR-0001](adr/0001-galaxy-initiated-audio-handoff.md)、[ADR-0002](adr/0002-bidirectional-handoff-and-yielded-link.md) | 说明影响的模式、默认行为和例外，再更新测试与规格 |

接手任务时先读 [AGENTS.md](../AGENTS.md)，核对分支和未提交改动。版本号相同的工作区与已发布 APK 可能有差异。涉及真机结论时注明设备、固件与实测范围。

## 核心说明与适配

- [连接能力与系统适配](adapters.md) — 直连决策、桥接精确匹配、实验性 prologue 扫描与临时 Root payload 目录
- [多代型号说明](airpods-models.md) — AACP 型号注册表与能力门控规则
- [Payload 导入说明](payload-import.md) — 本地 payload 移植步骤、验证清单与导入设计

## 版本发布与问题台账

- [v2.0 / build211 开发记录](../CHANGELOG.md) — Smart Router 与原生交接修复，待真机验收
- [v2.1 历史开发说明](release/v2.1.md) — 本地 3D 构建、Root 适配与实验功能
- [v2.0 版本说明](release/v2.0.md) — 当前正式发布版本（v2.0 / build200）说明与验收边界
- [v1.3 开发归档](release/v1.3.md) — 未单独发布，已合并入 v2.0
- [v1.2 版本说明](release/v1.2.md) — 历史预发布版本（v1.2 / build103）说明与已知限制
- [v1.1 版本说明](release/v1.1.md) — 历史版本说明
- [v1.0 版本说明](release/v1.0.md) — 历史版本说明
- [已知问题与验收矩阵](issues/README.md) — 待验证场景与 `SM-X810` 真机验收矩阵

## 设计方案与实施计划（过程文档）

- [Halo UI 改版设计规格与交互原型](design/ui-redesign/spec.md)
- [多代 AirPods 设计方案](superpowers/specs/2026-11-17-multi-generation-airpods-design.md)
- [多代 AirPods 实施计划](superpowers/plans/2026-11-17-multi-generation-airpods.md)
- [v1.1 发布实施计划](superpowers/plans/2026-11-17-release-v1.1.md)

## 调研记录

- [Apple Smart Routing 原生协议兼容性研究总览](research/apple-smart-routing.md)
- [Apple AACP / OPACK 与 Smart Routing 协议规格与状态机](research/aacp-protocol.md)
- [Android 免 Root 可行性突破研究（H1–H8）](research/rootless-feasibility.md)
- [Smart Routing 自动化实验平台与离线实验报告](research/smart-routing-experiments.md)
- [Apple Smart Routing 研究进度与交接账本](research/smart-routing-progress.md)
- [小米 HyperOS 与 OPPO ColorOS 原生 AirPods 实现调研及可复用方案](research/xiaomi-oppo-airpods.md)
- [开源 AirPods 智能路由调研](research/open-source-airpods-smart-routing.md)
- [AirPods 跨设备交接市场调研](research/market-airpods-handoff.md)

## 架构决策记录（ADR）

- [0001 Galaxy 发起的音频交接](adr/0001-galaxy-initiated-audio-handoff.md)
- [0002 双向交接与让出链路](adr/0002-bidirectional-handoff-and-yielded-link.md)

## Agent 协作配置

- [领域文档约定](agents/domain.md)
- [Issue Tracker 约定](agents/issue-tracker.md)
- [Triage 标签映射](agents/triage-labels.md)

## 审核模板

- [审核模板目录说明](reviews/README.md)
- [PR 审核回复模板](reviews/PR-REVIEW-TEMPLATE.md)
