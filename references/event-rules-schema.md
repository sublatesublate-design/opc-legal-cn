# 事件规则数据结构

`event_rules` 保存“创业事件—适用条件—操作动作”的映射，不替代来源、抽象规则、案例和城市流程表。

机器可读结构以 `data/schema/event-rule.schema.json` 为准；本文件只解释字段语义。`data/schema/seed.schema.json` 和 `data/schema/task-catalog.schema.json` 分别约束唯一事实源及内部任务目录。运行 `scripts/validate_schemas.py` 对三份Schema及当前数据执行Draft 2020-12校验。

## 必填字段

| 字段 | 类型 | 规则 |
|---|---|---|
| `id` | string | 稳定的英文短横线标识 |
| `title` | string | 面向创业者的中文动作标题 |
| `lifecycle_stage` | enum | 13 个生命周期阶段之一 |
| `business_models` | string[] | 0 个或多个业务类型；空数组表示通用 |
| `trigger_event` | string | 可观察的事实事件，不使用抽象法律主题 |
| `applicable_conditions` | string[] | 可检验的适用条件 |
| `obligation_level` | enum | `mandatory`、`conditional`、`recommended`、`informational` |
| `required_actions` | string[] | 法定必须动作；建议或背景记录可以为空 |
| `recommended_actions` | string[] | 风险控制动作 |
| `deadline` | string/null | 可读期限；没有固定期限时为 `null` |
| `responsible_role` | string | 创始人、股东、董事、法定代表人、财务、产品、安全、人事或清算组 |
| `required_documents` | string[] | 需要准备或形成的文件 |
| `evidence_to_retain` | string[] | 证明完成事项的证据 |
| `legal_consequence` | string | 未完成事项的直接后果 |
| `jurisdiction` | string | `中国大陆` 或具体地方 |
| `legal_basis` | object[] | 每项包含 `source_id`、`article`、`proposition` |
| `source_authority` | string | 发布机关或法源类别 |
| `source_status` | enum | `effective`、`amended`、`repealed`、`draft`、`local_practice`、`judicial_view` |
| `effective_from` | date/null | ISO 日期 |
| `effective_to` | date/null | ISO 日期 |
| `last_verified_at` | date | ISO 日期 |
| `needs_local_verification` | boolean | 登记、税务、许可、备案或地方实践可能不同时为 true |

## 受控枚举

生命周期阶段：

`pre_incorporation`、`entity_selection`、`incorporation`、`post_incorporation`、`product_launch`、`commercial_operation`、`team_building`、`growth_and_financing`、`incident_and_dispute`、`suspension`、`sale_or_transfer`、`dissolution_and_liquidation`、`deregistration_or_bankruptcy`。

业务类型：

`b2b_saas`、`consumer_app`、`ai_service`、`content_platform`、`ecommerce`、`marketplace_platform`、`software_outsourcing`、`online_membership`、`creator_business`、`cross_border_service`。

## 完整性规则

1. `mandatory` 必须至少包含一项 `required_actions`，并由 `effective` 或 `amended` 法源支持。
2. `conditional` 必须至少包含一项 `applicable_conditions`。
3. `recommended` 和 `informational` 不得把草案写成现行义务。
4. `effective_to` 不得早于 `effective_from`。
5. 失效来源不得支持现行强制动作。
6. 每个生命周期阶段至少有一条事件规则，并在矩阵中对应决策、动作、文件、证据、风险和后续动作。
7. 地方实践必须写明地区，并将 `needs_local_verification` 设为 true。
8. 临时税收、许可、备案和城市流程必须记录 `last_verified_at`。

## Agent投影视图

运行时数据库从上述唯一事实字段生成 `agent_task_matrix` 视图，不在第二份数据中重复维护事实。映射如下：

| Agent需要的字段 | 唯一事实来源 |
|---|---|
| 用户事实 | `trigger_event` + `applicable_conditions` |
| 生命周期、业务模式、注册地 | `lifecycle_stage`、`business_models`、`jurisdiction` |
| 法定义务和条件义务 | `obligation_level`、`required_actions` |
| 主管机关 | `source_authority` |
| 材料与操作步骤 | `required_documents`、`required_actions`、`recommended_actions` |
| 办结结果 | `title` + `evidence_to_retain` |
| 失败分支 | `legal_consequence` |
| 证据 | `evidence_to_retain` |
| 法源、效力和核验日期 | `legal_basis`、`source_status`、`last_verified_at` |
| 专业分流 | 生命周期和 `needs_local_verification` 生成初始提示，再由Agent按具体风险确定人员和交付物 |

使用 `python "<SKILL_ROOT>/scripts/query_db.py" matrix --stage product_launch` 查看该投影视图。内部标签只用于Agent路由，不复制到公开文章。
