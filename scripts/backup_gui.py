"""
Tkinter UI for laboratory database backup.

Launched by backup.bat — choose a folder and backup type (daily / weekly / monthly).
"""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

from db_backup_common import create_backup, ensure_database_running, load_db_settings


class BackupApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("S Testing Laboratory — Database Backup")
        self.geometry("640x420")
        self.minsize(560, 380)
        self._busy = False

        pad = {"padx": 12, "pady": 6}
        frm = ttk.Frame(self, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frm,
            text="Save a full copy of the laboratory database to a folder "
            "(USB drive, external disk, or network folder).",
            wraplength=580,
        ).pack(anchor=tk.W, **pad)

        path_row = ttk.Frame(frm)
        path_row.pack(fill=tk.X, **pad)
        ttk.Label(path_row, text="Backup folder:").pack(anchor=tk.W)
        self.path_var = tk.StringVar()
        entry = ttk.Entry(path_row, textvariable=self.path_var)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        ttk.Button(path_row, text="Browse…", command=self._browse).pack(side=tk.RIGHT)

        type_row = ttk.Frame(frm)
        type_row.pack(fill=tk.X, **pad)
        ttk.Label(type_row, text="Backup type:").pack(side=tk.LEFT)
        self.label_var = tk.StringVar(value="daily")
        ttk.Combobox(
            type_row,
            textvariable=self.label_var,
            values=("daily", "weekly", "monthly"),
            state="readonly",
            width=12,
        ).pack(side=tk.LEFT, padx=8)

        ttk.Label(
            frm,
            text="Tip: Use Daily on workdays, Weekly once a week, Monthly on the 1st. "
            "Each run creates a new dated file; older files are kept.",
            wraplength=580,
        ).pack(anchor=tk.W, **pad)

        btn_row = ttk.Frame(frm)
        btn_row.pack(fill=tk.X, **pad)
        self.run_btn = ttk.Button(btn_row, text="Start Backup", command=self._start)
        self.run_btn.pack(side=tk.LEFT)
        ttk.Button(btn_row, text="Check Database", command=self._check_db).pack(
            side=tk.LEFT, padx=8
        )

        ttk.Label(frm, text="Status:").pack(anchor=tk.W, padx=12, pady=(12, 0))
        self.log = tk.Text(frm, height=12, wrap=tk.WORD)
        self.log.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)
        self._log("Ready. Choose a folder, then click Start Backup.")

    def _log(self, msg: str) -> None:
        self.log.insert(tk.END, msg.rstrip() + "\n")
        self.log.see(tk.END)

    def _browse(self) -> None:
        chosen = filedialog.askdirectory(title="Choose backup folder")
        if chosen:
            self.path_var.set(chosen)

    def _check_db(self) -> None:
        ok, msg = ensure_database_running(load_db_settings())
        self._log(msg)
        if ok:
            messagebox.showinfo("Database", msg)
        else:
            messagebox.showerror("Database", msg)

    def _start(self) -> None:
        if self._busy:
            return
        folder = (self.path_var.get() or "").strip()
        if not folder:
            messagebox.showwarning("Backup folder", "Please choose or paste a folder path.")
            return
        self._busy = True
        self.run_btn.configure(state=tk.DISABLED)
        self._log("Starting backup…")
        label = self.label_var.get() or "daily"
        threading.Thread(
            target=self._run_backup, args=(folder, label), daemon=True
        ).start()

    def _run_backup(self, folder: str, label: str) -> None:
        try:
            out = create_backup(Path(folder), label=label)
            size_kb = out.stat().st_size / 1024.0
            self.after(
                0,
                lambda: self._done(
                    True,
                    f"Backup completed.\n\nFile:\n{out}\n\nSize: {size_kb:.1f} KB",
                ),
            )
        except Exception as exc:  # noqa: BLE001
            self.after(0, lambda: self._done(False, str(exc)))

    def _done(self, ok: bool, message: str) -> None:
        self._busy = False
        self.run_btn.configure(state=tk.NORMAL)
        self._log(message)
        if ok:
            messagebox.showinfo("Backup complete", message)
        else:
            messagebox.showerror("Backup failed", message)


def main() -> int:
    app = BackupApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
