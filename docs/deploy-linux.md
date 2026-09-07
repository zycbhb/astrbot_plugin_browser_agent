# Linux 部署（AstrBot + 本插件）

> 适用：Ubuntu/Debian 等常见 Linux 服务器。假设你已经跑起了 AstrBot（Python 源码方式），
> 下面只讲**安装本插件 + 浏览器依赖**。若还没装 AstrBot，先按
> [AstrBot 手动部署](https://docs.astrbot.app/deploy/astrbot/cli.html) 装好。

## 1. 确认 AstrBot 环境

```bash
# AstrBot 通常在 ~/AstrBot，虚拟环境在 ~/AstrBot/.venv
ls ~/AstrBot/.venv/bin/python
~/AstrBot/.venv/bin/python --version    # 需要 >= 3.11
```

下文把虚拟环境 python 记为 `PY`，如果你的路径不同请替换：

```bash
PY=~/AstrBot/.venv/bin/python
```

## 2. 安装插件

把整个 `astrbot_plugin_browser_agent` 文件夹放进 AstrBot 的插件目录：

```bash
PLUGIN_DIR=~/AstrBot/data/plugins/astrbot_plugin_browser_agent
mkdir -p "$PLUGIN_DIR"
# 将本插件的 main.py / browser_agent_tools.py / metadata.yaml / _conf_schema.json / __init__.py 拷贝进去
cp main.py browser_agent_tools.py metadata.yaml _conf_schema.json __init__.py "$PLUGIN_DIR/"
ls -l "$PLUGIN_DIR"
```

> ⚠️ 如果你之前装过**同名**的 `astrbot_plugin_browser_agent`（如官方市场版），
> 请先在 WebUI 停用/删除旧版，再放入本插件，避免目录/身份冲突。

## 3. 安装浏览器依赖（playwright + Chromium）

```bash
# 3.1 安装 playwright 到 AstrBot 的虚拟环境（国内可用 -i 镜像加速）
$PY -m pip install playwright -i https://mirrors.aliyun.com/pypi/simple/

# 3.2 安装 Chromium 运行所需的系统库（需要 root）
sudo $PY -m playwright install-deps chromium

# 3.3 下载 Chromium 浏览器（国内可先设置镜像源）
export PLAYWRIGHT_DOWNLOAD_HOST=https://npmmirror.com/mirrors/playwright/
$PY -m playwright install chromium
```

> 未安装依赖时插件仍能加载，只是调用工具会提示安装；建议一次装齐。

## 4. 启用插件并配置

1. 登录 AstrBot WebUI；
2. 进入 **插件** 页面，启用 `astrbot_plugin_browser_agent`；
3. 点插件的 **配置**，设置：
   - `whitelist_enabled`：保持 `true`；
   - `whitelist`：填入允许使用的**平台用户 ID**（管理员无需填，始终可用）；
   - `deny_message`：按需修改拒绝提示。
4. 保存后，给机器人发消息测试：
   > “打开 https://example.com，告诉我页面上写了什么”

## 5. 查看日志/排错

```bash
# AstrBot 以 systemd 运行时
sudo journalctl -u astrbot -f | grep -i "browser\|playwright"
```

常见问题：

| 现象 | 处理 |
|---|---|
| 调用工具返回 “playwright 未就绪” | 重做第 3 步，然后重启 AstrBot |
| Chromium 启动报缺系统库 | 执行 `sudo $PY -m playwright install-deps chromium` |
| 用户被拒绝 | 在 WebUI 白名单中加入该用户 ID（用 `/sid` 查询） |

## 6. 更新

替换 `data/plugins/astrbot_plugin_browser_agent/` 内文件后，在 WebUI 重载/重启 AstrBot 即可。
