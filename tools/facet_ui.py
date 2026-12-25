"""Facet native Tk adapter. The supplied appearance registry is the sole color authority."""
from __future__ import annotations
import json
from pathlib import Path


def colors(root: Path, theme: str) -> dict:
    data = json.loads((root / "assets" / "appearance.json").read_text(encoding="utf-8"))
    brand = data["brand"]
    roles = dict(data["themes"][theme])
    for key, value in list(roles.items()):
        if isinstance(value, str) and value.startswith("{brand.") and value.endswith("}"):
            roles[key] = brand[value[7:-1]]
    return {**roles, "brand": brand["primary"], "onBrand": brand["onPrimary"],
            "brandHover": brand["hover"], "brandPressed": brand["pressed"]}


def apply_styles(window, root: Path, theme: str) -> dict:
    from tkinter import ttk
    c = colors(root, theme)
    style = ttk.Style(window)
    style.theme_use("clam")
    window.configure(background=c["canvas"])
    ui = ("Segoe UI", 11)
    meta = ("Segoe UI", 10)
    style.configure(".", font=ui, background=c["canvas"], foreground=c["text"], focuscolor=c["focus"])
    style.configure("TFrame", background=c["canvas"])
    style.configure("Panel.TFrame", background=c["surface"], borderwidth=1, relief="solid",
                    bordercolor=c["line"], lightcolor=c["line"], darkcolor=c["line"])
    style.configure("Surface.TFrame", background=c["surface"])
    style.configure("Brand.TFrame", background=colors(root, "light")["surface"])
    style.configure("TLabel", background=c["canvas"], foreground=c["text"], font=ui)
    style.configure("Surface.TLabel", background=c["surface"], foreground=c["text"], font=ui)
    style.configure("Title.TLabel", background=c["canvas"], font=("Segoe UI", 25, "bold"), foreground=c["text"])
    style.configure("Header.TLabel", background=c["canvas"], font=("Segoe UI", 18, "bold"), foreground=c["text"])
    style.configure("Section.TLabel", background=c["surface"], font=("Segoe UI", 16, "bold"), foreground=c["text"])
    style.configure("Meta.TLabel", background=c["canvas"], font=meta, foreground=c["muted"])
    style.configure("SurfaceMeta.TLabel", background=c["surface"], font=meta, foreground=c["muted"])
    for role in ("success", "warning", "danger", "info", "muted"):
        color = c["muted"] if role == "muted" else c["status"][role]
        style.configure(f"{role}.SurfaceStatus.TLabel", background=c["surface"], foreground=color, font=meta)
        style.configure(f"{role}.Status.TLabel", background=c["canvas"], foreground=color,
                        font=("Segoe UI", 11, "bold"))
    style.configure("TButton", font=meta, padding=(12, 8), background=c["surface"], foreground=c["text"],
                    bordercolor=c["controlLine"], lightcolor=c["surface"], darkcolor=c["line"],
                    focuscolor=c["focus"], relief="flat")
    style.map("TButton", background=[("disabled", c["raised"]), ("pressed", c["selection"]), ("active", c["raised"])],
              foreground=[("disabled", c["muted"])], bordercolor=[("focus", c["focus"])])
    style.configure("Primary.TButton", font=("Segoe UI", 11, "bold"), padding=(14, 10),
                    background=c["brand"], foreground=c["onBrand"], bordercolor=c["brand"],
                    lightcolor=c["brand"], darkcolor=c["brand"], focuscolor=c["focus"])
    style.map("Primary.TButton", background=[("disabled", c["raised"]), ("pressed", c["brandPressed"]), ("active", c["brandHover"])],
              foreground=[("disabled", c["muted"])], bordercolor=[("focus", c["focus"])])
    style.configure("TEntry", fieldbackground=c["surface"], foreground=c["text"], insertcolor=c["text"],
                    bordercolor=c["controlLine"], padding=7, lightcolor=c["surface"], darkcolor=c["line"])
    style.map("TEntry", bordercolor=[("focus", c["focus"])])
    style.configure("TCombobox", fieldbackground=c["surface"], background=c["surface"], foreground=c["text"],
                    arrowcolor=c["text"], selectbackground=c["selection"], selectforeground=c["text"], padding=7)
    style.map("TCombobox", fieldbackground=[("readonly", c["surface"]), ("disabled", c["raised"])],
              foreground=[("disabled", c["muted"])])
    window.option_add("*TCombobox*Listbox.background", c["surface"])
    window.option_add("*TCombobox*Listbox.foreground", c["text"])
    window.option_add("*TCombobox*Listbox.selectBackground", c["selection"])
    window.option_add("*TCombobox*Listbox.selectForeground", c["text"])
    style.configure("TCheckbutton", background=c["surface"], foreground=c["text"], padding=4)
    style.configure("Treeview", font=meta, background=c["surface"], fieldbackground=c["surface"],
                    foreground=c["text"], bordercolor=c["line"], rowheight=31)
    style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background=c["raised"], foreground=c["text"], padding=(6, 8))
    style.map("Treeview", background=[("selected", c["selection"])], foreground=[("selected", c["text"])])
    style.configure("TSeparator", background=c["line"])
    style.configure("Horizontal.TProgressbar", background=c["brand"], troughcolor=c["raised"], bordercolor=c["line"],
                    lightcolor=c["brand"], darkcolor=c["brand"], thickness=9)
    return c
