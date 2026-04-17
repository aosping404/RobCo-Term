from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import dataclass
from typing import Any
import warnings

import psutil
from rich.table import Table
from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.geometry import Size
from textual.widgets import Footer, Header, Input, RichLog, Static

try:
    warnings.filterwarnings(
        "ignore",
        message="The pynvml package is deprecated.*",
        category=FutureWarning,
    )
    from pynvml import (  # type: ignore
        nvmlDeviceGetHandleByIndex,
        nvmlDeviceGetMemoryInfo,
        nvmlDeviceGetName,
        nvmlDeviceGetTemperature,
        nvmlInit,
        nvmlShutdown,
        NVMLError,
        NVML_TEMPERATURE_GPU,
    )

    NVML_AVAILABLE = True
except Exception:
    NVML_AVAILABLE = False
    NVMLError = RuntimeError


@dataclass(frozen=True)
class RobCoTheme:
    name: str
    bg: str
    surface: str
    text_primary: str
    text_dim: str
    text_warning: str
    border: str
    accent: str
    header_bg: str
    input_bg: str
    title_fg: str


THEMES: dict[str, RobCoTheme] = {
    "dark": RobCoTheme(
        name="dark",
        bg="#000a00",
        surface="#001100",
        text_primary="#33ff00",
        text_dim="#1a8000",
        text_warning="#ffd966",
        border="#1a8000",
        accent="#33ff00",
        header_bg="#0b2c00",
        input_bg="#001100",
        title_fg="#33ff00",
    ),
    "amber": RobCoTheme(
        name="amber",
        bg="#120b00",
        surface="#1a1200",
        text_primary="#ffbf45",
        text_dim="#8c5c12",
        text_warning="#ffd966",
        border="#8c5c12",
        accent="#ffbf45",
        header_bg="#2a1800",
        input_bg="#1a1200",
        title_fg="#ffbf45",
    ),
    "mono": RobCoTheme(
        name="mono",
        bg="#000000",
        surface="#111111",
        text_primary="#e0e0e0",
        text_dim="#9a9a9a",
        text_warning="#ffffff",
        border="#8a8a8a",
        accent="#ffffff",
        header_bg="#222222",
        input_bg="#111111",
        title_fg="#ffffff",
    ),
    "ansi": RobCoTheme(
        name="ansi",
        bg="black",
        surface="black",
        text_primary="ansi_green",
        text_dim="ansi_bright_black",
        text_warning="ansi_yellow",
        border="ansi_green",
        accent="ansi_bright_green",
        header_bg="black",
        input_bg="black",
        title_fg="ansi_bright_green",
    ),
}

# ----------------------------------------------------------------
# 罗科工业核心探针 (模块逻辑保持不变)
# ----------------------------------------------------------------
@dataclass
class GpuSnapshot:
    name: str
    memory_used_mb: int
    memory_total_mb: int
    memory_percent: float
    temperature: int

class HardwareProbe:
    def __init__(self) -> None:
        self._gpu_ready = False
        self._gpu_handle: Any = None
        self._gpu_error = "NVIDIA probe offline."
        if NVML_AVAILABLE:
            try:
                nvmlInit()
                self._gpu_handle = nvmlDeviceGetHandleByIndex(0)
                self._gpu_ready = True
                self._gpu_error = ""
            except NVMLError as exc:
                self._gpu_error = f"NVIDIA probe unavailable: {exc}"
        else:
            self._gpu_error = "pynvml not installed."

    def close(self) -> None:
        if self._gpu_ready:
            try:
                nvmlShutdown()
            except NVMLError:
                pass

    def snapshot(self) -> dict[str, Any]:
        cpu_per_core = psutil.cpu_percent(interval=None, percpu=True)
        memory = psutil.virtual_memory()

        payload: dict[str, Any] = {
            "timestamp": dt.datetime.now().strftime("%H:%M:%S"),
            "cpu_per_core": cpu_per_core,
            "cpu_avg": sum(cpu_per_core) / max(len(cpu_per_core), 1),
            "ram_used_gb": memory.used / (1024**3),
            "ram_total_gb": memory.total / (1024**3),
            "ram_percent": memory.percent,
            "gpu": None,
            "gpu_error": self._gpu_error,
        }

        if self._gpu_ready:
            try:
                mem = nvmlDeviceGetMemoryInfo(self._gpu_handle)
                name = nvmlDeviceGetName(self._gpu_handle)
                temp = nvmlDeviceGetTemperature(self._gpu_handle, NVML_TEMPERATURE_GPU)
                used_mb = int(mem.used / (1024**2))
                total_mb = int(mem.total / (1024**2))
                payload["gpu"] = GpuSnapshot(
                    name=name.decode() if isinstance(name, bytes) else str(name),
                    memory_used_mb=used_mb,
                    memory_total_mb=total_mb,
                    memory_percent=(used_mb / max(total_mb, 1)) * 100,
                    temperature=temp,
                )
                payload["gpu_error"] = ""
            except NVMLError as exc:
                payload["gpu_error"] = f"NVIDIA read failed: {exc}"

        return payload

# ----------------------------------------------------------------
# 视觉渲染工具箱
# ----------------------------------------------------------------
def make_progress_bar(percent: float, width: int = 12) -> str:
    """生成废土风格的块状进度条"""
    filled_length = int(width * percent // 100)
    bar = "█" * filled_length + "░" * (width - filled_length)
    return bar

ROBCO_LOGO = """
    ██████╗  ██████╗ ██████╗  ██████╗ ██████╗ 
    ██╔══██╗██╔═══██╗██╔══██╗██╔════╝██╔═══██╗
    ██████╔╝██║   ██║██████╔╝██║     ██║   ██║
    ██╔══██╗██║   ██║██╔══██╗██║     ██║   ██║
    ██║  ██║╚██████╔╝██████╔╝╚██████╗╚██████╔╝
    ╚═╝  ╚═╝ ╚═════╝ ╚═════╝  ╚═════╝ ╚═════╝ 
               [ TERMINAL OP-CORE ]
"""

# ----------------------------------------------------------------
# 相位 1：开机自检动画屏幕
# ----------------------------------------------------------------
class BootScreen(Screen):
    CSS = """
    BootScreen {
        align: center middle;
        background: #000a00;
    }
    #boot_display {
        color: #33ff00;
        text-align: left;
        width: 60;
    }
    """

    def compose(self) -> ComposeResult:
        yield Static(id="boot_display")

    def on_mount(self) -> None:
        """放弃阻塞式的 async on_mount，改为瞬间挂载并触发后台 Worker"""
        self.run_boot_sequence()

    @work
    async def run_boot_sequence(self) -> None:
        """后台独立执行的动画协程，不再阻塞主渲染线程"""
        # 等待极短时间，确保 DOM 节点已在屏幕上完全就绪
        await asyncio.sleep(0.1) 
        
        display = self.query_one("#boot_display", Static)
        
        sequence = [
            "ROBCO INDUSTRIES UNIFIED OPERATING SYSTEM",
            "COPYRIGHT 2077 ROBCO INDUSTRIES",
            "-Server 1-",
            "Compiled on Ubuntu 24.04 LTS (Noble)",
            "Initializing Subsystems...",
            "Memory: 640K RAM SYSTEM / 6144M VRAM OK.",
            "Neural Link: STANDBY.",
            "UPLINK ESTABLISHED.",
            "Loading UI Matrix..."
        ]
        
        content = ""
        # 1. 逐行打印日志
        for line in sequence:
            content += line + "\n"
            display.update(content)
            await asyncio.sleep(0.15) # 模拟老式 IO 延迟
            
        await asyncio.sleep(0.5)
        
        # 2. 闪现 Logo
        content += f"\n[bold #33ff00]{ROBCO_LOGO}[/]"
        display.update(content)
        await asyncio.sleep(1.2)
        
        # 3. 动画结束，切换至主控界面
        self.app.switch_screen("main")


# ----------------------------------------------------------------
# 相位 2：主控终端屏幕
# ----------------------------------------------------------------
class MainScreen(Screen):
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Vertical():
            with Horizontal(id="body", classes="role-layout"):
                yield Static(id="stats_panel", classes="role-surface role-primary")
                with Vertical(id="comm_shell", classes="role-surface role-primary"):
                    yield RichLog(id="comm_panel", wrap=True, markup=True, auto_scroll=True)
            yield Input(placeholder="ROBCO-TERM> AWAITING INPUT...", id="command_input")
        yield Footer()

    def on_mount(self) -> None:
        self.app.apply_theme()
        self.write_log(f"[bold {self.app.robco_theme.accent}]{ROBCO_LOGO}[/]")
        self.write_log(
            f"[bold {self.app.robco_theme.accent}]SYSTEM BOOT COMPLETE.[/] 输入 `help` 查看可用协议。"
        )
        self.app.probe_refresh()
        self.set_interval(1.0, self.app.probe_refresh)

    def on_resize(self, event: Size) -> None:  # type: ignore[override]
        self.app.update_layout_mode()

    def write_log(self, message: str) -> None:
        log = self.query_one("#comm_panel", RichLog)
        theme = self.app.robco_theme
        now = dt.datetime.now().strftime("%H:%M:%S")
        log.write(
            f"[bold {theme.text_dim}][{now}][/bold {theme.text_dim}] {message}"
        )

    def update_probe_display(self, snapshot: dict[str, Any]) -> None:
        """接收最新探针数据并重绘仪表盘"""
        theme = self.app.robco_theme
        panel = self.query_one("#stats_panel", Static)

        cpu_table = Table.grid(padding=(0, 1))
        cpu_table.add_column("Core", justify="left", style=f"bold {theme.text_primary}")
        cpu_table.add_column("Bar", justify="left", style=theme.text_dim)
        cpu_table.add_column("Load", justify="right", style=theme.text_primary)

        for idx, value in enumerate(snapshot["cpu_per_core"]):
            bar = make_progress_bar(value, width=10)
            cpu_table.add_row(f"C{idx:02d}", f"[{bar}]", f"{value:5.1f}%")

        gpu = snapshot["gpu"]
        gpu_text = Text()
        if gpu:
            gpu_text.append(f"GPU: {gpu.name}\n", style=f"bold {theme.text_primary}")
            gpu_bar = make_progress_bar(gpu.memory_percent, width=20)
            gpu_text.append(
                f"VRAM [{gpu_bar}] {gpu.memory_percent:.1f}%\n",
                style=theme.text_dim,
            )
            gpu_text.append(
                f"USED: {gpu.memory_used_mb}M / {gpu.memory_total_mb}M\n",
                style=theme.text_primary,
            )
            temp_style = (
                "bold red blink"
                if gpu.temperature > 80
                else f"bold {theme.text_primary}"
            )
            gpu_text.append(f"TEMP: {gpu.temperature}°C", style=temp_style)
        else:
            gpu_text.append(f"{snapshot['gpu_error']}", style=theme.text_warning)

        ram_bar = make_progress_bar(snapshot["ram_percent"], width=20)
        ram_text = (
            f"RAM  [{ram_bar}] {snapshot['ram_percent']:.1f}%\n"
            f"USED: {snapshot['ram_used_gb']:.2f}G / {snapshot['ram_total_gb']:.2f}G"
        )

        content = Table.grid(expand=True)
        content.add_row(Text(f"SCAN @ {snapshot['timestamp']}", style=f"bold {theme.accent}"))
        content.add_row(Text("-" * 38, style=theme.text_dim))
        content.add_row(Text(ram_text, style=theme.text_primary))
        content.add_row(Text("-" * 38, style=theme.text_dim))
        content.add_row(cpu_table)
        content.add_row(Text("-" * 38, style=theme.text_dim))
        content.add_row(gpu_text)

        panel.update(content)

    @on(Input.Submitted)
    def handle_command(self, event: Input.Submitted) -> None:
        command = event.value.strip()
        event.input.value = ""
        if not command:
            return

        self.write_log(f"[bold {self.app.robco_theme.accent}]ROBCO-TERM>[/] {command}")
        normalized = command.lower()

        if normalized in {"exit", "quit"}:
            self.write_log(f"[bold {self.app.robco_theme.accent}]TERMINATING NEURAL LINK...[/]")
            self.app.exit()
            return

        if normalized == "help":
            self.write_log(
                "可用协议: [bold]sys_stat[/], [bold]sys_pause[/], [bold]sys_resume[/], "
                "[bold]theme_set dark|amber|mono|ansi[/], [bold]clear[/], [bold]exit[/]"
            )
            return

        if normalized == "sys_stat":
            self.app.probe_refresh()
            self.write_log("PIP-OS probe manually synchronized.")
            return

        if normalized == "sys_pause":
            self.app.monitoring_enabled = False
            self.write_log("Hardware probe stream [bold red]PAUSED[/].")
            return

        if normalized == "sys_resume":
            self.app.monitoring_enabled = True
            self.app.probe_refresh()
            self.write_log("Hardware probe stream [bold #33ff00]RESUMED[/].")
            return

        if normalized == "clear":
            self.query_one("#comm_panel", RichLog).clear()
            self.write_log("COMM_LOG memory purged.")
            return

        if normalized.startswith("theme_set "):
            name = normalized.split(maxsplit=1)[1].strip()
            if self.app.set_theme(name):
                self.write_log(f"THEME SWITCHED -> [bold]{name}[/]")
            else:
                valid = ", ".join(THEMES.keys())
                self.write_log(f"[bold red]INVALID THEME[/]. 可用: {valid}")
            return

        self.write_log(f"[bold red]UNKNOWN COMMAND:[/] {command}")


# ----------------------------------------------------------------
# 应用入口与状态管理
# ----------------------------------------------------------------
class RobCoTerminal(App[None]):
    CSS = """
    Screen {
        background: #000a00;
        color: #33ff00;
    }

    Header {
        background: #0b2c00;
        color: #33ff00;
        text-style: bold;
    }

    #body {
        height: 1fr;
        min-height: 12;
    }

    .role-surface {
        padding: 0 1;
    }

    #stats_panel {
        width: 42;
        min-width: 42;
    }

    #comm_shell {
        width: 1fr;
        min-width: 24;
    }

    #comm_panel {
        background: transparent;
    }

    #command_input {
        border: solid #1a8000;
        background: #001100;
        color: #33ff00;
        text-style: bold;
    }

    #command_input:focus {
        border: double #33ff00;
    }
    """

    BINDINGS = [("ctrl+c", "quit", "Exit")]

    def __init__(self) -> None:
        super().__init__()
        self.probe = HardwareProbe()
        self.monitoring_enabled = True
        self.robco_theme_name = "dark"
        self.robco_theme = THEMES[self.robco_theme_name]

    def on_mount(self) -> None:
        self.title = "ROBCO INDUSTRIES"
        self.sub_title = "Unified Terminal Interface"
        self.install_screen(BootScreen(), "boot")
        self.install_screen(MainScreen(), "main")
        self.push_screen("boot")

    def on_unmount(self) -> None:
        self.probe.close()

    def set_theme(self, name: str) -> bool:
        if name not in THEMES:
            return False
        self.robco_theme_name = name
        self.robco_theme = THEMES[name]
        self.apply_theme()
        return True

    def apply_theme(self) -> None:
        theme = self.robco_theme
        self.styles.background = theme.bg
        self.styles.color = theme.text_primary
        self.sub_title = f"Unified Terminal Interface [{theme.name}]"

        screen = self.screen
        header = screen.query_one(Header)
        footer = screen.query_one(Footer)
        input_box = screen.query_one("#command_input", Input)
        stats_panel = screen.query_one("#stats_panel", Static)
        comm_shell = screen.query_one("#comm_shell", Vertical)
        comm_log = screen.query_one("#comm_panel", RichLog)

        header.styles.background = theme.header_bg
        header.styles.color = theme.text_primary
        footer.styles.background = theme.header_bg
        footer.styles.color = theme.text_dim

        for box in (stats_panel, comm_shell):
            box.styles.background = theme.surface
            box.styles.color = theme.text_primary
            box.styles.border = ("round", theme.border)

        stats_panel.border_title = f"[{theme.title_fg}]PIP-OS SYS_STAT[/]"
        comm_shell.border_title = f"[{theme.title_fg}]COMM_LOG[/]"
        input_box.border_title = f"[{theme.title_fg}]COMMAND[/]"

        input_box.styles.background = theme.input_bg
        input_box.styles.color = theme.text_primary
        input_box.styles.border = ("round", theme.border)

        comm_log.styles.color = theme.text_primary
        comm_log.styles.background = theme.surface

        self.update_layout_mode()

    def update_layout_mode(self) -> None:
        width = self.size.width
        screen = self.get_screen("main")
        if not isinstance(screen, MainScreen):
            return

        body = screen.query_one("#body", Horizontal)
        stats_panel = screen.query_one("#stats_panel", Static)
        comm_shell = screen.query_one("#comm_shell", Vertical)

        if width >= 100:
            body.styles.layout = "horizontal"
            body.styles.gap = 1
            stats_panel.styles.width = 46
            stats_panel.styles.min_width = 42
            stats_panel.styles.height = "1fr"
            comm_shell.styles.height = "1fr"
        elif width >= 70:
            body.styles.layout = "horizontal"
            body.styles.gap = 1
            stats_panel.styles.width = 38
            stats_panel.styles.min_width = 34
            stats_panel.styles.height = "1fr"
            comm_shell.styles.height = "1fr"
        else:
            body.styles.layout = "vertical"
            body.styles.gap = 1
            stats_panel.styles.width = "1fr"
            stats_panel.styles.min_width = 0
            stats_panel.styles.height = 17
            comm_shell.styles.height = "1fr"

    def probe_refresh(self) -> None:
        """由 MainScreen 定时触发的全局探针刷新逻辑"""
        if self.monitoring_enabled:
            try:
                main_screen = self.get_screen("main")
                if main_screen.is_current:
                    snapshot = self.probe.snapshot()
                    assert isinstance(main_screen, MainScreen)
                    main_screen.update_probe_display(snapshot)
            except Exception:
                pass


if __name__ == "__main__":
    RobCoTerminal().run()