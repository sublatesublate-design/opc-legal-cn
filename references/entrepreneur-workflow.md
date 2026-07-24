# 创业者工作流

## 生命周期路由

每次只选择一个主要生命周期阶段：

`pre_incorporation`、`entity_selection`、`incorporation`、`post_incorporation`、`product_launch`、`commercial_operation`、`team_building`、`growth_and_financing`、`incident_and_dispute`、`suspension`、`sale_or_transfer`、`dissolution_and_liquidation`、`deregistration_or_bankruptcy`。

再叠加一个或多个业务类型：

`b2b_saas`、`consumer_app`、`ai_service`、`content_platform`、`ecommerce`、`marketplace_platform`、`software_outsourcing`、`online_membership`、`creator_business`、`cross_border_service`。

先查询事件规则：

```powershell
python "<SKILL_ROOT>/scripts/query_db.py" events --stage product_launch
python "<SKILL_ROOT>/scripts/query_db.py" events --business-model ai_service
```

处理跨阶段请求时，先读根目录 `manifest.yaml` 和 `data/task_catalog.json`。一般认知读取唯一文章，具体办理只打开命中的内部模块。不得默认检索项目根目录的 `archive/`。

## 输出结构

先写创业者的下一步动作。将法定必须、条件触发、风险建议和背景信息分开。每项动作说明责任角色、期限、文件、证据、后果、地区、法源状态和核验日期。

自然说明完成后进入的下一生命周期阶段。除非用户明确需要可勾选的内部项目管理表，不输出统一完成检查表。

## 内部强制升级

出现以下任一情形时，停止普通自助操作：

- 公司不能清偿到期债务或已经资不抵债；
- 股东与公司账户长期混用；
- 注册资本明显超过实际出资能力；
- 产品涉及金融、医疗、教育、新闻、出版、视听等特殊行业；
- 收集人脸、身份证、健康、金融账户、精准位置等敏感个人信息；
- 大规模处理个人信息或发生数据泄露；
- 使用算法推荐、深度合成或向公众提供生成式 AI；
- 引入外部投资人或设置员工期权；
- 收到行政调查、律师函、法院材料或知识产权投诉；
- 准备注销但仍有员工、债务、税款、诉讼或未履行合同；
- 账簿、印章、代码或核心账户缺失。

在对应问题出现的位置输出立即止损、证据保全、期限登记、不得实施的动作，并明确交给律师、会计师、税务师或安全机构解决的具体问题及材料。不得把本列表原样复制为正文结尾。
