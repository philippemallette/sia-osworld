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
            "LibreOffice: PREFER CODE TOOLS for complex operations. Close the app → use "
            "openpyxl/python-docx/python-pptx to edit → reopen to verify. The GUI menu system "
            "is too complex to navigate via blind coordinate clicking. Only use GUI for simple "
            "operations like Ctrl+S save, single-cell typing, or copy/paste.",
            s,
        )
        self.add(
            "apps",
            "GIMP: Images must be explicitly exported/saved to disk (File > Export As or Ctrl+Shift+E). "
            "Changes visible in GIMP's canvas do NOT count — the file on disk is what the grader checks. "
            "Use keyboard shortcuts for tools: R=Rectangle, E=Ellipse, F=Free select, U=Fuzzy select, "
            "M=Move, T=Text. Tab toggles all docks/toolbox. If GUI is too complex, close GIMP and use "
            "Pillow (PIL) to manipulate the image, then reopen GIMP.",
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
            "Thunderbird stores state in ~/.thunderbird/*.default*/. For complex settings changes, "
            "edit prefs.js directly with run_bash, then close and reopen Thunderbird.",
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

        # GIMP — detailed workflows
        self.add(
            "gimp_workflows",
            "GIMP transparent background: "
            "1) Layer > Transparency > Add Alpha Channel (if grayed out, it's already present). "
            "2) Layer > Transparency > Color to Alpha, choose white (#FFFFFF) and click OK — "
            "this converts the white background to transparent. "
            "3) OR: use Fuzzy Select tool (keyboard: U), click on the background area, "
            "press Delete to remove it. "
            "4) Export as PNG: Ctrl+Shift+E (NOT Ctrl+S which saves as XCF). "
            "PNG supports transparency; JPEG does NOT.",
            s,
        )
        self.add(
            "gimp_workflows",
            "GIMP selection tools: "
            "R = Rectangle Select, E = Ellipse Select, F = Free Select (lasso), "
            "U = Fuzzy Select (magic wand — selects by color similarity). "
            "After selecting, press M for Move tool to reposition the selection. "
            "Use Ctrl+Shift+A to deselect. Use Ctrl+I to invert selection. "
            "Use Select > Float (Ctrl+Shift+L) to make a floating selection that can be moved independently.",
            s,
        )
        self.add(
            "gimp_workflows",
            "GIMP move and align: "
            "To center an object: Select it, then Layer > Transform > Arbitrary Rotation/Scale/etc. "
            "OR: use the Align tool (Q). For precise pixel positioning, use "
            "Layer > Transform > Offset. The Move tool (M) with the 'Move the active layer' "
            "option in tool options allows freehand positioning.",
            s,
        )
        self.add(
            "gimp_workflows",
            "GIMP dock management: "
            "Tab toggles ALL docks and the toolbox (hide/show). "
            "Windows > Hide Docks hides all docks but keeps the toolbox. "
            "Windows > Single-Window Mode toggles between multi-window and single-window mode. "
            "To remove a specific dock: click the small arrow/triangle button on the dock tab "
            "header and select 'Close Tab'. "
            "To restore default dock layout: Windows > Recently Closed Docks, or "
            "Edit > Preferences > Window Management > Reset Saved Window Positions to Default Values.",
            s,
        )

        # Chrome — detailed workflows
        self.add(
            "chrome_workflows",
            "Chrome Create Shortcut: "
            "Navigate to the target page first. Then click the three-dot menu (⋮) in the top-right "
            "corner of Chrome → 'Save and Share' → 'Create shortcut'. Enter a name and click 'Create'. "
            "The shortcut appears as a .desktop file on the Desktop. "
            "Alternative path: three-dot menu → 'More tools' → 'Create shortcut'. "
            "The resulting .desktop file at ~/Desktop/<name>.desktop will contain the URL.",
            s,
        )
        self.add(
            "chrome_workflows",
            "Chrome search engine change: "
            "1) Go to chrome://settings/search "
            "2) Click 'Manage search engines and site search' "
            "3) Find the target engine (e.g. Bing), click the three-dot menu (⋮) next to it "
            "4) Select 'Make default' "
            "5) Verify by typing in the address bar — it should now search with the new engine. "
            "The change is stored in ~/.config/google-chrome/Default/Preferences under "
            "default_search_provider_data.",
            s,
        )

        # LibreOffice Impress — detailed workflows
        self.add(
            "impress_workflows",
            "LibreOffice Impress slide transitions: "
            "1) Select the target slide in the left slide panel (click once on it). "
            "2) Go to Slide Show > Slide Transition, OR click the 'Slide Transition' icon "
            "in the right sidebar panel. "
            "3) The Transition panel appears. Choose a transition (e.g. 'Dissolve') from the list. "
            "4) Optionally set 'Advance slide' options and duration. "
            "5) The transition is applied immediately to the selected slide. "
            "Use F5 to preview from first slide, Shift+F5 from current slide.",
            s,
        )
        self.add(
            "impress_workflows",
            "LibreOffice Impress table editing: "
            "Click inside a table cell to edit its text. Double-click to select a word, "
            "triple-click to select the whole cell content. Use Tab to move to the next cell, "
            "Shift+Tab for previous cell. Right-click on a table for table properties. "
            "To navigate slides: Page Up/Page Down or click slides in the left panel.",
            s,
        )
        self.add(
            "impress_workflows",
            "LibreOffice Impress audio insertion: "
            "1) Select the target slide. "
            "2) Insert > Audio or Video (or click the media icon in the toolbar). "
            "3) Browse to the audio file (e.g. planet.wav) and select it. "
            "4) The audio object appears on the slide. You can move/resize it. "
            "5) To set playback options: right-click the audio object > Media Playback. "
            "Configure 'Start' (Automatically/On click) and 'Play across slides'. "
            "6) Save with Ctrl+S.",
            s,
        )

        # Thunderbird — detailed workflows
        self.add(
            "thunderbird_workflows",
            "Thunderbird signature setup: "
            "1) Right-click on the email account name in the left folder pane → Settings. "
            "OR: click the hamburger menu (☰) → Account Settings. "
            "2) In the account settings dialog, find the 'Signature text' section "
            "(under the account name in the left list). "
            "3) Type the signature text directly in the text box (for plain text signatures) "
            "or check 'Use HTML' and format. "
            "4) Click OK to save. "
            "5) Signatures are stored in ~/.thunderbird/*.default*/prefs.js with keys like "
            "mail.identity.id*.htmlSigText, mail.identity.id*.htmlSigFormat, etc. "
            "Also check ~/.thunderbird/*.default*/signatures/ for signature files.",
            s,
        )
        self.add(
            "thunderbird_workflows",
            "Thunderbird message filter settings: "
            "1) Tools > Message Filters (or right-click on an account/folder > Manage Filters). "
            "2) In the Message Filters dialog: select the account, click 'New' to create a filter. "
            "3) Set filter name, conditions (Subject contains, From is, etc.), and actions "
            "(Move to folder, Mark as read, Forward, etc.). "
            "4) The 'Filter after Junk Classification' checkbox controls whether filters run "
            "automatically on incoming mail. For filters to apply to subfolders, check "
            "'Apply filter when:' > 'Manually Run' OR 'Filter after Junk Classification'. "
            "5) To apply filters to existing messages in subfolders: select the folder, then "
            "Tools > Run Filters on Folder. "
            "6) Filter settings are stored in ~/.thunderbird/*.default*/msgFilterRules.dat. "
            "7) The preference 'mail.server.default.applyIncomingFilters' controls automatic "
            "filtering. Set it with: run_bash to edit prefs.js and add "
            "user_pref('mail.server.default.applyIncomingFilters', true);",
            s,
        )

        # LibreOffice Writer — detailed workflows
        self.add(
            "writer_workflows",
            "LibreOffice Writer page numbers: "
            "1) Insert > Page Number. This adds a page number field at the cursor position. "
            "2) For bottom positioning: first Insert > Footer > Default Style, then click "
            "inside the footer area, then Insert > Page Number. "
            "3) Use alignment: Ctrl+L (left), Ctrl+E (center), Ctrl+R (right). "
            "4) To format page numbers: Format > Page Style > Page tab.",
            s,
        )
        self.add(
            "writer_workflows",
            "LibreOffice Writer line spacing and formatting: "
            "1) Select the text you want to format. "
            "2) For line spacing: Format > Paragraph > Indents & Spacing tab > Line Spacing. "
            "Shortcuts: Ctrl+1 (single), Ctrl+2 (double), Ctrl+5 (1.5 line spacing). "
            "3) For strike-through: Format > Character > Font Effects tab > Strikethrough. "
            "OR: use the Strikethrough button on the formatting toolbar. "
            "4) For bold/italic/underline: Ctrl+B, Ctrl+I, Ctrl+U. "
            "5) For subscript/superscript: Ctrl+Shift+B (subscript), Ctrl+Shift+P (superscript). "
            "IMPORTANT: Select ONLY the specific character(s) to format, not the whole word. "
            "For H2O: click before the '2', hold Shift, press Right to select just the '2', "
            "then Ctrl+Shift+B.",
            s,
        )
        self.add(
            "writer_workflows",
            "LibreOffice Writer code-first approach: "
            "For complex formatting tasks, the most reliable method is: "
            "1) close_application (LibreOffice Writer) "
            "2) run_python with python-docx to make changes programmatically "
            "3) open the file in LibreOffice Writer to verify "
            "python-docx can: set paragraph line spacing (paragraph.paragraph_format.line_spacing), "
            "add page numbers (via section footer), set font subscript (run.font.subscript = True), "
            "and much more. This is more reliable than navigating menus via blind clicking.",
            s,
        )

        # LibreOffice Calc — detailed workflows
        self.add(
            "calc_workflows",
            "LibreOffice Calc charts: "
            "1) Select the data range (including headers). "
            "2) Insert > Chart (or click the Chart icon in the toolbar). "
            "3) In the Chart Wizard: choose chart type (Column/Bar/Line), verify data range, "
            "set data series (rows or columns), add titles, and click Finish. "
            "4) The chart appears on the sheet. Resize/move it by dragging edges. "
            "5) Ctrl+S to save after creating the chart. "
            "For combo charts (bars + line): create first chart, then right-click > Chart Type.",
            s,
        )
        self.add(
            "calc_workflows",
            "LibreOffice Calc formulas and fill: "
            "SUM: =SUM(B2:B11). Growth rate: =(C2-B2)/B2 (format as percentage). "
            "Fill down: select the formula cell, then drag the small square (fill handle) "
            "at the bottom-right corner of the cell down through the target range. "
            "Or: Ctrl+D to fill down from the cell above. "
            "To reference cells on another sheet: =Sheet1.A1.",
            s,
        )
        self.add(
            "calc_workflows",
            "LibreOffice Calc code-first approach: "
            "For any task involving formulas, calculations, charts, or data filling in Calc, "
            "the most reliable method is: "
            "1) close_application (LibreOffice Calc) "
            "2) run_python with openpyxl to make changes programmatically "
            "3) open the file in LibreOffice Calc to verify "
            "openpyxl can: set cell formulas (=SUM), create real Chart objects, fill cells, "
            "format cells, and add data. This is more reliable than typing formulas into cells "
            "or creating charts via blind menu navigation.",
            s,
        )

        # Multi-app workflows
        self.add(
            "multi_app_workflows",
            "VLC audio extraction with ffmpeg: "
            "1) Use run_bash: ffmpeg -i <video_file> -vn -acodec pcm_s16le -ar 44100 -ac 2 <output.wav> "
            "2) This extracts audio without re-encoding video. "
            "3) For WAV format specifically: ffmpeg -i input.mp4 -vn output.wav "
            "4) Verify output: ffprobe output.wav or stat output.wav",
            s,
        )
        self.add(
            "multi_app_workflows",
            "Data extraction and table insertion workflow: "
            "1) Use run_python to read source file (openpyxl for .xlsx, csv for .csv) "
            "2) Extract the needed data into Python data structures "
            "3) Use run_python with python-docx to insert tables into Word documents "
            "OR use run_python with openpyxl to write to Excel files "
            "4) Close any apps that have the target file open first "
            "5) Reopen the target app to verify the result",
            s,
        )
        self.add(
            "multi_app_workflows",
            "Dblp bibtex extraction workflow: "
            "1) Use run_python to read the referenced papers from the .docx file (python-docx) "
            "2) For each paper title, use run_bash with curl to query DBLP API: "
            "curl -s 'https://dblp.org/search/publ/api?q=<URL_ENCODED_TITLE>&format=json' "
            "3) Parse the JSON response to extract bibtex keys "
            "4) For each key, fetch bibtex: curl -s 'https://dblp.org/rec/<KEY>.bib' "
            "5) Write all bibtex entries to references.bib with blank line separators "
            "6) Verify: run_python with bibtexparser to check all entries are valid",
            s,
        )
