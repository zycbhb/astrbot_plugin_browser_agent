"""
AstrBot Browser Agent — 白名单 / 管理员访问控制版
==================================================
让 LLM 在对话中自主调用浏览器（打开网页、阅读、点击、填表、截图、下载等）。

相比原版 browser_agent，本插件增加了**访问控制**：
  - 管理员始终可以使用全部浏览器工具；
  - 是否允许「非管理员」使用，由插件配置中的**白名单**决定；
  - 插件的全部可配置项只能由管理员在 WebUI → 插件 中修改（插件不提供任何
    聊天内修改配置的指令，因此普通用户无法改动配置）。
"""
import asyncio
import os
import sys

_PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
if _PLUGIN_DIR not in sys.path:
    sys.path.insert(0, _PLUGIN_DIR)

from astrbot.api import AstrBotConfig
from astrbot.api.event import filter, AstrMessageEvent
from astrbot.api.star import Context, Star, register
from astrbot.api import logger

# 浏览器引擎依赖 playwright。若未安装，不让插件整体加载失败，
# 而是降级为占位函数并给出安装指引，便于用户排查。
try:
    from browser_agent_tools import (
        _browser,
        browser_open, browser_read, browser_click, browser_click_text,
        browser_type, browser_wait, browser_screenshot, browser_evaluate,
        browser_scroll, browser_get_state,
        browser_select, browser_check, browser_upload,
        browser_dialog, browser_tab, browser_iframe,
        browser_cookies, browser_download,
    )
    _ENGINE_ERROR: str | None = None
except Exception as _engine_err:  # pragma: no cover - 依赖缺失路径
    _ENGINE_ERROR = str(_engine_err)
    logger.error(
        "BrowserAgent(ACL): 浏览器引擎加载失败，请安装 playwright。%s",
        _ENGINE_ERROR,
    )

    class _NoBrowser:
        async def close(self):
            pass

    _browser = _NoBrowser()

    async def _no_engine(*args, **kwargs):  # noqa: ANN002
        return {"success": False, "error": "playwright 未就绪，请安装后重启。"}

    browser_open = browser_read = browser_click = browser_click_text = _no_engine
    browser_type = browser_wait = browser_screenshot = browser_evaluate = _no_engine
    browser_scroll = browser_get_state = browser_select = browser_check = _no_engine
    browser_upload = browser_dialog = browser_tab = browser_iframe = _no_engine
    browser_cookies = browser_download = _no_engine


@register("astrbot_plugin_browser_agent", "Zane",
          "浏览器 Agent（白名单版）：让 LLM 能自主操作任意网页，仅管理员 / 白名单用户可用", "1.0.2")
class BrowserAgentPlugin(Star):
    def __init__(self, context: Context, config: AstrBotConfig = None):
        super().__init__(context)
        self.config = config or {}

    async def initialize(self):
        if _ENGINE_ERROR is not None:
            logger.error(
                "BrowserAgent(ACL) 加载失败：playwright 未安装或未初始化。"
                "请执行：pip install playwright && python -m playwright install chromium。"
            )
        logger.info("BrowserAgent(ACL) 已就绪。whitelist_enabled=%s, 白名单=%s",
                    self.config.get("whitelist_enabled", True),
                    self.config.get("whitelist", []))

    # ------------------------------------------------------------------
    #  访问控制：管理员始终可用；白名单（enable 时）内的用户也可用
    # ------------------------------------------------------------------
    def _authorize(self, event: AstrMessageEvent, tool_name: str) -> str | None:
        """通过返回 None 表示放行；否则返回拒绝原因（该字符串将回给 LLM）。

        判定规则：
          1. 事件角色为 admin → 放行；
          2. 否则若 whitelist_enabled=True 且 sender_id 在白名单中 → 放行；
          3. 否则拒绝。
        """
        uid = str(event.get_sender_id())

        # 管理员始终放行
        if event.role == "admin":
            return None

        # 白名单开关
        if not bool(self.config.get("whitelist_enabled", True)):
            return self._build_deny(event, tool_name, uid, reason="已关闭白名单模式，仅管理员可用")

        wl = self.config.get("whitelist", []) or []
        wl = [str(x).strip() for x in wl if str(x).strip()]
        if uid in wl:
            return None

        return self._build_deny(event, tool_name, uid)

    def _build_deny(self, event, tool_name: str, uid: str, reason: str = "") -> str:
        template = self.config.get(
            "deny_message",
            "❌ 权限不足：{tool} 仅限管理员或白名单用户使用。\n"
            "如需使用，请联系管理员在 WebUI → 插件 → 浏览器Agent 的配置中，"
            "把你的用户 ID 加入白名单。\n你的用户 ID: {uid}",
        ) or "❌ 权限不足"
        try:
            msg = str(template).replace("{uid}", uid).replace("{tool}", tool_name)
        except Exception:
            msg = f"❌ 权限不足：{tool_name} 仅限管理员或白名单用户使用。你的 ID: {uid}"
        if reason:
            msg = f"{msg}\n({reason})"
        logger.info("[BrowserAgent-ACL] 拒绝非白名单用户 %s 使用 %s", uid, tool_name)
        return msg

    # ════════════════════════════════════════════════════════════════
    #  浏览器工具
    # ════════════════════════════════════════════════════════════════

    @filter.llm_tool(name="browser_open")
    async def tool_open(self, event: AstrMessageEvent, url: str, wait_until: str = "domcontentloaded", **kwargs):
        """打开一个网页，返回页面标题和可见文本摘要。当用户让你去某个网站查东西、做测试、填表单时，第一个调用此工具。

        Args:
            url (str): 要打开的完整网页 URL（包含 https://）
            wait_until (str): 页面等待条件，默认 domcontentloaded；也可选 load、commit 或 networkidle
        """
        if err := self._authorize(event, "browser_open"): return err
        r = await browser_open(url, wait_until=wait_until)
        if r["success"]:
            return f"📄 {r.get('title','')}\n{r.get('url','')}\n\n{r.get('summary','')[:800]}"
        return f"❌ 打开失败: {r.get('error')}"

    @filter.llm_tool(name="browser_read")
    async def tool_read(self, event: AstrMessageEvent, **kwargs):
        """读取当前页面的可见文本和所有可交互元素（按钮、链接、输入框、下拉框等）。当你需要了解页面上有什么内容、有什么可以点时调用此工具。"""
        if err := self._authorize(event, "browser_read"): return err
        r = await browser_read()
        if not r["success"]:
            return f"❌ 读取失败: {r.get('error')}"
        text = r.get("text", "")
        els = r.get("interactive_elements", [])
        lines = [f"📍 {r.get('url','')}", f"📄 {r.get('title','')}", "",
                 "── 页面正文 ──", text[:2000] if text else "(空)", "",
                 f"── 可操作元素 ({len(els)} 个) ──"]
        for el in els[:30]:
            txt = (el.get("text","") or "")[:60]
            lines.append(f"  [{el['tag']}] {txt}  (可见:{'✓' if el.get('visible') else '✗'})")
        if len(els) > 30:
            lines.append(f"  ... 还有 {len(els)-30} 个")
        return "\n".join(lines)

    @filter.llm_tool(name="browser_click")
    async def tool_click(self, event: AstrMessageEvent, selector: str, timeout: float = 10.0, **kwargs):
        """通过CSS选择器点击页面元素。自动等待元素出现、滚动到可视区域后点击。当你有稳定的CSS选择器时使用。

        Args:
            selector (str): 元素的CSS选择器（如 #submit-btn, button.primary）
            timeout (float): 等待超时秒数，默认10秒
        """
        if err := self._authorize(event, "browser_click"): return err
        r = await browser_click(selector, timeout)
        if r["success"]:
            return f"✅ 已点击\n{r.get('summary','')[:500]}"
        return f"❌ 点击失败: {r.get('error')}"

    @filter.llm_tool(name="browser_click_text")
    async def tool_click_text(self, event: AstrMessageEvent, text: str, **kwargs):
        """点击页面上包含指定文本的按钮或链接。例如：点击下一题、提交、A、B、登录等。支持精确匹配，优先找可见可用的元素。

        Args:
            text (str): 按钮或链接上显示的文本
        """
        if err := self._authorize(event, "browser_click_text"): return err
        r = await browser_click_text(text)
        if r["success"]:
            return f"✅ 已点击「{text}」\n{r.get('summary','')[:500]}"
        return f"❌ 点击「{text}」失败: {r.get('error')}"

    @filter.llm_tool(name="browser_type")
    async def tool_type(self, event: AstrMessageEvent, selector: str, text: str, **kwargs):
        """在输入框中输入文本。先用 browser_read 查看输入框的选择器，再用此工具填入内容。

        Args:
            selector (str): 输入框的 CSS 选择器（如 #username, input[name=q]）
            text (str): 要输入的文本内容
        """
        if err := self._authorize(event, "browser_type"): return err
        r = await browser_type(selector, text)
        if r["success"]:
            return f"✏️ 已输入「{r.get('typed','')}」" + ("" if r.get("verified") else " ⚠️ 验证失败")
        return f"❌ 输入失败: {r.get('error')}"

    @filter.llm_tool(name="browser_wait")
    async def tool_wait(self, event: AstrMessageEvent, seconds: float = 2.0, **kwargs):
        """等待页面加载或固定时长。在点击后、页面跳转后调用，给浏览器足够时间渲染。

        Args:
            seconds (float): 等待秒数，默认 2 秒
        """
        if err := self._authorize(event, "browser_wait"): return err
        await browser_wait(condition="timeout", timeout=seconds)
        return f"⏱️ 等待 {seconds} 秒"

    @filter.llm_tool(name="browser_screenshot")
    async def tool_screenshot(self, event: AstrMessageEvent, **kwargs):
        """截取当前浏览器页面的截图，返回 base64。当你需要确认页面显示是否正确时调用。"""
        if err := self._authorize(event, "browser_screenshot"): return err
        r = await browser_screenshot()
        if r["success"]:
            return f"📸 截图完成 ({r['size_bytes']} bytes)"
        return f"❌ 截图失败: {r.get('error')}"

    @filter.llm_tool(name="browser_scroll")
    async def tool_scroll(self, event: AstrMessageEvent, direction: str = "down", **kwargs):
        """滚动页面。当页面内容超出屏幕时需要滚动查看。

        Args:
            direction (str): 滚动方向。可选值: down（向下）, up（向上）, to_bottom（到底部）, to_top（到顶部）
        """
        if err := self._authorize(event, "browser_scroll"): return err
        r = await browser_scroll(direction=direction)
        if r["success"]:
            return f"📜 已滚动 {direction} (y={r.get('scroll_y')})"
        return f"❌ 滚动失败: {r.get('error')}"

    @filter.llm_tool(name="browser_status")
    async def tool_status(self, event: AstrMessageEvent, **kwargs):
        """获取浏览器当前状态：当前 URL、页面标题、可交互元素数量、滚动位置。用于确认当前在哪个页面。"""
        if err := self._authorize(event, "browser_status"): return err
        r = await browser_get_state()
        if r["success"]:
            return f"📍 {r.get('url','')}\n📄 {r.get('title','')}\n🔘 可操作元素: {r.get('interactive_elements', 0)} 个\n📜 滚动: {r.get('scroll_y','?')}/{r.get('scroll_height','?')}"
        return f"❌ 状态获取失败: {r.get('error')}"

    @filter.llm_tool(name="browser_close")
    async def tool_close(self, event: AstrMessageEvent, **kwargs):
        """关闭浏览器，释放资源。所有操作完成后调用此工具清理。"""
        if err := self._authorize(event, "browser_close"): return err
        await _browser.close()
        return "🛑 浏览器已关闭"

    @filter.llm_tool(name="browser_select")
    async def tool_select(self, event: AstrMessageEvent, selector: str, value: str, **kwargs):
        """选择下拉框（select）的选项。

        Args:
            selector (str): 下拉框的 CSS 选择器
            value (str): 要选中的 option 的 value 或 label 文本
        """
        if err := self._authorize(event, "browser_select"): return err
        r = await browser_select(selector, value)
        if r["success"]:
            return f"📑 下拉框已选择: {r.get('selected')}"
        return f"❌ 下拉框选择失败: {r.get('error')}"

    @filter.llm_tool(name="browser_check")
    async def tool_check(self, event: AstrMessageEvent, selector: str, checked: bool = True, **kwargs):
        """勾选或取消勾选复选框/单选框。

        Args:
            selector (str): 复选框的 CSS 选择器
            checked (bool): true=勾选, false=取消
        """
        if err := self._authorize(event, "browser_check"): return err
        r = await browser_check(selector, checked)
        if r["success"]:
            return f"☑️ 复选框已{'勾选' if r.get('checked') else '取消'}"
        return f"❌ 复选框操作失败: {r.get('error')}"

    @filter.llm_tool(name="browser_upload")
    async def tool_upload(self, event: AstrMessageEvent, selector: str, file_content: str, filename: str = "upload.txt", **kwargs):
        """上传文件。创建一个临时文件并填入文件选择框。

        Args:
            selector (str): 文件选择框 (input[type=file]) 的 CSS 选择器
            file_content (str): 文件内容文本
            filename (str): 文件名
        """
        if err := self._authorize(event, "browser_upload"): return err
        r = await browser_upload(selector, file_content, filename)
        if r["success"]:
            return f"📎 文件已上传: {r.get('file')}"
        return f"❌ 上传失败: {r.get('error')}"

    @filter.llm_tool(name="browser_dialog")
    async def tool_dialog(self, event: AstrMessageEvent, action: str = "accept", text: str = None, **kwargs):
        """处理浏览器弹窗（alert/confirm/prompt）。先调用 browser_dialog 获取弹窗内容，再 accept 或 dismiss。

        Args:
            action (str): accept=确定 dismiss=取消 auto_accept=自动确定 auto_dismiss=自动取消
            text (str): prompt 弹窗的输入文本
        """
        if err := self._authorize(event, "browser_dialog"): return err
        r = await browser_dialog(action, text)
        if r["success"]:
            return f"🪟 弹窗已{r.get('action')}: 类型={r.get('dialog_type')}, 内容={r.get('message','')[:100]}"
        return f"ℹ️ 弹窗: {r.get('error')}"

    @filter.llm_tool(name="browser_tab")
    async def tool_tab(self, event: AstrMessageEvent, action: str = "list", index: int = 0, **kwargs):
        """管理多标签页。list=列出所有标签页, switch=切换到指定标签页, new=新建标签页, close=关闭标签页。

        Args:
            action (str): list / switch / new / close
            index (int): 标签页索引（从 0 开始）
        """
        if err := self._authorize(event, "browser_tab"): return err
        r = await browser_tab(action, index)
        if r["success"]:
            if action == "list":
                tabs = "\n".join(f"  [{t['index']}] {t['title'][:40]} | {t['url'][:50]}" for t in r.get("tabs",[]))
                return f"📑 标签页 ({r.get('active',0)} 个):\n{tabs}"
            if action == "switch":
                return f"📑 已切换到标签页 [{index}]: {r.get('title','')}"
            if action == "new":
                return f"📑 已新建标签页: {r.get('url','')}"
            if action == "close":
                return f"📑 已关闭标签页 [{index}], 剩余 {r.get('remaining_tabs',0)} 个"
        return f"❌ 标签页操作失败: {r.get('error')}"

    @filter.llm_tool(name="browser_iframe")
    async def tool_iframe(self, event: AstrMessageEvent, selector: str = "", action: str = "list", **kwargs):
        """管理页面中的iframe。list=列出所有iframe, enter=进入指定iframe进行后续操作。

        Args:
            selector (str): iframe的CSS选择器（enter时必填）
            action (str): list=列出所有iframe, enter=进入iframe
        """
        if err := self._authorize(event, "browser_iframe"): return err
        r = await browser_iframe(selector, action)
        if r["success"]:
            if action == "list":
                frames = "\n".join(f"  [{f['index']}] {f['name']} | {f['url'][:60]}" for f in r.get("frames",[]))
                return f"🖼️ iframe ({r.get('total',0)} 个):\n{frames}"
            if action == "enter":
                return f"🖼️ 已定位到iframe: {selector}"
        return f"❌ iframe操作失败: {r.get('error')}"

    @filter.llm_tool(name="browser_cookies")
    async def tool_cookies(self, event: AstrMessageEvent, action: str = "get", data: str = None, **kwargs):
        """Cookie 管理。get=获取当前所有 Cookie, clear=清除所有 Cookie, set=设置 Cookie（JSON 格式传入）。

        Args:
            action (str): get / set / clear
            data (str): set 操作时的 JSON 格式 Cookie 数据
        """
        if err := self._authorize(event, "browser_cookies"): return err
        r = await browser_cookies(action, data)
        if r["success"]:
            if action == "get":
                cookies = "\n".join(f"  {c['name']}={c['value'][:30]}" for c in r.get("cookies",[]))
                return f"🍪 Cookies ({r.get('count',0)} 个):\n{cookies if cookies else '  (无)'}"
            if action == "clear":
                return "🍪 所有 Cookie 已清除"
            if action == "set":
                return f"🍪 已设置 {r.get('added',0)} 个 Cookie"
        return f"❌ Cookie 操作失败: {r.get('error')}"

    @filter.llm_tool(name="browser_download")
    async def tool_download(self, event: AstrMessageEvent, timeout: float = 30.0, **kwargs):
        """获取最近一次下载的文件。返回文件名和保存路径。

        Args:
            timeout (float): 等待下载完成的超时秒数
        """
        if err := self._authorize(event, "browser_download"): return err
        r = await browser_download(timeout)
        if r["success"]:
            return f"⬇️ 下载完成: {r.get('filename','')} → {r.get('path','')}"
        return f"❌ 下载失败: {r.get('error')}"
