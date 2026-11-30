"""
AstrBot Browser Agent Tools
============================
一套通用的浏览器操作工具，供 LLM Agent 调用。
不依赖任何网站特定逻辑，模型自己决定调用顺序。
"""

import asyncio
import base64
import json
import os
import re
import shlex
import sys
from typing import Optional

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import async_playwright, Page, BrowserContext, Download


class BrowserManager:
    """管理浏览器实例的生命周期"""

    def __init__(self):
        self._playwright = None
        self._browser = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None
        self._dialog_queue: asyncio.Queue = asyncio.Queue()
        self._last_download: Optional[Download] = None
        self._auto_accept_dialogs = False

    async def ensure_browser(self):
        if self._page and not self._page.is_closed():
            return self._page
        if not self._playwright:
            self._playwright = await async_playwright().start()
        if not self._browser:
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-blink-features=AutomationControlled"]
            )
        self._context = await self._browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            locale="zh-CN",
            accept_downloads=True,
        )
        await self._context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', { get: () => false });"
        )
        self._page = await self._context.new_page()

        # 弹窗监听
        self._page.on("dialog", lambda d: asyncio.ensure_future(self._on_dialog(d)))
        # 下载监听
        self._page.on("download", lambda d: setattr(self, '_last_download', d))

        return self._page

    async def _on_dialog(self, dialog):
        if self._auto_accept_dialogs:
            await dialog.accept()
        else:
            await self._dialog_queue.put(dialog)

    async def get_active_page(self) -> Page:
        """获取当前活跃页面（多 tab 时返回最新）"""
        pages = self._context.pages
        if not pages:
            self._page = await self._context.new_page()
            return self._page
        # 取最后一个有焦点的页面
        for p in reversed(pages):
            try:
                _ = p.url
                self._page = p
                return p
            except:
                continue
        self._page = pages[-1]
        return self._page

    async def close(self):
        try:
            if self._context:
                await self._context.close()
            if self._browser:
                await self._browser.close()
            if self._playwright:
                await self._playwright.stop()
        finally:
            self._page = None
            self._context = None
            self._browser = None
            self._playwright = None


_browser = BrowserManager()

# ═══════════════════════════════════════════════════════════════
#  核心工具 (原有 10 个)
# ═══════════════════════════════════════════════════════════════

async def browser_open(url: str, wait_until: str = "domcontentloaded") -> dict:
    try:
        page = await _browser.ensure_browser()
    except PlaywrightError as exc:
        if "Executable doesn't exist" in str(exc):
            if os.name == "nt":
                python = "& '" + sys.executable.replace("'", "''") + "'"
            else:
                python = shlex.quote(sys.executable)
            return {
                "success": False,
                "error": (
                    "缺少当前 Playwright 所需的 Chromium。请在 AstrBot 运行环境中，"
                    "使用运行 AstrBot 的账户执行以下命令后重试（Windows 使用 PowerShell）：\n"
                    f"{python} -m playwright install chromium"
                ),
            }
        return {"success": False, "error": str(exc)}
    try:
        await page.goto(url, wait_until=wait_until, timeout=30000)
        await page.wait_for_timeout(1500)
        return {
            "success": True,
            "title": await page.title(),
            "url": page.url,
            "summary": await _extract_page_summary(page),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_read() -> dict:
    page = await _browser.get_active_page()
    try:
        await page.wait_for_load_state("domcontentloaded")
        text = await page.evaluate("document.body.innerText")
        interactive_js = """
        () => {
            const sel = [
                "button", "a", "input", "select", "textarea",
                "[role=button]", "[role=link]", "[role=option]",
                "[role=tab]", "[role=menuitem]",
                "[tabindex]:not([tabindex='-1'])"
            ].join(",");
            const seen = new Set();
            const result = [];
            for (const el of document.querySelectorAll(sel)) {
                const r = el.getBoundingClientRect();
                if (r.width === 0 || r.height === 0) continue;
                const tag = el.tagName.toLowerCase();
                const text = (el.textContent || "").trim().slice(0, 120);
                const key = tag + "::" + text;
                if (seen.has(key)) continue;
                seen.add(key);
                let selector = "";
                if (el.id) selector = "#" + el.id.replace(/[^a-zA-Z0-9_-]/g, "\\\\$&");
                else {
                    let cur = el, parts = [];
                    while (cur && cur !== document.body && cur !== document.documentElement) {
                        let t = cur.tagName.toLowerCase();
                        const p = cur.parentElement;
                        if (p) {
                            const same = Array.from(p.children).filter(c => c.tagName === cur.tagName);
                            if (same.length > 1) {
                                const idx = same.indexOf(cur) + 1;
                                t += ":nth-of-type(" + idx + ")";
                            }
                        }
                        parts.unshift(t);
                        cur = p;
                    }
                    selector = parts.join(" > ");
                }
                result.push({
                    tag, text,
                    type: el.type || null,
                    placeholder: el.placeholder || null,
                    href: el.href || null,
                    role: el.getAttribute("role") || null,
                    visible: r.top < window.innerHeight && r.bottom > 0,
                    selector
                });
            }
            return result;
        }
        """
        interactive = await page.evaluate(interactive_js)
        return {
            "success": True,
            "url": page.url,
            "title": await page.title(),
            "text": text.strip() if text else "",
            "interactive_elements": interactive,
            "element_count": len(interactive),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_click(selector: str, timeout: float = 10.0) -> dict:
    page = await _browser.get_active_page()
    try:
        el = await page.wait_for_selector(selector, state="attached", timeout=int(timeout * 1000))
        if not el:
            return {"success": False, "error": "元素未找到"}
        await el.scroll_into_view_if_needed()
        await page.wait_for_timeout(300)
        await page.wait_for_function(
            """(sel) => {
                const el = document.querySelector(sel);
                if (!el) return false;
                const box = el.getBoundingClientRect();
                return box.width > 0 && box.height > 0 && !el.disabled;
            }""",
            arg=selector, timeout=5000,
        )
        await el.click(force=False, timeout=5000)
        try:
            await page.wait_for_load_state("networkidle", timeout=15000)
        except:
            pass
        await page.wait_for_timeout(500)
        return {
            "success": True, "url": page.url, "title": await page.title(),
            "summary": await _extract_page_summary(page),
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_click_text(text: str, timeout: float = 10.0) -> dict:
    page = await _browser.get_active_page()
    try:
        import json as _j
        text_json = _j.dumps(text, ensure_ascii=False)
        click_js = """
        (function() {
            const text = """ + text_json + """;
            const candidates = document.querySelectorAll(
                "button, a, [role=button], [role=tab], " +
                "[role=menuitem], [role=option], " +
                "span, div, label, li"
            );
            for (const el of candidates) {
                const t = (el.textContent || "").trim();
                if (t === text && el.offsetParent !== null) {
                    el.scrollIntoView({behavior: "instant", block: "center"});
                    el.click();
                    return true;
                }
            }
            return false;
        })()
        """
        clicked = await page.evaluate(click_js)
        if clicked:
            try:
                await page.wait_for_load_state("networkidle", timeout=15000)
            except:
                pass
            await page.wait_for_timeout(500)
            return {
                "success": True, "url": page.url, "title": await page.title(),
                "summary": await _extract_page_summary(page),
            }
        else:
            return {"success": False, "error": f"未找到包含文本「{text}」的可见元素"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_type(selector: str, text: str, timeout: float = 10.0) -> dict:
    page = await _browser.get_active_page()
    try:
        el = await page.wait_for_selector(selector, state="attached", timeout=int(timeout * 1000))
        if not el:
            return {"success": False, "error": "输入框未找到"}
        await el.scroll_into_view_if_needed()
        await el.click()
        await el.fill("")
        await page.wait_for_timeout(100)
        await el.type(text, delay=20)
        actual = await el.input_value()
        return {
            "success": True, "typed": text, "verified": actual == text,
            "actual": actual if actual != text else None,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_wait(condition: str = "networkidle", timeout: float = 15.0, selector: Optional[str] = None) -> dict:
    page = await _browser.get_active_page()
    try:
        if condition == "element" and selector:
            await page.wait_for_selector(selector, timeout=int(timeout * 1000))
        elif condition == "timeout":
            await page.wait_for_timeout(int(timeout * 1000))
        else:
            await page.wait_for_load_state(condition, timeout=int(timeout * 1000))
        return {"success": True, "condition": condition}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_screenshot(full_page: bool = True) -> dict:
    page = await _browser.get_active_page()
    try:
        await page.wait_for_timeout(300)
        data = await page.screenshot(full_page=full_page, type="png")
        b64 = base64.b64encode(data).decode("utf-8")
        return {"success": True, "screenshot_base64": b64, "size_bytes": len(data)}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_evaluate(js_code: str) -> dict:
    page = await _browser.get_active_page()
    try:
        result = await page.evaluate(js_code)
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_scroll(direction: str = "down", amount: int = 500) -> dict:
    page = await _browser.get_active_page()
    try:
        if direction == "to_bottom":
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        elif direction == "to_top":
            await page.evaluate("window.scrollTo(0, 0)")
        elif direction == "down":
            await page.evaluate(f"window.scrollBy(0, {amount})")
        elif direction == "up":
            await page.evaluate(f"window.scrollBy(0, -{amount})")
        else:
            return {"success": False, "error": f"未知方向: {direction}"}
        await page.wait_for_timeout(200)
        return {"success": True, "scroll_y": await page.evaluate("window.scrollY")}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_get_state() -> dict:
    page = await _browser.get_active_page()
    try:
        state = await page.evaluate("""
            () => ({
                url: location.href,
                title: document.title,
                text_length: (document.body.innerText || '').length,
                interactive_elements: document.querySelectorAll(
                    'button, a, input, select, textarea, [role="button"]'
                ).length,
                scroll_y: window.scrollY,
                scroll_height: document.body.scrollHeight,
                viewport_height: window.innerHeight,
            })
        """)
        return {"success": True, **state}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ═══════════════════════════════════════════════════════════════
#  新增工具
# ═══════════════════════════════════════════════════════════════

async def browser_select(selector: str, value: str) -> dict:
    """选择下拉框选项"""
    page = await _browser.get_active_page()
    try:
        el = await page.wait_for_selector(selector, state="attached", timeout=10000)
        if not el:
            return {"success": False, "error": "下拉框未找到"}
        await el.scroll_into_view_if_needed()
        await el.select_option(value)
        return {"success": True, "selected": value}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_check(selector: str, checked: bool = True) -> dict:
    """勾选或取消勾选复选框/单选框"""
    page = await _browser.get_active_page()
    try:
        el = await page.wait_for_selector(selector, state="attached", timeout=10000)
        if not el:
            return {"success": False, "error": "元素未找到"}
        await el.scroll_into_view_if_needed()
        await el.set_checked(checked)
        return {"success": True, "checked": checked}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_upload(selector: str, file_content: str, filename: str = "upload.txt") -> dict:
    """上传文件（通过写入临时文件）"""
    page = await _browser.get_active_page()
    try:
        el = await page.wait_for_selector(selector, state="attached", timeout=10000)
        if not el:
            return {"success": False, "error": "文件选择框未找到"}
        tmp_path = os.path.join(os.path.dirname(__file__), filename)
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(file_content)
        await el.set_input_files(tmp_path)
        return {"success": True, "file": filename}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_dialog(action: str = "accept", text: Optional[str] = None) -> dict:
    """处理弹窗：accept（确定）/ dismiss（取消），或获取当前弹窗内容"""
    try:
        page = await _browser.get_active_page()
        if action == "auto_accept":
            _browser._auto_accept_dialogs = True
            return {"success": True, "action": "auto_accept_on"}
        if action == "auto_dismiss":
            _browser._auto_accept_dialogs = False
            page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
            return {"success": True, "action": "auto_dismiss_on"}

        dialog = await asyncio.wait_for(_browser._dialog_queue.get(), timeout=15.0)
        msg = dialog.message
        d_type = dialog.type
        if action == "accept":
            if text:
                await dialog.accept(prompt_text=text)
            else:
                await dialog.accept()
        elif action == "dismiss":
            await dialog.dismiss()
        else:
            await dialog.accept()
        return {"success": True, "dialog_type": d_type, "message": msg, "action": action}
    except asyncio.TimeoutError:
        return {"success": False, "error": "等待弹窗超时（15s 内无弹窗）"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_tab(action: str = "list", index: int = 0) -> dict:
    """多 Tab 管理：list / switch / close / new"""
    try:
        ctx = _browser._context
        if not ctx:
            return {"success": False, "error": "浏览器未初始化"}

        pages = ctx.pages
        if action == "list":
            infos = []
            for i, p in enumerate(pages):
                try:
                    infos.append({"index": i, "title": await p.title(), "url": p.url})
                except:
                    infos.append({"index": i, "title": "[closed]", "url": ""})
            return {"success": True, "tabs": infos, "active": len(pages)}

        if action == "new":
            new_page = await ctx.new_page()
            _browser._page = new_page
            return {"success": True, "url": new_page.url, "tabs": len(ctx.pages)}

        if action == "switch":
            if index < 0 or index >= len(pages):
                return {"success": False, "error": f"标签页索引 {index} 超出范围 (0-{len(pages)-1})"}
            p = pages[index]
            await p.bring_to_front()
            _browser._page = p
            return {"success": True, "title": await p.title(), "url": p.url, "index": index}

        if action == "close":
            if index < 0 or index >= len(pages):
                return {"success": False, "error": f"标签页索引 {index} 超出范围"}
            if len(pages) <= 1:
                return {"success": False, "error": "最后一个标签页不能关闭"}
            await pages[index].close()
            # 切到第一个可用页
            remaining = ctx.pages
            if remaining:
                _browser._page = remaining[0]
            return {"success": True, "remaining_tabs": len(ctx.pages)}

        return {"success": False, "error": f"未知操作: {action}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_iframe(selector: str, action: str = "enter") -> dict:
    """进入/退出 iframe 上下文"""
    page = await _browser.get_active_page()
    try:
        if action == "list":
            frames = page.frames
            infos = []
            for i, f in enumerate(frames):
                try:
                    infos.append({"index": i, "url": f.url, "name": f.name})
                except:
                    infos.append({"index": i, "url": "[error]", "name": ""})
            return {"success": True, "frames": infos, "total": len(frames)}

        if action == "enter":
            frame = await page.wait_for_selector(selector, timeout=10000)
            if not frame:
                return {"success": False, "error": f"iframe 未找到: {selector}"}
            # Playwright 的 frame_locator 不需要 switch
            return {"success": True, "message": f"iframe 已定位: {selector}"}

        return {"success": False, "error": f"未知操作: {action}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_cookies(action: str = "get", data: Optional[str] = None) -> dict:
    """Cookie 管理：get / set / clear"""
    try:
        ctx = _browser._context
        if not ctx:
            return {"success": False, "error": "浏览器未初始化"}

        if action == "get":
            cookies = await ctx.cookies()
            infos = [{"name": c["name"], "value": c["value"][:30], "domain": c.get("domain", "")} for c in cookies]
            return {"success": True, "cookies": infos, "count": len(cookies)}

        if action == "clear":
            await ctx.clear_cookies()
            return {"success": True, "message": "所有 Cookie 已清除"}

        if action == "set" and data:
            import json as _j
            try:
                cookie_list = _j.loads(data)
                if isinstance(cookie_list, dict):
                    cookie_list = [cookie_list]
                await ctx.add_cookies(cookie_list)
                return {"success": True, "added": len(cookie_list)}
            except json.JSONDecodeError:
                return {"success": False, "error": "Cookie 数据不是有效 JSON"}
            except Exception as e:
                return {"success": False, "error": f"设置 Cookie 失败: {e}"}

        return {"success": False, "error": f"未知操作: {action}"}
    except Exception as e:
        return {"success": False, "error": str(e)}


async def browser_download(timeout: float = 30.0) -> dict:
    """获取最近一次下载的文件信息"""
    try:
        download = _browser._last_download
        if not download:
            return {"success": False, "error": "没有下载记录（可能尚未完成）"}

        path = os.path.join(os.path.dirname(__file__), download.suggested_filename or "download")
        await download.save_as(path)
        return {
            "success": True,
            "filename": download.suggested_filename,
            "path": path,
            "url": download.url,
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


# ═══════════════════════════════════════════════════════════════
#  辅助函数
# ═══════════════════════════════════════════════════════════════

async def _extract_page_summary(page: Page, max_len: int = 600) -> str:
    try:
        text = await page.evaluate("document.body.innerText")
        if not text:
            return ""
        text = re.sub(r'\s+', ' ', text).strip()
        return text[:max_len] + "..." if len(text) > max_len else text
    except Exception:
        return ""

