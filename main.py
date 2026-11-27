"""FastDM - open-source download manager.  Interface: English / العربية"""
import os, queue, re, subprocess, sys
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import ttk, filedialog, messagebox
from engine import Manager, FORMATS, CAT_ORDER, task_category
from server import start_server, PORT

S = {
    "add_url": ("+ Add URL", "+ إضافة رابط"),
    "pause": ("Pause", "إيقاف مؤقت"),
    "resume": ("Resume", "استكمال"),
    "pause_all": ("Pause all", "إيقاف الكل"),
    "remove": ("Remove", "حذف"),
    "settings": ("Settings", "الإعدادات"),
    "shutdown": ("Shut down PC when all downloads finish", "إيقاف الجهاز بعد انتهاء كل التحميلات"),
    "name": ("Name", "الاسم"), "size": ("Size", "الحجم"), "progress": ("Progress", "التقدم"),
    "speed": ("Speed", "السرعة"), "eta": ("Time left", "المتبقي"), "status": ("Status", "الحالة"),
    "open_file": ("Open file", "فتح الملف"), "open_folder": ("Open folder", "فتح الفولدر"),
    "copy_link": ("Copy link", "نسخ الرابط"),
    "remove_del": ("Remove + delete partial files", "حذف + مسح الملفات الجزئية"),
    "all": ("All Downloads", "كل التحميلات"), "unfinished": ("Unfinished", "غير المكتملة"),
    "finished": ("Finished", "المكتملة"),
    "cat_compressed": ("Compressed", "مضغوطة"), "cat_documents": ("Documents", "مستندات"),
    "cat_music": ("Music", "موسيقى وصوتيات"), "cat_programs": ("Programs", "برامج"),
    "cat_video": ("Video", "فيديو"), "cat_images": ("Images", "صور"), "cat_other": ("General", "عام"),
    "add_title": ("Add downloads", "إضافة تحميلات"),
    "links": ("Links (one per line):", "الروابط (رابط في كل سطر):"),
    "quality": ("Video quality:", "جودة الفيديو:"),
    "as_video": ("Treat as video page", "اعتبره صفحة فيديو"),
    "schedule": ("Schedule start at (HH:MM, 24h):", "جدولة البدء الساعة (HH:MM):"),
    "start": ("Start download", "ابدأ التحميل"),
    "invalid": ("{n} invalid link(s) skipped.", "تم تخطي {n} رابط غير صالح."),
    "bad_time": ("Time must look like 03:30", "الوقت لازم يكون بالشكل 03:30"),
    "confirm_remove": ("Remove {n} item(s) from the list?", "حذف {n} عنصر من القائمة؟"),
    "save_folder": ("Save folder:", "فولدر الحفظ:"),
    "connections": ("Connections per file:", "عدد الاتصالات لكل ملف:"),
    "language": ("Language:", "اللغة:"),
    "organize": ("Sort downloads into category folders", "ترتيب التحميلات في فولدرات حسب النوع"),
    "save": ("Save", "حفظ"),
    "srv_on": ("Browser integration: ON (port {p})", "التكامل مع المتصفح: شغّال (بورت {p})"),
    "srv_off": ("Browser integration: OFF (port {p} busy - is FastDM already open?)",
                "التكامل مع المتصفح: مقفول (البورت {p} مشغول - هل FastDM مفتوح بالفعل؟)"),
    "sched_at": ("Scheduled {t}", "مجدول {t}"),
    "shutdown_msg": ("All downloads finished.\nThe PC will shut down in 60 seconds.\n\nPress Cancel to stop the shutdown.",
                     "انتهت كل التحميلات.\nسيتم إيقاف الجهاز بعد 60 ثانية.\n\nاضغط Cancel لإلغاء الإيقاف."),
    "tray_show": ("Show FastDM", "إظهار FastDM"), "tray_quit": ("Quit", "إغلاق البرنامج"),
}
STATUS_AR = {"Downloading": "جاري التحميل", "Paused": "متوقف مؤقتاً", "Done": "اكتمل", "Error": "خطأ",
             "Queued": "في الانتظار", "Connecting": "جاري الاتصال", "Merging": "جاري الدمج",
             "Processing": "جاري المعالجة", "Pausing...": "جاري الإيقاف..."}
FONT = ("Segoe UI", 10)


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
        self.geometry("1100x560")
        self.mgr = Manager()
        self.tick = 0
        self.cmds = queue.Queue()
        self.shut = tk.BooleanVar(value=False)
        self.was_busy = False
        self.tray = None
        self.filter = "all"
        try:
            start_server(self.mgr)
            self.srv_ok = True
        except OSError:
            self.srv_ok = False
        st = ttk.Style(self)
        st.configure("Treeview", rowheight=26, font=FONT)
        st.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        self.option_add("*Font", FONT)
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._setup_tray()
        if "--minimized" in sys.argv and self.tray:
            self.withdraw()
        self.after(300, self.refresh)

    # ---------- language ----------
    @property
    def ar(self):
        return self.mgr.settings.get("lang", "ar") == "ar"

    def t(self, key, **kw):
        s = S[key][1 if self.ar else 0]
        return s.format(**kw) if kw else s

    def stat(self, s):
        return STATUS_AR.get(s, s) if self.ar else s

    def rebuild(self):
        for w in self.winfo_children():
            w.destroy()
        self._build()

    # ---------- layout ----------
    def _build(self):
        ar = self.ar
        bar = ttk.Frame(self, padding=6)
        bar.pack(fill="x")
        side_bar = "right" if ar else "left"
        for key, cmd in [("add_url", self.add_dialog), ("pause", lambda: self.each(lambda t: t.pause())),
                         ("resume", lambda: self.each(lambda t: t.start())), ("pause_all", self.pause_all),
                         ("remove", lambda: self.remove(False)), ("settings", self.settings_dialog)]:
            ttk.Button(bar, text=self.t(key), command=cmd).pack(side=side_bar, padx=3)
        ttk.Checkbutton(bar, text=self.t("shutdown"), variable=self.shut).pack(
            side="left" if ar else "right", padx=6)

        self.status = ttk.Label(self, text="", padding=6)
        self.status.pack(side="bottom", fill="x")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=6)
        self.side = ttk.Treeview(body, show="tree", selectmode="browse", height=12)
        self.side.column("#0", width=190)
        self.side.pack(side="right" if ar else "left", fill="y", padx=(6, 0) if ar else (0, 6))
        self.side.insert("", "end", iid="all", text="📁 " + self.t("all"), open=True)
        for c in CAT_ORDER:
            self.side.insert("all", "end", iid="c:" + c, text="📂 " + self.t("cat_" + c))
        self.side.insert("", "end", iid="unfinished", text="⏳ " + self.t("unfinished"))
        self.side.insert("", "end", iid="finished", text="✅ " + self.t("finished"))
        self.side.selection_set(self.filter)
        self.side.bind("<<TreeviewSelect>>", self.on_side)

        cols = ("name", "size", "progress", "speed", "eta", "status")
        self.tree = ttk.Treeview(body, columns=cols, show="headings", selectmode="extended")
        for c, w in zip(cols, (330, 85, 160, 95, 80, 170)):
            self.tree.heading(c, text=self.t(c))
            self.tree.column(c, width=w, anchor="e" if (ar and c == "name") else "w")
        self.tree.pack(side="left", fill="both", expand=True)

        self.menu = tk.Menu(self, tearoff=0)
        for key, cmd in [("pause", lambda: self.each(lambda t: t.pause())),
                         ("resume", lambda: self.each(lambda t: t.start())),
                         ("open_file", self.open_file), ("open_folder", self.open_folder),
                         ("copy_link", self.copy_link), ("remove", lambda: self.remove(False)),
                         ("remove_del", lambda: self.remove(True))]:
            self.menu.add_command(label=self.t(key), command=cmd)
        self.tree.bind("<Button-3>", self.popup)
        self.tree.bind("<Double-1>", lambda e: self.open_file())
        self.bind("<Delete>", lambda e: self.remove(False))

    def on_side(self, _e=None):
        sel = self.side.selection()
        if sel:
            self.filter = sel[0]
            self.render()

    def match(self, t):
        f = self.filter
        if f == "unfinished":
            return t.status != "Done"
        if f == "finished":
            return t.status == "Done"
        if f.startswith("c:"):
            return task_category(t) == f[2:]
        return True

    # ---------- actions ----------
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
        if sel and messagebox.askyesno("FastDM", self.t("confirm_remove", n=len(sel))):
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
            if os.path.isdir(t.folder):
                open_path(t.folder)

    def copy_link(self):
        sel = self.selected()
        if sel:
            self.clipboard_clear()
            self.clipboard_append("\n".join(t.url for t in sel))

    def add_dialog(self):
        w = tk.Toplevel(self)
        w.title(self.t("add_title"))
        w.geometry("600x340")
        w.transient(self)
        anc = "e" if self.ar else "w"
        ttk.Label(w, text=self.t("links")).pack(anchor=anc, padx=10, pady=(10, 2))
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
        ttk.Label(row, text=self.t("quality")).pack(side="left")
        fmt = ttk.Combobox(row, values=FORMATS, state="readonly", width=12)
        fmt.set("Best")
        fmt.pack(side="left", padx=6)
        video = tk.BooleanVar()
        ttk.Checkbutton(row, text=self.t("as_video"), variable=video).pack(side="left", padx=10)
        row2 = ttk.Frame(w)
        row2.pack(fill="x", padx=10)
        sched = tk.BooleanVar()
        ttk.Checkbutton(row2, text=self.t("schedule"), variable=sched).pack(side="left")
        when = ttk.Entry(row2, width=7)
        when.insert(0, (datetime.now() + timedelta(hours=1)).strftime("%H:%M"))
        when.pack(side="left", padx=6)

        def go():
            start_at = 0
            if sched.get():
                mt = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*", when.get())
                if not mt or int(mt.group(1)) > 23 or int(mt.group(2)) > 59:
                    messagebox.showwarning("FastDM", self.t("bad_time"))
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
                messagebox.showwarning("FastDM", self.t("invalid", n=bad))
            w.destroy()
        ttk.Button(w, text=self.t("start"), command=go).pack(pady=10)

    def settings_dialog(self):
        w = tk.Toplevel(self)
        w.title(self.t("settings"))
        w.transient(self)
        s = self.mgr.settings
        ttk.Label(w, text=self.t("save_folder")).grid(row=0, column=0, padx=10, pady=8, sticky="w")
        folder = tk.StringVar(value=s["folder"])
        ttk.Entry(w, textvariable=folder, width=45).grid(row=0, column=1)
        ttk.Button(w, text="...", width=3, command=lambda: folder.set(
            filedialog.askdirectory(initialdir=folder.get()) or folder.get())).grid(row=0, column=2, padx=6)
        ttk.Label(w, text=self.t("connections")).grid(row=1, column=0, padx=10, pady=4, sticky="w")
        seg = tk.IntVar(value=s["segments"])
        ttk.Spinbox(w, from_=1, to=16, textvariable=seg, width=5).grid(row=1, column=1, sticky="w")
        ttk.Label(w, text=self.t("language")).grid(row=2, column=0, padx=10, pady=4, sticky="w")
        lang = ttk.Combobox(w, values=["العربية", "English"], state="readonly", width=12)
        lang.set("العربية" if self.ar else "English")
        lang.grid(row=2, column=1, sticky="w")
        org = tk.BooleanVar(value=s.get("organize", True))
        ttk.Checkbutton(w, text=self.t("organize"), variable=org).grid(
            row=3, column=0, columnspan=3, padx=10, pady=6, sticky="w")

        def ok():
            new_lang = "ar" if lang.get() == "العربية" else "en"
            changed = new_lang != s.get("lang")
            s.update(folder=folder.get(), segments=seg.get(), organize=org.get(), lang=new_lang)
            self.mgr.save()
            w.destroy()
            if changed:
                self.rebuild()
        ttk.Button(w, text=self.t("save"), command=ok).grid(row=4, column=1, pady=12)

    # ---------- list refresh ----------
    def render(self):
        total_speed, ids = 0, set()
        for t in list(self.mgr.tasks):
            if not self.match(t):
                continue
            ids.add(t.id)
            dl = t.status == "Downloading"
            pct = (t.downloaded / t.total * 100) if t.total else 0
            prog = (f"{'█' * int(pct // 10)}{'░' * (10 - int(pct // 10))} {pct:.0f}%"
                    if t.total else (fmt_size(t.downloaded) if t.downloaded else "-"))
            sp = t.speed if dl else 0
            eta = fmt_eta((t.total - t.downloaded) / sp) if sp > 0 and t.total else ""
            st = self.stat(t.status) + (f": {t.error[:35]}" if t.status == "Error" else "")
            if t.status == "Scheduled" and t.start_at:
                st = self.t("sched_at", t=datetime.fromtimestamp(t.start_at).strftime("%H:%M (%d/%m)"))
            vals = (t.filename or t.url, fmt_size(t.total), prog,
                    fmt_size(sp) + "/s" if sp else "", eta, st)
            if self.tree.exists(t.id):
                self.tree.item(t.id, values=vals)
            else:
                self.tree.insert("", "end", iid=t.id, values=vals)
        for t in list(self.mgr.tasks):
            if t.status == "Downloading":
                total_speed += t.speed
        for iid in self.tree.get_children():
            if iid not in ids:
                self.tree.delete(iid)
        srv = self.t("srv_on", p=PORT) if self.srv_ok else self.t("srv_off", p=PORT)
        self.status.config(text=f"{srv}   |   {self.t('speed')}: {fmt_size(total_speed)}/s")

    def refresh(self):
        self.mgr.check_schedule()
        while not self.cmds.empty():
            c = self.cmds.get()
            if c == "show":
                self.deiconify()
                self.lift()
            elif c == "quit":
                return self.quit_app()
        self.render()
        tasks = list(self.mgr.tasks)
        busy = any(t.active or t.status in ("Scheduled", "Queued") for t in tasks)
        if busy:
            self.was_busy = True
        elif self.shut.get() and self.was_busy:
            self.was_busy = False
            self.shut.set(False)
            self.after(100, self.do_shutdown)
        self.tick += 1
        if self.tick % 20 == 0:
            self.mgr.save()
        self.after(500, self.refresh)

    # ---------- tray / shutdown / quit ----------
    def _setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
            img = Image.new("RGBA", (64, 64), (26, 115, 232, 255))
            ImageDraw.Draw(img).polygon([(32, 52), (13, 30), (26, 30), (26, 10), (38, 10),
                                         (38, 30), (51, 30)], fill="white")
            menu = pystray.Menu(
                pystray.MenuItem(lambda item: self.t("tray_show"), lambda i, it: self.cmds.put("show"), default=True),
                pystray.MenuItem(lambda item: self.t("tray_quit"), lambda i, it: self.cmds.put("quit")))
            self.tray = pystray.Icon("FastDM", img, "FastDM", menu)
            self.tray.run_detached()
        except Exception:
            self.tray = None

    def do_shutdown(self):
        win = sys.platform.startswith("win")
        try:
            subprocess.Popen(["shutdown", "/s", "/t", "60"] if win else ["shutdown", "-h", "+1"])
        except OSError:
            return
        self.deiconify()
        self.lift()
        if not messagebox.askokcancel("FastDM", self.t("shutdown_msg")):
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
            self.withdraw()
        else:
            self.quit_app()


if __name__ == "__main__":
    App().mainloop()
