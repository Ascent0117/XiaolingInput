# 小聆输入法 · Xiaoling Input

**简体中文** · [English](README.en.md)

在 Windows 上按右 Alt，说出想写的内容。文字会直接出现在光标处，无需切换输入法。

**[下载 Windows x64 安装程序](https://github.com/Ascent0117/XiaolingInput/releases/download/v1.0/Xiaoling-1.0-Setup-x64.exe)**

![小聆主页](docs/settings-preview.png)

## 快速上手

1. 下载并运行 `Xiaoling-1.0-Setup-x64.exe`，按向导选择安装目录。安装包包含离线听写、翻译和文本净化所需的模型。安装到当前用户，无需管理员权限。
2. 从开始菜单打开「小聆输入法」。默认使用本地模型，无需账户或密钥。
3. 在目标应用中点选输入框，按右 Alt 开始说话，再按一次结束。也可在主页开启「按住说」。

| 快捷键 | 功能 |
| --- | --- |
| 右 Alt | 听写 |
| 右 Alt + M | 按住翻译 |
| 右 Alt + Enter | 补输上次结果 |

## 检查更新

打开「偏好」，点击「检查更新」。发现新版本后，小聆会在按钮内显示下载进度。下载并校验完成后，点击「安装更新」启动安装向导。更新时请先结束听写。

## 环境和升级

Windows 10/11 x64，需 .NET Framework 4.8。默认安装在 `%LOCALAPPDATA%\Programs\XiaolingInput`。升级前请从托盘退出旧版。可通过 Windows「已安装的应用」卸载，用户设置和自行下载的模型会保留。

安装程序未进行代码签名。可以用 PowerShell 的 `Get-FileHash` 命令核对发行页中的 SHA-256 校验值。

## 识别
在「识别 → 本地」切换已安装的模型。[千问 ASR 0.6B](https://huggingface.co/csukuangfj2/sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25) 通过 sherpa-onnx 在 CPU 运行 INT8 模型，自动判断说话语言。Whisper 模型可在应用内下载，支持 CPU 和兼容的 NVIDIA 显卡。CUDA 加速库已内置。优先语言默认跟随系统，仅在候选相近时作为参考。

云端使用阿里云百炼（北京）的千问 ASR Flash。在「识别 → 云端」获取并粘贴北京地域密钥，自动加密保存。云端会上传录音，可能按量计费。旧版自定义接口配置不会沿用，首次升级默认本地。切换模式和模型自动保存，选择尚未下载的 Whisper 模型后，下载完成前会临时使用千问。

## 翻译

按住右 Alt + M 说话，松开任一键结束，整句识别后用本地 Qwen2.5 模型翻译并输入。

在「偏好 → 翻译为」选择英语、简体中文、日语、韩语、法语、德语、西班牙语、葡萄牙语、俄语、阿拉伯语、印地语或意大利语。翻译语言与识别语言分别设置。

本地模型对不同语言的翻译质量有差异，建议分句口述，核对人名、数字和时间。

## 输出
“偏好”提供完整标点、省略句末标点、标点换空格。格式化在转写和 AI 净化后执行。完整模式采用模型生成的标点，必要时补结束符。本地边说边输会预加载模型，并在录音途中多次识别。连续两次一致的开头先输入，停顿或松开后补齐剩余部分。已提交的文字不会被 AI 净化重新改写。云端按短句分段提交。翻译在松键后整句处理。焦点变化后保留结果。已写入的片段不会被回删。重新输入整段前应检查已有文字，以免重复。

“偏好 → 本地 AI 净化”使用内置的 Qwen2.5-0.5B-Instruct Q4_K_M 和 llama.cpp 在本机整理文本。可清理语气词、重复和部分口误。超过 800 个字符时直接保留原文。仅选择云端语音识别时才向阿里云百炼发送录音。

默认处理时限为 30 秒，可在偏好中选择 15、30、60 或 120 秒。超时会终止卡住的识别进程，下次自动重新加载。实时输入已写入的内容会保留。

## 使用边界
文字通过 Windows Unicode 输入事件写入普通权限窗口。特定控件、以管理员身份运行的程序可能拒绝输入。位置保护检查前台窗口及原生焦点控件，同一网页内移动光标时有些应用不会改变焦点句柄。开机启动在偏好中自选。设置保存在当前用户原 VoiceBridge 配置目录，以便兼容旧版。识别结果只在内存中保留。

## 主题

![深色模式与配色](docs/theme-dark.png)

## 从源码运行

在 Windows x64 上安装 Python 3.12 和 .NET Framework 4.8，进入仓库根目录后运行以下 PowerShell 命令。

```powershell
.\install-local.cmd
.\build-native.ps1
.\.venv\Scripts\python.exe -m unittest discover -s . -p "test_*.py"
```

将安装目录中的 `models` 文件夹复制到仓库根目录，然后运行 `start.cmd`。可在 `validation.json` 查看测试记录。云端测试使用模拟响应，真实听写需要有效的百炼北京地域密钥。

如需构建便携版，在虚拟环境中安装 PyInstaller 后运行 `python -m PyInstaller XiaolingInput.spec`，将安装目录中的 `models` 和 `_internal/cuda` 复制到 `dist/XiaolingInput` 下的相同位置。各模型及 CUDA 组件的许可文件随发行包提供。

使用 Inno Setup 7 编译安装程序。准备好上述 `dist/XiaolingInput` 文件夹后，运行 `ISCC.exe installer.iss`。
