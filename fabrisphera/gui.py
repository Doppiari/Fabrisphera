# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tk engineering console backed by the local engine."""

import sqlite3
import subprocess
import tkinter as tk
from queue import Empty, Queue
from threading import Thread
from tkinter import filedialog, messagebox, ttk


def launch(engine):
    root = tk.Tk()
    root.title("Fabrisphera by Doppiari")
    root.geometry("1000x660")
    root.minsize(630, 400)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("Heading.TLabel", font=("TkDefaultFont", 20, "bold"), padding=(0, 0, 0, 14))
    surface = ttk.Frame(root, padding=20)
    surface.pack(fill="both", expand=True)
    ttk.Label(surface, text="Fabrisphera", style="Heading.TLabel").pack(anchor="w")
    toolbar = ttk.Frame(surface)
    toolbar.pack(fill="x", pady=(0, 10))
    chooser = ttk.Combobox(toolbar, state="readonly", width=33)
    chooser.pack(side="left")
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
        if not messagebox.askyesno("Run task", f"Run {action} in the selected worktree?"):
            return
        project = selected[chooser.current()]["id"]
        busy = True
        outcome["text"] = "Running"

        def execute():
            try:
                messages.put(engine.execute(project, action)["status"])
            except (OSError, ValueError, sqlite3.Error) as exc:
                messages.put(str(exc))

        Thread(target=execute).start()

    ttk.Button(toolbar, text="Import worktree", command=import_project).pack(side="left", padx=8)
    ttk.Button(toolbar, text="Verify evidence", command=lambda: run("verify-evidence")).pack(side="left")
    ttk.Button(toolbar, text="Agent navigation", command=lambda: run("agent-navigation")).pack(side="left", padx=8)
    outcome = ttk.Label(surface, text="Local execution")
    outcome.pack(anchor="w")
    events = tk.Text(surface, wrap="word", font="TkFixedFont", state="disabled", padx=12, pady=10)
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
