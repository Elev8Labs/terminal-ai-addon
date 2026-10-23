import ctypes
import json
import os
import queue
import shutil
import sys
import threading
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageEnhance, ImageTk

from ai_assistant import SessionMemory, ensure_model, stream_chat
from consent import require_runtime
from paths import is_windows, project_root

POLL_MS = 250
MAX_WINDOW_OUTPUT = 20000
PROJECT_ROOT = project_root()
COVER_PATH = os.path.join(PROJECT_ROOT, "logo.png")


def pid_alive(pid):
    if not pid:
        return False
    if is_windows():
        SYNCHRONIZE = 0x00100000
        handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, int(pid))
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
            return True
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


ROLE_META = {
    "ready": {"label": "", "fill": "#141414", "outline": "#2a2a2a", "text": "#f3f3f3"},
    "meta": {"label": "OWL", "fill": "#121212", "outline": "#262626", "text": "#bdbdbd"},
    "cmd": {"label": "TERM", "fill": "#101010", "outline": "#2a2a2a", "text": "#f5f5f5"},
    "out": {"label": "TERM", "fill": "#101010", "outline": "#2a2a2a", "text": "#d4d4d4"},
    "user": {"label": "YOU", "fill": "#171717", "outline": "#333333", "text": "#f7f7f7"},
    "ai": {"label": "OWL", "fill": "#141414", "outline": "#2c2c2c", "text": "#f3f3f3"},
    "err": {"label": "OWL", "fill": "#1a1010", "outline": "#5a2a2a", "text": "#ff8a80"},
}


def rounded_rect_points(x1, y1, x2, y2, radius=18):
    r = min(radius, max(0, (x2 - x1) / 2), max(0, (y2 - y1) / 2))
    return [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]


def dim_cover(path):
    image = Image.open(path).convert("RGBA")
    image = ImageEnhance.Brightness(image).enhance(0.42)
    veil = Image.new("RGBA", image.size, (0, 0, 0, 110))
    return Image.alpha_composite(image, veil)


class OwlWindow:
    def __init__(self, session_dir, shell_pid):
        self.session_dir = session_dir
        self.shell_pid = shell_pid
        self.events_path = os.path.join(session_dir, "events.jsonl")
        self.stop_path = os.path.join(session_dir, "stop")
        self.events_offset = 0
        self.ui_queue = queue.Queue()
        self.work_queue = queue.Queue()
        self.closed = False
        self.conversation_started = False
        self.model_ready = threading.Event()
        self.memory = SessionMemory()
        self.messages = []
        self.scroll = 0
        self.content_height = 0
        self.bg_item = None
        self.ready_item = None
        self.cover_photo = None
        self.cover_src = dim_cover(COVER_PATH)
        self.input_box = None

        self.root = tk.Tk()
        self.root.title("OWL")
        self.root.geometry("760x820")
        self.root.minsize(520, 620)
        self.root.configure(bg="#000000")
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.font_ready = self._font(["Segoe UI", "DejaVu Sans", "Helvetica"], 26)
        self.font_label = self._font(["Segoe UI", "DejaVu Sans", "Helvetica"], 8)
        self.font_body = self._font(["Segoe UI", "DejaVu Sans", "Helvetica"], 12)
        self.font_input = self._font(["Segoe UI", "DejaVu Sans", "Helvetica"], 11)

        self.canvas = tk.Canvas(
            self.root,
            bg="#000000",
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        self.input_canvas = tk.Canvas(
            self.root,
            bg="#000000",
            height=86,
            highlightthickness=0,
            bd=0,
        )
        self.input_canvas.pack(fill="x", side="bottom")

        self.placeholder = "ASK OWL"
        self.entry = tk.Entry(
            self.input_canvas,
            bg="#141414",
            fg="#6f6f6f",
            insertbackground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=self.font_input,
        )
        self.entry.insert(0, self.placeholder)
        self.entry.bind("<Return>", self.on_send)
        self.entry.bind("<FocusIn>", self.on_focus_in)
        self.entry.bind("<FocusOut>", self.on_focus_out)
        self.entry_window = None

        self.canvas.bind("<Configure>", self.on_resize)
        self.canvas.bind("<MouseWheel>", self.on_mousewheel)
        self.canvas.bind("<Button-4>", self.on_mousewheel)
        self.canvas.bind("<Button-5>", self.on_mousewheel)
        self.input_canvas.bind("<Configure>", self.draw_input_bar)

        threading.Thread(target=self.worker, daemon=True).start()
        self.root.after(80, self.show_ready)
        self.root.after(120, self.bootstrap_model)
        self.root.after(POLL_MS, self.tick)

    def _font(self, families, size):
        available = set(tkfont.families(self.root))
        for family in families:
            if family in available:
                return tkfont.Font(root=self.root, family=family, size=size)
        fallback = "Segoe UI" if is_windows() else "DejaVu Sans"
        return tkfont.Font(root=self.root, family=fallback, size=size)

    def show_ready(self):
        self.draw_background()
        self.draw_input_bar()
        self.place_ready("READY")

    def place_ready(self, text):
        width = self.canvas.winfo_width() or 760
        height = self.canvas.winfo_height() or 720
        if self.ready_item:
            self.canvas.itemconfigure(self.ready_item, text=text)
            self.canvas.coords(self.ready_item, width / 2, height * 0.74)
            return
        self.ready_item = self.canvas.create_text(
            width / 2,
            height * 0.74,
            text=text,
            fill="#eaeaea",
            font=self.font_ready,
            anchor="center",
        )

    def hide_ready(self):
        if self.ready_item:
            self.canvas.delete(self.ready_item)
            self.ready_item = None
        self.conversation_started = True

    def draw_background(self):
        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)
        size = max(1, min(width, height))
        image = self.cover_src.copy()
        image.thumbnail((size, size), Image.Resampling.LANCZOS)
        self.cover_photo = ImageTk.PhotoImage(image)
        if self.bg_item:
            self.canvas.coords(self.bg_item, width / 2, height / 2)
            self.canvas.itemconfigure(self.bg_item, image=self.cover_photo)
        else:
            self.bg_item = self.canvas.create_image(
                width / 2,
                height / 2,
                image=self.cover_photo,
                anchor="center",
            )
        self.canvas.tag_lower(self.bg_item)
        if self.ready_item:
            self.canvas.coords(self.ready_item, width / 2, height * 0.74)
            self.canvas.tag_raise(self.ready_item)

    def draw_input_bar(self, _event=None):
        canvas = self.input_canvas
        canvas.delete("input_chrome")
        width = max(canvas.winfo_width(), 40)
        height = max(canvas.winfo_height(), 70)
        pad_x, pad_y = 22, 16
        x1, y1, x2, y2 = pad_x, pad_y, width - pad_x, height - pad_y
        canvas.create_polygon(
            rounded_rect_points(x1, y1, x2, y2, radius=22),
            smooth=True,
            splinesteps=36,
            fill="#141414",
            outline="#2c2c2c",
            tags="input_chrome",
        )
        if self.entry_window is None:
            self.entry_window = canvas.create_window(
                pad_x + 18,
                height / 2,
                window=self.entry,
                anchor="w",
            )
        else:
            canvas.coords(self.entry_window, pad_x + 18, height / 2)
        canvas.itemconfigure(self.entry_window, width=max(width - (pad_x + 18) * 2, 80))

    def on_resize(self, _event=None):
        self.draw_background()
        self.relayout()

    def on_mousewheel(self, event):
        if event.num == 4 or event.delta > 0:
            self.scroll = max(0, self.scroll - 48)
        else:
            self.scroll = min(self.max_scroll(), self.scroll + 48)
        self.relayout()

    def max_scroll(self):
        view = max(self.canvas.winfo_height(), 1)
        return max(0, self.content_height - view + 28)

    def scroll_to_end(self):
        self.scroll = self.max_scroll()
        self.relayout()

    def add_line(self, text, role):
        if not self.conversation_started:
            self.hide_ready()
        style = ROLE_META.get(role, ROLE_META["ai"])
        label_item = None
        if style["label"]:
            label_item = self.canvas.create_text(
                24,
                24,
                text=style["label"],
                fill="#7a7a7a",
                font=self.font_label,
                anchor="nw",
            )
        text_item = self.canvas.create_text(
            24,
            24,
            text=text or " ",
            fill=style["text"],
            font=self.font_body,
            anchor="nw",
            width=320,
        )
        box_item = self.canvas.create_polygon(
            rounded_rect_points(24, 24, 120, 80, radius=18),
            smooth=True,
            splinesteps=36,
            fill=style["fill"],
            outline=style["outline"],
        )
        self.canvas.tag_raise(text_item, box_item)
        if label_item:
            self.canvas.tag_raise(label_item)
        self.messages.append(
            {
                "role": role,
                "text": text,
                "label": label_item,
                "box": box_item,
                "text_item": text_item,
            }
        )
        self.relayout()
        self.scroll_to_end()

    def append_last(self, text):
        if not self.messages:
            self.add_line(text, "ai")
            return
        last = self.messages[-1]
        last["text"] += text
        self.canvas.itemconfigure(last["text_item"], text=last["text"] or " ")
        self.relayout()
        self.scroll_to_end()

    def relayout(self):
        canvas_w = max(self.canvas.winfo_width(), 200)
        max_inner = int(canvas_w * 0.70)
        y = 28 - self.scroll
        pad_x, pad_y, radius = 16, 12, 18

        for msg in self.messages:
            self.canvas.itemconfigure(msg["text_item"], width=max_inner)
            bbox = self.canvas.bbox(msg["text_item"])
            if not bbox:
                continue
            text_w = max(bbox[2] - bbox[0], 24)
            text_h = max(bbox[3] - bbox[1], 16)
            bubble_w = min(max_inner + pad_x * 2, text_w + pad_x * 2)
            bubble_h = text_h + pad_y * 2

            if msg["role"] == "user":
                x1 = canvas_w - 28 - bubble_w
            else:
                x1 = 28
            x2 = x1 + bubble_w

            label_h = 0
            if msg["label"]:
                self.canvas.coords(msg["label"], x1 + 4, y)
                label_h = 18

            y1 = y + label_h
            y2 = y1 + bubble_h
            self.canvas.coords(
                msg["box"],
                *rounded_rect_points(x1, y1, x2, y2, radius=radius),
            )
            self.canvas.coords(msg["text_item"], x1 + pad_x, y1 + pad_y)
            self.canvas.tag_raise(msg["text_item"], msg["box"])
            if msg["label"]:
                self.canvas.tag_raise(msg["label"])
            y = y2 + 14

        self.content_height = y + self.scroll
        if self.bg_item:
            self.canvas.tag_lower(self.bg_item)

    def on_focus_in(self, _event=None):
        if self.entry.get() == self.placeholder:
            self.entry.delete(0, "end")
            self.entry.configure(fg="#f5f5f5")

    def on_focus_out(self, _event=None):
        if not self.entry.get().strip():
            self.entry.delete(0, "end")
            self.entry.insert(0, self.placeholder)
            self.entry.configure(fg="#6f6f6f")

    def on_send(self, _event=None):
        text = self.entry.get().strip()
        if not text or text == self.placeholder:
            return "break"
        self.entry.delete(0, "end")
        self.ui_queue.put(("add", text, "user"))
        self.work_queue.put({"type": "chat", "text": text})
        return "break"

    def bootstrap_model(self):
        def run():
            ok, message = ensure_model()
            if ok:
                self.model_ready.set()
            else:
                self.ui_queue.put(("ready", message.upper()))
                self.ui_queue.put(("add", message, "err"))

        threading.Thread(target=run, daemon=True).start()

    def shell_alive(self):
        return pid_alive(self.shell_pid)

    def read_new_events(self):
        if not os.path.exists(self.events_path):
            return
        try:
            with open(self.events_path, "r", encoding="utf-8") as handle:
                handle.seek(self.events_offset)
                lines = handle.readlines()
                self.events_offset = handle.tell()
        except OSError:
            return

        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            event["type"] = "terminal"
            self.work_queue.put(event)

    def worker(self):
        while not self.closed:
            try:
                event = self.work_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            if event.get("type") == "chat":
                self.handle_chat(event.get("text") or "")
            else:
                self.handle_terminal(event)

    def wait_for_model(self):
        if not self.model_ready.wait(timeout=180):
            self.ui_queue.put(("add", "Owl is still starting. Try again in a moment.", "err"))
            return False
        return True

    def stream_reply(self):
        reply = []
        self.ui_queue.put(("add", "", "ai"))
        try:
            for chunk in stream_chat(self.memory.build_messages()):
                if self.closed:
                    break
                reply.append(chunk)
                self.ui_queue.put(("append", chunk))
        except Exception as exc:
            self.ui_queue.put(("add", f"Could not reach the model: {exc}", "err"))
            return ""
        text = "".join(reply).strip()
        if text:
            self.memory.add_assistant(text)
        return text

    def handle_terminal(self, event):
        if not self.wait_for_model():
            return
        cmd = event.get("cmd") or ""
        cwd = event.get("cwd") or ""
        status = event.get("status", 0)
        output = event.get("output") or ""
        shown = (
            output
            if len(output) <= MAX_WINDOW_OUTPUT
            else output[:MAX_WINDOW_OUTPUT] + "\n... [truncated]\n"
        )

        self.memory.record_action(cmd, output, status, cwd)
        self.memory.add_user(
            "A command just ran in the terminal.\n"
            f"Directory: {cwd}\n"
            f"Exit status: {status}\n"
            f"Command: {cmd}\n"
            f"Output:\n{shown or '(no output)'}"
        )

        block = f"$ {cmd}"
        if shown.strip():
            block += "\n\n" + shown.rstrip()
        self.ui_queue.put(("add", block, "cmd"))
        self.stream_reply()

    def handle_chat(self, text):
        if not self.wait_for_model():
            return
        self.memory.add_user(text)
        self.stream_reply()

    def drain_ui(self):
        while True:
            try:
                item = self.ui_queue.get_nowait()
            except queue.Empty:
                break
            kind = item[0]
            if kind == "add":
                _, text, role = item
                self.add_line(text, role)
            elif kind == "append":
                _, text = item
                self.append_last(text)
            elif kind == "ready":
                _, text = item
                if not self.conversation_started:
                    self.place_ready(text)

    def tick(self):
        if self.closed:
            return
        if os.path.exists(self.stop_path):
            self.close()
            return
        self.read_new_events()
        self.drain_ui()
        if not self.shell_alive():
            self.close()
            return
        self.root.after(POLL_MS, self.tick)

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            with open(self.stop_path, "w", encoding="utf-8") as handle:
                handle.write("1")
        except OSError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass


    def run(self):
        self.root.mainloop()


def _wipe_session(session_dir):
    try:
        shutil.rmtree(session_dir, ignore_errors=True)
    except OSError:
        pass


def run_sidecar(session_dir, shell_pid):
    os.makedirs(session_dir, mode=0o700, exist_ok=True)
    ok, errors = require_runtime()
    if not ok:
        print("\n".join(errors), file=sys.stderr)
        _wipe_session(session_dir)
        raise SystemExit(1)
    try:
        OwlWindow(session_dir, shell_pid).run()
    finally:
        if not pid_alive(shell_pid):
            _wipe_session(session_dir)
