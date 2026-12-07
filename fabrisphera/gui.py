# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tk engineering console backed by the local engine."""

import sqlite3
import subprocess
import tkinter as tk
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk


BACKGROUND = "#12151b"
SURFACE = "#1a2028"
CONTROL = "#202630"
EDGE = "#536071"
INK = "#e3e5e9"
FOCUS = "#c6b7d9"


def launch(engine):
    root = tk.Tk()
    root.title("Fabrisphera by Doppiari")
    artwork = Path(__file__).with_name("assets") / "fabrisphera-48.png"
    icon = tk.PhotoImage(file=artwork)
    root.iconphoto(True, icon)
    root.geometry("1000x660")
    root.minsize(630, 400)
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(background=BACKGROUND)
    style.configure("TFrame", background=BACKGROUND)
    style.configure("TLabel", background=BACKGROUND, foreground=INK)
    style.configure("Heading.TLabel", font=("TkDefaultFont", 20, "bold"))
    style.configure("Tagline.TLabel", foreground=FOCUS)
    style.configure("TButton", background=CONTROL, foreground=INK,
                    bordercolor=EDGE, focuscolor=FOCUS, padding=(12, 7))
    style.map("TButton", background=[("pressed", "#302b40"), ("active", "#323947")],
              bordercolor=[("focus", FOCUS)])
    style.configure("TCombobox", background=CONTROL, foreground=INK,
                    fieldbackground=SURFACE, arrowcolor=INK, bordercolor=EDGE, padding=6)
    style.map("TCombobox", fieldbackground=[("readonly", SURFACE)],
              foreground=[("readonly", INK)], bordercolor=[("focus", FOCUS)])
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", "#302b40")
    root.option_add("*TCombobox*Listbox.selectForeground", INK)
    surface = ttk.Frame(root, padding=20)
    surface.pack(fill="both", expand=True)
    heading = ttk.Frame(surface)
    heading.pack(fill="x", pady=(0, 10))
    ttk.Label(heading, image=icon).pack(side="left", padx=(0, 12))
    ttk.Label(heading, text="Fabrisphera by Doppiari", style="Heading.TLabel").pack(anchor="w")
    ttk.Label(heading, text="Forge of possibilities.", style="Tagline.TLabel").pack(anchor="w", pady=(3, 0))
    toolbar = ttk.Frame(surface)
    toolbar.pack(fill="x", pady=(0, 10))
    chooser = ttk.Combobox(toolbar, state="readonly", width=33)
    chooser.pack(anchor="w", fill="x", pady=(0, 8))
    actions = ttk.Frame(toolbar)
    actions.pack(fill="x")
    messages = Queue()
    selected, rendered = [], []
    busy = False

    def refresh_projects():
        selected[:] = engine.list("projects")
        chooser["values"] = [f'{project["id"]} · {project["name"]}' for project in selected]
        if selected and chooser.current() < 0:
            chooser.current(0)

    def import_project():
        folder = filedialog.askdirectory()
        if folder:
            try:
                identifier = engine.import_project(folder)
                refresh_projects()
                chooser.current(next(i for i, project in enumerate(selected) if project["id"] == identifier))
            except (OSError, ValueError, sqlite3.Error, subprocess.CalledProcessError) as exc:
                messagebox.showerror("Import failed", str(exc))

    def run(action):
        nonlocal busy
        if chooser.current() < 0 or busy:
            return
        project = selected[chooser.current()]
        catalog = None
        if action == "verify-context":
            base = Path(project["root"])
            path = filedialog.askopenfilename(
                title="Select architecture catalog", initialdir=base, initialfile="workspace.json",
                filetypes=[("Context catalog", "*.json")],
            )
            if not path:
                return
            try:
                catalog = Path(path).relative_to(base).as_posix()
            except ValueError:
                messagebox.showerror("Catalog outside project", "Select a catalog inside the imported worktree.")
                return
        elif not messagebox.askyesno("Run task", f"Run {action} in the selected worktree?"):
            return
        busy = True
        outcome["text"] = "Running"

        def execute():
            try:
                messages.put(engine.execute(project["id"], action, catalog=catalog)["status"])
            except (OSError, ValueError, sqlite3.Error) as exc:
                messages.put(str(exc))

        Thread(target=execute).start()

    ttk.Button(actions, text="Import worktree", command=import_project).pack(side="left", padx=(0, 8))
    ttk.Button(actions, text="Verify evidence", command=lambda: run("verify-evidence")).pack(side="left")
    ttk.Button(actions, text="Verify architecture", command=lambda: run("verify-context")).pack(side="left", padx=8)
    ttk.Button(actions, text="Agent navigation", command=lambda: run("agent-navigation")).pack(side="left", padx=8)
    outcome = ttk.Label(surface, text="Local execution")
    outcome.pack(anchor="w")
    events = tk.Text(surface, wrap="word", font="TkFixedFont", state="disabled",
                     background=SURFACE, foreground=INK, relief="flat",
                     highlightbackground=EDGE, highlightcolor=FOCUS, highlightthickness=1,
                     selectbackground="#302b40", selectforeground=INK, padx=14, pady=12)
    events.pack(fill="both", expand=True, pady=(8, 0))

    def poll():
        nonlocal busy
        try:
            message = messages.get_nowait()
            busy = False
            outcome["text"] = message
        except Empty:
            pass
        rows = engine.list("events")
        if rows != rendered:
            rendered[:] = rows
            events.configure(state="normal")
            events.delete("1.0", "end")
            for row in reversed(rows):
                events.insert("end", f'Task {row["run"]} · {row["kind"]}\n{row["detail"]}\n\n')
            events.configure(state="disabled")
            events.see("end")
        root.after(350, poll)

    refresh_projects()
    engine.recover()
    poll()
    root.mainloop()
