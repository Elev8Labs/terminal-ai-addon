import ctypes
import json
import os
import queue
import shutil
import sys
import threading
import tkinter as tk
from tkinter import font as tkfont

try:
    from PIL import Image, ImageEnhance, ImageTk
    HAS_PIL_TK = True
except Exception:
    Image = None
    ImageEnhance = None
    ImageTk = None
    HAS_PIL_TK = False

from ai_assistant import SessionMemory, ensure_model, get_model_name, stream_chat
from consent import require_runtime
from paths import is_windows, project_root

# Enable High-DPI awareness on Windows before initializing Tkinter to prevent cursor offset bugs
if is_windows():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

POLL_MS = 250
MAX_WINDOW_OUTPUT = 20000
PROJECT_ROOT = project_root()
def _resolve_cover_path():
    for name in ("logo.png", "loogo.png"):
        p = os.path.join(PROJECT_ROOT, name)
        if os.path.isfile(p):
            return p
    return None

COVER_PATH = _resolve_cover_path()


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
    "ready": {"label": "", "text": "#f3f3f3"},
    "meta": {"label": "OWL", "text": "#8b949e"},
    "cmd": {"label": "TERM", "text": "#3fb950"},
    "out": {"label": "", "text": "#c9d1d9"},
    "user": {"label": "YOU", "text": "#58a6ff"},
    "ai": {"label": "OWL", "text": "#f0f6fc"},
    "err": {"label": "OWL", "text": "#ff7b72"},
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


def make_cover(path, brightness, alpha_scale=1.0):
    if not HAS_PIL_TK or Image is None:
        return None
    if not path or not os.path.isfile(path):
        return Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    try:
        image = Image.open(path).convert("RGBA")
        gray = image.convert("L")
        mask = gray.point(lambda p: 255 if p > 25 else 0)
        enhancer = ImageEnhance.Brightness(image)
        adjusted = enhancer.enhance(brightness)
        final_alpha = mask.point(lambda p: int(p * alpha_scale))
        adjusted.putalpha(final_alpha)
        return adjusted
    except Exception:
        return Image.new("RGBA", (512, 512), (0, 0, 0, 0))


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
        self.user_scrolled_up = False
        self.bg_item = None
        self.ready_item = None
        self.cover_photo = None
        self.cover_ready = make_cover(COVER_PATH, brightness=0.95, alpha_scale=0.90)
        self.cover_dimmed = make_cover(COVER_PATH, brightness=0.45, alpha_scale=0.30)
        self.cover_src = self.cover_ready
        self.input_box = None
        self.thinking_timer = None
        self.thinking_dots = 1
        self.active_ai_msg = None

        self.root = tk.Tk()
        self.root.title("OWL")
        self.root.geometry("760x820")
        self.root.minsize(520, 620)
        self.root.configure(bg="#000000")
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.font_ready = self._font(["Consolas", "Cascadia Code", "DejaVu Sans Mono", "Courier New"], 26)
        self.font_label = self._font(["Consolas", "Cascadia Code", "DejaVu Sans Mono", "Courier New"], 9)
        self.font_body = self._font(["Consolas", "Cascadia Code", "DejaVu Sans Mono", "Courier New"], 11)
        self.entry_font = self.font_body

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
        self.max_input_lines = 8
        self._input_lines = 1
        self._input_scrollable = False
        self.entry_scroll = tk.Scrollbar(
            self.input_canvas,
            orient="vertical",
            bg="#21262d",
            troughcolor="#161b22",
            activebackground="#58a6ff",
            relief="flat",
            bd=0,
            width=10,
        )
        self.entry = tk.Text(
            self.input_canvas,
            height=1,
            wrap="word",
            bg="#161b22",
            fg="#8b949e",
            insertbackground="#ffffff",
            insertwidth=2,
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=0,
            pady=0,
            font=self.entry_font,
            exportselection=False,
            undo=True,
            yscrollcommand=self.entry_scroll.set,
        )
        self.entry_scroll.configure(command=self.entry.yview)
        self.entry.insert("1.0", self.placeholder)
        self.entry.bind("<Return>", self.on_send)
        self.entry.bind("<KP_Enter>", self.on_send)
        self.entry.bind("<Shift-Return>", self.on_shift_return)
        self.entry.bind("<Tab>", lambda _e: "break")
        self.entry.bind("<FocusIn>", self.on_focus_in)
        self.entry.bind("<FocusOut>", self.on_focus_out)
        self.entry.bind("<KeyRelease>", self.on_entry_key)
        self.entry.bind("<<Paste>>", self.on_entry_paste)
        self.entry.bind("<<Cut>>", self.on_entry_paste)
        self.entry.bind("<MouseWheel>", self.on_entry_mousewheel)
        self.entry.bind("<Button-4>", self.on_entry_mousewheel)
        self.entry.bind("<Button-5>", self.on_entry_mousewheel)
        self.entry_window = None
        self.entry_scroll_window = None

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
        self.conversation_started = True
        if self.ready_item:
            self.canvas.delete(self.ready_item)
            self.ready_item = None
        self.cover_src = self.cover_dimmed
        self.draw_background()

    def draw_background(self):
        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)
        if HAS_PIL_TK and self.cover_src is not None and Image is not None and ImageTk is not None:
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
            fill="#161b22",
            outline="#30363d",
            tags="input_chrome",
        )
        # Send button icon on the bottom-right of the pill (centered when 1 line)
        btn_x = width - pad_x - 24
        btn_y = height - pad_y - 27
        send_btn = canvas.create_text(
            btn_x,
            btn_y,
            text="➤",
            fill="#58a6ff",
            font=self._font(["Segoe UI Symbol", "DejaVu Sans", "Arial"], 13),
            anchor="center",
            tags=("input_chrome", "send_btn"),
        )
        canvas.tag_bind(send_btn, "<Button-1>", lambda e: self.on_send())
        canvas.tag_bind(send_btn, "<Enter>", lambda e: canvas.itemconfigure(send_btn, fill="#79c0ff"))
        canvas.tag_bind(send_btn, "<Leave>", lambda e: canvas.itemconfigure(send_btn, fill="#58a6ff"))

        scroll_reserve = 14 if self._input_scrollable else 0
        entry_width = max(width - (pad_x + 18) * 2 - 36 - scroll_reserve, 80)
        line_h = max(self.font_body.metrics("linespace"), 20)
        entry_height = max(line_h + 2, self._input_lines * line_h + 2)
        if self.entry_window is None:
            self.entry_window = canvas.create_window(
                pad_x + 18,
                height / 2,
                window=self.entry,
                anchor="w",
            )
        else:
            canvas.coords(self.entry_window, pad_x + 18, height / 2)
        canvas.itemconfigure(self.entry_window, width=entry_width, height=entry_height)

        if self._input_scrollable:
            sb_x = pad_x + 18 + entry_width + 4
            if self.entry_scroll_window is None:
                self.entry_scroll_window = canvas.create_window(
                    sb_x,
                    height / 2,
                    window=self.entry_scroll,
                    anchor="w",
                    height=entry_height,
                )
            else:
                canvas.coords(self.entry_scroll_window, sb_x, height / 2)
                canvas.itemconfigure(self.entry_scroll_window, height=entry_height, state="normal")
        elif self.entry_scroll_window is not None:
            canvas.itemconfigure(self.entry_scroll_window, state="hidden")

        if _event is not None:
            self.root.after_idle(self.update_input_height)

    def _measure_input_lines(self):
        try:
            res = self.entry.count("1.0", "end", "displaylines")
            if res and res[0]:
                return int(res[0])
        except Exception:
            pass
        text = self.entry.get("1.0", "end-1c")
        return max(1, text.count("\n") + 1)

    def update_input_height(self, _event=None):
        raw_lines = self._measure_input_lines()
        lines = max(1, min(self.max_input_lines, raw_lines))
        scrollable = raw_lines > self.max_input_lines
        if lines != self._input_lines or scrollable != self._input_scrollable:
            self._input_lines = lines
            self._input_scrollable = scrollable
            self.entry.configure(height=lines)
            line_h = max(self.font_body.metrics("linespace"), 20)
            target_h = 86 + (lines - 1) * line_h
            self.input_canvas.configure(height=target_h)
            self.draw_input_bar()
        try:
            self.entry.see("insert")
        except Exception:
            pass

    def on_entry_key(self, _event=None):
        self.root.after_idle(self.update_input_height)

    def on_entry_paste(self, _event=None):
        self.root.after_idle(self.update_input_height)

    def on_shift_return(self, _event=None):
        self.entry.insert("insert", "\n")
        self.root.after_idle(self.update_input_height)
        return "break"

    def on_entry_mousewheel(self, event):
        if not self._input_scrollable:
            return "break"
        if event.num == 4 or event.delta > 0:
            self.entry.yview_scroll(-2, "units")
        else:
            self.entry.yview_scroll(2, "units")
        return "break"

    def on_resize(self, _event=None):
        self.draw_background()
        self.relayout()

    def on_mousewheel(self, event):
        if event.num == 4 or event.delta > 0:
            self.scroll = max(0, self.scroll - 48)
        else:
            self.scroll = min(self.max_scroll(), self.scroll + 48)

        # Smart scroll: if user scrolled away from the bottom, pause auto-scroll
        max_s = self.max_scroll()
        if max_s > 0 and self.scroll < (max_s - 36):
            self.user_scrolled_up = True
        else:
            self.user_scrolled_up = False
        self.relayout()

    def max_scroll(self):
        view = max(self.canvas.winfo_height(), 1)
        return max(0, self.content_height - view + 28)

    def scroll_to_end(self, force=False):
        if force or not self.user_scrolled_up:
            self.scroll = self.max_scroll()
            self.relayout()

    def start_thinking(self):
        if not self.active_ai_msg or not self.active_ai_msg.get("label"):
            return
        self.thinking_dots = 1
        self._animate_thinking()

    def _animate_thinking(self):
        if not self.active_ai_msg or not self.active_ai_msg.get("label"):
            return
        dots = "." * self.thinking_dots
        try:
            self.canvas.itemconfigure(self.active_ai_msg["label"], text=f"OWL {dots}")
            self.thinking_dots = (self.thinking_dots % 3) + 1
            self.thinking_timer = self.root.after(350, self._animate_thinking)
        except Exception:
            pass

    def stop_thinking(self):
        if self.thinking_timer:
            try:
                self.root.after_cancel(self.thinking_timer)
            except Exception:
                pass
            self.thinking_timer = None
        if self.active_ai_msg and self.active_ai_msg.get("label"):
            try:
                self.canvas.itemconfigure(self.active_ai_msg["label"], text="OWL")
            except Exception:
                pass
        self.active_ai_msg = None

    def copy_to_clipboard(self, msg_obj, item_id):
        text_to_copy = msg_obj.get("text", "").rstrip(" ✓").strip()
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text_to_copy)
            self.canvas.itemconfigure(item_id, text="✓ Copied!", fill="#3fb950")
            self.root.after(1500, lambda: self.canvas.itemconfigure(item_id, text="📋 Copy", fill="#8b949e"))
        except Exception:
            pass

    def add_line(self, text, role):
        if not self.conversation_started:
            self.hide_ready()
        style = ROLE_META.get(role, ROLE_META["ai"])
        label_item = None
        if style.get("label"):
            label_color = "#3fb950" if role == "cmd" else ("#58a6ff" if role in ("ai", "user") else "#8b949e")
            if role == "err":
                label_color = "#ff7b72"
            label_item = self.canvas.create_text(
                28,
                28,
                text=style["label"],
                fill=label_color,
                font=self.font_label,
                anchor="nw",
            )
        text_item = self.canvas.create_text(
            28,
            28,
            text=text or " ",
            fill=style["text"],
            font=self.font_body,
            anchor="nw",
            width=max(self.canvas.winfo_width() - 56, 200),
        )
        if label_item:
            self.canvas.tag_raise(label_item)
        self.canvas.tag_raise(text_item)

        copy_item = None
        if role == "ai":
            copy_item = self.canvas.create_text(
                28,
                28,
                text="📋 Copy",
                fill="#8b949e",
                font=self.font_label,
                anchor="nw",
                state="hidden",
            )
            self.canvas.tag_bind(
                copy_item,
                "<Button-1>",
                lambda e, m=None, it=copy_item: self.copy_to_clipboard(m, it),
            )
            self.canvas.tag_bind(
                copy_item,
                "<Enter>",
                lambda e, it=copy_item: self.canvas.itemconfigure(it, fill="#58a6ff"),
            )
            self.canvas.tag_bind(
                copy_item,
                "<Leave>",
                lambda e, it=copy_item: self.canvas.itemconfigure(it, fill="#8b949e"),
            )

        msg_obj = {
            "role": role,
            "text": text,
            "label": label_item,
            "box": None,
            "text_item": text_item,
            "copy_item": copy_item,
        }
        if copy_item:
            self.canvas.tag_bind(
                copy_item,
                "<Button-1>",
                lambda e, m=msg_obj, it=copy_item: self.copy_to_clipboard(m, it),
            )
        self.messages.append(msg_obj)
        if role == "ai":
            self.active_ai_msg = msg_obj
        self.relayout()
        if role in ("user", "cmd"):
            self.user_scrolled_up = False
            self.scroll_to_end(force=True)
        else:
            self.scroll_to_end(force=False)

    def append_last(self, text):
        if self.thinking_timer:
            self.stop_thinking()
        if not self.messages:
            self.add_line(text, "ai")
            return
        last = self.messages[-1]
        last["text"] += text
        self.canvas.itemconfigure(last["text_item"], text=last["text"] or " ")
        self.relayout()
        self.scroll_to_end(force=False)

    def finish_ai_reply(self):
        if not self.messages:
            return
        for msg in reversed(self.messages):
            if msg["role"] == "ai":
                if msg["text"] and not msg["text"].endswith(" ✓"):
                    msg["text"] += "  ✓"
                    self.canvas.itemconfigure(msg["text_item"], text=msg["text"])
                if msg.get("copy_item") and msg["text"].strip():
                    self.canvas.itemconfigure(msg["copy_item"], state="normal")
                break
        self.relayout()
        self.scroll_to_end(force=False)

    def relayout(self):
        canvas_w = max(self.canvas.winfo_width(), 200)
        content_w = max(canvas_w - 56, 150)
        y = 28 - self.scroll

        for msg in self.messages:
            if not msg["text"].strip():
                self.canvas.itemconfigure(msg["text_item"], state="hidden")
                if msg.get("copy_item"):
                    self.canvas.itemconfigure(msg["copy_item"], state="hidden")
                if msg["label"]:
                    self.canvas.coords(msg["label"], 28, y)
                    self.canvas.tag_raise(msg["label"])
                    y += 24
                continue

            self.canvas.itemconfigure(msg["text_item"], state="normal")
            self.canvas.itemconfigure(msg["text_item"], width=content_w)
            bbox = self.canvas.bbox(msg["text_item"])
            if not bbox:
                continue
            text_h = max(bbox[3] - bbox[1], 16)

            x1 = 28
            label_h = 0
            if msg["label"]:
                self.canvas.coords(msg["label"], x1, y)
                self.canvas.tag_raise(msg["label"])
                label_h = 22

            self.canvas.coords(msg["text_item"], x1, y + label_h)
            self.canvas.tag_raise(msg["text_item"])
            y += label_h + text_h + 8

            if msg.get("copy_item") and self.canvas.itemcget(msg["copy_item"], "state") != "hidden":
                self.canvas.coords(msg["copy_item"], x1, y)
                self.canvas.tag_raise(msg["copy_item"])
                y += 24

            y += 8

        self.content_height = y + self.scroll
        if self.bg_item:
            self.canvas.tag_lower(self.bg_item)

    def on_focus_in(self, _event=None):
        if self.entry.get("1.0", "end-1c") == self.placeholder:
            self.entry.delete("1.0", "end")
            self.entry.configure(fg="#f5f5f5")
            self.update_input_height()

    def on_focus_out(self, _event=None):
        if not self.entry.get("1.0", "end-1c").strip():
            self.entry.delete("1.0", "end")
            self.entry.insert("1.0", self.placeholder)
            self.entry.configure(fg="#6f6f6f")
            self.update_input_height()

    def on_send(self, _event=None):
        text = self.entry.get("1.0", "end-1c").strip()
        if not text or text == self.placeholder:
            return "break"
        self.entry.delete("1.0", "end")
        self.update_input_height()
        self.user_scrolled_up = False
        self.ui_queue.put(("add", text, "user"))
        self.work_queue.put({"type": "chat", "text": text})
        return "break"

    def bootstrap_model(self):
        def run():
            ok, message = ensure_model()
            if ok:
                self.model_ready.set()
                self.ui_queue.put(("ready", f"READY: {get_model_name().upper()}"))
            else:
                self.ui_queue.put(("ready", "OFFLINE"))
                self.ui_queue.put(("add", f"{message}\nTip: Run 'ollama serve' or start LM Studio (port 1234).", "err"))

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
        if not self.model_ready.is_set():
            # Dynamically re-check! If the user started Ollama or pulled a model while the window was open, connect immediately!
            ok, message = ensure_model()
            if ok:
                self.model_ready.set()
                self.ui_queue.put(("ready", f"READY: {get_model_name().upper()}"))
                return True
            self.ui_queue.put(("add", f"{message}\nTip: Run 'ollama serve' or start LM Studio (port 1234).", "err"))
            return False
        return True

    def stream_reply(self):
        reply = []
        self.ui_queue.put(("add", "", "ai"))
        self.ui_queue.put(("start_thinking",))
        try:
            for chunk in stream_chat(self.memory.build_messages()):
                if self.closed:
                    break
                reply.append(chunk)
                self.ui_queue.put(("append", chunk))
        except Exception as exc:
            self.ui_queue.put(("add", f"Could not reach the model: {exc}", "err"))
            return ""
        finally:
            self.ui_queue.put(("stop_thinking",))
        text = "".join(reply).strip()
        if not text:
            text = "Command executed. No errors or deprecations detected."
            self.ui_queue.put(("append", text))
        if text:
            self.memory.add_assistant(text)
            self.ui_queue.put(("finish_ai",))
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
            elif kind == "start_thinking":
                self.start_thinking()
            elif kind == "stop_thinking":
                self.stop_thinking()
            elif kind == "finish_ai":
                self.finish_ai_reply()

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
        self.stop_thinking()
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
