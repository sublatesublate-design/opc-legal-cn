# OPC Legal CN

面向中国大陆互联网创业者的一篇完整OPC法律指北，以及供AI Agent调用的配套法律Skill。

- [阅读《一个人做互联网产品：从创业想法到公司退出的法律指北》](article/中国大陆OPC互联网创业法律指北.md)
- [下载最新正式版本](../../releases/latest)

## 两个交付物

1. **完整文章**：从商业验证、主体选择、产品上线和首个客户，一直讲到融资、暂停与退出。
2. **法律Skill**：按城市、业务模式、主体和生命周期调用内部SOP、事件规则、法源、案例、数据库与税负测算。

文章在仓库中只有一个源文件：`article/中国大陆OPC互联网创业法律指北.md`。版本化的独立Markdown和Skill ZIP只通过GitHub Release发布，不提交到Git仓库。

## 适用范围与边界

- 适用于中国大陆互联网创业者和以创始人为核心的轻量组织。
- 全国规则为基础；涉及登记入口时以北京为主要示例。
- 法源与规则最后核验日期：2026年7月24日。
- 未完成真实账号逐屏复现的事项会明确说明核验边界。
- 本项目提供一般性信息与工作路线，不替代针对具体交易、争议或申报的法律、税务、安全意见。

## Agent兼容

核心格式是根目录的 `SKILL.md`，可用于Codex、OpenCode和Claude Code。不同工具使用不同安装目录：

- Codex：`.agents/skills/opc-legal-cn/`
- OpenCode：`.opencode/skills/opc-legal-cn/`，同时兼容 `.agents/skills/` 和 `.claude/skills/`
- Claude Code：`.claude/skills/opc-legal-cn/`

`agents/openai.yaml` 仅提供Codex/ChatGPT界面元数据，不影响其他Agent读取核心Skill。

## 安装

下载[最新Release](../../releases/latest)中的Skill ZIP并解压，将整个 `opc-legal-cn` 目录复制到对应位置：

```text
Codex：<项目目录>/.agents/skills/opc-legal-cn/
OpenCode：<项目目录>/.opencode/skills/opc-legal-cn/
Claude Code：<项目目录>/.claude/skills/opc-legal-cn/
```

安装后应当存在：

```text
<对应目录>/opc-legal-cn/SKILL.md
```

不要只复制 `SKILL.md`；`data/`、`procedures/`、`references/` 和 `scripts/` 也是Skill的一部分。OpenCode会发现 `.opencode/skills/`、`.claude/skills/` 和 `.agents/skills/` 下的Skill，并要求目录名称与 `SKILL.md` 中的名称一致；Codex与Claude Code同样将Skill作为包含 `SKILL.md` 和配套资源的完整目录使用。参见 [OpenCode Agent Skills](https://opencode.ai/docs/skills/)、[OpenAI Build skills](https://learn.chatgpt.com/docs/build-skills) 和 [Claude Code Skills](https://code.claude.com/docs/en/skills)。

## 本地校验

需要Python 3.11或更高版本。

```bash
python -m pip install -r requirements.txt
python scripts/validate_schemas.py
python scripts/validate_data.py
python scripts/build_db.py
python scripts/calculate_tax_scenarios.py
python scripts/check_completeness.py
python scripts/check_guides.py
```

## 构建发布附件

以下命令在仓库外生成三个GitHub Release附件：

```bash
python scripts/build_github_release.py
```

生成文件：

- `opc-legal-cn-guide-v<version>.md`
- `opc-legal-cn-skill-v<version>.zip`
- `SHA256SUMS.txt`

Skill ZIP不包含运行时生成的SQLite数据库；首次查询时由 `data/seed.json` 构建。发布包必须通过：

```bash
python scripts/verify_release.py "<ZIP路径>"
```

## 版本规则

- `manifest.yaml` 是版本号、公开文章和发布状态的权威清单。
- Git标签与GitHub Release统一使用 `v<major>.<minor>.<patch>`。
- 源码、文章和内部规则通过提交记录展示差异；ZIP不提交到仓库。
- 公开发布前必须更新核验日期、运行全部校验并验证字节级可重复构建。

## 许可与免责声明

本项目采用 [MIT License](LICENSE.md)。法律信息可能因法律、政策、系统页面和地方口径变化而失效，使用前应核对现行官方来源。

## 联系

如需交流项目使用、内容勘误或合作事项，可以通过微信联系。

<img src="assets/wechat.jpg" alt="微信二维码" width="360">
