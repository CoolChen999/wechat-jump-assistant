# 跳一跳助手 · WeChat Jump Assistant

跳一跳助手是适用于 Windows 的微信「跳一跳」单人模式自动操作工具。程序通过 OpenCV 识别棋子和目标平台，根据距离计算蓄力时间，仅向选定的游戏窗口发送按压和松开消息。

## 快速开始

在 [Releases](https://github.com/CoolChen999/wechat-jump-assistant/releases/latest) 下载以 `windows-x64.exe` 结尾的文件。便携版支持 64 位 Windows 10 和 Windows 11，无需安装 Python 或 OpenCV。

1. 在 Windows 版微信中打开「跳一跳」，进入单人局。待左上角显示分数后，双击运行助手。
2. 助手自动识别游戏画面。若匹配到多个窗口，从下拉列表中选择目标窗口。
3. 确认游戏画面完整可见后，点击「开始自动跳」。按 **F8** 或点击「暂停」可暂停操作。

助手支持紫色和金色棋子。单局达到 100,000 分时，助手会复核分数、保存截图并继续运行。窗口选择、自动重开和日志位置详见[使用说明](使用说明.md)。

## 从源码运行

开发环境需要 64 位 Python 3.12 和 Tkinter。在项目根目录打开 PowerShell，执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

## 测试与打包

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe build.py
```

单元测试使用合成图像，覆盖窗口缩放、黑边、多窗口匹配、分数读取和异常处理，无需启动游戏。打包完成后，可直接运行 `dist/跳一跳助手.exe`。

## 代码结构

| 文件 | 功能 |
| --- | --- |
| `app.py` | Tkinter 界面、窗口选择和暂停 |
| `window.py` | Windows 窗口枚举、DPI 换算、截图和按压 |
| `locator.py` | 从窗口中定位游戏区域，转换坐标 |
| `vision.py` | 分数、棋子、目标平台和菜单识别 |
| `runner.py` | 蓄力计算、落点复核、重试和运行记录 |
| `verify.py` | 从本地日志和达标截图复核分数 |

## 数据与使用范围

查找游戏窗口时，程序会在本机读取候选窗口画面。运行记录及游戏截图默认保存在程序旁的 `logs` 文件夹，目录不可写时改用 `%LOCALAPPDATA%\跳一跳助手\logs`。程序不上传这些记录。提交问题时，请先检查截图中是否包含个人信息。

这是独立的计算机视觉练习项目，与微信或腾讯无隶属关系。仓库不包含游戏本体或游戏素材。请只在允许自动化的环境中使用，并遵守对应平台的规则。

## 许可证

[MIT](LICENSE)
