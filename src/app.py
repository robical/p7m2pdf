"""p7m2pdf — GUI application for extracting documents from .p7m files and saving as PDF."""

import os
import platform
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, scrolledtext, ttk

# Allow running as `python -m src.app` or from PyInstaller bundle
if __name__ == "__main__" and __package__ is None:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "src"

from .p7m_extractor import extract_p7m
from .pdf_converter import convert_to_pdf, detect_content_type
from .utils import resource_path


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("p7m2pdf — Estrattore documenti firmati")
        self.root.geometry("700x620")
        self.root.minsize(600, 500)

        # Set window icon
        self._set_icon()

        self.p7m_files: list = []
        self.output_dir = str(Path.home() / "Desktop")
        self.msg_queue: queue.Queue = queue.Queue()
        self.processing = False

        self._setup_styles()
        self._build_ui()
        self._poll_queue()

    def _set_icon(self):
        """Set window icon, works on both macOS and Windows."""
        try:
            icon_path = resource_path(os.path.join("assets", "icon.png"))
            if os.path.isfile(icon_path):
                icon = tk.PhotoImage(file=icon_path)
                self.root.iconphoto(True, icon)
                self._icon_ref = icon  # prevent garbage collection
        except Exception:
            pass  # icon is cosmetic, never crash over it

    def _setup_styles(self):
        """Configure ttk styles that work across platforms."""
        style = ttk.Style()
        # Use a theme that looks native on each platform
        available = style.theme_names()
        if "vista" in available:        # Windows
            style.theme_use("vista")
        elif "aqua" in available:       # macOS
            style.theme_use("aqua")
        elif "clam" in available:       # Linux / fallback
            style.theme_use("clam")

        # Custom style for the main action button
        style.configure(
            "Action.TButton",
            font=("Helvetica", 13, "bold"),
            padding=(16, 6),
        )

    # ── UI Construction ──────────────────────────────────────────────

    def _build_ui(self):
        pad = {"padx": 10, "pady": 4}

        # Title
        title = tk.Label(self.root, text="p7m2pdf", font=("Helvetica", 18, "bold"))
        title.pack(pady=(10, 2))
        subtitle = tk.Label(self.root, text="Estrai e converti documenti da file .p7m firmati digitalmente")
        subtitle.pack(pady=(0, 8))

        # ── Input selection ─────────────────────────────────────────
        input_frame = ttk.Frame(self.root)
        input_frame.pack(fill="x", **pad)

        btn_files = ttk.Button(input_frame, text="Seleziona file P7M...", command=self._select_files)
        btn_files.pack(side="left", padx=(0, 6))

        btn_folder = ttk.Button(input_frame, text="Seleziona cartella...", command=self._select_folder)
        btn_folder.pack(side="left")

        self.lbl_count = ttk.Label(input_frame, text="Nessun file selezionato")
        self.lbl_count.pack(side="left", padx=(12, 0))

        # ── Output folder ───────────────────────────────────────────
        out_frame = ttk.Frame(self.root)
        out_frame.pack(fill="x", **pad)

        ttk.Label(out_frame, text="Cartella output:").pack(side="left")
        self.lbl_output = ttk.Label(out_frame, text=self.output_dir, foreground="blue")
        self.lbl_output.pack(side="left", padx=(6, 6), fill="x", expand=True)
        btn_out = ttk.Button(out_frame, text="Cambia...", command=self._select_output)
        btn_out.pack(side="right")

        # ── Progress ────────────────────────────────────────────────
        prog_frame = ttk.Frame(self.root)
        prog_frame.pack(fill="x", **pad)

        self.progress = ttk.Progressbar(prog_frame, mode="determinate")
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.lbl_progress = ttk.Label(prog_frame, text="")
        self.lbl_progress.pack(side="right")

        # ── Log area ────────────────────────────────────────────────
        self.log = scrolledtext.ScrolledText(self.root, height=16, state="disabled", wrap="word", font=("Courier", 11))
        self.log.pack(fill="both", expand=True, **pad)

        # ── Action buttons ──────────────────────────────────────────
        action_frame = ttk.Frame(self.root)
        action_frame.pack(fill="x", padx=10, pady=(4, 10))

        self.btn_convert = ttk.Button(
            action_frame, text="CONVERTI", style="Action.TButton",
            command=self._start_conversion,
        )
        self.btn_convert.pack(side="left", padx=(0, 8))

        self.btn_open = ttk.Button(action_frame, text="Apri cartella output", command=self._open_output_folder)
        self.btn_open.pack(side="left")

    # ── File / Folder Selection ──────────────────────────────────────

    def _select_files(self):
        files = filedialog.askopenfilenames(
            title="Seleziona file .p7m",
            filetypes=[("File P7M", "*.p7m"), ("Tutti i file", "*.*")],
        )
        if files:
            self.p7m_files = list(files)
            self._update_count()

    def _select_folder(self):
        folder = filedialog.askdirectory(title="Seleziona cartella con file .p7m")
        if folder:
            found = []
            for dirpath, _, filenames in os.walk(folder):
                for fn in filenames:
                    if fn.lower().endswith(".p7m"):
                        found.append(os.path.join(dirpath, fn))
            found.sort()
            self.p7m_files = found
            self._update_count()

    def _select_output(self):
        folder = filedialog.askdirectory(title="Cartella di destinazione", initialdir=self.output_dir)
        if folder:
            self.output_dir = folder
            self.lbl_output.config(text=folder)

    def _update_count(self):
        n = len(self.p7m_files)
        if n == 0:
            self.lbl_count.config(text="Nessun file selezionato")
        elif n == 1:
            self.lbl_count.config(text="1 file selezionato")
        else:
            self.lbl_count.config(text=f"{n} file selezionati")

    # ── Conversion ───────────────────────────────────────────────────

    def _start_conversion(self):
        if self.processing:
            return
        if not self.p7m_files:
            self._log("Nessun file selezionato.\n")
            return

        self.processing = True
        self.btn_convert.config(state="disabled")
        self.progress["value"] = 0
        self.progress["maximum"] = len(self.p7m_files)
        self.lbl_progress.config(text=f"0 / {len(self.p7m_files)}")

        # Clear log
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.config(state="disabled")

        thread = threading.Thread(target=self._worker, daemon=True)
        thread.start()

    def _worker(self):
        total = len(self.p7m_files)
        successes = 0
        errors = 0

        for idx, fpath in enumerate(self.p7m_files, 1):
            fname = os.path.basename(fpath)
            self._enqueue("progress", idx)
            self._enqueue("log", f"{'─' * 50}\n[{idx}/{total}] {fname}\n")

            # Extract
            result = extract_p7m(fpath)
            if not result.success:
                self._enqueue("log", f"  ERRORE: {result.error}\n")
                errors += 1
                continue

            # Log signer info
            for s in result.signers:
                for line in s.summary().splitlines():
                    self._enqueue("log", f"  {line}\n")

            # Detect type
            content_type = detect_content_type(result.content, result.original_filename)
            self._enqueue("log", f"  Tipo contenuto: {content_type}\n")

            # Determine output filename
            out_name = self._safe_output_name(result.original_filename, content_type)
            out_path = os.path.join(self.output_dir, out_name)

            # Convert
            err = convert_to_pdf(result.content, content_type, out_path)
            if err:
                self._enqueue("log", f"  AVVISO: {err}\n")
            else:
                self._enqueue("log", f"  Salvato: {out_name}\n")
                successes += 1

        self._enqueue("log", f"\n{'═' * 50}\n")
        self._enqueue("log", f"Completato: {successes} convertiti, {errors} errori su {total} file\n")
        self._enqueue("done", None)

    def _safe_output_name(self, original: str, content_type: str) -> str:
        """Generate a collision-free output filename."""
        base, ext = os.path.splitext(original)
        if content_type in ("pdf", "jpeg", "png", "tiff", "bmp", "gif", "text", "xml", "docx"):
            ext = ".pdf"
        elif not ext:
            ext = ".pdf"

        name = base + ext
        full = os.path.join(self.output_dir, name)
        counter = 1
        while os.path.exists(full):
            name = f"{base} ({counter}){ext}"
            full = os.path.join(self.output_dir, name)
            counter += 1
        return name

    # ── Queue / UI Update ────────────────────────────────────────────

    def _enqueue(self, kind: str, data):
        self.msg_queue.put((kind, data))

    def _poll_queue(self):
        try:
            while True:
                kind, data = self.msg_queue.get_nowait()
                if kind == "log":
                    self.log.config(state="normal")
                    self.log.insert("end", data)
                    self.log.see("end")
                    self.log.config(state="disabled")
                elif kind == "progress":
                    self.progress["value"] = data
                    self.lbl_progress.config(text=f"{data} / {int(self.progress['maximum'])}")
                elif kind == "done":
                    self.processing = False
                    self.btn_convert.config(state="normal")
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _log(self, text: str):
        self.log.config(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.config(state="disabled")

    # ── Open Output Folder ───────────────────────────────────────────

    def _open_output_folder(self):
        path = self.output_dir
        if platform.system() == "Darwin":
            subprocess.run(["open", path])
        elif platform.system() == "Windows":
            os.startfile(path)
        else:
            subprocess.run(["xdg-open", path])


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
