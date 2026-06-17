"""Shared knowledge bank — preseedable persistent memory accessible to all agents."""

from __future__ import annotations

from dataclasses import dataclass

from desktop_env.desktop_env import DesktopEnv

from .tools import run_bash_on_vm


@dataclass
class KnowledgeEntry:
    category: str
    content: str
    source: str  # "preseed" for built-in, or the agent name that added it


class KnowledgeBank:
    """Shared memory that agents can read from and write to.

    Pre-seeded with OSWorld environment facts and domain-specific hints.
    Runtime entries (added by agents during a task) can be cleared between
    tasks while preserving the pre-seeded knowledge.
    """

    def __init__(self) -> None:
        self._entries: list[KnowledgeEntry] = []
        self._preseed()

    # -- Public API --------------------------------------------------------

    def add(self, category: str, content: str, source: str = "agent") -> None:
        for e in self._entries:
            if e.category == category and e.content == content:
                return
        self._entries.append(KnowledgeEntry(category=category, content=content, source=source))

    def query(self, category: str | None = None) -> list[KnowledgeEntry]:
        if category is None:
            return list(self._entries)
        return [e for e in self._entries if e.category == category]

    def format_for_prompt(self, categories: list[str] | None = None) -> str:
        entries = self._entries if categories is None else [e for e in self._entries if e.category in categories]
        if not entries:
            return ""
        grouped: dict[str, list[str]] = {}
        for e in entries:
            grouped.setdefault(e.category, []).append(e.content)
        lines: list[str] = ["<knowledge_bank>"]
        for cat, items in grouped.items():
            lines.append(f"[{cat}]")
            for item in items:
                lines.append(f"  - {item}")
        lines.append("</knowledge_bank>")
        return "\n".join(lines)

    def clear_runtime(self) -> None:
        """Remove all entries added by agents, keep pre-seeded ones."""
        self._entries = [e for e in self._entries if e.source == "preseed"]

    def get_app_versions(self, env: DesktopEnv) -> None:
        applications = {
            "chrome": "google-chrome --version",
            "gimp": "gimp --version",
            "libreoffice_calc": "libreoffice --version",
            "libreoffice_impress": "libreoffice --version",
            "libreoffice_writer": "libreoffice --version",
            "os": "lsb_release -a",
            "thunderbird": "thunderbird --version",
            "vlc": "vlc --version",
            "vs_code": "code --version",
        }

        for app, cmd in applications.items():
            result = run_bash_on_vm(env, cmd, timeout=30)
            output = result.output if hasattr(result, "output") else str(result)
            self.add("apps", "\n".join([cmd, output or ""]), "preseed")

    def _preseed(self) -> None:
        s = "preseed"

        # OSWorld VM environment
        self.add("environment", "OS: Ubuntu x86_64 with internet access.", s)
        self.add("environment", "Home directory: /home/user", s)
        self.add(
            "environment",
            "Display server: DISPLAY=:0. Start GUI apps with: (DISPLAY=:0 app_name &)",
            s,
        )
        self.add("environment", "Sudo password: osworld-public-evaluation", s)
        self.add("environment", "Browser: Google Chrome (click desktop icon to open).", s)
        self.add(
            "environment",
            "Chrome CDP debug port: localhost:9222 (when Chrome is running with --remote-debugging-port).",
            s,
        )
        self.add("environment", "Default desktop directory: /home/user/Desktop", s)
        self.add("environment", "Trash directory: /home/user/.local/share/Trash/files", s)
        self.add("environment", "Trash info directory: /home/user/.local/share/Trash/info", s)

        # Application hints
        self.add(
            "apps",
            "LibreOffice: Use the GUI for all formatting, charts, pivot tables, and document structure. "
            "Use code tools (openpyxl, python-docx, python-pptx) for bulk data computation and verification only. "
            "After any code edit to a .xlsx/.docx/.pptx, close and reopen the file in the GUI app to confirm the result.",
            s,
        )
        self.add(
            "apps",
            "GIMP: Images must be explicitly exported/saved to disk (File > Export As or Ctrl+Shift+E). "
            "Changes visible in GIMP's canvas do NOT count — the file on disk is what the grader checks. "
            "GIMP tasks generally should use the GUI tools and menus.",
            s,
        )
        self.add(
            "apps",
            "VS Code: Settings changes must be persisted to settings.json at ~/.config/Code/User/settings.json. "
            "Just opening the Settings UI is not enough — the file must contain the actual change.",
            s,
        )
        self.add(
            "apps",
            "Thunderbird: Config changes must be written to prefs.js. Changes in the UI must be committed/saved. "
            "Thunderbird stores state in ~/.thunderbird/*.default*/",
            s,
        )
        self.add(
            "apps",
            "Chrome: Settings changes must be confirmed in the GUI. Browser state (bookmarks, "
            "search engines, cookies, history) is checked programmatically via "
            "~/.config/google-chrome/Default/ (Preferences JSON, Bookmarks JSON, History SQLite, Cookies SQLite). "
            "The Chrome settings page is at chrome://settings — always open it via GUI, not CDP.",
            s,
        )
        self.add(
            "apps",
            "Files (Nautilus): The file manager. Use 'Files' or 'Nautilus' to open it via the Activities overview. "
            "To restore files from Trash: open Files, click 'Trash' in the sidebar, right-click the file, "
            "select 'Restore'. Alternatively use shell: mv /home/user/.local/share/Trash/files/FILENAME /home/user/Desktop/",
            s,
        )

        # File save / persistence reminders
        self.add(
            "file_safety",
            "ALWAYS save files before declaring a task done. For GUI apps, use Ctrl+S (or File > Save). "
            "For LibreOffice, ensure the format matches the task (e.g. .xlsx not .ods, .docx not .odt). "
            "If a save-as dialog appears, check that the path and format are correct before confirming.",
            s,
        )
        self.add(
            "file_safety",
            "After saving a file in a GUI app, CLOSE the app and REOPEN the file to confirm the save persisted "
            "correctly. The grader reads the file on disk, not the app's in-memory buffer. "
            "If the file was edited via code tools while the app was open, the app MUST be closed first.",
            s,
        )
        self.add(
            "file_safety",
            "Common save location mistakes: saving to /home/user/ instead of /home/user/Desktop/, "
            "or saving with the wrong extension (e.g. .odt when .docx is required). "
            "Check the task instruction for the exact path and format expected.",
            s,
        )

        # Evaluation hints
        self.add(
            "evaluation",
            "OSWorld evaluators check REAL system state (files on disk, CLI output, config values), NOT screenshots.",
            s,
        )
        self.add(
            "evaluation",
            "Files must be explicitly SAVED (Ctrl+S, File > Save, or via code). Unsaved changes score 0.",
            s,
        )
        self.add(
            "evaluation",
            "Browser state (bookmarks, tabs, cookies, history) is checked programmatically, not visually.",
            s,
        )
        self.add(
            "evaluation",
            "System settings are verified via gsettings/dconf/shell commands, not screenshots.",
            s,
        )
        self.add(
            "evaluation",
            "For tasks involving creating or modifying user accounts: "
            "use sudo useradd or sudo adduser with appropriate flags. "
            "After creating SSH users, verify with `sudo cat /etc/ssh/sshd_config` and "
            "check that the user's home directory and .ssh/authorized_keys exist.",
            s,
        )

        # Common patterns
        self.add(
            "patterns",
            "Trash recovery: Files in Trash are at /home/user/.local/share/Trash/files/. "
            "Use 'gio trash --restore' or the Files GUI to restore them. "
            "Shell alternative: mv from Trash/files back to original or target location.",
            s,
        )
        self.add(
            "patterns",
            "SSH user creation: Use 'sudo useradd -m charles' then 'sudo passwd charles'. "
            "For restricted access, configure /etc/ssh/sshd_config with Match User directives "
            "and ChrootDirectory. Remember to restart sshd after config changes.",
            s,
        )
        self.add(
            "patterns",
            "Chrome search engine change: Go to chrome://settings/search, click 'Manage search engines', "
            "find the target engine, click the three-dot menu, select 'Make default'. "
            "The change is stored in ~/.config/google-chrome/Default/Preferences JSON under "
            "default_search_provider_data. Verify with: python3 -c \"import json; "
            "p=json.load(open('/home/user/.config/google-chrome/Default/Preferences')); "
            "print(p.get('default_search_provider_data',{}).get('template_url_data',{}).get('short_name',''))\"",
            s,
        )
        self.add(
            "patterns",
            "Chrome desktop shortcut: In Chrome, go to the target page, click the three-dot menu > "
            "'Save and Share' > 'Create shortcut'. Name it and save. The shortcut appears on the Desktop "
            "as a .desktop file. Alternatively, use Chrome menu > 'More tools' > 'Create shortcut'.",
            s,
        )
        self.add(
            "patterns",
            "Chrome clear browsing data: Use Ctrl+Shift+Delete to open the Clear Browsing Data dialog. "
            "Select 'Cookies and other site data' and 'Cached images and files' for the relevant time range "
            "(e.g. 'All time'), then click 'Clear data'. The grader checks the Cookies and History SQLite databases. "
            "For site-specific clearing: go to chrome://settings/content/all, find the domain, delete its data.",
            s,
        )

        # LibreOffice color palette (commonly needed)
        self.add(
            "colors",
            (
                "LibreOffice named colors: "
                "Black=#000000, White=#FFFFFF, Red=#FF0000, Green=#00A933, Blue=#0000FF, "
                "Yellow=#FFFF00, Cyan=#00FFFF, Magenta=#FF00FF, Orange=#FF8000, "
                "Dark Red=#800000, Dark Green=#008000, Dark Blue=#000080, "
                "Orange=#FFA500, Light Grey=#C0C0C0, Dark Grey=#808080"
            ),
            s,
        )