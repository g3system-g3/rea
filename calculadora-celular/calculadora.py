"""Calculadora com visual do Windows 11 e porcentagem estilo celular (Tkinter).

Execute com:  python calculadora.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import tkinter as tk
import tkinter.font as tkfont
from datetime import datetime
from decimal import Decimal
from tkinter import messagebox, simpledialog

import loja
from calc_engine import (DIVIDE, MINUS, PLUS, TIMES, Calculator, display,
                         format_number, parse_value, to_input)

APP_ID = "G3.CalculadoraCelular"
DEFAULT_GEOMETRY = "340x540"


# --------------------------------------------------------------------------
# Tamanho e posição da janela, lembrados entre aberturas
# --------------------------------------------------------------------------

def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "CalculadoraG3")


def settings_path() -> str:
    return os.path.join(data_dir(), "janela.json")


def history_path() -> str:
    return os.path.join(data_dir(), "historico.json")


HISTORY_LIMIT = 300


def load_history() -> list[dict]:
    """Contas salvas: [{"expr": "100 + 158%", "result": "258", "name": "", "time": ...}]."""
    try:
        with open(history_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    items = []
    for d in data:
        if isinstance(d, dict) and isinstance(d.get("result"), str):
            items.append({"expr": str(d.get("expr", "")), "result": d["result"],
                          "name": str(d.get("name", "")), "time": str(d.get("time", ""))})
    return items[-HISTORY_LIMIT:]


def save_history(items: list[dict]) -> None:
    path = history_path()
    tmp = path + ".tmp"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(items[-HISTORY_LIMIT:], fh, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except OSError:
        pass


def load_window_settings() -> dict:
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_window_settings(data: dict) -> None:
    path = settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    except OSError:
        pass


_GEOMETRY_RE = re.compile(r"^(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)$")


def fit_geometry(geometry: str, screen_w: int, screen_h: int,
                 min_w: int = 320, min_h: int = 500) -> str | None:
    """Garante que a janela salva cabe e aparece na tela atual."""
    m = _GEOMETRY_RE.match(geometry or "")
    if not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    x, y = (int(g.replace("+", "", 1).replace("--", "-")) for g in (m.group(3), m.group(4)))
    w = max(min_w, min(w, screen_w))
    h = max(min_h, min(h, screen_h))
    x = max(0, min(x, screen_w - w))
    y = max(0, min(y, screen_h - h))
    return f"{w}x{h}+{x}+{y}"


# --------------------------------------------------------------------------
# Tema (claro/escuro, segue a configuração do Windows)
# --------------------------------------------------------------------------

LIGHT = {
    "bg": "#F3F3F3", "panel": "#F3F3F3", "text": "#1A1A1A", "dim": "#5F5F5F",
    "num": "#FFFFFF", "num_hover": "#F9F9F9", "num_press": "#F0F0F0",
    "fn": "#F9F9F9", "fn_hover": "#F3F3F3", "fn_press": "#EDEDED",
    "border": "#E5E5E5", "accent": "#005FB8", "accent_hover": "#1A6FC0",
    "accent_press": "#3381CA", "accent_text": "#FFFFFF", "disabled": "#A0A0A0",
    "tab_line": "#005FB8", "hist_hover": "#EAEAEA",
}
DARK = {
    "bg": "#202020", "panel": "#202020", "text": "#FFFFFF", "dim": "#C5C5C5",
    "num": "#3B3B3B", "num_hover": "#323232", "num_press": "#2B2B2B",
    "fn": "#323232", "fn_hover": "#3B3B3B", "fn_press": "#2B2B2B",
    "border": "#2E2E2E", "accent": "#4CC2FF", "accent_hover": "#48B1E8",
    "accent_press": "#42A1D2", "accent_text": "#000000", "disabled": "#6E6E6E",
    "tab_line": "#4CC2FF", "hist_hover": "#2D2D2D",
}


def windows_uses_dark_mode() -> bool:
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                             r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return value == 0
    except Exception:
        return False


T = DARK if (windows_uses_dark_mode() or os.environ.get("CALC_THEME") == "dark") else LIGHT


def resource_path(name: str) -> str:
    """Acha arquivos tanto rodando o .py quanto dentro do .exe (PyInstaller)."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def pick_font(*names: str) -> str:
    available = set(tkfont.families())
    for n in names:
        if n in available:
            return n
    return "Segoe UI"


# --------------------------------------------------------------------------
# Botão retangular com cantos arredondados (estilo Fluent)
# --------------------------------------------------------------------------

def round_rect(canvas, x0, y0, x1, y1, r, **kw):
    pts = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
           x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return canvas.create_polygon(pts, smooth=True, **kw)


class FluentButton(tk.Canvas):
    def __init__(self, master, text, command, kind="num", font=None):
        super().__init__(master, bg=T["bg"], highlightthickness=0, bd=0)
        self.text = text
        self.command = command
        self.kind = kind
        self.font = font
        self.state = "normal"  # normal | hover | press
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<Enter>", lambda e: self._set("hover"))
        self.bind("<Leave>", lambda e: self._set("normal"))
        self.bind("<ButtonPress-1>", lambda e: self._set("press"))
        self.bind("<ButtonRelease-1>", self._release)

    def _set(self, state):
        self.state = state
        self.redraw()

    def _release(self, event):
        inside = 0 <= event.x <= self.winfo_width() and 0 <= event.y <= self.winfo_height()
        was = self.state == "press"
        self._set("hover" if inside else "normal")
        if was and inside:
            self.command()

    def flash(self):
        self._set("press")
        self.after(100, lambda: self._set("normal"))

    def colors(self):
        suffix = {"normal": "", "hover": "_hover", "press": "_press"}[self.state]
        if self.kind == "accent":
            return T["accent" + suffix], T["accent_text"], T["accent" + suffix]
        fg = T["text"] if self.state != "press" else T["dim"]
        return T[self.kind + suffix], fg, T["border"]

    def redraw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 6 or h < 6:
            return
        fill, fg, border = self.colors()
        round_rect(self, 1, 1, w - 2, h - 2, 6, fill=fill, outline=border)
        self.create_text(w / 2, h / 2, text=self.text, fill=fg, font=self.font)


class FlatButton(tk.Label):
    """Botões de texto simples (MC, MR, M+...)."""

    def __init__(self, master, text, command, font):
        super().__init__(master, text=text, bg=T["bg"], fg=T["text"], font=font,
                         padx=6, pady=6, cursor="hand2")
        self.command = command
        self.enabled = True
        self.bind("<Enter>", lambda e: self.enabled and self.configure(bg=T["hist_hover"]))
        self.bind("<Leave>", lambda e: self.configure(bg=T["bg"]))
        self.bind("<Button-1>", lambda e: self.enabled and self.command())

    def set_enabled(self, enabled: bool):
        self.enabled = enabled
        self.configure(fg=T["text"] if enabled else T["disabled"],
                       cursor="hand2" if enabled else "arrow")


# --------------------------------------------------------------------------
# Aplicativo
# --------------------------------------------------------------------------

class App:
    SIDE_PANEL_MIN_WIDTH = 620

    def __init__(self, root: tk.Tk):
        self.root = root
        self.calc = Calculator()
        self.error_text = ""
        self.memory: list[Decimal] = []
        self.last_expr = ""  # conta mostrada em cima depois do "="
        self.side_tab = "hist"
        self.history = load_history()
        self._popup = None  # (janela, frame) do histórico em janela separada

        ui = pick_font("Segoe UI Variable Text", "Segoe UI")
        disp = pick_font("Segoe UI Variable Display", "Segoe UI")
        self.f_title = tkfont.Font(family=disp, size=-20, weight="bold")
        self.f_big_family = disp
        self.f_big = tkfont.Font(family=disp, size=-48, weight="bold")
        self.f_expr = tkfont.Font(family=ui, size=-15)
        self.f_key = tkfont.Font(family=ui, size=-17)
        self.f_key_num = tkfont.Font(family=ui, size=-19, weight="bold")
        self.f_key_op = tkfont.Font(family=ui, size=-24)
        self.f_small = tkfont.Font(family=ui, size=-13)
        self.f_tab = tkfont.Font(family=ui, size=-15)
        self.f_tab_on = tkfont.Font(family=ui, size=-15, weight="bold")
        self.f_hist_expr = tkfont.Font(family=ui, size=-13)
        self.f_hist_res = tkfont.Font(family=disp, size=-22, weight="bold")

        root.title("Calculadora")
        root.configure(bg=T["bg"])
        root.minsize(320, 500)
        # a janela nunca muda de tamanho sozinha, só quando o usuário arrasta
        root.pack_propagate(False)
        saved = load_window_settings()
        geometry = fit_geometry(saved.get("geometry", ""), root.winfo_screenwidth(),
                                root.winfo_screenheight())
        root.geometry(geometry or DEFAULT_GEOMETRY)
        if saved.get("zoomed"):
            try:
                root.state("zoomed")
            except tk.TclError:
                pass
        self._save_job = None
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._set_icon(root)
        self.mode = saved.get("mode") if saved.get("mode") in ("padrao", "loja") else "padrao"
        self.topmost = bool(saved.get("topmost"))
        if self.topmost:
            root.attributes("-topmost", True)

        # ---- coluna da calculadora ----
        self.main = tk.Frame(root, bg=T["bg"])
        self.side = tk.Frame(root, bg=T["panel"], width=300)
        self.side.pack_propagate(False)
        self.side_visible = False
        self.main.pack(side="left", fill="both", expand=True)

        header = tk.Frame(self.main, bg=T["bg"])
        header.pack(fill="x", padx=6, pady=(8, 0))
        menu_btn = tk.Label(header, text="☰", bg=T["bg"], fg=T["text"], font=(ui, 15),
                            cursor="hand2", padx=6)
        menu_btn.pack(side="left")
        self.title_label = tk.Label(header, text="Padrão", bg=T["bg"], fg=T["text"],
                                    font=self.f_title, cursor="hand2")
        self.title_label.pack(side="left", padx=(2, 0))
        self.mode_menu = tk.Menu(root, tearoff=0)
        self.mode_var = tk.StringVar(value=self.mode)
        self.mode_menu.add_radiobutton(label="Padrão", value="padrao", variable=self.mode_var,
                                       command=lambda: self.set_mode("padrao"))
        self.mode_menu.add_radiobutton(label="Loja (preço, desconto e parcelas)", value="loja",
                                       variable=self.mode_var, command=lambda: self.set_mode("loja"))
        for w in (menu_btn, self.title_label):
            w.bind("<Button-1>", lambda e, w=w: self.mode_menu.tk_popup(
                w.winfo_rootx(), w.winfo_rooty() + w.winfo_height()))
        self.hist_btn = tk.Label(header, text="🕘", bg=T["bg"], fg=T["text"],
                                 font=(ui, 14), cursor="hand2", padx=6)
        self.hist_btn.pack(side="right")
        self.hist_btn.bind("<Button-1>", lambda e: self.show_history_popup())
        self.pin_btn = tk.Label(header, text="📌", bg=T["bg"], font=(ui, 13),
                                cursor="hand2", padx=6)
        self.pin_btn.pack(side="right")
        self.pin_btn.bind("<Button-1>", lambda e: self.toggle_topmost())
        self._paint_pin()

        self.calc_body = tk.Frame(self.main, bg=T["bg"])
        self.loja_body = tk.Frame(self.main, bg=T["bg"])

        # visor
        screen = tk.Frame(self.calc_body, bg=T["bg"])
        screen.pack(fill="both", expand=True, padx=14)
        self.expr_label = tk.Label(screen, text="", bg=T["bg"], fg=T["dim"], anchor="e",
                                   font=self.f_expr)
        self.big_label = tk.Label(screen, text="0", bg=T["bg"], fg=T["text"], anchor="e",
                                  font=self.f_big)
        self.big_label.pack(side="bottom", fill="x")
        self.expr_label.pack(side="bottom", fill="x")
        self.big_label.bind("<Configure>", lambda e: self._fit_big())

        # memória
        mem = tk.Frame(self.calc_body, bg=T["bg"])
        mem.pack(fill="x", padx=4)
        self.mem_buttons = {}
        for i, (label, cmd) in enumerate([
            ("MC", self.mem_clear), ("MR", self.mem_recall), ("M+", lambda: self.mem_add(1)),
            ("M−", lambda: self.mem_add(-1)), ("MS", self.mem_store),
        ]):
            mem.columnconfigure(i, weight=1, uniform="m")
            b = FlatButton(mem, label, cmd, self.f_small)
            b.grid(row=0, column=i, sticky="nsew", padx=1)
            self.mem_buttons[label] = b

        # teclado
        pad = tk.Frame(self.calc_body, bg=T["bg"])
        pad.pack(fill="both", expand=True, padx=4, pady=(2, 4))
        layout = [
            ["%", "CE", "C", "⌫"],
            ["¹⁄ₓ", "x²", "²√x", DIVIDE],
            ["7", "8", "9", TIMES],
            ["4", "5", "6", MINUS],
            ["1", "2", "3", PLUS],
            ["+/−", "0", ",", "="],
        ]
        self.buttons: dict[str, FluentButton] = {}
        for r, row in enumerate(layout):
            pad.rowconfigure(r, weight=1, uniform="r")
            for c, label in enumerate(row):
                pad.columnconfigure(c, weight=1, uniform="c")
                if label == "=":
                    kind, font = "accent", self.f_key_op
                elif label in (PLUS, MINUS, TIMES, DIVIDE):
                    kind, font = "fn", self.f_key_op
                elif label.isdigit() or label in ("+/−", ","):
                    kind, font = "num", self.f_key_num
                else:
                    kind, font = "fn", self.f_key
                btn = FluentButton(pad, label, lambda l=label: self.on_key(l), kind, font)
                btn.grid(row=r, column=c, sticky="nsew", padx=1, pady=1)
                self.buttons[label] = btn

        self._build_side_panel()
        self._build_loja(self.loja_body)
        root.bind("<Key>", self.on_keyboard)
        root.bind("<Configure>", self._on_resize)
        for seq in ("<Control-c>", "<Control-C>", "<Control-Insert>"):
            root.bind(seq, self.copy_value)
        for seq in ("<Control-v>", "<Control-V>", "<Shift-Insert>"):
            root.bind(seq, self.paste_value)
        self.set_mode(self.mode, save=False)
        self.refresh()

    # ------------------------------------------------------------------
    def _set_icon(self, window):
        ico = resource_path("icon.ico")
        if os.path.exists(ico):
            try:
                window.iconbitmap(default=ico)
            except tk.TclError:
                pass

    def save_window(self):
        self._save_job = None
        try:
            zoomed = self.root.state() == "zoomed"
        except tk.TclError:
            zoomed = False
        data = load_window_settings()
        data["zoomed"] = zoomed
        data["mode"] = self.mode
        data["topmost"] = self.topmost
        if self.root.state() == "normal":
            data["geometry"] = self.root.wm_geometry()
        save_window_settings(data)

    def on_close(self):
        self.save_window()
        self.root.destroy()

    def _on_resize(self, event):
        if event.widget is not self.root:
            return
        # salva o tamanho um pouco depois de parar de arrastar
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(600, self.save_window)
        want = event.width >= self.SIDE_PANEL_MIN_WIDTH
        if want and not self.side_visible:
            self.side.pack(side="right", fill="y", before=self.main)
            self.hist_btn.pack_forget()
            self.side_visible = True
        elif not want and self.side_visible:
            self.side.pack_forget()
            self.hist_btn.pack(side="right")
            self.side_visible = False

    # ---- painel lateral (Histórico / Memória) -------------------------
    def _build_side_panel(self):
        tabs = tk.Frame(self.side, bg=T["panel"])
        tabs.pack(fill="x", padx=12, pady=(14, 0))
        self.tab_labels = {}
        for key, text in (("hist", "Histórico"), ("mem", "Memória")):
            f = tk.Frame(tabs, bg=T["panel"])
            f.pack(side="left", padx=(0, 18))
            lbl = tk.Label(f, text=text, bg=T["panel"], fg=T["text"], font=self.f_tab, cursor="hand2")
            lbl.pack()
            line = tk.Frame(f, bg=T["panel"], height=3, width=18)
            line.pack(pady=(3, 0))
            lbl.bind("<Button-1>", lambda e, k=key: self._select_tab(k))
            self.tab_labels[key] = (lbl, line)
        self.side_list = tk.Frame(self.side, bg=T["panel"])
        self.side_list.pack(fill="both", expand=True, padx=8, pady=8)

    def _select_tab(self, key):
        self.side_tab = key
        self._render_side()

    def _render_side(self):
        for key, (lbl, line) in self.tab_labels.items():
            active = key == self.side_tab
            line.configure(bg=T["tab_line"] if active else T["panel"])
            lbl.configure(font=self.f_tab_on if active else self.f_tab)
        for w in self.side_list.winfo_children():
            w.destroy()
        if self.side_tab == "hist":
            self._render_history_into(self.side_list, self.use_result)
            return
        items = [{"expr": "", "result": format_number(v), "name": ""} for v in reversed(self.memory)]
        if not items:
            tk.Label(self.side_list, text="Não há nada salvo na memória.", bg=T["panel"],
                     fg=T["text"], font=self.f_small, anchor="w").pack(fill="x", padx=6, pady=4)
            return
        for entry in items:
            self._history_item(self.side_list, entry, self.use_result, menu=False)

    SHOWN_HISTORY = 40

    def _render_history_into(self, frame, on_click):
        for w in frame.winfo_children():
            w.destroy()
        if not self.history:
            tk.Label(frame, text="Ainda não há histórico.", bg=T["panel"], fg=T["text"],
                     font=self.f_small, anchor="w").pack(fill="x", padx=6, pady=4)
            return
        tk.Label(frame, text="Botão direito numa conta: dar nome, copiar ou apagar. O histórico fica salvo.",
                 bg=T["panel"], fg=T["dim"], font=self.f_hist_expr, anchor="w",
                 wraplength=270, justify="left").pack(fill="x", padx=8, pady=(0, 4))
        for entry in reversed(self.history[-self.SHOWN_HISTORY:]):
            self._history_item(frame, entry, on_click)

    def refresh_history_views(self):
        self._render_side()
        if self._popup is not None:
            win, frame = self._popup
            if win.winfo_exists():
                self._render_history_into(frame, self._popup_pick)
            else:
                self._popup = None

    def add_history(self, expr: str, result: str):
        self.history.append({"expr": expr, "result": result, "name": "",
                             "time": datetime.now().isoformat(timespec="seconds")})
        del self.history[:-HISTORY_LIMIT]
        save_history(self.history)

    def _history_menu(self, event, entry):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Dar nome…" if not entry.get("name") else "Mudar nome…",
                         command=lambda: self.rename_history(entry))
        full = f"{entry['expr']} = {entry['result']}" if entry["expr"] else entry["result"]
        menu.add_command(label="Copiar resultado", command=lambda: self.copy_text(
            to_input(parse_value(entry["result"]) or Decimal(0))))
        menu.add_command(label="Copiar a conta inteira", command=lambda: self.copy_text(full))
        menu.add_command(label="Selecionar um pedaço para copiar…",
                         command=lambda: self.select_text_dialog(entry.get("name") or "Copiar", full))
        menu.add_command(label="Apagar esta conta", command=lambda: self.delete_history(entry))
        menu.add_separator()
        menu.add_command(label="Limpar todo o histórico", command=self.clear_history)
        menu.tk_popup(event.x_root, event.y_root)

    def select_text_dialog(self, title: str, text: str):
        """Mostra a conta num campo onde dá para selecionar qualquer parte e copiar."""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.configure(bg=T["panel"])
        win.resizable(True, False)
        win.transient(self.root)
        if self.topmost:
            win.attributes("-topmost", True)
        tk.Label(win, text="Selecione com o mouse e aperte Ctrl+C:", bg=T["panel"],
                 fg=T["dim"], font=self.f_small, anchor="w").pack(fill="x", padx=12, pady=(10, 4))
        var = tk.StringVar(value=text)
        e = tk.Entry(win, textvariable=var, font=self.f_key, relief="flat", bg=T["num"],
                     fg=T["text"], readonlybackground=T["num"], state="readonly", width=32,
                     highlightthickness=1, highlightbackground=T["border"],
                     highlightcolor=T["accent"])
        e.pack(fill="x", padx=12, ipady=4)
        e.select_range(0, "end")
        e.focus_set()
        tk.Button(win, text="Fechar", command=win.destroy, relief="flat", bg=T["fn"],
                  fg=T["text"], font=self.f_small, padx=14).pack(anchor="e", padx=12, pady=10)
        win.bind("<Escape>", lambda ev: win.destroy())

    def rename_history(self, entry):
        name = simpledialog.askstring("Dar nome", "Nome da conta (ex.: conta de luz):",
                                      initialvalue=entry.get("name", ""), parent=self.root)
        if name is None:
            return
        entry["name"] = name.strip()[:60]
        save_history(self.history)
        self.refresh_history_views()

    def delete_history(self, entry):
        self.history = [e for e in self.history if e is not entry]
        save_history(self.history)
        self.refresh_history_views()

    def clear_history(self):
        if messagebox.askyesno("Limpar histórico", "Apagar todas as contas do histórico?",
                               parent=self.root):
            self.history = []
            save_history(self.history)
            self.refresh_history_views()

    def _history_item(self, parent, entry, on_click, menu=True):
        expr, result, name = entry["expr"], entry["result"], entry.get("name", "")
        box = tk.Frame(parent, bg=T["panel"], cursor="hand2")
        box.pack(fill="x", pady=1)
        widgets = [box]
        if name:
            l0 = tk.Label(box, text=name, bg=T["panel"], fg=T["accent"],
                          font=self.f_tab_on, anchor="w")
            l0.pack(fill="x", padx=8, pady=(6, 0))
            widgets.append(l0)
        if expr:
            l1 = tk.Label(box, text=f"{expr} =", bg=T["panel"], fg=T["dim"],
                          font=self.f_hist_expr, anchor="e")
            l1.pack(fill="x", padx=8, pady=(6, 0))
            widgets.append(l1)
        l2 = tk.Label(box, text=result, bg=T["panel"], fg=T["text"],
                      font=self.f_hist_res, anchor="e")
        l2.pack(fill="x", padx=8, pady=(0, 6))
        widgets.append(l2)
        for w in widgets:
            w.bind("<Enter>", lambda e: [x.configure(bg=T["hist_hover"]) for x in widgets])
            w.bind("<Leave>", lambda e: [x.configure(bg=T["panel"]) for x in widgets])
            w.bind("<Button-1>", lambda e: on_click(result, expr))
            if menu:
                w.bind("<Button-3>", lambda e: self._history_menu(e, entry))

    def use_result(self, result: str, expr: str = ""):
        self.error_text = ""
        self.calc.clear()
        self.calc.expr = result.replace(".", "").replace("-", MINUS)
        self.calc.just_evaluated = True
        self.last_expr = f"{expr} =" if expr else ""
        self.refresh()

    def show_history_popup(self):
        """Com a janela estreita, o histórico abre numa janelinha."""
        win = tk.Toplevel(self.root)
        win.title("Histórico")
        win.configure(bg=T["panel"])
        win.geometry("300x420")
        if self.topmost:
            win.attributes("-topmost", True)
        frame = tk.Frame(win, bg=T["panel"])
        frame.pack(fill="both", expand=True, padx=8, pady=8)

        def pick(result, expr):
            self.use_result(result, expr)
            win.destroy()

        self._popup_pick = pick
        self._popup = (win, frame)
        self._render_history_into(frame, pick)

    # ---- memória -------------------------------------------------------
    def mem_store(self):
        self.memory.append(self.calc.current_value())
        self.refresh()

    def mem_add(self, sign):
        value = self.calc.current_value() * sign
        if self.memory:
            self.memory[-1] += value
        else:
            self.memory.append(value)
        self.refresh()

    def mem_recall(self):
        if self.memory:
            self.calc.insert_value(self.memory[-1])
            self.last_expr = ""
            self.refresh()

    def mem_clear(self):
        self.memory.clear()
        self.refresh()

    # ---- teclas --------------------------------------------------------
    def on_key(self, label: str):
        c = self.calc
        if self.error_text:
            self.error_text = ""
            c.clear()
            if label in ("C", "CE", "⌫"):
                self.refresh()
                return
        was_evaluated = c.just_evaluated
        if label.isdigit():
            c.press_digit(label)
        elif label == ",":
            c.press_decimal()
        elif label in (PLUS, MINUS, TIMES, DIVIDE):
            c.press_operator(label)
        elif label == "%":
            c.press_percent()
        elif label == "+/−":
            c.press_sign()
        elif label == "⌫":
            if not c.just_evaluated:
                c.backspace()
        elif label == "C":
            c.clear()
        elif label == "CE":
            c.clear_entry()
        elif label in ("¹⁄ₓ", "x²", "²√x"):
            func = {"¹⁄ₓ": "inv", "x²": "sqr", "²√x": "sqrt"}[label]
            if not c.apply_function(func):
                self.error_text = ("Não é possível dividir por zero" if func == "inv"
                                   else "Entrada inválida")
        elif label == "=":
            if c.expr and not c.just_evaluated:
                if c.equals() == "Erro":
                    self.error_text = "Não é possível dividir por zero"
                else:
                    expr, result = c.history[-1]
                    self.last_expr = expr + " ="
                    self.add_history(expr, result)
        if was_evaluated and not c.just_evaluated:
            self.last_expr = ""
        self.refresh()

    def on_keyboard(self, event):
        if self.mode != "padrao" or event.state & 0x4:  # modo loja ou Ctrl+tecla
            return
        if isinstance(event.widget, tk.Entry):
            return
        key, ch = event.keysym, event.char
        mapping = {
            "Return": "=", "KP_Enter": "=", "equal": "=",
            "BackSpace": "⌫", "Escape": "C", "Delete": "CE",
            "plus": PLUS, "KP_Add": PLUS, "minus": MINUS, "KP_Subtract": MINUS,
            "asterisk": TIMES, "KP_Multiply": TIMES, "slash": DIVIDE, "KP_Divide": DIVIDE,
            "percent": "%", "comma": ",", "period": ",", "KP_Decimal": ",",
            "KP_Separator": ",", "F9": "+/−", "r": "¹⁄ₓ", "q": "x²", "at": "²√x",
        }
        label = mapping.get(key)
        if label is None and ch and ch.isdigit():
            label = ch
        if label is None:
            return
        btn = self.buttons.get(label)
        if btn:
            btn.flash()
        self.on_key(label)

    # ---- copiar e colar -----------------------------------------------
    def copy_text(self, text: str):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def copy_value(self, event=None):
        """Ctrl+C: copia o número do visor, sem pontos de milhar (ex.: 1250,9)."""
        if isinstance(self.root.focus_get(), tk.Entry):
            return None  # deixa o campo de texto copiar normalmente
        if self.mode != "padrao" or self.error_text:
            return "break"
        value = parse_value(self.big_label.cget("text"))
        if value is not None:
            self.copy_text(to_input(value))
            self.buttons["="].flash()
        return "break"

    def paste_value(self, event=None):
        """Ctrl+V: aceita valores como "R$ 1.250,90", "1250.90" ou "-3,5"."""
        if isinstance(self.root.focus_get(), tk.Entry):
            return None
        if self.mode != "padrao":
            return "break"
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            text = ""
        value = parse_value(text)
        if value is None:
            self.calc.clear()
            self.error_text = "Valor colado inválido"
        else:
            self.error_text = ""
            self.calc.insert_value(value)
            self.last_expr = ""
        self.refresh()
        return "break"

    # ---- fixar por cima ----------------------------------------------
    def _paint_pin(self):
        self.pin_btn.configure(fg=T["accent"] if self.topmost else T["disabled"],
                               bg=T["hist_hover"] if self.topmost else T["bg"])

    def toggle_topmost(self):
        self.topmost = not self.topmost
        self.root.attributes("-topmost", self.topmost)
        self._paint_pin()
        self.save_window()

    # ---- modos ---------------------------------------------------------
    def set_mode(self, mode: str, save: bool = True):
        self.mode = mode
        self.mode_var.set(mode)
        self.title_label.configure(text="Padrão" if mode == "padrao" else "Loja")
        if mode == "padrao":
            self.loja_body.pack_forget()
            self.calc_body.pack(fill="both", expand=True)
            self.root.focus_set()
        else:
            self.calc_body.pack_forget()
            self.loja_body.pack(fill="both", expand=True)
            self.loja_fields["custo"].focus_set()
        if save:
            self.save_window()

    def _build_loja(self, parent):
        canvas = tk.Canvas(parent, bg=T["bg"], highlightthickness=0, bd=0)
        bar = tk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        canvas.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canvas, bg=T["bg"])
        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")

        def on_inner(_e):
            canvas.configure(scrollregion=canvas.bbox("all"))
            needs = inner.winfo_reqheight() > canvas.winfo_height()
            if needs and not bar.winfo_ismapped():
                bar.pack(side="right", fill="y", before=canvas)
            elif not needs and bar.winfo_ismapped():
                bar.pack_forget()

        inner.bind("<Configure>", on_inner)
        wrapping: list[tk.Label] = []

        def on_canvas(e):
            canvas.itemconfigure(win_id, width=e.width)
            for lbl in wrapping:  # rótulos quebram linha quando a janela é estreita
                lbl.configure(wraplength=max(90, e.width - 205))
            on_inner(e)

        canvas.bind("<Configure>", on_canvas)

        def wheel(e):
            if inner.winfo_reqheight() > canvas.winfo_height():
                canvas.yview_scroll(int(-e.delta / 120) or (-1 if e.delta > 0 else 1), "units")

        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        self.loja_fields: dict[str, tk.Entry] = {}
        self.loja_vars: dict[str, tk.StringVar] = {}
        self.loja_out: dict[str, tk.Label] = {}
        inner.columnconfigure(0, weight=1)
        row = [0]

        def section(title):
            tk.Label(inner, text=title, bg=T["bg"], fg=T["text"], font=self.f_tab_on,
                     anchor="w").grid(row=row[0], column=0, columnspan=2, sticky="ew",
                                      padx=12, pady=(10, 2))
            row[0] += 1

        def field(key, label, default=""):
            lbl = tk.Label(inner, text=label, bg=T["bg"], fg=T["dim"], font=self.f_small,
                           anchor="w", justify="left")
            lbl.grid(row=row[0], column=0, sticky="ew", padx=(14, 4), pady=2)
            wrapping.append(lbl)
            var = tk.StringVar(value=default)
            e = tk.Entry(inner, textvariable=var, width=9, justify="right", font=self.f_key,
                         relief="flat", bg=T["num"], fg=T["text"], insertbackground=T["text"],
                         highlightthickness=1, highlightbackground=T["border"],
                         highlightcolor=T["accent"])
            e.grid(row=row[0], column=1, sticky="e", padx=(0, 14), pady=2, ipady=3)
            var.trace_add("write", lambda *_: self.update_loja())
            e.bind("<Return>", lambda ev: ev.widget.tk_focusNext().focus_set())
            self.loja_fields[key], self.loja_vars[key] = e, var
            row[0] += 1

        def result(key, label, big=False):
            lbl = tk.Label(inner, text=label, bg=T["bg"], fg=T["text"], font=self.f_small,
                           anchor="w", justify="left")
            lbl.grid(row=row[0], column=0, sticky="ew", padx=(14, 4))
            wrapping.append(lbl)
            out = tk.Label(inner, text="—", bg=T["bg"], fg=T["accent"] if big else T["text"],
                           font=self.f_hist_res if big else self.f_tab_on, anchor="e",
                           cursor="hand2")
            out.grid(row=row[0], column=1, sticky="e", padx=(0, 14))
            out.bind("<Button-1>", lambda e, k=key: self._copy_loja(k))
            self.loja_out[key] = out
            row[0] += 1

        def note(text):
            tk.Label(inner, text=text, bg=T["bg"], fg=T["dim"], font=self.f_hist_expr,
                     anchor="w", justify="left", wraplength=290).grid(
                row=row[0], column=0, columnspan=2, sticky="ew", padx=14, pady=(2, 0))
            row[0] += 1

        section("Preço de venda")
        field("custo", "Custo (R$)")
        field("margem", "Margem sobre o custo (%)")
        result("preco", "Preço de venda", big=True)
        result("lucro", "Lucro por unidade")
        result("sobre_venda", "Lucro sobre a venda")
        note("A margem é calculada sobre o custo, como a % da calculadora: "
             "custo 100 + 30% = venda 130.")

        section("Desconto")
        field("preco_desc", "Preço (vazio = o de venda)")
        field("desconto", "Desconto (%)")
        result("final", "Valor com desconto", big=True)
        result("economia", "Desconto em R$")

        section("Parcelamento")
        field("valor_parc", "Valor (vazio = o de cima)")
        field("parcelas", "Número de parcelas", "1")
        field("juros", "Juros ao mês (%)", "0")
        result("parcela", "Cada parcela", big=True)
        result("total", "Total a pagar")
        result("juros_total", "Juros no total")
        note("Com juros, as parcelas são fixas (tabela Price). Juros 0 = sem juros.")

        self.loja_status = tk.Label(inner, text="Clique num resultado para copiar.",
                                    bg=T["bg"], fg=T["dim"], font=self.f_hist_expr, anchor="w")
        self.loja_status.grid(row=row[0], column=0, columnspan=2, sticky="ew", padx=14,
                              pady=(8, 10))
        self.loja_values: dict[str, Decimal] = {}
        self.update_loja()

    def update_loja(self):
        v = {k: loja.read(var.get()) for k, var in self.loja_vars.items()}
        out: dict[str, str] = {}
        vals: dict[str, Decimal] = {}
        preco = None
        if v["custo"] is not None and v["margem"] is not None:
            p = loja.preco_de_venda(v["custo"], v["margem"])
            preco = p.preco
            vals.update(preco=p.preco, lucro=p.lucro)
            out["preco"], out["lucro"] = loja.format_money(p.preco), loja.format_money(p.lucro)
            if p.margem_sobre_venda is not None:
                out["sobre_venda"] = loja.format_percent(p.margem_sobre_venda)
        base_desc = v["preco_desc"] if self.loja_vars["preco_desc"].get().strip() else preco
        final = None
        if base_desc is not None and v["desconto"] is not None:
            d = loja.aplicar_desconto(base_desc, v["desconto"])
            final = d.final
            vals.update(final=d.final, economia=d.economia)
            out["final"], out["economia"] = loja.format_money(d.final), loja.format_money(d.economia)
        if self.loja_vars["valor_parc"].get().strip():
            base_parc = v["valor_parc"]
        else:
            base_parc = final if final is not None else (base_desc if base_desc is not None else preco)
        n = v["parcelas"]
        juros = v["juros"] if v["juros"] is not None else (
            Decimal(0) if not self.loja_vars["juros"].get().strip() else None)
        if (base_parc is not None and n is not None and n == n.to_integral_value()
                and 1 <= n <= 360 and juros is not None and juros >= 0):
            pc = loja.parcelar(base_parc, int(n), juros)
            vals.update(parcela=pc.parcela, total=pc.total, juros_total=pc.juros)
            out["parcela"] = f"{int(n)}x de {loja.format_money(pc.parcela)}"
            out["total"] = loja.format_money(pc.total)
            out["juros_total"] = loja.format_money(max(pc.juros, Decimal(0)))
        for key, label in self.loja_out.items():
            label.configure(text=out.get(key, "—"))
        self.loja_values = vals

    def _copy_loja(self, key):
        value = self.loja_values.get(key)
        if value is None:
            return
        self.copy_text(to_input(loja.money(value)))
        self.loja_status.configure(text=f"Copiado: {loja.format_money(value)}")
        self.root.after(2500, lambda: self.loja_status.configure(
            text="Clique num resultado para copiar."))

    # ---- tela ----------------------------------------------------------
    def refresh(self):
        c = self.calc
        if self.error_text:
            self.expr_label.configure(text="")
            self.big_label.configure(text=self.error_text)
        elif c.just_evaluated:
            self.expr_label.configure(text=self.last_expr)
            self.big_label.configure(text=display(c.expr) if c.expr else "0")
        else:
            preview = c.preview()
            if preview:
                self.expr_label.configure(text=display(c.expr))
                self.big_label.configure(text=preview)
            else:
                self.expr_label.configure(text="")
                self.big_label.configure(text=display(c.expr) if c.expr else "0")
        has_mem = bool(self.memory)
        for k in ("MC", "MR"):
            self.mem_buttons[k].set_enabled(has_mem)
        self._fit_big()
        self._render_side()

    def _fit_big(self):
        width = self.big_label.winfo_width()
        if width < 50:
            return
        text = self.big_label.cget("text")
        size = 26 if self.error_text else 48
        f = tkfont.Font(family=self.f_big_family, size=-size, weight="bold")
        while size > 14 and f.measure(text) > width - 6:
            size -= 2
            f.configure(size=-size)
        if self.f_big.cget("size") != -size:
            self.f_big.configure(size=-size)


def main():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
