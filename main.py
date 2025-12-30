#!/usr/bin/env python3
"""
wxPython GUI Application for Django Server Management.

This standalone application provides a GUI to start/stop a Django development server
and automatically opens the browser when the server is running.
"""

import os
import sys
import socket
import subprocess
import threading
import webbrowser

import wx


def get_base_path():
    """
    Get the base path for the application.
    Works both in development and when frozen (py2app/PyInstaller).
    """
    if getattr(sys, 'frozen', False):
        # Running as compiled/frozen (py2app or PyInstaller)
        if hasattr(sys, '_MEIPASS'):
            # PyInstaller
            return sys._MEIPASS
        else:
            # py2app: app is in .app/Contents/Resources
            return os.path.dirname(sys.executable)
    else:
        # Running in development
        return os.path.dirname(os.path.abspath(__file__))


def get_python_executable():
    """
    Get the Python executable to use for running Django.
    """
    if getattr(sys, 'frozen', False):
        # When frozen, use the bundled Python
        return sys.executable
    else:
        # In development, use the current Python
        return sys.executable


# Auto-detect paths
BASE_DIR = get_base_path()

# Django project can be in different locations depending on packaging
POSSIBLE_DJANGO_PATHS = [
    os.path.join(BASE_DIR, "project_django"),  # Development & PyInstaller
    os.path.join(BASE_DIR, "..", "Resources", "project_django"),  # py2app
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "project_django"),  # Fallback
]

DJANGO_PROJECT_PATH = None
for path in POSSIBLE_DJANGO_PATHS:
    if os.path.exists(os.path.join(path, "manage.py")):
        DJANGO_PROJECT_PATH = os.path.abspath(path)
        break

if DJANGO_PROJECT_PATH is None:
    DJANGO_PROJECT_PATH = os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "project_django"
    )


def get_local_ip():
    """Get the local IP address of the machine."""
    try:
        # Create a socket to determine the local IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def get_local_hostname():
    """Get the local hostname for mDNS/Bonjour (.local domain)."""
    try:
        hostname = socket.gethostname()
        # Remove .local if already present
        if hostname.endswith('.local'):
            return hostname
        # On macOS, add .local for Bonjour/mDNS
        return f"{hostname}.local"
    except Exception:
        return None


def get_network_info():
    """Get all network access information."""
    ip = get_local_ip()
    hostname = get_local_hostname()
    return {
        'ip': ip,
        'hostname': hostname,
    }


class DjangoServerManager:
    """Manages the Django development server process."""

    def __init__(self, port=8000):
        self.project_path = DJANGO_PROJECT_PATH
        self.port = port
        self.process = None
        self.is_running = False

    def start(self, log_callback=None):
        """Start the Django development server."""
        if self.is_running:
            return False

        manage_py = os.path.join(self.project_path, "manage.py")
        if not os.path.exists(manage_py):
            if log_callback:
                log_callback(f"ERROR: manage.py not found in {self.project_path}")
                log_callback("Please ensure your Django project is in 'project_django' folder")
            return False

        ip_address = get_local_ip()
        python_exe = get_python_executable()
        
        cmd = [
            python_exe,
            manage_py,
            "runserver",
            f"{ip_address}:{self.port}",
        ]

        # Set up environment for Django
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        
        # Add project path to PYTHONPATH
        python_path = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{self.project_path}:{python_path}"

        try:
            if log_callback:
                log_callback(f"Using Python: {python_exe}")
                log_callback(f"Django project: {self.project_path}")
                log_callback(f"Starting server on {ip_address}:{self.port}...")
            
            self.process = subprocess.Popen(
                cmd,
                cwd=self.project_path,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            self.is_running = True

            # Start a thread to read output
            if log_callback:
                threading.Thread(
                    target=self._read_output,
                    args=(log_callback,),
                    daemon=True,
                ).start()

            return True
        except Exception as e:
            if log_callback:
                log_callback(f"ERROR: Failed to start server: {e}")
            return False

    def _read_output(self, callback):
        """Read server output and send to callback."""
        if self.process and self.process.stdout:
            for line in iter(self.process.stdout.readline, ""):
                if line:
                    wx.CallAfter(callback, line.strip())
                if not self.is_running:
                    break

    def stop(self):
        """Stop the Django development server."""
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None
        self.is_running = False

    def get_url(self):
        """Get the URL where the server is running."""
        return f"http://{get_local_ip()}:{self.port}/"

    def get_urls(self):
        """Get all URLs where the server can be accessed."""
        info = get_network_info()
        urls = {
            'ip': f"http://{info['ip']}:{self.port}/",
        }
        if info['hostname']:
            urls['hostname'] = f"http://{info['hostname']}:{self.port}/"
        return urls

    def run_command(self, command, log_callback=None):
        """Run a Django management command."""
        manage_py = os.path.join(self.project_path, "manage.py")
        if not os.path.exists(manage_py):
            if log_callback:
                log_callback(f"ERROR: manage.py not found")
            return False

        python_exe = get_python_executable()
        cmd = [python_exe, manage_py] + command.split()

        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        python_path = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{self.project_path}:{python_path}"

        try:
            result = subprocess.run(
                cmd,
                cwd=self.project_path,
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if log_callback:
                if result.stdout:
                    log_callback(result.stdout)
                if result.stderr:
                    log_callback(result.stderr)
            return result.returncode == 0
        except subprocess.TimeoutExpired:
            if log_callback:
                log_callback("ERROR: Command timed out")
            return False
        except Exception as e:
            if log_callback:
                log_callback(f"ERROR: {e}")
            return False


class ShellDialog(wx.Dialog):
    """Interactive Django shell dialog."""

    def __init__(self, parent, server_manager):
        super().__init__(
            parent,
            title="Django Shell",
            size=(700, 500),
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )
        self.server_manager = server_manager
        self.shell_process = None
        self._init_ui()
        self._start_shell()

    def _init_ui(self):
        """Initialize the shell UI."""
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Output display
        self.output_text = wx.TextCtrl(
            panel,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2 | wx.HSCROLL,
        )
        self.output_text.SetBackgroundColour(wx.Colour(30, 30, 30))
        self.output_text.SetForegroundColour(wx.Colour(0, 255, 0))
        font = wx.Font(12, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL)
        self.output_text.SetFont(font)

        # Input area
        input_sizer = wx.BoxSizer(wx.HORIZONTAL)
        prompt_label = wx.StaticText(panel, label=">>>")
        prompt_label.SetForegroundColour(wx.Colour(0, 255, 0))
        
        self.input_text = wx.TextCtrl(
            panel,
            style=wx.TE_PROCESS_ENTER,
        )
        self.input_text.SetBackgroundColour(wx.Colour(40, 40, 40))
        self.input_text.SetForegroundColour(wx.Colour(255, 255, 255))
        self.input_text.SetFont(font)
        self.input_text.Bind(wx.EVT_TEXT_ENTER, self._on_send_command)

        send_btn = wx.Button(panel, label="Send")
        send_btn.Bind(wx.EVT_BUTTON, self._on_send_command)

        input_sizer.Add(prompt_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        input_sizer.Add(self.input_text, 1, wx.EXPAND | wx.RIGHT, 5)
        input_sizer.Add(send_btn, 0)

        # Button row
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)
        clear_btn = wx.Button(panel, label="Clear")
        clear_btn.Bind(wx.EVT_BUTTON, self._on_clear)
        
        migrate_btn = wx.Button(panel, label="Run Migrations")
        migrate_btn.Bind(wx.EVT_BUTTON, self._on_migrate)
        
        close_btn = wx.Button(panel, label="Close")
        close_btn.Bind(wx.EVT_BUTTON, self._on_close)

        btn_sizer.Add(clear_btn, 0, wx.RIGHT, 5)
        btn_sizer.Add(migrate_btn, 0, wx.RIGHT, 5)
        btn_sizer.AddStretchSpacer()
        btn_sizer.Add(close_btn, 0)

        main_sizer.Add(self.output_text, 1, wx.EXPAND | wx.ALL, 10)
        main_sizer.Add(input_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        main_sizer.Add(btn_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(main_sizer)
        
        # Command history
        self.command_history = []
        self.history_index = -1
        self.input_text.Bind(wx.EVT_KEY_DOWN, self._on_key_down)

        self.Bind(wx.EVT_CLOSE, self._on_close)

    def _start_shell(self):
        """Start the Django shell process."""
        manage_py = os.path.join(self.server_manager.project_path, "manage.py")
        python_exe = get_python_executable()
        
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        python_path = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{self.server_manager.project_path}:{python_path}"

        try:
            self.shell_process = subprocess.Popen(
                [python_exe, manage_py, "shell"],
                cwd=self.server_manager.project_path,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            
            # Start output reader thread
            threading.Thread(target=self._read_shell_output, daemon=True).start()
            
            self._append_output("Django Shell Started\n")
            self._append_output("Type Python commands and press Enter\n")
            self._append_output("-" * 50 + "\n")
            
        except Exception as e:
            self._append_output(f"ERROR: Failed to start shell: {e}\n")

    def _read_shell_output(self):
        """Read output from the shell process."""
        if self.shell_process and self.shell_process.stdout:
            for line in iter(self.shell_process.stdout.readline, ""):
                if line:
                    wx.CallAfter(self._append_output, line)

    def _append_output(self, text):
        """Append text to the output display."""
        self.output_text.AppendText(text)

    def _on_send_command(self, event):
        """Send command to the shell."""
        command = self.input_text.GetValue().strip()
        if not command:
            return

        self._append_output(f">>> {command}\n")
        self.command_history.append(command)
        self.history_index = len(self.command_history)
        self.input_text.Clear()

        if self.shell_process and self.shell_process.stdin:
            try:
                self.shell_process.stdin.write(command + "\n")
                self.shell_process.stdin.flush()
            except Exception as e:
                self._append_output(f"ERROR: {e}\n")

    def _on_key_down(self, event):
        """Handle key events for command history."""
        key = event.GetKeyCode()
        
        if key == wx.WXK_UP:
            # Previous command
            if self.command_history and self.history_index > 0:
                self.history_index -= 1
                self.input_text.SetValue(self.command_history[self.history_index])
                self.input_text.SetInsertionPointEnd()
        elif key == wx.WXK_DOWN:
            # Next command
            if self.history_index < len(self.command_history) - 1:
                self.history_index += 1
                self.input_text.SetValue(self.command_history[self.history_index])
                self.input_text.SetInsertionPointEnd()
            elif self.history_index == len(self.command_history) - 1:
                self.history_index = len(self.command_history)
                self.input_text.Clear()
        else:
            event.Skip()

    def _on_clear(self, event):
        """Clear the output."""
        self.output_text.Clear()

    def _on_migrate(self, event):
        """Run Django migrations."""
        self._append_output("\n--- Running migrations ---\n")
        self.server_manager.run_command("migrate", self._append_output)

    def _on_close(self, event):
        """Close the shell dialog."""
        if self.shell_process:
            self.shell_process.terminate()
            try:
                self.shell_process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.shell_process.kill()
        self.EndModal(wx.ID_OK)


class MainFrame(wx.Frame):
    """Main application window."""

    def __init__(self):
        super().__init__(
            parent=None,
            title="Django Server Manager",
            size=(700, 500),
        )

        self.server_manager = DjangoServerManager()
        self._init_ui()
        self.Centre()

    def _init_ui(self):
        """Initialize the user interface."""
        panel = wx.Panel(self)
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Project info display (read-only)
        info_sizer = wx.BoxSizer(wx.HORIZONTAL)
        info_label = wx.StaticText(panel, label="Django Project:")
        project_display = DJANGO_PROJECT_PATH if DJANGO_PROJECT_PATH else "Not found"
        self.project_label = wx.StaticText(panel, label=project_display)
        self.project_label.SetForegroundColour(wx.Colour(100, 100, 100))

        info_sizer.Add(info_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        info_sizer.Add(self.project_label, 1, wx.ALIGN_CENTER_VERTICAL)

        # Port selector
        port_sizer = wx.BoxSizer(wx.HORIZONTAL)
        port_label = wx.StaticText(panel, label="Port:")
        self.port_spin = wx.SpinCtrl(panel, value="8000", min=1024, max=65535)

        port_sizer.Add(port_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)
        port_sizer.Add(self.port_spin, 0)

        # Control buttons - Row 1
        btn_sizer1 = wx.BoxSizer(wx.HORIZONTAL)
        self.run_btn = wx.Button(panel, label="▶ Run Server")
        self.run_btn.SetBackgroundColour(wx.Colour(76, 175, 80))
        self.run_btn.SetForegroundColour(wx.WHITE)
        self.run_btn.Bind(wx.EVT_BUTTON, self._on_run)

        self.stop_btn = wx.Button(panel, label="⏹ Stop Server")
        self.stop_btn.SetBackgroundColour(wx.Colour(244, 67, 54))
        self.stop_btn.SetForegroundColour(wx.WHITE)
        self.stop_btn.Enable(False)
        self.stop_btn.Bind(wx.EVT_BUTTON, self._on_stop)

        self.open_browser_btn = wx.Button(panel, label="🌐 Open in Browser")
        self.open_browser_btn.Enable(False)
        self.open_browser_btn.Bind(wx.EVT_BUTTON, self._on_open_browser)

        btn_sizer1.Add(self.run_btn, 0, wx.RIGHT, 5)
        btn_sizer1.Add(self.stop_btn, 0, wx.RIGHT, 5)
        btn_sizer1.Add(self.open_browser_btn, 0)

        # Control buttons - Row 2 (Shell & Management)
        btn_sizer2 = wx.BoxSizer(wx.HORIZONTAL)
        
        self.shell_btn = wx.Button(panel, label="🐍 Django Shell")
        self.shell_btn.SetBackgroundColour(wx.Colour(33, 150, 243))
        self.shell_btn.SetForegroundColour(wx.WHITE)
        self.shell_btn.Bind(wx.EVT_BUTTON, self._on_shell)

        self.migrate_btn = wx.Button(panel, label="📦 Run Migrations")
        self.migrate_btn.SetBackgroundColour(wx.Colour(156, 39, 176))
        self.migrate_btn.SetForegroundColour(wx.WHITE)
        self.migrate_btn.Bind(wx.EVT_BUTTON, self._on_migrate)

        self.collectstatic_btn = wx.Button(panel, label="📁 Collect Static")
        self.collectstatic_btn.SetBackgroundColour(wx.Colour(255, 152, 0))
        self.collectstatic_btn.SetForegroundColour(wx.WHITE)
        self.collectstatic_btn.Bind(wx.EVT_BUTTON, self._on_collectstatic)

        btn_sizer2.Add(self.shell_btn, 0, wx.RIGHT, 5)
        btn_sizer2.Add(self.migrate_btn, 0, wx.RIGHT, 5)
        btn_sizer2.Add(self.collectstatic_btn, 0)

        # Status display
        status_label = wx.StaticText(panel, label="Status:")
        self.status_text = wx.StaticText(panel, label="Server stopped")
        self.status_text.SetForegroundColour(wx.Colour(100, 100, 100))

        # Log output
        log_label = wx.StaticText(panel, label="Server Output:")
        self.log_text = wx.TextCtrl(
            panel,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.HSCROLL,
        )
        self.log_text.SetBackgroundColour(wx.Colour(30, 30, 30))
        self.log_text.SetForegroundColour(wx.Colour(200, 200, 200))

        # Layout
        main_sizer.Add(info_sizer, 0, wx.EXPAND | wx.ALL, 10)
        main_sizer.Add(port_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        main_sizer.Add(btn_sizer1, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        main_sizer.Add(btn_sizer2, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        main_sizer.Add(status_label, 0, wx.LEFT | wx.RIGHT, 10)
        main_sizer.Add(self.status_text, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)
        main_sizer.Add(log_label, 0, wx.LEFT | wx.RIGHT, 10)
        main_sizer.Add(self.log_text, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(main_sizer)

        # Bind close event
        self.Bind(wx.EVT_CLOSE, self._on_close)

    def _on_run(self, event):
        """Handle run button click."""
        self.server_manager.port = self.port_spin.GetValue()

        self.log_text.Clear()
        self._log("Starting Django server...")

        if self.server_manager.start(log_callback=self._log):
            self.run_btn.Enable(False)
            self.stop_btn.Enable(True)
            self.open_browser_btn.Enable(True)
            
            # Show all access URLs
            urls = self.server_manager.get_urls()
            self.status_text.SetLabel(f"Server running at {urls['ip']}")
            self.status_text.SetForegroundColour(wx.Colour(76, 175, 80))
            
            # Log all access methods
            self._log("")
            self._log("=" * 50)
            self._log("🌐 Server is accessible at:")
            self._log(f"   IP Address: {urls['ip']}")
            if 'hostname' in urls:
                self._log(f"   Local Domain: {urls['hostname']}")
            self._log("")
            self._log("📱 Other devices on the same network can access via:")
            if 'hostname' in urls:
                self._log(f"   {urls['hostname']}")
            self._log(f"   {urls['ip']}")
            self._log("=" * 50)
            self._log("")

            # Delay browser opening to allow server startup
            wx.CallLater(2000, self._open_browser)
        else:
            self._log("Failed to start server.")

    def _on_stop(self, event):
        """Handle stop button click."""
        self._log("Stopping server...")
        self.server_manager.stop()
        self.run_btn.Enable(True)
        self.stop_btn.Enable(False)
        self.open_browser_btn.Enable(False)
        self.status_text.SetLabel("Server stopped")
        self.status_text.SetForegroundColour(wx.Colour(100, 100, 100))
        self._log("Server stopped.")

    def _on_open_browser(self, event):
        """Handle open browser button click."""
        self._open_browser()

    def _open_browser(self):
        """Open the browser to the server URL."""
        if self.server_manager.is_running:
            url = self.server_manager.get_url()
            webbrowser.open(url)
            self._log(f"Opened browser at {url}")

    def _on_shell(self, event):
        """Open Django shell dialog."""
        dlg = ShellDialog(self, self.server_manager)
        dlg.ShowModal()
        dlg.Destroy()

    def _on_migrate(self, event):
        """Run Django migrations."""
        self._log("\n--- Running migrations ---")
        self.server_manager.run_command("migrate", self._log)

    def _on_collectstatic(self, event):
        """Run Django collectstatic."""
        self._log("\n--- Collecting static files ---")
        self.server_manager.run_command("collectstatic --noinput", self._log)

    def _log(self, message):
        """Add a message to the log output."""
        self.log_text.AppendText(message + "\n")

    def _on_close(self, event):
        """Handle window close event."""
        if self.server_manager.is_running:
            dlg = wx.MessageDialog(
                self,
                "Server is still running. Stop it before closing?",
                "Confirm Exit",
                wx.YES_NO | wx.YES_DEFAULT | wx.ICON_QUESTION,
            )
            if dlg.ShowModal() == wx.ID_YES:
                self.server_manager.stop()
            dlg.Destroy()
        self.Destroy()


def main():
    """Main entry point."""
    app = wx.App()
    frame = MainFrame()
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
