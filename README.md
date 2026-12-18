# 跳一跳助手 · WeChat Jump Assistant

## EXE 使用方法

**[下载 Windows 便携版 EXE](https://github.com/CoolChen999/wechat-jump-assistant/releases/download/v1.0.2/wechat-jump-assistant-v1.0.2-windows-x64.exe)** · 支持 64 位 Windows 10 / 11，无需安装 Python 或 OpenCV。

1. 在 Windows 版微信中打开「跳一跳」，停留在左图的游戏菜单。
2. 双击下载的 EXE，保持游戏和助手两个窗口同时打开。
3. 等右侧助手显示「已识别」，点击绿色的 **「开始自动跳」** 即可。助手会自动进入单人局。

![左侧为微信「跳一跳」游戏菜单，右侧为已识别游戏窗口的助手，点击右侧绿色的「开始自动跳」按钮](docs/images/quick-start.png)

按 **F8** 或点击「暂停」可暂停。若助手未找到游戏窗口，点击「重新识别」或使用「鼠标指定」。更多操作见[使用说明](使用说明.md)。

点击开始后，助手会显示等待状态，最多等待 20 秒供游戏加载和开场动画完成，再识别首个计分画面。等待期间同样可以按 F8 暂停。若超时，界面会显示原因，日志目录中会保存 `diagnostic.json`。更新版本前请关闭现有助手窗口，v1.0.2 的窗口标题包含版本号。

## 项目介绍

跳一跳助手是适用于 Windows 的微信「跳一跳」单人模式自动操作工具。程序通过 OpenCV 识别棋子和目标平台，根据距离计算蓄力时间，仅向选定的游戏窗口发送按压和松开消息。

助手支持紫色和金色棋子。单局达到 100,000 分时，助手会复核分数、保存截图并继续运行。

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

这是独立的计算机视觉练习项目，与微信或腾讯无隶属关系。截图仅用于演示操作，仓库不包含游戏本体。请只在允许自动化的环境中使用，并遵守对应平台的规则。

## 许可证

[MIT](LICENSE)
