# Windows 部署（AstrBot + 本插件）

> 适用：在 Windows 上以源码方式运行 AstrBot。假设你已装好 Python 3.11+ 并跑起 AstrBot。

## 1. 找到 AstrBot 数据目录

AstrBot 插件目录一般在：
```
<你的 AstrBot 目录>/data/plugins/
```
例如：`D:\AstrBot\data\plugins\`

## 2. 安装插件

1. 把整个 `astrbot_plugin_browser_agent` 文件夹复制到
   `data/plugins\` 下，最终路径应为：
   ```
   data\plugins\astrbot_plugin_browser_agent\
       ├── main.py
       ├── browser_agent_tools.py
       ├── metadata.yaml
       ├── _conf_schema.json
       └── __init__.py
   ```
2. 如果之前装过**同名**插件，先在 WebUI 停用/删除旧版。

## 3. 安装浏览器依赖（playwright + Chromium）

打开 `cmd` 或 PowerShell，**使用 AstrBot 所在的 Python**（即你运行 `main.py` 用的那个 Python / venv）：

```bat
python -m pip install playwright -i https://mirrors.aliyun.com/pypi/simple/
python -m playwright install chromium
```

> 若你是通过 `uv`/venv 运行 AstrBot，请切换到对应解释器再执行上面命令。
> 例如：`venv\Scripts\python -m pip install playwright`

## 4. 启用插件并配置

1. 启动 AstrBot，登录 WebUI；
2. **插件** 页面 → 启用 `astrbot_plugin_browser_agent`；
3. 点 **配置**，设置白名单（`whitelist` 填允许使用的平台用户 ID，管理员始终可用）；
4. 给机器人发消息测试：
   > “打开 https://example.com，把页面标题告诉我”

## 5. 排错

| 现象 | 处理 |
|---|---|
| 返回 “playwright 未就绪” | 重做第 3 步（确认用的是运行 AstrBot 的同一个 Python）后重启 |
| Chromium 启动报错 | 尝试：`python -m playwright install chromium`（已装则 `--force`） |
| 用户被拒绝 | 在 WebUI 白名单中加入其用户 ID（用 `/sid` 查询） |

## 6. 开机自启（可选）

建议用 `nssm` 或 Windows 计划任务把 AstrBot 注册为开机自启；插件无需单独自启。
