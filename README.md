# 小聆输入法 · Xiaoling Input

独立运行的 Windows 语音输入工具。保留当前输入法，按右 Alt 即可在光标位置听写。

**[下载 Windows x64 安装程序](https://github.com/Ascent0117/XiaolingInput/releases/latest/download/Xiaoling-0.10.1-Setup-x64.exe)**　·　[离线模型与 CUDA 组件](https://github.com/Ascent0117/XiaolingInput/releases/tag/v0.10.0)

安装程序约 **123 MB**。标准安装只下载千问 ASR，约 **853 MB**。安装完成后无需联网。

| 组件 | 下载量 | 默认安装 |
| --- | ---: | :---: |
| 千问 ASR 0.6B | 853 MB | ✓ |
| Whisper small | 448 MB | — |
| 本地翻译与 AI 净化 | 478 MB | — |

如需离线安装，可预先下载 [qwen3-asr.zip](https://github.com/Ascent0117/XiaolingInput/releases/download/v0.10.0/qwen3-asr.zip)，保持文件名不变，与安装程序放在同一目录。安装程序会核对 SHA-256。选装组件也支持此方式，分别对应 `small.zip` 和 `cleanup.zip`。

![小聆主页](docs/settings-preview.png)

## 快速上手

1. 下载并运行 `Xiaoling-0.10.1-Setup-x64.exe`，按向导选择安装目录。保留「标准安装」只装千问，或选择自定义组件。安装到当前用户，无需管理员权限。
2. 从开始菜单打开「小聆输入法」。默认使用本地模型，无需账户或密钥。
3. 在目标应用中点选输入框，按右 Alt 开始说话，再按一次结束。也可在主页开启「按住说」。

| 快捷键 | 功能 |
| --- | --- |
| 右 Alt | 听写 |
| 右 Alt + M | 按住翻译（选装） |
| 右 Alt + Enter | 补输上次结果 |

可选的 CUDA 压缩包只包含加速组件。需要使用 NVIDIA 显卡加速 Whisper 时，从 CUDA 压缩包中取出 `Xiaoling-0.10/_internal/cuda` 文件夹，复制到安装目录的 `_internal` 下，确保 DLL 位于 `_internal/cuda/`。千问本地识别使用 CPU。

## 环境和升级

Windows 10/11 x64，需 .NET Framework 4.8。默认安装在 `%LOCALAPPDATA%\Programs\XiaolingInput`。升级前请从托盘退出旧版。可通过 Windows「已安装的应用」卸载，用户设置和自行下载的模型会保留。

安装程序未进行代码签名。可以用 PowerShell 的 `Get-FileHash` 命令核对发行页中的 SHA-256 校验值。

## 识别
“识别 → 本地”默认使用千问 ASR 0.6B，也可选择其他已安装的模型。千问通过 sherpa-onnx 在 CPU 运行 INT8 模型，自动判断说话语言。模型来自 https://huggingface.co/csukuangfj2/sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25 。Whisper 可用 CPU 或 CUDA，优先语言默认跟随系统，仅在候选相近时作为参考。云端固定使用阿里云百炼（北京）的千问 ASR Flash。在「识别 → 云端」获取并粘贴北京地域密钥，自动加密保存。云端会上传录音，可能按量计费。旧版自定义接口配置不会沿用，首次升级默认本地。切换模式和模型自动保存，选择尚未下载的 Whisper 模型后，下载完成前会临时使用千问。

## 翻译（选装）

重新运行安装程序并勾选「翻译与净化」即可添加此功能。
按住右 Alt + M 说话，松开任一键结束，整句识别后用本地 Qwen2.5 模型翻译并输入。偏好中可设置英语、简体中文或日语，默认英语。长段落建议分句。右 Alt + 回车再次输入上次的完整文本。

## 输出
“偏好”提供完整标点、省略句末标点、标点换空格。格式化在转写和 AI 净化后执行。完整模式采用模型生成的标点，必要时补结束符。本地边说边输会预加载模型，并在录音途中多次识别。连续两次一致的开头先输入，停顿或松开后补齐剩余部分。已提交的文字不会被 AI 净化重新改写。云端按短句分段提交。翻译在松键后整句处理。焦点变化后保留结果。已写入的片段不会被回删。重新输入整段前应检查已有文字，以免重复。

“偏好 → 本地 AI 净化”使用选装的 Qwen2.5-0.5B-Instruct Q4_K_M 和 llama.cpp 在本机整理文本。可清理语气词、重复和部分口误。超过 800 个字符时直接保留原文。仅选择云端语音识别时才向阿里云百炼发送录音。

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
.\.venv\Scripts\python.exe -m unittest discover -s . -p test_app.py
```

将安装目录中的 `models` 文件夹复制到仓库根目录，然后运行 `start.cmd`。可在 `validation.json` 查看测试记录。云端测试使用模拟响应，真实听写需要有效的百炼北京地域密钥。

如需构建便携版，在虚拟环境中安装 PyInstaller 后运行 `python -m PyInstaller XiaolingInput.spec`，将模型目录复制到 `dist/XiaolingInput/models`。各模型及 CUDA 组件的许可文件随发行包提供。

使用 Inno Setup 7 编译安装程序。准备好上述 `dist/XiaolingInput` 文件夹后，运行 `ISCC.exe installer.iss`。安装程序会按所选组件获取模型。
