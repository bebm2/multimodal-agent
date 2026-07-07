---
name: bmad-agent
status: final
sources:
  - ../briefs/brief-bmad-agent-2026-07-06/brief.md
  - ../prds/prd-bmad-agent-2026-07-06/prd.md
  - ../architecture/architecture-bmad-agent-2026-07-06/ARCHITECTURE-SPINE.md
updated: "2026-07-06"
colors:
  # 全部继承 agent-service-toolkit / Streamlit 默认主题，无品牌层覆盖。
  # 如需后续统一企业视觉，再在此添加 primary / accent 等 token。
typography:
  # 继承 Streamlit 默认字体栈（通常为用户浏览器系统字体）。
rounded:
spacing:
components:
  result-card:
    # 扩展组件：用于在 Streamlit 聊天消息中展示 ExtractedResult。
    # 视觉样式继承 Streamlit expander + code block / metric。
    structure:
      - summary_text: "自然语言摘要，以普通 assistant 消息文本展示"
      - expander:
          label: "查看结构化结果"
          default_open: false
          content: "JSON 字段列表，支持字段状态标识（confirmed / pending_confirmation）与 confidence 数值"
      - pending_field:
          trigger: "status == pending_confirmation"
          inline_input: "用户在字段旁直接输入修正值，或点击“重新上传”选择更清晰图片"
          submit: "Enter 或确认按钮，作为 user 消息重新进入处理流程"
---

# DESIGN.md — bmad-agent 多模态智能体

## Brand & Style

bmad-agent 是企业内部员工使用的图片信息提取工具。视觉风格完全继承 [agent-service-toolkit](https://github.com/JoshuaC215/agent-service-toolkit) 的 Streamlit UI，不做独立品牌层或设计系统覆盖。

设计原则：
- **最小扩展**：只新增多模态消息渲染与 JSON 结果卡片，不动框架默认配色、字体、圆角、间距。
- **工具感优先**：页面是任务导向的对话界面，不是营销或品牌展示页面。
- **一致性**：所有交互组件优先使用 Streamlit 原生组件（`st.chat_message`, `st.chat_input`, `st.file_uploader`, `st.expander`, `st.json` 等）。

## Colors

- 无品牌覆盖。
- 继承 Streamlit 默认 light/dark 主题切换；若企业有强制主题，通过 Streamlit `config.toml` 或 `.streamlit/config.toml` 设置。
- 结果卡片中的状态色：
  - `confirmed`：继承 Streamlit `success` 语义（通常绿色系）。
  - `pending_confirmation`：继承 Streamlit `warning` 语义（通常黄色/橙色系）。

## Typography

- 继承 Streamlit 默认字体栈。
- 无需自定义 display / body / label 规格。

## Layout & Spacing

- 单栏对话布局，继承 `st.chat_message` 默认间距。
- 输入区域固定在页面底部。
- 结果卡片内部使用 `st.expander` 折叠，保持页面整洁。

## Elevation & Depth

- 无自定义阴影或深度层。
- 继承 Streamlit 默认卡片/分隔线视觉。

## Shapes

- 继承 Streamlit 默认圆角与按钮形状。

## Components

### 继承组件（直接使用，不修改视觉）

- `st.chat_message` — 消息气泡。
- `st.chat_input` — 底部文字输入框。
- `st.file_uploader` — 图片上传控件。
- `st.spinner` / `st.status` — 处理中状态。
- `st.toast` — 全局错误/成功提示。

### 扩展组件：Result Card（结果卡片）

用于展示 assistant 返回的 `ExtractedResult`。

**结构：**
1. **摘要文本**：以普通 `st.chat_message` assistant 文本展示 `summary`。
2. **可折叠 JSON 区域**：使用 `st.expander(label="查看结构化结果")` 包裹 JSON 字段列表。
3. **字段状态**：每个字段旁展示状态标签：
   - `confirmed` → 绿色对勾 / "已确认"
   - `pending_confirmation` → 黄色警告 / "待确认"
4. **待确认字段输入**：对 `pending_confirmation` 字段，在字段旁渲染 `st.text_input` 或 `st.number_input`，并同时提供“重新上传”按钮；用户输入后按 Enter 或点击“确认”按钮提交，也可上传更清晰图片后触发重新识别。
5. **置信度展示**：在 `st.expander` 展开的字段列表中以 small caption 展示 `confidence` 数值（`[0,1]`，保留两位小数）；摘要文本与折叠标题不展示。
6. **重新处理触发**：用户提交修正或重新上传图片后，该值/新图片作为新的 user 消息进入后端，触发新一轮字段抽取。

关键屏参考：[`mockups/result-card.html`](mockups/result-card.html)。

**Do's and Don'ts**

| Do | Don't |
| --- | --- |
| 使用 Streamlit 原生组件保持最小改动 | 引入外部 CSS 框架或自定义大量样式 |
| 结果卡片默认折叠，摘要优先 | 默认展开大段 JSON |
| 用颜色/标签区分 confirmed 与 pending_confirmation | 只用文字描述状态 |
| 待确认字段提供明确的输入框和提交按钮 | 让用户在聊天框里手动输入字段名和值 |
