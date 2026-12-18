#!/usr/bin/env python3
"""Velvet keymap renderer (Charybdis/MiniMax style).

Reads the real Velvet physical layout (61 keys: 4 rows, bottom/thumb keys and
the three central mouse buttons) and the ZMK keymap, then draws:

  0. KEY INDEX  - every key with its ZMK key position number
  1. COMBOS     - combo lines over the empty physical layout
  2..7. LAYERS  - Base, Mouse, Symbols, Navigation, Functions, Reset

The existing keymap-drawer output is kept as the primary drawing; this script
is an additional, geometry-accurate option.

Usage:
    python3 tools/render_velvet.py -o docs/keymap.svg --png docs/keymap.png \
        --index-output docs/keymap-index.svg --index-png docs/keymap-index.png
"""
import argparse
import math
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# ---------- style ----------
BG_COLOR = "#1e293b"
EMPTY_KEY_FILL = "#334155"
EMPTY_KEY_STROKE = "#64748b"
KEY_FILL = "#e5e7eb"
KEY_STROKE = "#9ca3af"
LAYER_TITLES = {
    0: "#475569",
    1: "#8b5cf6",
    2: "#3b82f6",
    3: "#10b981",
    4: "#ec4899",
    5: "#f59e0b",
    6: "#0ea5e9",
}
COMBO_COLOR = "#3b82f6"
COMBO_DARK = "#1e40af"
COMBO_SERVICE_COLOR = "#dc2626"
COMBO_SERVICE_DARK = "#991b1b"
SERVICE_COMBOS = {
    "flash",
    "combo_unlock",
    "combo_ctrl_backspace",
    "combo_sticky_functions",
    "combo_reset_layer_left",
    "combo_reset_layer_right",
    "combo_bootloader",
}

KEY = 96                 # px per 100 layout units
MARGIN = 18
TITLE_H = 38
KEY_Y_PAD = TITLE_H + 8  # keys start below the section title bar
SECTION_PAD = 22

MOD_TEXT = {
    "LSHIFT": "LShift", "RSHIFT": "RShift",
    "LCTRL": "LCtrl", "RCTRL": "RCtrl",
    "LALT": "LAlt", "RALT": "RAlt",
    "LGUI": "LWin", "RGUI": "RWin",
}
MOD_COLORS = {
    "LSHIFT": "#fbbf24", "RSHIFT": "#fbbf24",
    "LCTRL": "#f87171", "RCTRL": "#f87171",
    "LALT": "#60a5fa", "RALT": "#60a5fa",
    "LGUI": "#34d399", "RGUI": "#34d399",
}
LAYER_SHORT = {
    "Base": "Base", "Mouse": "Mouse", "Symbols": "Sym",
    "Navigation": "Nav", "Functions": "Fun", "Reset": "Rst",
    "Game": "Game",
}

SHORT = {
    "TAB": "Tab", "ESCAPE": "Esc", "RET": "Ent", "ENTER": "Ent", "SPACE": "Sp",
    "BSPC": "Bksp", "DEL": "Del", "CAPS": "Cap", "KP_NUMLOCK": "Num",
    "INSERT": "Ins", "PRINTSCREEN": "PrSc", "K_APPLICATION": "Appl",
    "K_MUTE": "Mute", "K_VOL_UP": "Vol+", "K_VOL_DN": "Vol-",
    "LBRACKET": "[", "RBRACKET": "]", "LBKT": "[", "RBKT": "]",
    "LBRC": "{", "RBRC": "}", "BSLH": "\\", "PIPE": "|",
    "GRAVE": "`", "TILDE": "~", "MINUS": "-", "UNDER": "_",
    "EQUAL": "=", "PLUS": "+", "SEMI": ";", "COLON": ":", "SQT": "'", "DQT": '"',
    "COMMA": ",", "LT": "<", "DOT": ".", "GT": ">", "SLASH": "/", "QUESTION": "?",
    "EXCL": "!", "AT": "@", "HASH": "#", "DOLLAR": "$", "PRCNT": "%",
    "CARET": "^", "AMPS": "&", "ASTRK": "*", "LPAR": "(", "RPAR": ")",
    "HOME": "Home", "END": "End", "PG_UP": "PgUp", "PG_DN": "PgDn",
    "UP": "↑", "DOWN": "↓", "LEFT": "←", "RIGHT": "→",
    "KP_SLASH": "KP/", "KP_ASTERISK": "KP*", "KP_COMMA": "KP,", "KP_DOT": "KP.",
    "KP_MINUS": "KP-", "KP_PLUS": "KP+",
    "LALT": "Alt", "LSHIFT": "Shift", "LGUI": "LWin", "LCTRL": "Ctrl",
    "RALT": "AltG", "RSHIFT": "Shift", "RGUI": "Win", "RCTRL": "Ctrl",
    "LCLK": "LMB", "RCLK": "RMB", "MCLK": "Wheel",
    "MB1": "LMB", "MB2": "RMB", "MB3": "Wheel",
    "MOVE_Y": "Scroll",
}
for _i in range(10):
    SHORT[f"N{_i}"] = str(_i)
for _l in "QWERTYUIOPASDFGHJKLZXCVBNM":
    SHORT[_l] = _l
for _i in range(1, 13):
    SHORT[f"F{_i}"] = f"F{_i}"

MOUSE_KEYS = {18: "RMB", 31: "Wheel", 44: "LMB"}


# ---------- parsing ----------
def split_bindings(block):
    parts = re.split(r"(&\w+)", block)
    out = []
    for i in range(1, len(parts), 2):
        args = re.sub(r"\s+", " ", parts[i + 1]).strip() if i + 1 < len(parts) else ""
        out.append((parts[i], args))
    return out


def parse_keymap(path):
    src = path.read_text()

    # display-name of custom behaviors (td_g, td_h, ...)
    beh_names = {}
    bstart = src.find("behaviors {")
    bend = src.find("combos {", bstart)
    if bstart != -1 and bend != -1:
        body = src[bstart:bend]
        for node in re.finditer(r"^\s*(\w+): (\w+) \{(.*?)^\s*\};", body, re.S | re.M):
            label, _, props = node.groups()
            dn = re.search(r'display-name = "([^"]+)"', props)
            if dn:
                beh_names["&" + label] = dn.group(1)

    # layers
    layers = []
    kstart = src.find("keymap {")
    keymap_body = src[kstart:] if kstart != -1 else src
    for m in re.finditer(
        r'^\s*(\w+) \{\n\s+display-name = "([^"]+)";(.*?)^\s*\};',
        keymap_body,
        re.S | re.M,
    ):
        node, name, body = m.groups()
        b = re.search(r"bindings = <(.*?)>;", body, re.S)
        if not b:
            continue
        toks = split_bindings(b.group(1))
        if len(toks) == 61:
            layers.append((name, toks))

    # combos
    combos = []
    cstart = src.find("combos {")
    cend = src.find("scroll_up_listener", cstart)
    if cstart != -1:
        compat = src.find('compatible = "zmk,combos";', cstart, cend if cend != -1 else len(src))
        start = (
            compat + len('compatible = "zmk,combos";')
            if compat != -1
            else cstart + len("combos {")
        )
        combo_body = src[start:cend if cend != -1 else len(src)]
        for m in re.finditer(r"^\s*(\w+) \{(.*?)^\s*\};", combo_body, re.S | re.M):
            name, body = m.groups()
            kp = re.search(r"key-positions = <([\d\s]+)>;", body)
            b = re.search(r"bindings = <(.*?)>;", body, re.S)
            if not kp or not b:
                continue
            combos.append((name, [int(x) for x in kp.group(1).split()], b.group(1).strip()))

    return layers, beh_names, combos


def parse_layout(path):
    dtsi = path.read_text()
    keys = []
    for m in re.finditer(
        r"&key_physical_attrs\s+(\d+)\s+(\d+)\s+(-?\d+)\s+(-?\d+)\s+\(?(-?\d+)\)?\s+(-?\d+)\s+(-?\d+)",
        dtsi,
    ):
        w, h, x, y, rot, rx, ry = (int(g) for g in m.groups())
        keys.append(dict(w=w, h=h, x=x, y=y, rot=rot, rx=rx, ry=ry))
    return keys


# ---------- geometry ----------
def key_center(k):
    cx = (k["x"] + k["w"] / 2) * KEY / 100.0
    cy = (k["y"] + k["h"] / 2) * KEY / 100.0
    ang = math.radians(k["rot"] / 100.0)
    px, py = k["rx"] * KEY / 100.0, k["ry"] * KEY / 100.0
    dx, dy = cx - px, cy - py
    return (
        px + dx * math.cos(ang) - dy * math.sin(ang),
        py + dx * math.sin(ang) + dy * math.cos(ang),
    )


def rot_point(x, y, k):
    ang = math.radians(k["rot"] / 100.0)
    px, py = k["rx"] * KEY / 100.0, k["ry"] * KEY / 100.0
    dx, dy = x - px, y - py
    return (
        px + dx * math.cos(ang) - dy * math.sin(ang),
        py + dx * math.sin(ang) + dy * math.cos(ang),
    )


def key_bottom(k):
    x = (k["x"] + k["w"] / 2) * KEY / 100.0
    y = (k["y"] + k["h"]) * KEY / 100.0
    return rot_point(x, y, k)


# ---------- labels ----------
def short(kc):
    if kc in SHORT:
        return SHORT[kc]
    if kc.startswith("KC_"):
        kc = kc[3:]
    return SHORT.get(kc, kc)


def label_for(beh, args, beh_names, layer_names):
    """-> (top, bottom, bottom_color)."""
    if beh == "&none":
        return ("NO", None, None)
    if beh == "&trans":
        return ("▽", None, None)
    if beh == "&kp":
        kc = args.split()[0] if args else ""
        if kc.startswith("LC("):
            return ("Ctl+" + short(kc[3:-1]), None, None)
        if kc.startswith("LG("):
            return ("Win+" + short(kc[3:-1]), None, None)
        if kc.startswith("LS("):
            inner = kc[3:-1]
            if inner == "N7":
                return ("?", None, None)
            return ("Shift+" + short(inner), None, None)
        return (short(kc), None, None)
    if beh == "&mt":
        mod, kc = (args.split() + ["?"])[:2]
        return (short(kc), MOD_TEXT.get(mod, mod), MOD_COLORS.get(mod, "#9ca3af"))
    if beh in ("&lt", "&lt_spc"):
        layer, kc = (args.split() + ["?"])[:2]
        name = layer_names.get(int(layer) if layer.isdigit() else -1, "L" + layer)
        return (short(kc), LAYER_SHORT.get(name, name), "#ddd6fe")
    if beh in ("&mo", "&to", "&sl", "&tog"):
        name = layer_names.get(int(args) if args.isdigit() else -1, args)
        return (
            {"&mo": "MO", "&to": "TO", "&sl": "Sticky", "&tog": "TOG"}[beh],
            LAYER_SHORT.get(name, name),
            "#d1fae5" if beh != "&sl" else "#fef3c7",
        )
    if beh == "&mkp":
        return (short(args.split()[0] if args else "MB1"), None, None)
    if beh == "&bt":
        if args.startswith("BT_SEL"):
            try:
                n = int(args.split()[-1]) + 1
                return (f"BT{n}", None, None)
            except ValueError:
                return ("BT" + args.split()[-1], None, None)
        if args == "BT_CLR":
            return ("BT CLR", None, None)
        if args == "BT_CLR_ALL":
            return ("BT CLR ALL", None, None)
        return (args.replace("BT_", "BT "), None, None)
    if beh == "&out":
        return (args.replace("OUT_", ""), None, None)
    if beh in ("&msc", "&scroll_up", "&scroll_down", "&mmv"):
        m = re.match(r"MOVE_Y\((-?\d+)\)", args)
        if m:
            v = int(m.group(1))
            return (("↑" if v > 0 else "↓") + str(abs(v)), "Wheel", "#d1fae5")
        a = args.split()[0] if args else ""
        if a == "SCRL_UP":
            return ("↑", "Wheel", "#d1fae5")
        if a == "SCRL_DOWN":
            return ("↓", "Wheel", "#d1fae5")
        return (a, None, None)
    if beh in beh_names:
        txt = beh_names[beh]
        if "/" in txt:
            a, b = txt.split("/", 1)
            return (a, b, "#cffafe")
        return (txt, None, None)
    if beh == "&m0":
        return ("Ctrl+Alt+Ins", "Macro", "#fde68a")
    if beh == "&caps_word":
        return ("CapsWord", None, None)
    if beh == "&bootloader":
        return ("BOOT", None, None)
    if beh == "&studio_unlock":
        return ("Studio", None, None)
    if beh == "&sys_reset":
        return ("Reset", None, None)
    if beh == "&sk":
        return (short(args.split()[0]) if args else "sk", "Sticky", "#fde68a")
    return (beh[1:], None, None)


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------- drawing ----------
def rect(x, y, w, h, fill, stroke, sw=1.5, rx=6, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
    )


def text(x, y, s, size=12, weight="700", color="#111827", anchor="middle"):
    size = round(size * KEY / 80.0, 1)
    return (
        f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" '
        f'font-family="ui-monospace,monospace" font-size="{size}" font-weight="{weight}" '
        f'fill="{color}">{esc(s)}</text>'
    )


def key_group(k, inner):
    px = k["rx"] * KEY / 100.0
    py = k["ry"] * KEY / 100.0
    deg = k["rot"] / 100.0
    return f'<g transform="rotate({deg:.2f} {px:.2f} {py:.2f})">{inner}</g>'


def draw_key(k, fill, stroke, rx=6, sw=1.5, dash=None):
    x = k["x"] * KEY / 100.0
    y = k["y"] * KEY / 100.0
    w = k["w"] * KEY / 100.0 - 2
    h = k["h"] * KEY / 100.0 - 2
    return key_group(k, rect(x, y, w, h, fill, stroke, sw, rx, dash))


def draw_number_key(k, idx):
    x = k["x"] * KEY / 100.0
    y = k["y"] * KEY / 100.0
    w = k["w"] * KEY / 100.0 - 2
    h = k["h"] * KEY / 100.0 - 2
    fill = "#fde68a" if idx in MOUSE_KEYS else KEY_FILL
    p = [rect(x, y, w, h, fill, KEY_STROKE, 1.5)]
    if idx in MOUSE_KEYS:
        p.append(text(x + w / 2, y + h / 2 - 2, str(idx), 13, "700", "#111827"))
        p.append(text(x + w / 2, y + h - 8, MOUSE_KEYS[idx], 8, "700", "#374151"))
    else:
        p.append(text(x + w / 2, y + h / 2 + 5, str(idx), 13, "700", "#111827"))
    return key_group(k, "".join(p))


def draw_binding(k, beh, args, beh_names, layer_names):
    x = k["x"] * KEY / 100.0
    y = k["y"] * KEY / 100.0
    w = k["w"] * KEY / 100.0 - 2
    h = k["h"] * KEY / 100.0 - 2
    top, bottom, color = label_for(beh, args, beh_names, layer_names)
    p = []
    if beh == "&none":
        # deliberately blank: unassigned key
        p.append(rect(x, y, w, h, "#374151", "#1f2937", 1.5))
    elif beh == "&trans":
        p.append(rect(x, y, w, h, "#f9fafb", "#d1d5db", 1.5, dash="3,2"))
        p.append(text(x + w / 2, y + h / 2 + 5, "▽", 13, "400", "#9ca3af"))
    elif bottom and color:
        half = h / 2
        p.append(rect(x, y, w, h, KEY_FILL, KEY_STROKE, 1.5))
        p.append(
            f'<path d="M {x:.1f} {y + half:.1f} L {x + w:.1f} {y + half:.1f} '
            f'L {x + w:.1f} {y + h - 6:.1f} Q {x + w:.1f} {y + h:.1f} {x + w - 6:.1f} {y + h:.1f} '
            f'L {x + 6:.1f} {y + h:.1f} Q {x:.1f} {y + h:.1f} {x:.1f} {y + h - 6:.1f} Z" fill="{color}"/>'
        )
        p.append(
            f'<line x1="{x:.1f}" y1="{y + half:.1f}" x2="{x + w:.1f}" y2="{y + half:.1f}" '
            f'stroke="#6b7280" stroke-width="1.5"/>'
        )
        p.append(text(x + w / 2, y + half / 2 + 4, top, 12, "700", "#111827"))
        tc = "#ffffff" if color in ("#f87171", "#3b82f6") else "#1f2937"
        p.append(text(x + w / 2, y + half + half / 2 + 4, bottom, 8, "700", tc))
    else:
        p.append(rect(x, y, w, h, KEY_FILL, KEY_STROKE, 1.5))
        s = str(top)
        size = 12 if len(s) <= 4 else (10 if len(s) <= 8 else 8)
        p.append(text(x + w / 2, y + h / 2 + 4, top, size, "700", "#111827"))
    return key_group(k, "".join(p))


def title_bar(y, w, title, color):
    return (
        rect(0, y, w, TITLE_H, color, color, 1, 6)
        + f'<text x="{MARGIN}" y="{y + TITLE_H / 2 + 6}" font-family="sans-serif" '
        f'font-size="16" font-weight="700" fill="#ffffff">{esc(title)}</text>'
    )


# ---------- sections ----------
def numbered_section(keys, width):
    x_max = max((k["x"] + k["w"]) for k in keys) * KEY / 100.0
    y_max = max((k["y"] + k["h"]) for k in keys) * KEY / 100.0
    board_w, board_h = x_max, y_max + 30
    body = [draw_number_key(k, i) for i, k in enumerate(keys)]
    p = [
        title_bar(0, width, "НУМЕРАЦИЯ КЛАВИШ (ZMK key positions)", "#0f766e"),
        f'<g transform="translate(0,{KEY_Y_PAD})">',
        "".join(body),
        "</g>",
    ]
    return "".join(p), KEY_Y_PAD + board_h + MARGIN


def combos_section(keys, combos, beh_names, layer_names, width):
    x_max = max((k["x"] + k["w"]) for k in keys) * KEY / 100.0
    y_max = max((k["y"] + k["h"]) for k in keys) * KEY / 100.0
    board_w, board_h = x_max, y_max + 30
    centers = [key_center(k) for k in keys]

    def side(pos):
        cx = centers[pos][0]
        if cx < 600:
            return "L"
        if cx > 1200:
            return "R"
        return "C"

    p = [
        title_bar(0, width, "КОМБО", COMBO_COLOR),
        f'<g transform="translate(0,{KEY_Y_PAD})">',
    ]
    for k in keys:
        p.append(draw_key(k, EMPTY_KEY_FILL, EMPTY_KEY_STROKE, 1))

    cross = []
    for ci, (name, pos, binding) in enumerate(combos):
        if len(pos) != 2:
            continue
        col, dark = (
            (COMBO_SERVICE_COLOR, COMBO_SERVICE_DARK)
            if name in SERVICE_COMBOS
            else (COMBO_COLOR, COMBO_DARK)
        )
        s1, s2 = side(pos[0]), side(pos[1])
        if {s1, s2} == {"L", "R"}:
            cross.append((name, pos, binding))
            continue
        c1, c2 = centers[pos[0]], centers[pos[1]]
        dx, dy = c2[0] - c1[0], c2[1] - c1[1]
        dist = math.hypot(dx, dy) or 1
        off = KEY * 0.30
        a = (c1[0] + dx / dist * off, c1[1] + dy / dist * off)
        b = (c2[0] - dx / dist * off, c2[1] - dy / dist * off)
        p.append(
            f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
            f'stroke="{col}" stroke-width="1.6" opacity="0.55"/>'
        )
        for c in (a, b):
            p.append(
                f'<circle cx="{c[0]:.1f}" cy="{c[1]:.1f}" r="3.5" fill="{col}" '
                f'stroke="{dark}" stroke-width="1"/>'
            )
        beh, args = split_bindings(binding)[0]
        top, bottom, _ = label_for(beh, args, beh_names, layer_names)
        lbl = top if not bottom else f"{top}/{bottom}"
        lw = max(22, len(lbl) * 6.5 + 10) * KEY / 80.0
        nx, ny = -dy / dist, dx / dist
        sh = (9 if ci % 2 == 0 else -9) * KEY / 80.0
        mx = (a[0] + b[0]) / 2 + nx * sh
        my = (a[1] + b[1]) / 2 + ny * sh
        bh = 16 * KEY / 80.0
        p.append(
            f'<rect x="{mx - lw / 2:.1f}" y="{my - bh / 2:.1f}" width="{lw:.1f}" height="{bh:.1f}" rx="3" '
            f'fill="{col}" stroke="{dark}" stroke-width="1.2"/>'
        )
        p.append(text(mx, my + 3.5 * KEY / 80.0, lbl, 9, "700", "#ffffff"))

    if cross:
        center_x = board_w / 2
        row_h = 26 * KEY / 80.0
        y0 = board_h + 8 * KEY / 80.0
        for k, (name, pos, binding) in enumerate(cross):
            cy_ = y0 + k * row_h
            col, dark = (
                (COMBO_SERVICE_COLOR, COMBO_SERVICE_DARK)
                if name in SERVICE_COMBOS
                else (COMBO_COLOR, COMBO_DARK)
            )
            beh, args = split_bindings(binding)[0]
            top, bottom, _ = label_for(beh, args, beh_names, layer_names)
            lbl = top if not bottom else f"{top}/{bottom}"
            lw = max(24, len(lbl) * 6.5 + 10) * KEY / 80.0
            bh = 16 * KEY / 80.0
            for pp in pos:
                bx, by = key_bottom(keys[pp])
                p.append(
                    f'<line x1="{bx:.1f}" y1="{by:.1f}" x2="{bx:.1f}" y2="{cy_:.1f}" '
                    f'stroke="{col}" stroke-width="1.4" opacity="0.5"/>'
                )
                tx = center_x - lw / 2 if bx < center_x else center_x + lw / 2
                p.append(
                    f'<line x1="{bx:.1f}" y1="{cy_:.1f}" x2="{tx:.1f}" y2="{cy_:.1f}" '
                    f'stroke="{col}" stroke-width="1.4" opacity="0.5"/>'
                )
                p.append(
                    f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="3.5" fill="{col}" '
                    f'stroke="{dark}" stroke-width="1"/>'
                )
            p.append(
                f'<rect x="{center_x - lw / 2:.1f}" y="{cy_ - bh / 2:.1f}" width="{lw:.1f}" '
                f'height="{bh:.1f}" rx="3" fill="{col}" stroke="{dark}" stroke-width="1.2"/>'
            )
            p.append(text(center_x, cy_ + 3.5 * KEY / 80.0, lbl, 9, "700", "#ffffff"))

    p.append("</g>")
    combo_h = KEY_Y_PAD + board_h + MARGIN + (
        len(cross) * 26 * KEY / 80.0 + 12 if cross else 0
    )
    return "".join(p), combo_h


def layer_section(keys, idx, name, toks, beh_names, layer_names, width):
    x_max = max((k["x"] + k["w"]) for k in keys) * KEY / 100.0
    y_max = max((k["y"] + k["h"]) for k in keys) * KEY / 100.0
    board_h = y_max + 30
    p = [
        title_bar(
            0, width, f"СЛОЙ {idx}  {name}", LAYER_TITLES.get(idx, "#1f2937")
        ),
        f'<g transform="translate(0,{KEY_Y_PAD})">',
    ]
    for k, (beh, args) in zip(keys, toks):
        p.append(draw_binding(k, beh, args, beh_names, layer_names))
    p.append("</g>")
    return "".join(p), KEY_Y_PAD + board_h + MARGIN


def write_svg(path, width, sections):
    total_h = sum(h for _, h in sections) + SECTION_PAD * (len(sections) - 1)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{total_h:.0f}" '
        f'viewBox="0 0 {width:.0f} {total_h:.0f}">',
        rect(0, 0, width, total_h, BG_COLOR, BG_COLOR, 0, 0),
    ]
    y = 0.0
    for sec, h in sections:
        out.append(f'<g transform="translate({MARGIN}, {y})">{sec}</g>')
        y += h + SECTION_PAD
    out.append("</svg>")
    Path(path).write_text("\n".join(out))


def write_png(svg_path, png_path, width):
    try:
        import cairosvg
    except ImportError:
        print("cairosvg не установлен — PNG не создан", file=sys.stderr)
        return
    cairosvg.svg2png(url=str(svg_path), write_to=str(png_path), output_width=width)
    try:
        from PIL import Image

        with Image.open(png_path) as im:
            im.save(png_path, format="PNG", optimize=True)
    except ImportError:
        pass


def legend_section(width):
    p = [title_bar(0, width, "ЛЕГЕНДА", "#475569")]
    left_x = MARGIN + 4
    right_x = width / 2 + 10
    y = TITLE_H + 26
    y2 = TITLE_H + 26

    p.append(text(left_x, y, "Служебные комбо (красные)", 12, "700", "#fca5a5", "start"))
    y += 22
    combo_rows = [
        ("flash", "Esc + TO Game (0+11) → bootloader"),
        ("combo_unlock", "Tab + R (12+16) → ZMK Studio unlock"),
        ("combo_ctrl_backspace", "[ + Shift (24+25) → Ctrl+Backspace"),
        ("combo_sticky_functions", "C + V (41+42) → sticky-слой Functions"),
        ("combo_reset_layer_left", "K + LCtrl (34+38) → слой Reset"),
        ("combo_reset_layer_right", "Z + B (39+43) → слой Reset"),
        ("combo_bootloader", "Alt + Bksp/Nav (53+57) → bootloader"),
    ]
    for name, desc in combo_rows:
        badge_w = max(64, len(name) * 5.6 + 14)
        p.append(rect(left_x, y - 12, badge_w, 18, COMBO_SERVICE_COLOR, COMBO_SERVICE_DARK, 1, 4))
        p.append(text(left_x + badge_w / 2, y + 1.2, name, 8, "700", "#ffffff"))
        p.append(text(left_x + badge_w + 10, y + 1.2, desc, 9, "600", "#e5e7eb", "start"))
        y += 23
    p.append(
        text(
            left_x,
            y + 4,
            "Обычное комбо 54+57 → Enter работает и в Game; G+H — смена языка (Win+Space).",
            9,
            "600",
            "#93c5fd",
            "start",
        )
    )
    p.append(
        text(
            left_x,
            y + 26,
            "В Game: 54=Space, 55=Enter, 57=Bksp; A/S/D/F и J/K/L/; — обычные буквы без удержаний.",
            9,
            "600",
            "#93c5fd",
            "start",
        )
    )
    p.append(
        text(
            left_x,
            y + 48,
            "Символьные комбо работают на Base и Symbols; сервисные (красные) — только на Base.",
            9,
            "600",
            "#93c5fd",
            "start",
        )
    )
    y += 74

    p.append(text(right_x, y2, "Сервисные клавиши и обозначения", 12, "700", "#fde68a", "start"))
    y2 += 22
    key_rows = [
        ("BT CLR", "сбросить текущий BLE-профиль"),
        ("BT1…BT5", "выбрать BLE-профиль 1–5"),
        ("USB / BLE", "вывод на USB / Bluetooth"),
        ("BT CLR ALL", "сбросить все BLE-профили"),
        ("BOOT", "перейти в bootloader"),
        ("TO Game / TO Base", "Base 11 → Game; Game 11 / Reset 11 → Base"),
        ("LWin", "левая Windows-клавиша на слое Game (51)"),
        ("Sp·Sym / Ent·Fun / Bksp·Nav", "тап — клавиша, удержание — слой (в Game — обычные)"),
        ("LMB / RMB / Wheel", "левая / правая / средняя кнопка мыши"),
        ("▽ / пусто", "прозрачно (наследует нижний слой) / &none"),
    ]
    for key, desc in key_rows:
        p.append(text(right_x, y2 + 1.2, key, 9, "700", "#fef3c7", "start"))
        p.append(text(right_x + 250, y2 + 1.2, desc, 9, "500", "#e5e7eb", "start"))
        y2 += 23

    h = max(y, y2) + 18
    return "".join(p), h


def render(keymap, layout_path, out_svg, out_png, index_svg, index_png, width):
    layers, beh_names, combos = parse_keymap(keymap)
    keys = parse_layout(layout_path)
    if len(keys) != 61:
        sys.exit(f"в layout {len(keys)} клавиш, ожидалось 61")
    if len(layers) != 7:
        sys.exit(f"найдено слоёв: {len(layers)}, ожидалось 7")
    if any(len(t) != 61 for _, t in layers):
        sys.exit("не все слои содержат 61 биндинг")

    layer_names = {i: name for i, (name, _) in enumerate(layers)}
    x_max = max((k["x"] + k["w"]) for k in keys) * KEY / 100.0
    section_w = x_max + MARGIN * 2

    index_sec, index_h = numbered_section(keys, section_w)
    combo_sec, combo_h = combos_section(keys, combos, beh_names, layer_names, section_w)
    sections = [(index_sec, index_h), (combo_sec, combo_h)]
    for idx, (name, toks) in enumerate(layers):
        sec, h = layer_section(keys, idx, name, toks, beh_names, layer_names, section_w)
        sections.append((sec, h))

    legend_sec, legend_h = legend_section(section_w)
    sections.append((legend_sec, legend_h))

    write_svg(out_svg, section_w, sections)
    print(f"SVG: {out_svg}  ({section_w:.0f}px wide, {len(sections)} sections)")
    if out_png:
        write_png(out_svg, out_png, width)
        print(f"PNG: {out_png}")

    if index_svg:
        write_svg(index_svg, section_w, [(index_sec, index_h)])
        print(f"INDEX SVG: {index_svg}")
        if index_png:
            write_png(index_svg, index_png, width)
            print(f"INDEX PNG: {index_png}")


def main():
    ap = argparse.ArgumentParser(description="Velvet keymap renderer (Charybdis style)")
    ap.add_argument("-i", "--input", default=str(REPO / "config/velvet.keymap"))
    ap.add_argument(
        "-l",
        "--layout",
        default=str(REPO / "boards/shields/velvet/velvet-layouts.dtsi"),
    )
    ap.add_argument("-o", "--output", default=str(REPO / "docs/keymap.svg"))
    ap.add_argument("--png", default=None)
    ap.add_argument(
        "--index-output", default=str(REPO / "docs/keymap-index.svg")
    )
    ap.add_argument("--index-png", default=None)
    ap.add_argument("--width", type=int, default=1900)
    a = ap.parse_args()
    render(
        Path(a.input),
        Path(a.layout),
        Path(a.output),
        Path(a.png) if a.png else None,
        Path(a.index_output) if a.index_output else None,
        Path(a.index_png) if a.index_png else None,
        a.width,
    )


if __name__ == "__main__":
    main()
