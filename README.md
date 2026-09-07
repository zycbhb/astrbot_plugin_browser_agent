# AstrBot 浏览器 Agent（白名单版）

让 AstrBot 的 AI Agent 通过 **18 个浏览器操作工具**，在对话中自主"上网办事"：
打开网页、读取页面、点击、填表、滚动、截图、下拉框、复选框、上传文件、
处理弹窗、多标签页、iframe、Cookie、下载文件等。

> 本插件是社区版 `astrbot_plugin_browser_agent` 的**重写 / 衍生版**，主要区别是内置了
> **「管理员 + 白名单」访问控制**，且所有配置项只能在 WebUI 中由管理员修改。

---

## ✨ 特性

| 特性 | 说明 |
|---|---|
| 浏览器引擎 | 基于 Playwright (Chromium)，无头运行 |
| 工具数量 | 18 个 `llm_tool`，AI 自动决定调用顺序 |
| 管理员控制 | 管理员（WebUI 配置的管理员 ID）始终可用全部工具 |
| 白名单 | 可配置"允许使用的用户 ID 白名单"，默认开启 |
| 配置安全 | 所有可配置项只能由管理员在 WebUI 修改，插件**不提供**聊天内改配置的指令 |
| 容错加载 | 未安装 playwright 时插件仍能加载，并给出安装指引 |

---

## ⚙️ 可配置项（_conf_schema.json，仅管理员可在 WebUI 修改）

| 配置键 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `whitelist_enabled` | bool | `true` | 是否启用白名单模式。`false` 时仅管理员可用 |
| `whitelist` | list | `[]` | 允许使用工具的用户 ID 白名单。留空 = 仅管理员 |
| `deny_message` | text | 见下 | 无权限提示，支持 `{uid}`、`{tool}` 占位符 |

默认拒绝提示：
```
❌ 权限不足：{tool} 仅限管理员或白名单用户使用。
如需使用，请联系管理员在 WebUI → 插件 → 浏览器Agent 的配置中把你的用户 ID 加入白名单。
你的用户 ID: {uid}
```

**访问控制规则**

1. 事件角色为 `admin`（管理员）→ 放行；
2. 否则若 `whitelist_enabled=true` 且发送者用户 ID 在 `whitelist` 中 → 放行；
3. 否则拒绝，返回上面的提示（含其用户 ID，方便管理员加白）。

> 如何获取用户 ID：让用户对机器人发送 `/sid`，或查看 AstrBot 日志。

---

## 🚀 快速开始

- **Linux** 部署：[docs/deploy-linux.md](docs/deploy-linux.md)
- **Windows** 部署：[docs/deploy-windows.md](docs/deploy-windows.md)

两步走：

1. 把插件放进 AstrBot 的 `data/plugins/` 目录（或在 WebUI 插件市场 / 自定义市场源安装），
   然后在 WebUI 启用；
2. 安装运行时依赖：
   ```bash
   pip install playwright
   python -m playwright install chromium        # Linux 再加：
   python -m playwright install-deps chromium
   ```

然后在 WebUI → 插件 → 浏览器Agent 中配置白名单，之后给机器人发消息让它"打开某网站 / 查一下……"即可。

---

## 🧰 工具清单

| 工具 | 作用 |
|---|---|
| `browser_open` | 打开一个网址 |
| `browser_read` | 读取当前页正文与可交互元素 |
| `browser_click` | 用 CSS 选择器点击元素 |
| `browser_click_text` | 点击包含指定文本的按钮/链接 |
| `browser_type` | 在输入框输入文本 |
| `browser_wait` | 等待页面加载 / 固定时长 |
| `browser_screenshot` | 页面截图 |
| `browser_scroll` | 滚动页面 |
| `browser_status` | 当前 URL / 标题 / 元素数 / 滚动位置 |
| `browser_close` | 关闭浏览器释放资源 |
| `browser_select` | 选择下拉框选项 |
| `browser_check` | 勾选 / 取消复选框 |
| `browser_upload` | 上传文件 |
| `browser_dialog` | 处理 alert/confirm/prompt 弹窗 |
| `browser_tab` | 多标签页管理（list/switch/new/close） |
| `browser_iframe` | iframe 管理（list/enter） |
| `browser_cookies` | Cookie 管理（get/set/clear） |
| `browser_download` | 获取最近一次下载 |

---

## 📦 目录结构

```
astrbot_plugin_browser_agent/
├── main.py                 # 插件主类：ACL 校验 + 18 个 llm_tool
├── browser_agent_tools.py  # 浏览器引擎（Playwright 封装，与业务无关）
├── metadata.yaml           # 插件元数据（发布市场必读）
├── _conf_schema.json       # 配置定义（WebUI 可视化）
├── requirements.txt        # 可选依赖
├── __init__.py
├── registry.json           # 插件市场源 JSON（符合 2026-06-27 规范，示例）
├── README.md
└── docs/
    ├── deploy-linux.md
    └── deploy-windows.md
```

---

## 📚 发布到插件市场

按官方规范：

1. 将本目录推送到 GitHub 仓库：`https://github.com/zyc5211314/astrbot_plugin_browser_agent`
2. 确保 `metadata.yaml` 的 `name/author/version/repo` 与仓库一致；
3. 压缩包大小必须 **< 16MB**；不要包含 `.git`、`__pycache__` 等；
4. 前往 [AstrBot 插件发布页](https://cloud.astrbot.app/publish) 发布；
5. 若要自建市场源，可直接引用本仓库的 `registry.json`
   （需符合 [插件市场 JSON 规范](https://docs.astrbot.app/dev/plugin-market/2026-06-27.html)）。

### 市场规范合规说明

- 插件身份 = `author/name` = `zyc5211314/astrbot_plugin_browser_agent`；
- `registry.json` 根 key 使用 `${author}/${name}`，`$meta.schema_version` 为 `1`；
- 包内 `metadata.yaml.author/name/version` 与市场记录保持一致。

---

## 🔒 安全提示

浏览器工具可以让 AI 访问真实网络、上传文件、下载文件。请务必：

- 保持白名单模式开启，只授权可信用户；
- 不要把插件放在公开、无鉴权的机器人上并关闭限制；
- 定期关注 AstrBot 日志中的拒绝记录。

## 📄 License

请根据你的选择添加开源许可证（如 MIT）。发布前在仓库根目录放置 `LICENSE` 文件。
