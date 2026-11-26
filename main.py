"""FastDM - open-source download manager (GUI)."""
import os, queue, re, subprocess, sys, time
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from engine import Manager, FORMATS
from server import start_server, PORT


def fmt_size(n):
    if not n:
        return "-"
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:.0f} B" if u == "B" else f"{n:.1f} {u}"
        n /= 1024


def fmt_eta(s):
    s = int(s)
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m {s:02d}s"


def open_path(p):
    if sys.platform.startswith("win"):
        os.startfile(p)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("FastDM")
        self.geometry("1000x520")
        self.mgr = Manager()
        self.tick = 0
        self.cmds = queue.Queue()
        self.shut = tk.BooleanVar(value=False)
        self.was_busy = False
        self.tray = None
        try:
            start_server(self.mgr)
            self.srv = f"Browser integration: ON (port {PORT})"
        except OSError:
            self.srv = f"Browser integration: OFF (port {PORT} busy - is FastDM already open?)"
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._setup_tray()
        if "--minimized" in sys.argv and self.tray:
            self.withdraw()
        self.after(300, self.refresh)

    def _build(self):
        bar = ttk.Frame(self, padding=6)
        bar.pack(fill="x")
        for text, cmd in [("+ Add URL", self.add_dialog), ("Pause", lambda: self.each(lambda t: t.pause())),
                          ("Resume", lambda: self.each(lambda t: t.start())),
                          ("Pause all", self.pause_all), ("Remove", lambda: self.remove(False)),
                          ("Settings", self.settings_dialog)]:
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=3)
        ttk.Checkbutton(bar, text="Shut down PC when all downloads finish",
                        variable=self.shut).pack(side="right", padx=6)
        cols = ("name", "size", "progress", "speed", "eta", "status")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", selectmode="extended")
        for c, w in zip(cols, (360, 90, 170, 100, 80, 180)):
            self.tree.heading(c, text=c.capitalize())
            self.tree.column(c, width=w, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=6)
        self.status = ttk.Label(self, text=self.srv, padding=6)
        self.status.pack(fill="x")
        self.menu = tk.Menu(self, tearoff=0)
        for label, cmd in [("Pause", lambda: self.each(lambda t: t.pause())),
                           ("Resume", lambda: self.each(lambda t: t.start())),
                           ("Open file", self.open_file), ("Open folder", self.open_folder),
                           ("Copy link", self.copy_link), ("Remove", lambda: self.remove(False)),
                           ("Remove + delete partial files", lambda: self.remove(True))]:
            self.menu.add_command(label=label, command=cmd)
        self.tree.bind("<Button-3>", self.popup)
        self.tree.bind("<Double-1>", lambda e: self.open_file())
        self.bind("<Delete>", lambda e: self.remove(False))

    def selected(self):
        ids = set(self.tree.selection())
        return [t for t in list(self.mgr.tasks) if t.id in ids]

    def each(self, fn):
        for t in self.selected():
            fn(t)

    def pause_all(self):
        for t in list(self.mgr.tasks):
            t.pause()

    def remove(self, delete):
        sel = self.selected()
        if sel and messagebox.askyesno("FastDM", f"Remove {len(sel)} item(s) from the list?"):
            for t in sel:
                self.mgr.remove(t, delete)

    def popup(self, e):
        row = self.tree.identify_row(e.y)
        if row:
            if row not in self.tree.selection():
                self.tree.selection_set(row)
            self.menu.tk_popup(e.x_root, e.y_root)

    def open_file(self):
        for t in self.selected():
            p = os.path.join(t.folder, t.filename)
            if t.status == "Done" and os.path.exists(p):
                open_path(p)

    def open_folder(self):
        for t in self.selected():
            open_path(t.folder)

    def copy_link(self):
        sel = self.selected()
        if sel:
            self.clipboard_clear()
            self.clipboard_append("\n".join(t.url for t in sel))

    def add_dialog(self):
        w = tk.Toplevel(self)
        w.title("Add downloads")
        w.geometry("560x300")
        w.transient(self)
        ttk.Label(w, text="Links (one per line):").pack(anchor="w", padx=10, pady=(10, 2))
        txt = tk.Text(w, height=8)
        txt.pack(fill="both", expand=True, padx=10)
        try:
            clip = self.clipboard_get().strip()
            if clip.lower().startswith("http"):
                txt.insert("1.0", clip)
        except tk.TclError:
            pass
        row = ttk.Frame(w)
        row.pack(fill="x", padx=10, pady=8)
        ttk.Label(row, text="Video quality:").pack(side="left")
        fmt = ttk.Combobox(row, values=FORMATS, state="readonly", width=12)
        fmt.set("Best")
        fmt.pack(side="left", padx=6)
        video = tk.BooleanVar()
        ttk.Checkbutton(row, text="Treat as video page", variable=video).pack(side="left", padx=10)
        row2 = ttk.Frame(w)
        row2.pack(fill="x", padx=10)
        sched = tk.BooleanVar()
        ttk.Checkbutton(row2, text="Schedule start at (HH:MM, 24h):", variable=sched).pack(side="left")
        when = ttk.Entry(row2, width=7)
        when.insert(0, (datetime.now() + timedelta(hours=1)).strftime("%H:%M"))
        when.pack(side="left", padx=6)

        def go():
            start_at = 0
            if sched.get():
                mt = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", when.get())
                if not mt or int(mt.group(1)) > 23 or int(mt.group(2)) > 59:
                    messagebox.showwarning("FastDM", "Time must look like 03:30")
                    return
                dt = datetime.now().replace(hour=int(mt.group(1)), minute=int(mt.group(2)),
                                            second=0, microsecond=0)
                if dt <= datetime.now():
                    dt += timedelta(days=1)
                start_at = dt.timestamp()
            bad = 0
            for line in txt.get("1.0", "end").splitlines():
                if line.strip():
                    try:
                        self.mgr.add(line, fmt=fmt.get(), video=video.get(), start_at=start_at)
                    except ValueError:
                        bad += 1
            if bad:
                messagebox.showwarning("FastDM", f"{bad} invalid link(s) skipped.")
            w.destroy()
        ttk.Button(w, text="Start download", command=go).pack(pady=(0, 10))

    def settings_dialog(self):
        w = tk.Toplevel(self)
        w.title("Settings")
        w.transient(self)
        ttk.Label(w, text="Save folder:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        folder = tk.StringVar(value=self.mgr.settings["folder"])
        ttk.Entry(w, textvariable=folder, width=45).grid(row=0, column=1)
        ttk.Button(w, text="...", width=3, command=lambda: folder.set(
            filedialog.askdirectory(initialdir=folder.get()) or folder.get())).grid(row=0, column=2, padx=6)
        ttk.Label(w, text="Connections per file:").grid(row=1, column=0, padx=10, sticky="w")
        seg = tk.IntVar(value=self.mgr.settings["segments"])
        ttk.Spinbox(w, from_=1, to=16, textvariable=seg, width=5).grid(row=1, column=1, sticky="w")

        def ok():
            self.mgr.settings.update(folder=folder.get(), segments=seg.get())
            self.mgr.save()
            w.destroy()
        ttk.Button(w, text="Save", command=ok).grid(row=2, column=1, pady=12)

    def refresh(self):
        self.mgr.check_schedule()
        while not self.cmds.empty():
            c = self.cmds.get()
            if c == "show":
                self.deiconify()
                self.lift()
            elif c == "quit":
                return self.quit_app()
        tasks, ids, total_speed = list(self.mgr.tasks), set(), 0
        for t in tasks:
            ids.add(t.id)
            dl = t.status == "Downloading"
            pct = (t.downloaded / t.total * 100) if t.total else 0
            prog = (f"{'█' * int(pct // 10)}{'░' * (10 - int(pct // 10))} {pct:.0f}%"
                    if t.total else (fmt_size(t.downloaded) if t.downloaded else "-"))
            sp = t.speed if dl else 0
            total_speed += sp
            eta = fmt_eta((t.total - t.downloaded) / sp) if sp > 0 and t.total else ""
            st = t.status + (f": {t.error[:35]}" if t.status == "Error" else "")
            if t.status == "Scheduled" and t.start_at:
                st = "Scheduled " + datetime.fromtimestamp(t.start_at).strftime("%H:%M (%d/%m)")
            vals = (t.filename or t.url, fmt_size(t.total), prog,
                    fmt_size(sp) + "/s" if sp else "", eta, st)
            if self.tree.exists(t.id):
                self.tree.item(t.id, values=vals)
            else:
                self.tree.insert("", "end", iid=t.id, values=vals)
        for iid in self.tree.get_children():
            if iid not in ids:
                self.tree.delete(iid)
        busy = any(t.active or t.status in ("Scheduled", "Queued") for t in tasks)
        if busy:
            self.was_busy = True
        elif self.shut.get() and self.was_busy:
            self.was_busy = False
            self.shut.set(False)
            self.after(100, self.do_shutdown)
        self.status.config(text=f"{self.srv}   |   Speed: {fmt_size(total_speed)}/s")
        self.tick += 1
        if self.tick % 20 == 0:
            self.mgr.save()
        self.after(500, self.refresh)

    def _setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
            img = Image.new("RGBA", (64, 64), (26, 115, 232, 255))
            ImageDraw.Draw(img).polygon([(32, 52), (13, 30), (26, 30), (26, 10), (38, 10),
                                         (38, 30), (51, 30)], fill="white")
            menu = pystray.Menu(
                pystray.MenuItem("Show FastDM", lambda i, it: self.cmds.put("show"), default=True),
                pystray.MenuItem("Quit", lambda i, it: self.cmds.put("quit")))
            self.tray = pystray.Icon("FastDM", img, "FastDM", menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None  # no tray available -> closing the window quits

    def do_shutdown(self):
        win = sys.platform.startswith("win")
        try:
            subprocess.Popen(["shutdown", "/s", "/t", "60"] if win else ["shutdown", "-h", "+1"])
        except OSError:
            return
        self.deiconify()
        self.lift()
        if not messagebox.askokcancel(
                "FastDM", "All downloads finished.\nThe PC will shut down in 60 seconds.\n\n"
                          "Press Cancel to stop the shutdown."):
            try:
                subprocess.Popen(["shutdown", "/a"] if win else ["shutdown", "-c"])
            except OSError:
                pass

    def quit_app(self):
        self.pause_all()
        self.mgr.save()
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.destroy()

    def on_close(self):
        if self.tray:
            self.withdraw()   # keep running in the tray
        else:
            self.quit_app()


if __name__ == "__main__":
    App().mainloop()
