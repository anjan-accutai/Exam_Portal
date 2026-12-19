import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox
import urllib.request
import webbrowser
import uvicorn

try:
    import winreg
except ImportError:
    winreg = None

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app import create_app
from config import get_app_data_dir, get_frontend_dist_dir
from db import (
    backup_sqlite_db,
    get_connection,
    init_db,
    is_postgres_dsn,
    migrate_sqlite_to_postgres,
    restore_sqlite_db,
)

APP_DISPLAY_NAME = "Accutai Exam Portal"
EXE_NAME = "AccutaiExamPortal.exe"
RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "AccutaiExamPortal"


def _redirect_null_streams(log_dir: str) -> None:
    """Prevent crashes in --windowed PyInstaller builds where stdout/stderr are None."""
    os.makedirs(log_dir, exist_ok=True)
    log_path = os.path.join(log_dir, "server.log")
    if sys.stdout is None:
        sys.stdout = open(log_path, "a", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(log_path, "a", encoding="utf-8")


def _settings_path(data_dir: str) -> str:
    return os.path.join(data_dir, "portal_settings.json")


def load_or_create_settings(data_dir: str) -> dict:
    """Load persisted launcher settings or initialize secure defaults."""
    os.makedirs(data_dir, exist_ok=True)
    path = _settings_path(data_dir)
    defaults = {
        "secret_key": secrets.token_urlsafe(32),
        "admin_passcode": os.environ.get("EXAM_PORTAL_ADMIN_PASSCODE", "admin123"),
        "port": int(os.environ.get("EXAM_PORTAL_PORT", "8000")),
        "database_url": os.environ.get("EXAM_PORTAL_DB_URL", ""),
    }
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for k in ("secret_key", "admin_passcode", "port"):
                    if k in loaded and loaded[k]:
                        defaults[k] = loaded[k]
                if "database_url" in loaded and isinstance(loaded["database_url"], str):
                    defaults["database_url"] = os.environ.get("EXAM_PORTAL_DB_URL") or loaded["database_url"]
        except Exception:
            pass
    save_settings(data_dir, defaults)
    return defaults


def save_settings(data_dir: str, settings: dict) -> None:
    os.makedirs(data_dir, exist_ok=True)
    with open(_settings_path(data_dir), "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)


def resolve_db_target(data_dir: str, settings: dict) -> str:
    db_url = (settings.get("database_url") or "").strip()
    if is_postgres_dsn(db_url):
        return db_url
    return os.path.join(data_dir, "exam_portal.db")


def detect_lan_ip() -> str:
    """Detect this machine's primary LAN IPv4 address for sharing with student/admin PCs."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(0.5)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


def _is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _is_our_server_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/config", timeout=1.5) as resp:
            return resp.status == 200 and b"exam_title" in resp.read()
    except Exception:
        return False


def _create_shortcut(link_path: str, target_path: str, working_dir: str) -> bool:
    """Create a Windows .lnk shortcut via WScript.Shell."""
    try:
        os.makedirs(os.path.dirname(link_path), exist_ok=True)
        esc_link = link_path.replace("'", "''")
        esc_target = target_path.replace("'", "''")
        esc_dir = working_dir.replace("'", "''")
        ps_cmd = (
            "$ws = New-Object -ComObject WScript.Shell; "
            f"$s = $ws.CreateShortcut('{esc_link}'); "
            f"$s.TargetPath = '{esc_target}'; "
            f"$s.WorkingDirectory = '{esc_dir}'; "
            f"$s.IconLocation = '{esc_target},0'; "
            "$s.Save()"
        )
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd],
            capture_output=True,
            timeout=10,
            creationflags=creationflags,
        )
        return res.returncode == 0 and os.path.isfile(link_path)
    except Exception:
        return False


def ensure_self_installed(data_dir: str) -> tuple[str, bool]:
    """
    When running as a frozen single-file EXE, install into AppData and create
    Desktop + Start Menu shortcuts so the user can always reopen it after reboot.
    """
    if not getattr(sys, "frozen", False):
        return os.path.abspath(__file__), False

    installed_exe = os.path.join(data_dir, EXE_NAME)
    current_exe = os.path.abspath(sys.executable)
    newly_installed = False

    if os.path.normcase(current_exe) != os.path.normcase(os.path.abspath(installed_exe)):
        try:
            shutil.copy2(current_exe, installed_exe)
            newly_installed = True
        except Exception:
            installed_exe = current_exe

    desktop_dir = os.path.join(os.path.expanduser("~"), "Desktop")
    start_menu_dir = os.path.join(
        os.environ.get("APPDATA", os.path.expanduser("~")),
        "Microsoft",
        "Windows",
        "Start Menu",
        "Programs",
    )
    desktop_lnk = os.path.join(desktop_dir, f"{APP_DISPLAY_NAME}.lnk")
    start_lnk = os.path.join(start_menu_dir, f"{APP_DISPLAY_NAME}.lnk")

    if newly_installed or not os.path.isfile(desktop_lnk):
        _create_shortcut(desktop_lnk, installed_exe, data_dir)
    if newly_installed or not os.path.isfile(start_lnk):
        _create_shortcut(start_lnk, installed_exe, data_dir)

    return installed_exe, newly_installed


def is_autostart_enabled() -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, RUN_VALUE_NAME)
            return True
    except OSError:
        return False


def set_autostart(enabled: bool, target_exe: str) -> bool:
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, RUN_VALUE_NAME, 0, winreg.REG_SZ, f'"{target_exe}"')
            else:
                try:
                    winreg.DeleteValue(key, RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False


class EmbeddedServer:
    """Runs FastAPI + Uvicorn cleanly on a background thread."""

    def __init__(self, application, host: str, port: int):
        self.application = application
        self.host = host
        self.port = port
        self.error = None
        self.config = uvicorn.Config(
            application,
            host=host,
            port=port,
            log_config=None,
            access_log=False,
        )
        self.server = uvicorn.Server(self.config)
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        try:
            self.server.run()
        except BaseException as exc:
            self.error = str(exc)

    def start(self, wait_seconds: float = 4.0) -> bool:
        self.thread.start()
        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if self.error:
                return False
            if self.server.started or _is_port_open(self.port):
                return True
            time.sleep(0.08)
        return _is_port_open(self.port)

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=3.0)


def _start_app_server(data_dir: str, settings: dict, port: int):
    db_target = resolve_db_target(data_dir, settings)
    init_db(db_target)
    application = create_app(
        db_path=db_target,
        admin_passcode=settings["admin_passcode"],
        secret_key=settings["secret_key"],
        seed_data=False,
    )
    server = EmbeddedServer(application, host="0.0.0.0", port=port)
    started = server.start(wait_seconds=5.0)
    return application, server, started, db_target


def run_desktop_gui() -> None:
    data_dir = get_app_data_dir()
    _redirect_null_streams(data_dir)
    settings = load_or_create_settings(data_dir)
    port = int(settings.get("port", 8000))
    local_admin_url = f"http://127.0.0.1:{port}/admin"

    installed_exe, newly_installed = ensure_self_installed(data_dir)

    if _is_port_open(port):
        if _is_our_server_running(port):
            webbrowser.open(local_admin_url)
            return
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Port Already In Use",
            f"Port {port} is already being used by another program on this PC.\n\n"
            "Close the other program or change the port in portal_settings.json.",
        )
        root.destroy()
        return

    frontend_dir = get_frontend_dist_dir()
    if not os.path.isdir(frontend_dir):
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Missing Frontend Build",
            f"Compiled frontend files were not found at:\n{frontend_dir}\n\n"
            "Run 'npm --prefix frontend run build' before packaging or launching.",
        )
        root.destroy()
        return

    try:
        application, server, started, active_db_target = _start_app_server(
            data_dir, settings, port
        )
    except Exception as exc:
        # Fall back to local SQLite if saved PostgreSQL server is temporarily unreachable
        fallback_err = str(exc)
        settings["database_url"] = ""
        application, server, started, active_db_target = _start_app_server(
            data_dir, settings, port
        )
        messagebox.showwarning(
            "Database Fallback",
            f"Could not connect to configured PostgreSQL database:\n{fallback_err}\n\n"
            "Started using local SQLite database instead. Check Database Settings below.",
        )

    state_holder = {
        "app": application,
        "server": server,
        "db_target": active_db_target,
    }

    root = tk.Tk()
    root.title(f"{APP_DISPLAY_NAME} — Server Control")
    root.geometry("610x625")
    root.resizable(False, False)
    root.configure(bg="#f4f6f9")

    container = tk.Frame(root, bg="#f4f6f9", padx=20, pady=14)
    container.pack(fill="both", expand=True)

    tk.Label(
        container,
        text=APP_DISPLAY_NAME,
        font=("Segoe UI", 16, "bold"),
        fg="#1e3a5f",
        bg="#f4f6f9",
    ).pack(anchor="w")

    status_var = tk.StringVar(
        value=(
            f"● Server Running on Network (0.0.0.0:{port})"
            if started
            else f"● Server Failed to Start: {server.error or 'Port blocked'}"
        )
    )
    status_label = tk.Label(
        container,
        textvariable=status_var,
        font=("Segoe UI", 10, "bold"),
        fg="#15803d" if started else "#b91c1c",
        bg="#f4f6f9",
        pady=2,
    )
    status_label.pack(anchor="w")

    if getattr(sys, "frozen", False):
        install_note = (
            "✓ Installed on this PC — Desktop & Start Menu shortcuts created!"
            if newly_installed
            else "✓ Installed app ready — open anytime from Desktop or Start Menu."
        )
        tk.Label(
            container,
            text=install_note,
            font=("Segoe UI", 9),
            fg="#1e40af",
            bg="#f4f6f9",
        ).pack(anchor="w", pady=(0, 4))

    # Shareable LAN URLs Card (Student + Admin)
    url_card = tk.LabelFrame(
        container,
        text=" Network URLs (Share on Same Wi-Fi / LAN) ",
        font=("Segoe UI", 9, "bold"),
        fg="#1e3a5f",
        bg="#ffffff",
        padx=12,
        pady=8,
    )
    url_card.pack(fill="x", pady=(6, 6))

    lan_ip = detect_lan_ip()
    student_url_var = tk.StringVar(value=f"http://{lan_ip}:{port}/")
    admin_lan_url_var = tk.StringVar(value=f"http://{lan_ip}:{port}/admin")
    copy_feedback = tk.StringVar(value="")

    def copy_text(val: str, label: str) -> None:
        root.clipboard_clear()
        root.clipboard_append(val)
        copy_feedback.set(f"{label} copied!")
        root.after(2000, lambda: copy_feedback.set(""))

    def refresh_ip() -> None:
        ip = detect_lan_ip()
        student_url_var.set(f"http://{ip}:{port}/")
        admin_lan_url_var.set(f"http://{ip}:{port}/admin")
        copy_feedback.set("IP refreshed!")
        root.after(2000, lambda: copy_feedback.set(""))

    # Row 1: Student URL
    stu_row = tk.Frame(url_card, bg="#ffffff")
    stu_row.pack(fill="x", pady=(0, 6))
    tk.Label(
        stu_row,
        text="Student URL:",
        width=11,
        anchor="w",
        font=("Segoe UI", 9, "bold"),
        bg="#ffffff",
        fg="#334155",
    ).pack(side="left")
    tk.Entry(
        stu_row,
        textvariable=student_url_var,
        font=("Consolas", 10, "bold"),
        state="readonly",
        readonlybackground="#f8fafc",
        fg="#0f172a",
        relief="solid",
        bd=1,
    ).pack(side="left", fill="x", expand=True, ipady=3)
    tk.Button(
        stu_row,
        text="Copy",
        command=lambda: copy_text(student_url_var.get(), "Student URL"),
        bg="#2563eb",
        fg="#ffffff",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=10,
        pady=3,
        cursor="hand2",
    ).pack(side="left", padx=(6, 0))

    # Row 2: Admin URL for other Admin PCs on Wi-Fi
    adm_row = tk.Frame(url_card, bg="#ffffff")
    adm_row.pack(fill="x")
    tk.Label(
        adm_row,
        text="Admin URL:",
        width=11,
        anchor="w",
        font=("Segoe UI", 9, "bold"),
        bg="#ffffff",
        fg="#334155",
    ).pack(side="left")
    tk.Entry(
        adm_row,
        textvariable=admin_lan_url_var,
        font=("Consolas", 10, "bold"),
        state="readonly",
        readonlybackground="#f8fafc",
        fg="#0f172a",
        relief="solid",
        bd=1,
    ).pack(side="left", fill="x", expand=True, ipady=3)
    tk.Button(
        adm_row,
        text="Copy",
        command=lambda: copy_text(admin_lan_url_var.get(), "Admin URL"),
        bg="#1e3a5f",
        fg="#ffffff",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=10,
        pady=3,
        cursor="hand2",
    ).pack(side="left", padx=(6, 4))
    tk.Button(
        adm_row,
        text="Refresh IP",
        command=refresh_ip,
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Segoe UI", 8),
        relief="flat",
        padx=8,
        pady=3,
        cursor="hand2",
    ).pack(side="left")

    tk.Label(
        url_card,
        textvariable=copy_feedback,
        font=("Segoe UI", 8, "bold"),
        fg="#15803d",
        bg="#ffffff",
    ).pack(anchor="w", pady=(3, 0))

    # Shared Database Settings Card (Local SQLite vs Shared PostgreSQL)
    db_card = tk.LabelFrame(
        container,
        text=" Database Mode (Multi-Admin Shared Network Support) ",
        font=("Segoe UI", 9, "bold"),
        fg="#1e3a5f",
        bg="#ffffff",
        padx=12,
        pady=8,
    )
    db_card.pack(fill="x", pady=6)

    db_mode_var = tk.StringVar(
        value="postgres" if is_postgres_dsn(settings.get("database_url", "")) else "sqlite"
    )
    pg_url_var = tk.StringVar(
        value=settings.get("database_url")
        or "postgresql://postgres:password@192.168.1.10:5432/exam_portal"
    )
    db_feedback = tk.StringVar(
        value=(
            "Active: Shared PostgreSQL Network Database"
            if db_mode_var.get() == "postgres"
            else f"Active: Local SQLite ({os.path.join(data_dir, 'exam_portal.db')})"
        )
    )

    mode_row = tk.Frame(db_card, bg="#ffffff")
    mode_row.pack(fill="x")
    tk.Radiobutton(
        mode_row,
        text="Local Database (SQLite — single server PC)",
        variable=db_mode_var,
        value="sqlite",
        bg="#ffffff",
        activebackground="#ffffff",
        font=("Segoe UI", 9),
    ).pack(side="left", padx=(0, 12))
    tk.Radiobutton(
        mode_row,
        text="Shared Network Database (PostgreSQL)",
        variable=db_mode_var,
        value="postgres",
        bg="#ffffff",
        activebackground="#ffffff",
        font=("Segoe UI", 9),
    ).pack(side="left")

    pg_row = tk.Frame(db_card, bg="#ffffff")
    pg_row.pack(fill="x", pady=(6, 4))
    tk.Label(
        pg_row,
        text="PostgreSQL URL:",
        font=("Segoe UI", 8, "bold"),
        bg="#ffffff",
        fg="#334155",
    ).pack(side="left")
    pg_entry = tk.Entry(
        pg_row,
        textvariable=pg_url_var,
        font=("Consolas", 9),
        relief="solid",
        bd=1,
    )
    pg_entry.pack(side="left", fill="x", expand=True, padx=6, ipady=2)

    db_btn_row = tk.Frame(db_card, bg="#ffffff")
    db_btn_row.pack(fill="x")

    def toggle_pg_entry_state(*_args) -> None:
        pg_entry.configure(
            state="normal" if db_mode_var.get() == "postgres" else "disabled"
        )

    db_mode_var.trace_add("write", toggle_pg_entry_state)
    toggle_pg_entry_state()

    def test_pg_connection() -> None:
        dsn = pg_url_var.get().strip()
        if not is_postgres_dsn(dsn):
            messagebox.showwarning(
                "Invalid URL",
                "PostgreSQL URL must start with postgresql:// or postgres://",
            )
            return
        try:
            conn = get_connection(dsn)
            conn.execute("SELECT 1").fetchone()
            conn.close()
            db_feedback.set("✓ PostgreSQL connection succeeded!")
        except Exception as exc:
            messagebox.showerror("Connection Failed", str(exc))

    def apply_db_settings() -> None:
        mode = db_mode_var.get()
        next_url = pg_url_var.get().strip() if mode == "postgres" else ""
        if mode == "postgres":
            if not is_postgres_dsn(next_url):
                messagebox.showwarning(
                    "Invalid URL",
                    "PostgreSQL URL must start with postgresql:// or postgres://",
                )
                return
            try:
                conn = get_connection(next_url)
                conn.execute("SELECT 1").fetchone()
                conn.close()
            except Exception as exc:
                messagebox.showerror("PostgreSQL Connection Failed", str(exc))
                return

        settings["database_url"] = next_url
        save_settings(data_dir, settings)
        state_holder["server"].stop()
        try:
            new_app, new_srv, new_ok, new_target = _start_app_server(
                data_dir, settings, port
            )
            state_holder["app"] = new_app
            state_holder["server"] = new_srv
            state_holder["db_target"] = new_target
            status_var.set(
                f"● Server Running on Network (0.0.0.0:{port})"
                if new_ok
                else f"● Server Failed: {new_srv.error or 'Port blocked'}"
            )
            status_label.configure(fg="#15803d" if new_ok else "#b91c1c")
            db_feedback.set(
                "✓ Switched to Shared PostgreSQL Database!"
                if mode == "postgres"
                else f"✓ Switched to Local SQLite ({new_target})"
            )
        except Exception as exc:
            messagebox.showerror("Server Restart Failed", str(exc))

    def copy_local_to_pg() -> None:
        dsn = pg_url_var.get().strip()
        local_db = os.path.join(data_dir, "exam_portal.db")
        if not is_postgres_dsn(dsn):
            messagebox.showwarning(
                "Invalid URL",
                "Enter a valid PostgreSQL URL (postgresql://...) first.",
            )
            return
        if not os.path.isfile(local_db):
            messagebox.showinfo(
                "No Local Data", "No local SQLite database file exists yet to copy."
            )
            return
        try:
            counts = migrate_sqlite_to_postgres(local_db, dsn)
            db_feedback.set(
                f"✓ Copied to PostgreSQL: {counts['students']} students, "
                f"{counts['questions']} questions, {counts['exam_attempts']} attempts."
            )
        except Exception as exc:
            messagebox.showerror("Migration Failed", str(exc))

    def backup_data() -> None:
        local_db = os.path.join(data_dir, "exam_portal.db")
        if not os.path.isfile(local_db):
            messagebox.showinfo("No Local Data", "No local database file found yet.")
            return
        dest = filedialog.asksaveasfilename(
            title="Save Exam Portal Database Backup",
            defaultextension=".db",
            initialfile="exam_portal_backup.db",
            filetypes=[("SQLite Database", "*.db"), ("All Files", "*.*")],
        )
        if not dest:
            return
        try:
            backup_sqlite_db(local_db, dest)
            db_feedback.set(f"✓ Backup saved to {os.path.basename(dest)}")
        except Exception as exc:
            messagebox.showerror("Backup Failed", str(exc))

    def restore_data() -> None:
        src = filedialog.askopenfilename(
            title="Select Exam Portal Database Backup to Restore",
            filetypes=[("SQLite Database", "*.db"), ("All Files", "*.*")],
        )
        if not src:
            return
        if not messagebox.askyesno(
            "Confirm Restore",
            "Restoring a backup replaces the current local SQLite database.\n"
            "Continue?",
        ):
            return
        local_db = os.path.join(data_dir, "exam_portal.db")
        state_holder["server"].stop()
        try:
            restore_sqlite_db(src, local_db)
            settings["database_url"] = ""
            db_mode_var.set("sqlite")
            save_settings(data_dir, settings)
            new_app, new_srv, new_ok, new_target = _start_app_server(
                data_dir, settings, port
            )
            state_holder["app"] = new_app
            state_holder["server"] = new_srv
            state_holder["db_target"] = new_target
            status_var.set(
                f"● Server Running on Network (0.0.0.0:{port})"
                if new_ok
                else f"● Server Failed: {new_srv.error or 'Port blocked'}"
            )
            status_label.configure(fg="#15803d" if new_ok else "#b91c1c")
            db_feedback.set(f"✓ Restored backup from {os.path.basename(src)}")
        except Exception as exc:
            messagebox.showerror("Restore Failed", str(exc))
            _new_app, new_srv, _new_ok, _new_target = _start_app_server(
                data_dir, settings, port
            )
            state_holder["server"] = new_srv

    tk.Button(
        db_btn_row,
        text="Test PG",
        command=test_pg_connection,
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Segoe UI", 8),
        relief="flat",
        padx=8,
        pady=3,
        cursor="hand2",
    ).pack(side="left")

    tk.Button(
        db_btn_row,
        text="Save & Apply",
        command=apply_db_settings,
        bg="#2563eb",
        fg="#ffffff",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        padx=9,
        pady=3,
        cursor="hand2",
    ).pack(side="left", padx=5)

    tk.Button(
        db_btn_row,
        text="Copy Local → PG",
        command=copy_local_to_pg,
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Segoe UI", 8),
        relief="flat",
        padx=8,
        pady=3,
        cursor="hand2",
    ).pack(side="left")

    tk.Button(
        db_btn_row,
        text="Restore",
        command=restore_data,
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Segoe UI", 8),
        relief="flat",
        padx=8,
        pady=3,
        cursor="hand2",
    ).pack(side="right", padx=(4, 0))

    tk.Button(
        db_btn_row,
        text="Backup",
        command=backup_data,
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Segoe UI", 8),
        relief="flat",
        padx=8,
        pady=3,
        cursor="hand2",
    ).pack(side="right")

    tk.Label(
        db_card,
        textvariable=db_feedback,
        font=("Segoe UI", 8),
        fg="#475569",
        bg="#ffffff",
    ).pack(anchor="w", pady=(4, 0))

    # Admin Portal Control Card
    admin_card = tk.LabelFrame(
        container,
        text=" Admin Control & Settings ",
        font=("Segoe UI", 9, "bold"),
        fg="#1e3a5f",
        bg="#ffffff",
        padx=12,
        pady=8,
    )
    admin_card.pack(fill="x", pady=6)

    admin_btn_row = tk.Frame(admin_card, bg="#ffffff")
    admin_btn_row.pack(fill="x", pady=(0, 8))

    tk.Button(
        admin_btn_row,
        text="Open Admin Portal in Browser",
        command=lambda: webbrowser.open(local_admin_url),
        bg="#1e3a5f",
        fg="#ffffff",
        font=("Segoe UI", 10, "bold"),
        relief="flat",
        padx=14,
        pady=5,
        cursor="hand2",
    ).pack(side="left")

    tk.Button(
        admin_btn_row,
        text="Open Data Folder",
        command=lambda: os.startfile(data_dir),
        bg="#e2e8f0",
        fg="#0f172a",
        font=("Segoe UI", 9),
        relief="flat",
        padx=10,
        pady=5,
        cursor="hand2",
    ).pack(side="right")

    pass_row = tk.Frame(admin_card, bg="#ffffff")
    pass_row.pack(fill="x", pady=(0, 6))
    tk.Label(
        pass_row,
        text="Shared Admin Passcode:",
        font=("Segoe UI", 9, "bold"),
        bg="#ffffff",
        fg="#334155",
    ).pack(side="left")

    pass_var = tk.StringVar(value=settings["admin_passcode"])
    tk.Entry(
        pass_row,
        textvariable=pass_var,
        font=("Consolas", 10),
        width=18,
        relief="solid",
        bd=1,
    ).pack(side="left", padx=8, ipady=2)

    pass_msg = tk.StringVar(value="")

    def update_passcode() -> None:
        new_pass = pass_var.get().strip()
        if len(new_pass) < 4:
            messagebox.showwarning(
                "Invalid Passcode", "Passcode must be at least 4 characters."
            )
            return
        settings["admin_passcode"] = new_pass
        save_settings(data_dir, settings)
        state_holder["app"].state.admin_passcode = new_pass
        pass_msg.set("Saved!")
        root.after(2000, lambda: pass_msg.set(""))

    tk.Button(
        pass_row,
        text="Save Passcode",
        command=update_passcode,
        bg="#2563eb",
        fg="#ffffff",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=10,
        pady=3,
        cursor="hand2",
    ).pack(side="left")

    tk.Label(
        pass_row,
        textvariable=pass_msg,
        font=("Segoe UI", 8, "bold"),
        fg="#15803d",
        bg="#ffffff",
    ).pack(side="left", padx=6)

    if getattr(sys, "frozen", False) and winreg is not None:
        autostart_var = tk.BooleanVar(value=is_autostart_enabled())

        def toggle_autostart() -> None:
            ok = set_autostart(autostart_var.get(), installed_exe)
            if not ok:
                autostart_var.set(is_autostart_enabled())
                messagebox.showerror("Error", "Could not update Windows startup setting.")

        tk.Checkbutton(
            admin_card,
            text="Start automatically when Windows turns on (recommended for server PC)",
            variable=autostart_var,
            command=toggle_autostart,
            bg="#ffffff",
            fg="#334155",
            font=("Segoe UI", 9),
            activebackground="#ffffff",
            cursor="hand2",
        ).pack(anchor="w")

    tk.Label(
        container,
        text="Other Admins on the same Wi-Fi can open the Admin URL in Chrome/Edge, or run their own EXE pointing to the same PostgreSQL URL.",
        font=("Segoe UI", 8),
        fg="#475569",
        bg="#f4f6f9",
        justify="left",
    ).pack(anchor="w", pady=(4, 6))

    def on_exit() -> None:
        state_holder["server"].stop()
        root.destroy()

    tk.Button(
        container,
        text="Stop Server & Exit",
        command=on_exit,
        bg="#b91c1c",
        fg="#ffffff",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        padx=14,
        pady=5,
        cursor="hand2",
    ).pack(anchor="e")

    root.protocol("WM_DELETE_WINDOW", on_exit)
    if started:
        root.after(400, lambda: webbrowser.open(local_admin_url))
    root.mainloop()


if __name__ == "__main__":
    if "--headless" in sys.argv:
        data_dir = get_app_data_dir()
        settings = load_or_create_settings(data_dir)
        db_target = resolve_db_target(data_dir, settings)
        init_db(db_target)
        application = create_app(
            db_path=db_target,
            admin_passcode=settings["admin_passcode"],
            secret_key=settings["secret_key"],
            seed_data=False,
        )
        uvicorn.run(
            application,
            host="0.0.0.0",
            port=int(settings.get("port", 8000)),
            log_config=None,
        )
    else:
        run_desktop_gui()
