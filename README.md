<div align="center">

![DNS Setter — Your connection. Your DNS.](docs/banner.svg)

**A small Windows utility for switching DNS without digging through settings.**

[![Windows](https://img.shields.io/badge/Windows-Desktop-3d5a78?style=flat-square)](#quick-start)
[![Python](https://img.shields.io/badge/Python-3.10%2B-7ecf8e?style=flat-square)](#run-from-source)
[![Download](https://img.shields.io/github/v/release/NKriZDev/dnssetter?style=flat-square&label=download&color=7ecf8e)](https://github.com/NKriZDev/dnssetter/releases/latest)

[**Download for Windows**](https://github.com/NKriZDev/dnssetter/releases/latest) · [Features](#what-you-can-do) · [Build it yourself](#build-a-windows-executable)

</div>

---

## What you can do

| | Feature | How it helps |
| :---: | --- | --- |
| ◈ | **Save DNS presets** | Keep named configurations with a primary and optional secondary IPv4 DNS server. |
| ⇄ | **Choose your adapters** | Apply a preset to one active physical adapter or all active physical adapters. |
| ↺ | **Return to automatic** | Restore automatic DNS server selection and flush the resolver cache together. |
| ◎ | **Inspect DNS mode** | See the selected adapter's reported DNS mode and IPv4 server addresses. |
| ✓ | **Validate before applying** | Reject invalid addresses, remove duplicates, and report errors in the app. |
| ◐ | **Use a focused dark interface** | Manage presets, adapters, and operation results in one window. |

## Quick start

1. Download **DNS-Setter.exe** from the [latest release](https://github.com/NKriZDev/dnssetter/releases/latest).
2. Put it in a writable folder and launch it. Windows requests administrator approval so the app can change DNS settings.
3. Choose a saved preset, or enter a config name and one or two IPv4 DNS addresses. Click **Save Config** to keep it.
4. Choose a network adapter, or **All active adapters**, then click **Apply Selected DNS**.
5. To return to the network's automatic DNS configuration, click **Automatic DNS + Flush**.

Applying a preset also flushes the DNS cache after the DNS change succeeds. **Refresh** reloads the list of active physical adapters.

> **Adapter scope:** the Python app lists active physical adapters. Virtual and VPN adapters are excluded from this selector.

## Your presets travel with the app

Presets are stored in **dns_configs.json**, beside the EXE when packaged or beside `main.py` when running from source. Keep that file with the app to retain your saved configurations.

The release includes the project's existing preset file as an optional download. Without a file, the app starts with its built-in **Default DNS** preset:

```json
{
  "configs": [
    {
      "name": "Default DNS",
      "servers": ["77.238.120.117", "77.238.120.116"]
    }
  ]
}
```

These are the project's bundled defaults. You can replace them with IPv4 DNS servers of your choice. Saving a configuration with an existing name updates that preset; preset names are matched without case sensitivity.

## Run from source

The primary application uses **Python 3.10+ and Tkinter**, with no third-party runtime Python dependencies. Use a Windows Python installation that includes Tcl/Tk.

```powershell
git clone https://github.com/NKriZDev/dnssetter.git
cd dnssetter
python main.py
```

The app requests administrator approval on startup. It uses Windows PowerShell to inspect adapters and apply DNS settings, with `ipconfig /flushdns` available as a cache-flush fallback.

## Build a Windows executable

Build on Windows with Python and PyInstaller:

```powershell
python -m pip install pyinstaller
python -m PyInstaller --clean --noconfirm main.spec
```

The standalone, windowed executable is written to **dist/DNS-Setter.exe**. The build spec uses the included `icon.ico`. Python does not need to be installed on a machine that runs the packaged EXE.

## Project map

```text
dnssetter/
├── main.py             Python / Tkinter desktop application
├── main.spec           PyInstaller build configuration
├── dns_configs.json    Saved DNS presets
├── icon.ico            Windows application icon
├── docs/banner.svg     README artwork
├── Cargo.toml          Rust prototype dependencies
└── src/main.rs         Earlier Rust / egui implementation
```

The downloadable release is built from **main.py**. The earlier Rust implementation is preserved in the repository; the Python feature descriptions above refer to the released app.

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Administrator approval was not granted | Launch again and approve the Windows prompt, or use **Run as administrator**. |
| No adapters appear | Connect an Ethernet or Wi-Fi adapter, then click **Refresh**. The selector excludes virtual adapters. |
| Presets cannot be saved | Keep the EXE in a folder where the app can write `dns_configs.json`. |
| Applying DNS or flushing fails | Read the operation result in the app. It reports Windows command errors and any adapters that failed. |
| You want to undo a manual DNS configuration | Select the relevant adapters and click **Automatic DNS + Flush**. |

---

<div align="center">
<sub>Built with Python, Tkinter, and native Windows networking commands.</sub>
</div>
