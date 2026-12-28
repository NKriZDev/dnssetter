"""
DNS Setter - Windows GUI to set DNS to saved server presets or reset adapters to automatic.

Uses only the Python standard library (tkinter). Run with Python 3.10+ on Windows.
Administrator rights are required to change DNS.
"""

from __future__ import annotations

import ctypes
import ipaddress
import json
import os
import subprocess
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import messagebox, ttk

PRIMARY_DNS = "77.238.120.117"
SECONDARY_DNS = "77.238.120.116"
DNS_SERVERS = (PRIMARY_DNS, SECONDARY_DNS)
DEFAULT_CONFIG_NAME = "Default DNS"
ALL_ACTIVE_ADAPTERS = "All active adapters"
CONFIG_FILE_NAME = "dns_configs.json"

BG = "#2a2a2c"
PANEL = "#343436"
BTN = "#3d3d42"
BTN_DISABLED = "#313135"
BTN_HOVER = "#4a4a52"
BTN_PRIMARY = "#3d5a78"
BTN_PRIMARY_HOVER = "#4a6a8c"
FIELD = "#2f2f34"
FG = "#e8e8ec"
FG_MUTED = "#a0a0a8"
ACCENT_OK = "#7ecf8e"
ACCENT_WARN = "#f0c674"
ACCENT_ERR = "#e88878"


@dataclass(frozen=True)
class Adapter:
    name: str
    description: str
    if_index: int

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.description})" if self.description else self.name


@dataclass(frozen=True)
class DnsConfig:
    name: str
    servers: tuple[str, ...]


def app_directory() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def config_path() -> str:
    return os.path.join(app_directory(), CONFIG_FILE_NAME)


def validate_dns_servers() -> None:
    normalize_dns_servers(*DNS_SERVERS)


def normalize_dns_servers(*values: str) -> tuple[str, ...]:
    servers: list[str] = []
    seen: set[str] = set()
    for raw in values:
        value = str(raw).strip()
        if not value:
            continue
        ip = ipaddress.ip_address(value)
        if ip.version != 4:
            raise ValueError(f"{value} is not an IPv4 DNS server.")
        normalized = str(ip)
        if normalized not in seen:
            servers.append(normalized)
            seen.add(normalized)
    if not servers:
        raise ValueError("Enter at least one IPv4 DNS server.")
    if len(servers) > 2:
        raise ValueError("Only up to two IPv4 DNS servers are supported.")
    return tuple(servers)


def default_dns_config() -> DnsConfig:
    return DnsConfig(name=DEFAULT_CONFIG_NAME, servers=normalize_dns_servers(*DNS_SERVERS))


def format_dns_servers(servers: tuple[str, ...]) -> str:
    return ", ".join(servers)


def load_dns_configs() -> tuple[list[DnsConfig], str | None]:
    fallback = [default_dns_config()]
    path = config_path()
    if not os.path.exists(path):
        return fallback, None

    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        return fallback, f"Could not load saved DNS configs: {exc}"

    raw_configs = data.get("configs", data) if isinstance(data, dict) else data
    if not isinstance(raw_configs, list):
        return fallback, "Saved DNS config file is not a list of configs."

    loaded: list[DnsConfig] = []
    seen: set[str] = set()
    for item in raw_configs:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", "")).strip()
        raw_servers = item.get("servers", [])
        if isinstance(raw_servers, str):
            server_values = [raw_servers]
        elif isinstance(raw_servers, list):
            server_values = [str(value) for value in raw_servers]
        else:
            continue
        if not name:
            continue
        try:
            servers = normalize_dns_servers(*server_values)
        except ValueError:
            continue
        key = name.casefold()
        if key in seen:
            continue
        loaded.append(DnsConfig(name=name, servers=servers))
        seen.add(key)

    if not loaded:
        return fallback, "Saved DNS config file did not contain any usable configs."

    default_key = DEFAULT_CONFIG_NAME.casefold()
    if default_key not in seen:
        loaded.insert(0, fallback[0])
    return loaded, None


def save_dns_configs(configs: list[DnsConfig]) -> tuple[bool, str]:
    path = config_path()
    payload = {
        "configs": [
            {
                "name": config.name,
                "servers": list(config.servers),
            }
            for config in configs
        ]
    }
    temp_path = f"{path}.tmp"
    try:
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        os.replace(temp_path, path)
    except OSError as exc:
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except OSError:
            pass
        return False, f"Could not save DNS configs: {exc}"
    return True, f"Saved DNS configs to {path}"


def find_dns_config(configs: list[DnsConfig], name: str) -> DnsConfig | None:
    selected = name.casefold()
    for config in configs:
        if config.name.casefold() == selected:
            return config
    return None



def upsert_dns_config(configs: list[DnsConfig], config: DnsConfig) -> list[DnsConfig]:
    updated: list[DnsConfig] = []
    replaced = False
    selected = config.name.casefold()
    for existing in configs:
        if existing.name.casefold() == selected:
            updated.append(config)
            replaced = True
        else:
            updated.append(existing)
    if not replaced:
        updated.append(config)
    return updated


def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def windows_system_executable(*parts: str) -> str:
    system_root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.join(system_root, "System32", *parts)


def run_process(command: list[str], timeout: int = 120) -> tuple[bool, str]:
    program = os.path.basename(command[0]) or command[0]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if sys.platform == "win32"
            else 0,
        )
    except subprocess.TimeoutExpired:
        return False, f"{program} timed out."
    except FileNotFoundError:
        return False, f"{program} not found."
    except OSError as exc:
        return False, str(exc)

    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    combined = out if not err else f"{out}\n{err}" if out else err
    return proc.returncode == 0, combined or "(no output)"


def run_powershell(command: str, timeout: int = 120) -> tuple[bool, str]:
    return run_process(
        [
            windows_system_executable("WindowsPowerShell", "v1.0", "powershell.exe"),
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            command,
        ],
        timeout=timeout,
    )


def is_windows_admin() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except OSError:
        return False


def show_startup_error(message: str) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(None, message, "DNS Setter", 0x10)
        except OSError:
            pass
    print(message, file=sys.stderr)


def relaunch_as_admin() -> None:
    if sys.platform != "win32" or is_windows_admin():
        return

    executable = sys.executable
    if getattr(sys, "frozen", False):
        params = subprocess.list2cmdline(sys.argv[1:])
    else:
        params = subprocess.list2cmdline([os.path.abspath(sys.argv[0]), *sys.argv[1:]])

    try:
        result = ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            executable,
            params or None,
            None,
            1,
        )
    except OSError as exc:
        raise RuntimeError(f"Unable to request administrator access: {exc}") from exc

    if result <= 32:
        raise RuntimeError("Administrator approval was not granted.")

    raise SystemExit(0)


def list_active_adapters() -> tuple[list[Adapter], str | None]:
    cmd = (
        "$ErrorActionPreference = 'Stop'; "
        "Get-NetAdapter -Physical | "
        "Where-Object { $_.Status -eq 'Up' -and -not $_.Virtual } | "
        "Sort-Object -Property InterfaceIndex | "
        "ForEach-Object { "
        "$name = $_.Name -replace '\\|','/'; "
        "$desc = $_.InterfaceDescription -replace '\\|','/'; "
        "\"$($_.InterfaceIndex)|$name|$desc\" "
        "}"
    )
    ok, text = run_powershell(cmd)
    if not ok:
        return [], text

    adapters: list[Adapter] = []
    for line in text.splitlines():
        parts = line.strip().split("|", 2)
        if len(parts) != 3:
            continue
        try:
            if_index = int(parts[0])
        except ValueError:
            continue
        name = parts[1].strip()
        if name:
            adapters.append(Adapter(name=name, description=parts[2].strip(), if_index=if_index))
    return adapters, None


def dns_command_for_adapter(adapter: Adapter, servers: tuple[str, ...]) -> str:
    addresses = ",".join(ps_quote(server) for server in servers)
    return (
        "$ErrorActionPreference = 'Stop'; "
        "Set-DnsClientServerAddress "
        f"-InterfaceIndex {adapter.if_index} "
        f"-ServerAddresses @({addresses})"
    )


def set_dns_on_adapter(adapter: Adapter, servers: tuple[str, ...]) -> tuple[bool, str]:
    return run_powershell(dns_command_for_adapter(adapter, servers))


def automatic_dns_command_for_adapter(adapter: Adapter) -> str:
    return (
        "$ErrorActionPreference = 'Stop'; "
        "Set-DnsClientServerAddress "
        f"-InterfaceIndex {adapter.if_index} "
        "-ResetServerAddresses"
    )


def reset_dns_on_adapter(adapter: Adapter) -> tuple[bool, str]:
    return run_powershell(automatic_dns_command_for_adapter(adapter))


def current_dns_mode_for_adapter(adapter: Adapter) -> tuple[bool, str]:
    cmd = (
        "$ErrorActionPreference = 'Stop'; "
        f"$cfg = Get-CimInstance Win32_NetworkAdapterConfiguration -Filter \"InterfaceIndex = {adapter.if_index}\"; "
        "$manual = @($cfg.DNSServerSearchOrder | Where-Object { $_ }); "
        f"$current = @((Get-DnsClientServerAddress -InterfaceIndex {adapter.if_index} -AddressFamily IPv4 -ErrorAction SilentlyContinue).ServerAddresses | Where-Object {{ $_ }}); "
        "if ($manual.Count -gt 0) { "
        "\"Manual | \" + ($manual -join ', ') "
        "} elseif ($current.Count -gt 0) { "
        "\"Automatic | \" + ($current -join ', ') "
        "} else { "
        "\"Automatic | No IPv4 DNS servers reported\" "
        "}"
    )
    ok, text = run_powershell(cmd)
    if not ok:
        return False, f"Unable to read DNS mode: {text}"
    return True, text


def set_dns_on_adapters(
    adapters: list[Adapter],
    servers: tuple[str, ...],
    config_name: str,
) -> tuple[bool, str]:
    if not adapters:
        return False, "No active physical network adapters were found."

    failures: list[str] = []
    successes: list[str] = []
    for adapter in adapters:
        ok, msg = set_dns_on_adapter(adapter, servers)
        if ok:
            successes.append(adapter.display_name)
        else:
            failures.append(f"{adapter.display_name}: {msg}")

    if failures:
        details = "\n\n".join(failures)
        if successes:
            success_text = "\n".join(f"- {name}" for name in successes)
            return (
                False,
                f"Applied {config_name} ({format_dns_servers(servers)}) on:\n{success_text}\n\nFailed adapters:\n{details}",
            )
        return False, details

    success_text = "\n".join(f"- {name}" for name in successes)
    return True, f"Applied {config_name} ({format_dns_servers(servers)}) on:\n{success_text}"


def reset_dns_on_adapters(adapters: list[Adapter]) -> tuple[bool, str]:
    if not adapters:
        return False, "No active physical network adapters were found."

    failures: list[str] = []
    successes: list[str] = []
    for adapter in adapters:
        ok, msg = reset_dns_on_adapter(adapter)
        if ok:
            successes.append(adapter.display_name)
        else:
            failures.append(f"{adapter.display_name}: {msg}")

    if failures:
        details = "\n\n".join(failures)
        if successes:
            success_text = "\n".join(f"- {name}" for name in successes)
            return (
                False,
                f"DNS reset to automatic on:\n{success_text}\n\nFailed adapters:\n{details}",
            )
        return False, details

    success_text = "\n".join(f"- {name}" for name in successes)
    return True, f"DNS reset to automatic on:\n{success_text}"


def dns_flush_failed(output: str) -> bool:
    text = output.casefold()
    return any(
        marker in text
        for marker in (
            "could not flush the dns resolver cache",
            "function failed during execution",
            "access is denied",
        )
    )


def flush_dns() -> tuple[bool, str]:
    results: list[str] = []
    errors: list[str] = []

    clear_ok, clear_msg = run_powershell(
        "$ErrorActionPreference = 'Stop'; "
        "Clear-DnsClientCache; "
        "'Windows DNS client cache cleared.'",
        timeout=60,
    )
    if clear_ok:
        results.append(clear_msg)
    else:
        errors.append(f"Clear-DnsClientCache: {clear_msg}")

    ipconfig_ok, ipconfig_msg = run_process(
        [windows_system_executable("ipconfig.exe"), "/flushdns"],
        timeout=60,
    )
    if ipconfig_ok and not dns_flush_failed(ipconfig_msg):
        if ipconfig_msg not in results:
            results.append(ipconfig_msg)
    else:
        errors.append(f"ipconfig /flushdns: {ipconfig_msg}")

    if results:
        return True, "\n\n".join(results)
    return False, "\n\n".join(errors) or "DNS cache flush failed."


class DnsSetterApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("DNS Setter")
        self.geometry("560x700")
        self.minsize(500, 620)
        self.configure(bg=BG)

        self._adapters: list[Adapter] = []
        self._configs, self._config_error = load_dns_configs()
        self._adapter_var = tk.StringVar(value=ALL_ACTIVE_ADAPTERS)
        self._config_var = tk.StringVar()
        self._config_name_var = tk.StringVar()
        self._primary_dns_var = tk.StringVar()
        self._secondary_dns_var = tk.StringVar()
        self._current_dns_var = tk.StringVar(value="Select an adapter to view its current DNS mode.")
        self._status_var = tk.StringVar()
        self._busy = False
        self._buttons: list[tk.Button] = []
        self._is_admin = is_windows_admin()
        self._dns_lookup_ticket = 0

        self._build_ui()
        self._sync_config_selector(self._configs[0].name)
        if self._config_error:
            self.after(150, lambda: messagebox.showwarning("DNS Setter", self._config_error))
        self.after(100, self._refresh_adapters)

    def _build_ui(self) -> None:
        pad = {"padx": 18, "pady": 8}
        title_font = tkfont.nametofont("TkDefaultFont").copy()
        title_font.configure(size=18, weight="bold")

        tk.Label(self, text="DNS Setter", font=title_font, fg=FG, bg=BG).pack(
            pady=(16, 4)
        )
        tk.Label(
            self,
            text="Apply saved DNS presets, reset adapters to automatic, and inspect the current DNS mode",
            fg=FG_MUTED,
            bg=BG,
            font=(None, 10),
        ).pack(pady=(0, 12))

        frame = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground="#4a4a50")
        frame.pack(fill=tk.BOTH, expand=True, padx=16, pady=(0, 16))

        inner = tk.Frame(frame, bg=PANEL)
        inner.pack(fill=tk.BOTH, expand=True, padx=14, pady=14)

        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "Dark.TCombobox",
            fieldbackground=BTN,
            background=BTN,
            foreground=FG,
            arrowcolor=FG,
            bordercolor="#555",
        )
        style.map("Dark.TCombobox", fieldbackground=[("readonly", BTN)])

        tk.Label(inner, text="Saved DNS config", fg=FG, bg=PANEL, font=(None, 10, "bold")).pack(
            anchor=tk.W
        )
        config_row = tk.Frame(inner, bg=PANEL)
        config_row.pack(fill=tk.X, pady=(6, 10))

        self._config_combo = ttk.Combobox(
            config_row,
            textvariable=self._config_var,
            state="readonly",
            style="Dark.TCombobox",
            width=34,
        )
        self._config_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._config_combo.bind("<<ComboboxSelected>>", self._on_config_selected)

        self._btn(config_row, "Save Config", self._on_save_config, width=12).pack(
            side=tk.LEFT, padx=(10, 0)
        )

        fields_row = tk.Frame(inner, bg=PANEL)
        fields_row.pack(fill=tk.X, pady=(0, 16))

        left = tk.Frame(fields_row, bg=PANEL)
        left.pack(side=tk.LEFT, fill=tk.X, expand=True)
        right = tk.Frame(fields_row, bg=PANEL)
        right.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(12, 0))

        tk.Label(left, text="Config name", fg=FG, bg=PANEL, font=(None, 9, "bold")).pack(anchor=tk.W)
        self._config_name_entry = self._entry(left, self._config_name_var)
        self._config_name_entry.pack(fill=tk.X, pady=(4, 10))

        tk.Label(left, text="Primary DNS", fg=FG, bg=PANEL, font=(None, 9, "bold")).pack(anchor=tk.W)
        self._primary_entry = self._entry(left, self._primary_dns_var)
        self._primary_entry.pack(fill=tk.X, pady=(4, 0))

        tk.Label(right, text="Current adapter DNS mode", fg=FG, bg=PANEL, font=(None, 9, "bold")).pack(anchor=tk.W)
        self._current_dns_label = tk.Label(
            right,
            textvariable=self._current_dns_var,
            fg=FG_MUTED,
            bg="#2e2e32",
            font=(None, 10),
            wraplength=220,
            justify=tk.LEFT,
            anchor=tk.NW,
            padx=10,
            pady=8,
            highlightthickness=1,
            highlightbackground="#555",
        )
        self._current_dns_label.pack(fill=tk.BOTH, expand=True, pady=(4, 10))

        tk.Label(right, text="Secondary DNS", fg=FG, bg=PANEL, font=(None, 9, "bold")).pack(anchor=tk.W)
        self._secondary_entry = self._entry(right, self._secondary_dns_var)
        self._secondary_entry.pack(fill=tk.X, pady=(4, 0))

        tk.Label(inner, text="Network adapter", fg=FG, bg=PANEL, font=(None, 10, "bold")).pack(
            anchor=tk.W
        )
        combo_row = tk.Frame(inner, bg=PANEL)
        combo_row.pack(fill=tk.X, pady=(6, 6))

        self._combo = ttk.Combobox(
            combo_row,
            textvariable=self._adapter_var,
            state="disabled",
            style="Dark.TCombobox",
            width=44,
        )
        self._combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self._combo.bind("<<ComboboxSelected>>", lambda _event: self._refresh_current_dns_status())

        self._btn(combo_row, "Refresh", self._refresh_adapters, width=10).pack(
            side=tk.LEFT, padx=(10, 0)
        )

        admin_text = (
            "Running as Administrator."
            if self._is_admin
            else "Not running as Administrator. Applying DNS will probably fail until you run it elevated."
        )
        self._admin_label = tk.Label(
            inner,
            text=admin_text,
            fg=ACCENT_OK if self._is_admin else ACCENT_WARN,
            bg=PANEL,
            font=(None, 9),
            wraplength=500,
            justify=tk.LEFT,
        )
        self._admin_label.pack(anchor=tk.W, pady=(4, 14))

        self._btn(inner, "Apply Selected DNS", self._on_apply, primary=True, height=2).pack(
            fill=tk.X, **pad
        )
        self._btn(inner, "Automatic DNS + Flush", self._on_flush, height=2).pack(
            fill=tk.X, padx=18, pady=(0, 8)
        )

        status_frame = tk.Frame(inner, bg="#2e2e32", highlightthickness=1, highlightbackground="#555")
        status_frame.pack(fill=tk.BOTH, expand=True, pady=(8, 0))
        self._status_label = tk.Label(
            status_frame,
            textvariable=self._status_var,
            fg=FG_MUTED,
            bg="#2e2e32",
            font=(None, 10),
            wraplength=480,
            justify=tk.LEFT,
            anchor=tk.NW,
        )
        self._status_label.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

    def _entry(self, parent: tk.Widget, variable: tk.StringVar) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=variable,
            bg=FIELD,
            fg=FG,
            insertbackground=FG,
            relief=tk.FLAT,
            highlightthickness=1,
            highlightbackground="#555",
            highlightcolor=BTN_PRIMARY,
            borderwidth=0,
            font=("Consolas", 10),
        )

    def _btn(
        self,
        parent: tk.Widget,
        text: str,
        command,
        *,
        primary: bool = False,
        width: int | None = None,
        height: int = 1,
    ) -> tk.Button:
        bg = BTN_PRIMARY if primary else BTN
        hover = BTN_PRIMARY_HOVER if primary else BTN_HOVER
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            fg=FG,
            bg=bg,
            disabledforeground=FG_MUTED,
            activeforeground=FG,
            activebackground=hover,
            relief=tk.FLAT,
            cursor="hand2",
            padx=16,
            pady=10,
            font=(None, 11, "bold" if primary else "normal"),
            highlightthickness=0,
            borderwidth=0,
        )
        btn._normal_bg = bg  # type: ignore[attr-defined]
        btn._hover_bg = hover  # type: ignore[attr-defined]
        self._buttons.append(btn)
        if width is not None:
            btn.configure(width=width)
        if height > 1:
            btn.configure(pady=12)

        def on_enter(_: tk.Event) -> None:
            if not self._busy and btn["state"] != tk.DISABLED:
                btn.configure(bg=hover)

        def on_leave(_: tk.Event) -> None:
            if btn["state"] != tk.DISABLED:
                btn.configure(bg=bg)

        btn.bind("<Enter>", on_enter)
        btn.bind("<Leave>", on_leave)
        return btn

    def _sync_config_selector(self, selected_name: str | None = None) -> None:
        values = [config.name for config in self._configs]
        self._config_combo["values"] = values
        if not values:
            self._config_var.set("")
            self._config_name_var.set("")
            self._primary_dns_var.set("")
            self._secondary_dns_var.set("")
            return

        if selected_name:
            config = find_dns_config(self._configs, selected_name)
        else:
            config = find_dns_config(self._configs, self._config_var.get())
        if config is None:
            config = self._configs[0]
        self._apply_config_to_fields(config)

    def _apply_config_to_fields(self, config: DnsConfig) -> None:
        self._config_var.set(config.name)
        self._config_name_var.set(config.name)
        self._primary_dns_var.set(config.servers[0] if config.servers else "")
        self._secondary_dns_var.set(config.servers[1] if len(config.servers) > 1 else "")

    def _selected_dns_servers(self) -> tuple[str, ...]:
        return normalize_dns_servers(self._primary_dns_var.get(), self._secondary_dns_var.get())

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.configure(cursor="watch" if busy else "")
        for button in self._buttons:
            button.configure(
                state=tk.DISABLED if busy else tk.NORMAL,
                bg=BTN_DISABLED if busy else button._normal_bg,  # type: ignore[attr-defined]
            )
        self._combo.configure(state="disabled" if busy or not self._adapters else "readonly")
        self._config_combo.configure(state="disabled" if busy else "readonly")

    def _set_status(self, ok: bool | None, message: str) -> None:
        self._status_var.set(message)
        if ok is True:
            self._status_label.configure(fg=ACCENT_OK)
        elif ok is False:
            self._status_label.configure(fg=ACCENT_ERR)
        else:
            self._status_label.configure(fg=FG_MUTED)

    def _set_current_dns(self, ok: bool | None, message: str) -> None:
        self._current_dns_var.set(message)
        if ok is False:
            self._current_dns_label.configure(fg=ACCENT_ERR)
        else:
            self._current_dns_label.configure(fg=FG_MUTED)

    def _on_config_selected(self, _event: tk.Event | None = None) -> None:
        config = find_dns_config(self._configs, self._config_var.get())
        if config is not None:
            self._apply_config_to_fields(config)

    def _on_save_config(self) -> None:
        name = self._config_name_var.get().strip()
        if not name:
            messagebox.showwarning("DNS Setter", "Enter a config name before saving.")
            return

        try:
            servers = self._selected_dns_servers()
        except ValueError as exc:
            messagebox.showerror("DNS Setter", str(exc))
            return

        config = DnsConfig(name=name, servers=servers)
        updated_configs = upsert_dns_config(self._configs, config)
        ok, message = save_dns_configs(updated_configs)
        if not ok:
            messagebox.showerror("DNS Setter", message)
            self._set_status(False, message)
            return

        self._configs = updated_configs
        self._sync_config_selector(config.name)
        self._set_status(True, f"Saved DNS config '{config.name}' with {format_dns_servers(config.servers)}.")

    def _refresh_adapters(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        self._set_status(None, "Finding active physical network adapters...")

        def work() -> None:
            adapters, error = list_active_adapters()

            def apply_list() -> None:
                self._set_busy(False)
                self._adapters = adapters
                values = [ALL_ACTIVE_ADAPTERS] + [adapter.display_name for adapter in adapters]
                self._combo["values"] = values
                if adapters:
                    if self._adapter_var.get() not in values:
                        self._adapter_var.set(ALL_ACTIVE_ADAPTERS)
                    self._combo.configure(state="readonly")
                    self._set_status(None, f"{len(adapters)} active physical adapter(s) found.")
                    self._refresh_current_dns_status()
                else:
                    self._adapter_var.set("")
                    self._combo.configure(state="disabled")
                    self._set_current_dns(None, "No active network adapters found.")
                    detail = f"\n{error}" if error else ""
                    self._set_status(
                        False,
                        "No active physical adapters found. Connect a network and tap Refresh."
                        f"{detail}",
                    )

            self.after(0, apply_list)

        threading.Thread(target=work, daemon=True).start()

    def _selected_adapters(self) -> list[Adapter]:
        selection = self._adapter_var.get()
        if selection == ALL_ACTIVE_ADAPTERS:
            return list(self._adapters)
        for adapter in self._adapters:
            if selection == adapter.display_name:
                return [adapter]
        return []

    def _refresh_current_dns_status(self) -> None:
        adapters = self._selected_adapters()
        self._dns_lookup_ticket += 1
        ticket = self._dns_lookup_ticket

        if not adapters:
            self._set_current_dns(None, "No active network adapter selected.")
            return

        self._set_current_dns(None, "Checking current DNS mode...")

        def work() -> None:
            lines: list[str] = []
            ok_all = True
            include_name = len(adapters) > 1
            for adapter in adapters:
                ok, message = current_dns_mode_for_adapter(adapter)
                ok_all = ok_all and ok
                prefix = f"{adapter.display_name}: " if include_name else ""
                lines.append(prefix + message)
            result = "\n".join(lines)

            def done() -> None:
                if ticket != self._dns_lookup_ticket:
                    return
                self._set_current_dns(ok_all, result)

            self.after(0, done)

        threading.Thread(target=work, daemon=True).start()

    def _on_apply(self) -> None:
        adapters = self._selected_adapters()
        if not adapters:
            messagebox.showwarning("DNS Setter", "No active network adapter is selected.")
            return

        try:
            servers = self._selected_dns_servers()
        except ValueError as exc:
            messagebox.showerror("DNS Setter", str(exc))
            return

        config_name = self._config_name_var.get().strip() or self._config_var.get().strip() or "Custom DNS"
        self._set_busy(True)
        self._set_status(None, f"Applying {config_name}...")

        def work() -> None:
            ok, msg = set_dns_on_adapters(adapters, servers, config_name)
            if ok:
                flush_ok, flush_msg = flush_dns()
                msg = f"{msg}\n\n{flush_msg}" if flush_ok else f"{msg}\n\nFlush failed:\n{flush_msg}"
                ok = flush_ok

            def done() -> None:
                self._set_busy(False)
                if ok:
                    self._set_status(True, msg)
                else:
                    self._set_status(
                        False,
                        f"{msg}\n\nRun this program as Administrator if Windows denied the change.",
                    )
                self._refresh_current_dns_status()

            self.after(0, done)

        threading.Thread(target=work, daemon=True).start()

    def _on_flush(self) -> None:
        if self._busy:
            return

        adapters = self._selected_adapters()
        if not adapters:
            messagebox.showwarning("DNS Setter", "No active network adapter is selected.")
            return

        self._set_busy(True)
        self._set_status(None, "Resetting DNS to automatic and flushing DNS cache...")

        def work() -> None:
            ok, msg = reset_dns_on_adapters(adapters)
            if ok:
                flush_ok, flush_msg = flush_dns()
                msg = f"{msg}\n\n{flush_msg}" if flush_ok else f"{msg}\n\nFlush failed:\n{flush_msg}"
                ok = flush_ok

            def done() -> None:
                self._set_busy(False)
                if ok:
                    self._set_status(True, msg)
                else:
                    self._set_status(
                        False,
                        f"{msg}\n\nRun this program as Administrator if Windows denied the change.",
                    )
                self._refresh_current_dns_status()

            self.after(0, done)

        threading.Thread(target=work, daemon=True).start()


def main() -> None:
    validate_dns_servers()
    if sys.platform != "win32":
        print("This tool is for Windows only.", file=sys.stderr)
        sys.exit(1)

    try:
        relaunch_as_admin()
    except RuntimeError as exc:
        show_startup_error(str(exc))
        sys.exit(1)

    app = DnsSetterApp()
    app.mainloop()


if __name__ == "__main__":
    main()
