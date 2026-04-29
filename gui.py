import threading
from pathlib import Path
from tkinter import Tk, StringVar, IntVar, filedialog, colorchooser, messagebox
from tkinter import ttk
from PIL import Image, ImageTk

from main import SUPPORTED_EXTS, cutout, compose, save, collect_inputs, output_path

PREVIEW_MAX = 360


class App:
    def __init__(self, root: Tk):
        self.root = root
        root.title("bg-switcher")

        self.input_path: Path | None = None
        self.bg_image_path: Path | None = None
        self.bg_color = (255, 255, 255)
        self.cached_fg: Image.Image | None = None
        self.preview_img: ImageTk.PhotoImage | None = None
        self.batch_files: list[Path] = []
        self.running = False

        self.status = StringVar(value="选择一张图或一个文件夹")
        self.color_var = StringVar(value="#FFFFFF")
        self.fmt_var = StringVar(value="png")
        self.input_var = StringVar(value="")
        self.output_var = StringVar(value="")
        self.bg_image_var = StringVar(value="")
        self.progress_var = IntVar(value=0)

        self._build()

    def _build(self):
        pad = {"padx": 6, "pady": 4}
        frm = ttk.Frame(self.root, padding=8)
        frm.grid(row=0, column=0, sticky="nsew")

        ttk.Button(frm, text="选图片", command=self.pick_file).grid(row=0, column=0, **pad)
        ttk.Button(frm, text="选文件夹", command=self.pick_folder).grid(row=0, column=1, **pad)
        ttk.Label(frm, textvariable=self.input_var, foreground="#555").grid(row=0, column=2, columnspan=3, sticky="w", **pad)

        ttk.Button(frm, text="选颜色", command=self.pick_color).grid(row=1, column=0, **pad)
        self.color_swatch = ttk.Label(frm, textvariable=self.color_var, background="#FFFFFF", width=12, anchor="center", relief="solid")
        self.color_swatch.grid(row=1, column=1, **pad)
        ttk.Button(frm, text="选背景图", command=self.pick_bg_image).grid(row=1, column=2, **pad)
        ttk.Label(frm, textvariable=self.bg_image_var, foreground="#555").grid(row=1, column=3, columnspan=2, sticky="w", **pad)

        ttk.Label(frm, text="格式").grid(row=2, column=0, sticky="e", **pad)
        ttk.Combobox(frm, textvariable=self.fmt_var, values=["png", "jpg"], width=6, state="readonly").grid(row=2, column=1, sticky="w", **pad)
        ttk.Button(frm, text="选输出路径", command=self.pick_output).grid(row=2, column=2, **pad)
        ttk.Label(frm, textvariable=self.output_var, foreground="#555").grid(row=2, column=3, columnspan=2, sticky="w", **pad)

        self.preview_label = ttk.Label(frm, relief="sunken", anchor="center", text="(预览)")
        self.preview_label.grid(row=3, column=0, columnspan=5, padx=6, pady=8, sticky="nsew")
        self.preview_label.configure(width=50)

        self.progress = ttk.Progressbar(frm, variable=self.progress_var, maximum=100)
        self.progress.grid(row=4, column=0, columnspan=5, sticky="ew", padx=6, pady=2)

        self.run_btn = ttk.Button(frm, text="开始", command=self.run)
        self.run_btn.grid(row=5, column=0, **pad)
        ttk.Label(frm, textvariable=self.status, foreground="#0a0").grid(row=5, column=1, columnspan=4, sticky="w", **pad)

    def pick_file(self):
        p = filedialog.askopenfilename(filetypes=[("images", "*.jpg *.jpeg *.png *.webp *.bmp"), ("all", "*.*")])
        if not p:
            return
        self.input_path = Path(p)
        self.batch_files = []
        self.input_var.set(self.input_path.name)
        self.cached_fg = None
        self._async_cutout_preview(self.input_path)

    def pick_folder(self):
        p = filedialog.askdirectory()
        if not p:
            return
        self.input_path = Path(p)
        self.batch_files = collect_inputs(self.input_path)
        self.input_var.set(f"[文件夹] {self.input_path.name} ({len(self.batch_files)} 张)")
        self.cached_fg = None
        if self.batch_files:
            self.status.set("抠首图作为预览...")
            self._async_cutout_preview(self.batch_files[0])
        else:
            self.preview_label.configure(image="", text="(文件夹无图片)")
            self.status.set("文件夹里没有受支持的图片")

    def pick_color(self):
        rgb, hexstr = colorchooser.askcolor(initialcolor=self.color_var.get())
        if hexstr is None:
            return
        self.bg_color = tuple(int(c) for c in rgb)
        self.color_var.set(hexstr.upper())
        self.color_swatch.configure(background=hexstr)
        self.bg_image_path = None
        self.bg_image_var.set("")
        self._refresh_preview()

    def pick_bg_image(self):
        p = filedialog.askopenfilename(filetypes=[("images", "*.jpg *.jpeg *.png *.webp *.bmp")])
        if not p:
            return
        self.bg_image_path = Path(p)
        self.bg_image_var.set(self.bg_image_path.name)
        self._refresh_preview()

    def pick_output(self):
        if self.input_path and self.input_path.is_dir():
            p = filedialog.askdirectory()
        else:
            p = filedialog.asksaveasfilename(defaultextension=f".{self.fmt_var.get()}")
        if p:
            self.output_var.set(p)

    def _async_cutout_preview(self, src: Path):
        self.status.set("抠图中...")
        self.preview_label.configure(image="", text="抠图中...")

        def worker():
            try:
                fg = cutout(src)
                self.root.after(0, self._on_cutout_done, fg)
            except Exception as e:
                self.root.after(0, lambda: self.status.set(f"失败: {e}"))

        threading.Thread(target=worker, daemon=True).start()

    def _on_cutout_done(self, fg: Image.Image):
        self.cached_fg = fg
        self.status.set("就绪")
        self._refresh_preview()

    def _refresh_preview(self):
        if self.cached_fg is None:
            return
        bg_img = Image.open(self.bg_image_path) if self.bg_image_path else None
        composed = compose(self.cached_fg, bg_img, self.bg_color if bg_img is None else None)
        thumb = composed.copy()
        thumb.thumbnail((PREVIEW_MAX, PREVIEW_MAX))
        self.preview_img = ImageTk.PhotoImage(thumb)
        self.preview_label.configure(image=self.preview_img, text="")

    def run(self):
        if not self.input_path:
            messagebox.showwarning("提示", "请先选输入")
            return
        if self.running:
            return
        out_arg = Path(self.output_var.get()) if self.output_var.get() else None
        fmt = self.fmt_var.get()
        bg_img = Image.open(self.bg_image_path) if self.bg_image_path else None
        bg_color = None if bg_img else self.bg_color
        files = collect_inputs(self.input_path)
        batch = self.input_path.is_dir()
        total = len(files)
        if total == 0:
            messagebox.showwarning("提示", "没有可处理的图片")
            return

        self.running = True
        self.run_btn.configure(state="disabled")
        self.progress.configure(maximum=total)
        self.progress_var.set(0)

        def worker():
            ok = 0
            for i, src in enumerate(files, 1):
                try:
                    reuse = (self.cached_fg is not None) and (
                        (not batch and src == self.input_path) or
                        (batch and self.batch_files and src == self.batch_files[0])
                    )
                    fg = self.cached_fg if reuse else cutout(src)
                    out_img = compose(fg, bg_img, bg_color)
                    dst = output_path(src, out_arg, fmt, batch)
                    save(out_img, dst, fmt)
                    ok += 1
                    self.root.after(0, lambda i=i, s=src: (self.progress_var.set(i), self.status.set(f"处理 {i}/{total} {s.name}")))
                except Exception as e:
                    self.root.after(0, lambda e=e, s=src, i=i: (self.progress_var.set(i), self.status.set(f"跳过 {s.name}: {e}")))
            self.root.after(0, lambda: (self.status.set(f"完成 {ok}/{total}"), self.run_btn.configure(state="normal")))
            self.running = False

        self.status.set("处理中...")
        threading.Thread(target=worker, daemon=True).start()


def main():
    root = Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
