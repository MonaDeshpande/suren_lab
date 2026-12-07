"""
Tkinter UI for laboratory database recovery.

Launched by recover.bat — choose a backup .dump file and restore into
the local Docker database so run_app.bat works immediately.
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

from db_backup_common import (
    ensure_database_running,
    load_db_settings,
    resolve_dump_file,
    restore_backup,
)


class RecoverApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("S Testing Laboratory — Database Recovery")
        self.geometry("660x480")
        self.minsize(580, 420)
        self._busy = False

        pad = {"padx": 12, "pady": 6}
        frm = ttk.Frame(self, padding=16)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frm,
            text="Restore laboratory data from a backup file into this computer’s "
            "database. After recovery, open the app with run_app.bat — no other steps.",
            wraplength=600,
        ).pack(anchor=tk.W, **pad)

        src_row = ttk.Frame(frm)
        src_row.pack(fill=tk.X, **pad)
        ttk.Label(src_row, text="Backup file (or folder containing .dump files):").pack(
            anchor=tk.W
        )
        self.source_var = tk.StringVar()
        ttk.Entry(src_row, textvariable=self.source_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8)
        )
        ttk.Button(src_row, text="Browse file…", command=self._browse_file).pack(
            side=tk.LEFT, padx=(0, 4)
        )
        ttk.Button(src_row, text="Browse folder…", command=self._browse_folder).pack(
            side=tk.LEFT
        )

        dest = ttk.LabelFrame(frm, text="Destination (this computer)", padding=10)
        dest.pack(fill=tk.X, **pad)
        ttk.Label(
            dest,
            text="Local laboratory database (Docker — same database used by run_app.bat)\n"
            "Current data in the database will be replaced by the backup.",
            wraplength=580,
        ).pack(anchor=tk.W)

        self.confirm_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            frm,
            text="I understand this will replace the current database with the backup.",
            variable=self.confirm_var,
        ).pack(anchor=tk.W, **pad)

        btn_row = ttk.Frame(frm)
        btn_row.pack(fill=tk.X, **pad)
        self.run_btn = ttk.Button(btn_row, text="Start Recovery", command=self._start)
        self.run_btn.pack(side=tk.LEFT)
        ttk.Button(btn_row, text="Check Database", command=self._check_db).pack(
            side=tk.LEFT, padx=8
        )

        ttk.Label(frm, text="Status:").pack(anchor=tk.W, padx=12, pady=(12, 0))
        self.log = tk.Text(frm, height=12, wrap=tk.WORD)
        self.log.pack(fill=tk.BOTH, expand=True, padx=12, pady=6)
        self._log("Ready. Select a backup .dump file, confirm, then Start Recovery.")

    def _log(self, msg: str) -> None:
        self.log.insert(tk.END, msg.rstrip() + "\n")
        self.log.see(tk.END)

    def _browse_file(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Choose backup file",
            filetypes=[("Database backup", "*.dump"), ("All files", "*.*")],
        )
        if chosen:
            self.source_var.set(chosen)

    def _browse_folder(self) -> None:
        chosen = filedialog.askdirectory(title="Choose folder with backup files")
        if chosen:
            self.source_var.set(chosen)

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
        source = (self.source_var.get() or "").strip()
        if not source:
            messagebox.showwarning(
                "Backup source", "Please choose or paste the backup file or folder path."
            )
            return
        if not self.confirm_var.get():
            messagebox.showwarning(
                "Confirm",
                "Please tick the confirmation box before starting recovery.",
            )
            return
        try:
            dump = resolve_dump_file(Path(source))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Backup source", str(exc))
            return

        if not messagebox.askyesno(
            "Confirm recovery",
            "Replace the laboratory database with this backup?\n\n"
            f"{dump}\n\n"
            "The app will be stopped automatically if it is running.",
        ):
            return

        self._busy = True
        self.run_btn.configure(state=tk.DISABLED)
        self._log("Starting recovery…")
        threading.Thread(
            target=self._run_restore, args=(str(dump),), daemon=True
        ).start()

    def _run_restore(self, source: str) -> None:
        try:
            notes = restore_backup(Path(source), stop_app=True)
            text = "\n".join(notes)
            self.after(0, lambda: self._done(True, text))
        except Exception as exc:  # noqa: BLE001
            self.after(0, lambda: self._done(False, str(exc)))

    def _done(self, ok: bool, message: str) -> None:
        self._busy = False
        self.run_btn.configure(state=tk.NORMAL)
        self._log(message)
        if ok:
            messagebox.showinfo(
                "Recovery complete",
                message + "\n\nDouble-click run_app.bat to open the laboratory app.",
            )
        else:
            messagebox.showerror("Recovery failed", message)


def main() -> int:
    app = RecoverApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
