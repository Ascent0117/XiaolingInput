# Xiaoling Input

[简体中文](README.md) · **English**

Press Right Alt and speak. Xiaoling types at the cursor on Windows while you keep using your preferred keyboard or input method.

**[Download for Windows x64](https://github.com/Ascent0117/XiaolingInput/releases/download/v1.0/Xiaoling-1.0-Setup-x64.exe)**

![Xiaoling Input home screen](docs/home-en.png)

## Get started

1. Run `Xiaoling-1.0-Setup-x64.exe`. The installer includes local models for dictation, translation, and text cleanup. It installs for your Windows account without administrator privileges.
2. Open **小聆输入法** from the Start menu. Local dictation works offline and requires no account or API key.
3. Click a text field, press **Right Alt** to start, and press it again to finish. To speak only while the key is down, turn on **Hold to talk** on the Home page.

| Shortcut | Action |
| --- | --- |
| Right Alt | Dictate |
| Right Alt + M | Hold to translate |
| Right Alt + Enter | Insert the entire previous result again |

## Check for updates

Open **Preferences** and select **Check for updates**. If a newer release is available, the download starts automatically and the button shows progress. After verification, finish dictating and select **Install update** to launch the installer.

## Requirements and updates

Windows 10 or 11 x64 with .NET Framework 4.8. The default installation folder is `%LOCALAPPDATA%\Programs\XiaolingInput`. Quit the previous version from the system tray before upgrading. Uninstalling through Windows Settings preserves user preferences and separately downloaded models.

The installer is unsigned. Use PowerShell's `Get-FileHash` to compare its SHA-256 hash with the checksum on the release page.

## Speech recognition

Choose an installed model under **Speech → Local**. [Qwen ASR 0.6B](https://huggingface.co/csukuangfj2/sherpa-onnx-qwen3-asr-0.6B-int8-2026-03-25) runs through sherpa-onnx using INT8 weights and detects the spoken language automatically. Download Whisper models from the Speech page. Whisper runs on the CPU or a compatible NVIDIA GPU using the included CUDA libraries. Its preferred language follows Windows by default and helps resolve close matches. Xiaoling temporarily uses Qwen if a selected Whisper model is still downloading.

**Speech → Cloud** uses Qwen ASR Flash on Alibaba Cloud Model Studio in Beijing. Enter a Beijing-region key, which Xiaoling stores using Windows encryption. Cloud recognition sends recordings to Alibaba Cloud and may incur charges. Upgrading from a custom endpoint switches recognition to local mode and leaves the old key behind.

## Translation

Hold **Right Alt + M** while speaking. Release either key to translate the transcript locally with Qwen2.5 and insert the result.

Under **Preferences → Translate to**, choose English, Simplified Chinese, Japanese, Korean, French, German, Spanish, Portuguese, Russian, Arabic, Hindi, or Italian. The translation target is independent of the speech recognition language.

Translation quality varies by language. Dictate short sentences and review names, numbers, dates, and times. Xiaoling can catch some changed hour values, but it can still miss errors in meaning.

## Text output

- **Punctuation** lets you keep full punctuation, omit the final mark, or replace punctuation with spaces.
- **Live input** inserts text as you speak. Local recognition waits for consecutive passes to agree on the first part of the transcript. Cloud recognition sends short segments. Text already inserted stays in place, even after cleanup or a timeout. Check the text field before reinserting a full result.
- **Local AI cleanup** uses the bundled Qwen2.5-0.5B-Instruct Q4_K_M model through llama.cpp to remove fillers, repetitions, and some false starts. It leaves text longer than 800 characters unchanged.
- **Timeout** defaults to 30 seconds. Choose 15, 30, 60, or 120 seconds. If recognition stalls, Xiaoling stops the worker and reloads it on the next request.

## Compatibility and privacy

Xiaoling uses Windows Unicode input events. Elevated applications and some custom controls may reject them. Xiaoling checks the foreground window and focused control before typing. Some browsers reuse the same control when you move between text fields.

Enable **Launch at login** in Preferences. Settings stay in the current user's VoiceBridge configuration folder for compatibility. Xiaoling keeps the last transcript in memory.

## Appearance

![Dark mode and color presets](docs/theme-en.png)

## Run from source

Install Python 3.12 and .NET Framework 4.8 on Windows x64, then run these commands in PowerShell from the repository root.

```powershell
.\install-local.cmd
.\build-native.ps1
.\.venv\Scripts\python.exe -m unittest discover -s . -p "test_*.py"
```

Copy the installed application's `models` directory into the repository root and run `start.cmd`. See [validation.json](validation.json) for test results. Cloud tests use simulated responses. Live cloud recognition requires a valid Beijing-region key.

For a portable build, install PyInstaller in the virtual environment and run `python -m PyInstaller XiaolingInput.spec`. Copy `models` and `_internal/cuda` from your installation to the same relative paths under `dist/XiaolingInput`. Model and CUDA licenses are included with their respective packages.

To build the installer, install Inno Setup 7 and run `ISCC.exe installer.iss` after preparing `dist/XiaolingInput`.
