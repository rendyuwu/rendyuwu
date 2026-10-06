#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools[woff]"]
# ///
"""Draws the SVGs the profile README shows. Run: uv run assets/build.py

Each SVG embeds only the Recursive glyphs it uses (the Tervia site's font), so
the text renders the same on every machine and the layout here can measure it.
Font and screenshots come from the tervia-web and subclave-web repos: rerun
after they change.
"""

import base64
import io
import urllib.request
from functools import cache
from html import escape
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

OUT = Path(__file__).parent
RAW = "https://raw.githubusercontent.com/rendyuwu/"
FONT = RAW + "tervia-web/main/assets/fonts/recursive-latin.woff2"
TERVIA_SHOTS = RAW + "tervia-web/main/assets/shots/"
SUBCLAVE_SHOTS = RAW + "subclave-web/main/assets/shots/"

RULE, INK, BODY, SLATE, DIM = "#2a2e55", "#e8eaf4", "#c3c8dc", "#9aa2ba", "#6b7393"
TEAL, TEAL_INK, INDIGO, LINE = "#2bb5ae", "#5fd0c8", "#8c92f0", "#6a70e0"
GOLD, BRASS = "#f5b83d", "#e2a33c"
MOTION_OFF = "@media (prefers-reduced-motion:no-preference){%s}"


@cache
def fetch(url):
    with urllib.request.urlopen(url) as response:
        return response.read()


@cache
def face(mono, weight):
    """A static Recursive instance as TTF bytes. MONO 0 is the sans, 1 the mono."""
    font = instantiateVariableFont(TTFont(io.BytesIO(fetch(FONT))), {"MONO": mono, "CASL": 0, "wght": weight})
    font.flavor = None
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


@cache
def advances(mono, weight):
    font = TTFont(io.BytesIO(face(mono, weight)))
    upm, hmtx = font["head"].unitsPerEm, font["hmtx"]
    return {chr(code): hmtx[glyph][0] / upm for code, glyph in font.getBestCmap().items()}


def width(text, size, mono=0, weight=400):
    # ponytail: ignores kerning; the room checks below leave a few px of slack for it.
    return sum(advances(mono, weight)[c] for c in text) * size


def subset(mono, weight, chars):
    font = TTFont(io.BytesIO(face(mono, weight)))
    options = Options()
    options.layout_features = ["kern"]
    options.hinting = False
    subsetter = Subsetter(options)
    subsetter.populate(text="".join(sorted(chars)))
    subsetter.subset(font)
    font.flavor = "woff2"
    buf = io.BytesIO()
    font.save(buf)
    return base64.b64encode(buf.getvalue()).decode()


class Svg:
    def __init__(self, w, h, label):
        self.w, self.h, self.label = w, h, label
        self.glyphs = {}  # (mono, weight) -> every character drawn in that face
        self.css, self.defs, self.body = [], [], []

    def add(self, *parts):
        self.body.extend(parts)

    def text(self, x, y, runs, size, mono=0, weight=400, fill=INK, cls="", style="", end=False, room=None):
        """Draws one line. runs is a string or (text, fill) pairs. Returns the line's width."""
        if isinstance(runs, str):
            runs = [(runs, fill)]
        line = "".join(t for t, _ in runs)
        w = width(line, size, mono, weight)
        assert room is None or w <= room, f"{line!r} is {w:.0f} wide, room for {room}"
        self.glyphs.setdefault((mono, weight), set()).update(line)
        inner = "".join(escape(t) if f == fill else f'<tspan fill="{f}">{escape(t)}</tspan>' for t, f in runs)
        attrs = f' class="{"m" if mono else "s"}{" " + cls if cls else ""}"'
        attrs += f' style="{style}"' if style else ""
        attrs += ' text-anchor="end"' if end else ""
        self.add(f'<text{attrs} x="{x:g}" y="{y:g}" font-size="{size}" font-weight="{weight}" fill="{fill}">{inner}</text>')
        return w

    def save(self, name):
        faces = "".join(
            f'@font-face{{font-family:{"rm" if mono else "rs"};font-weight:{weight};'
            f'src:url(data:font/woff2;base64,{subset(mono, weight, chars)}) format("woff2")}}'
            for (mono, weight), chars in sorted(self.glyphs.items())
        )
        css = faces + ".s{font-family:rs,system-ui,sans-serif}.m{font-family:rm,ui-monospace,monospace}" + "".join(self.css)
        (OUT / name).write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}"'
            f' xml:space="preserve" role="img" aria-label="{escape(self.label)}"><style>{css}</style>'
            f"<defs>{''.join(self.defs)}</defs>{''.join(self.body)}</svg>\n"
        )
        print(f"{name}: {(OUT / name).stat().st_size // 1024} KiB")


def backdrop(s, top, bottom, glows, rx):
    """Opens a rounded card: gradient, dot grid, soft glows. close() ends it."""
    w, h = s.w, s.h
    s.defs.append(
        f'<linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
        f'<stop offset="1" stop-color="{bottom}"/></linearGradient>'
        '<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">'
        '<circle cx="2" cy="2" r="1.1" fill="#fff" fill-opacity=".05"/></pattern>'
        f'<clipPath id="card"><rect width="{w}" height="{h}" rx="{rx}"/></clipPath>'
    )
    s.add('<g clip-path="url(#card)">', f'<rect width="{w}" height="{h}" fill="url(#bg)"/>')
    for i, (cx, cy, r, color, alpha) in enumerate(glows):
        s.defs.append(
            f'<radialGradient id="glow{i}"><stop offset="0" stop-color="{color}" stop-opacity="{alpha}"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></radialGradient>'
        )
        s.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="url(#glow{i})"/>')
    s.add(f'<rect width="{w}" height="{h}" fill="url(#dots)"/>')


def close(s, rx, edge):
    s.add("</g>", f'<rect x=".75" y=".75" width="{s.w - 1.5}" height="{s.h - 1.5}" rx="{rx - .75}" fill="none" stroke="{edge}" stroke-width="1.5"/>')


def prompt(s, x, y, size, command, typed):
    """rendy@homelab:~$ <command> with a block cursor; typed=True types the command out first."""
    w = s.text(x, y, [("rendy", TEAL_INK), ("@", DIM), ("homelab", INDIGO), (":~$", DIM)], size, mono=1, weight=600)
    adv = width(" ", size, 1, 600)  # mono: every glyph is this wide
    for i, ch in enumerate(command):
        step = f"--d:{.5 + .09 * (i + 1):.2f}s" if typed else ""
        s.text(x + w + adv * (i + 1), y, ch, size, mono=1, weight=600, cls="key" if typed else "", style=step)
    n = len(command)
    s.add(f'<rect class="cur" x="{x + w + adv * (n + 1) + 1:.1f}" y="{y - size * .8:.1f}" width="{adv - 2:.1f}" height="{size:.1f}" rx="2" fill="{TEAL_INK}"/>')
    type_in = f"type {.09 * n:.2f}s steps({n}) .5s both," if typed else ""
    s.css.append(
        MOTION_OFF % (f".key{{animation:rise .01s var(--d) both}}.cur{{animation:{type_in}blink 1.1s steps(1) {.5 + .09 * n if typed else 0:.2f}s infinite}}")
        + f"@keyframes type{{from{{transform:translateX({-adv * n:.2f}px)}}}}@keyframes blink{{50%{{opacity:0}}}}@keyframes rise{{from{{opacity:0}}}}"
    )


def header():
    s = Svg(1200, 470, "Rendy Wijaya (rendyuwu). I build local-first desktop apps and the plumbing between you and AI.")
    backdrop(s, "#12153a", "#0b0d22", [(120, 20, 560, TEAL, .17), (1120, 470, 560, LINE, .2)], rx=28)
    prompt(s, 64, 92, 20, "whoami", typed=True)
    s.text(64, 184, "Rendy Wijaya", 76, weight=800, style="letter-spacing:-1.5px", room=580)
    s.text(64, 246, [("I build ", BODY), ("local-first desktop apps", INK)], 27, fill=BODY, room=580)
    s.text(64, 284, [("and the ", BODY), ("plumbing between you and AI", INK), (".", BODY)], 27, fill=BODY, room=580)
    col = 64 + width(" ", 17, 1) * 11
    for i, (key, value, color) in enumerate(
        [("stack", "rust · typescript · python · go", BODY), ("ships to", "macos · linux · windows", BODY), ("telemetry", "none", TEAL_INK)]
    ):
        s.text(64, 354 + 32 * i, key, 17, mono=1, fill=DIM)
        s.text(col, 354 + 32 * i, value, 17, mono=1, fill=color, room=640 - col)

    # The project tree, drawn the way the Tervia site draws its host list.
    tree = [
        (0, "~/rendyuwu", "", INK),
        (1, "apps", "", SLATE),
        (2, "tervia", "ssh · rdp · sftp", TEAL_INK),
        (2, "subclave", "password vault", GOLD),
        (2, "ketikin", "auto-typer", BRASS),
        (1, "mcp", "", SLATE),
        (2, "noa", "infra ops", INK),
        (2, "arknights-mcp", "game data", INK),
        (1, "sillytavern", "", SLATE),
        (2, "side-thread", "/btw", INK),
        (2, "english-coach", "rp tutor", INK),
    ]
    size, meta_size, step, r = 17, 15, 34, 11
    top = (s.h - step * (len(tree) - 1)) / 2
    label_x = lambda d: 68 + 40 * max(d - 1, 0)  # root and depth 1 share a column, as on the site
    stem_x = lambda d: 32 if d == 0 else label_x(d) + 4
    meta_dx = max(label_x(d) + width(name, size, 1, 600) for d, name, _, _ in tree if d == 2) + 30
    x0 = 1200 - 64 - meta_dx - max(width(meta, meta_size, 1) for *_, meta, _ in tree if meta)
    s.defs.append(
        f'<linearGradient id="ink" gradientUnits="userSpaceOnUse" x1="{x0}" y1="{top}" x2="{x0 + 240}" y2="{top + 340}">'
        f'<stop offset="0" stop-color="{TEAL}"/><stop offset="1" stop-color="{LINE}"/></linearGradient>'
    )
    parents, lines, labels = {}, [], []
    for i, (depth, name, meta, color) in enumerate(tree):
        y, d = top + step * i, .15 + .1 * i
        if depth == 0:
            lines.append((f"M{x0 + 8} {y}H{x0 + 56}", d, .3))
        else:
            px, py = x0 + stem_x(depth - 1), parents[depth - 1] + (12 if depth == 1 else 14)
            lines.append((f"M{px} {py}V{y - r}A{r} {r} 0 0 0 {px + r} {y}H{x0 + label_x(depth) - 10}", d, .35))
        parents[depth] = y
        weight = {0: 700, 1: 600, 2: 600}[depth]
        labels.append((x0 + label_x(depth), y + size * .35, name, size, weight, color, d + .2))
        if meta:
            labels.append((x0 + meta_dx, y + meta_size * .35, meta, meta_size, 400, DIM, d + .3))
    s.add(*(f'<path class="ln" pathLength="1" style="--d:{d:.2f}s;--t:{t}s" d="{p}"/>' for p, d, t in lines))
    for x, y, name, sz, weight, color, d in labels:
        s.text(x, y, name, sz, mono=1, weight=weight, fill=color, cls="lb", style=f"--d:{d:.2f}s")
    s.css.append(
        ".ln{fill:none;stroke:url(#ink);stroke-width:6;stroke-linecap:round}"
        + MOTION_OFF
        % (
            ".ln{stroke-dasharray:1 1.01;stroke-dashoffset:1;animation:draw var(--t) cubic-bezier(.55,0,.25,1) var(--d) both}"
            ".lb{animation:rise .45s ease-out var(--d) both}"
        )
        + "@keyframes draw{0%{opacity:0}1%{opacity:1}100%{opacity:1;stroke-dashoffset:0}}"
    )
    close(s, 28, RULE)
    s.save("header.svg")


def tervia_logo(s, x, y, size):
    s.defs.append('<linearGradient id="tv" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#139491"/><stop offset="1" stop-color="#3a3fa6"/></linearGradient>')
    s.add(
        f'<g transform="translate({x} {y}) scale({size / 750:g})"><rect width="750" height="750" rx="165" fill="url(#tv)"/>'
        '<g fill="none" stroke="#fff" stroke-width="79" stroke-linecap="round"><path d="M174 213H574"/>'
        '<path d="M374.5 312V445A90.5 90.5 0 0 0 465 535.5H525"/></g></g>'
    )


def subclave_logo(s, x, y, size):
    s.defs.append('<linearGradient id="sc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d2b53"/><stop offset="1" stop-color="#0d1530"/></linearGradient>')
    s.add(
        f'<g transform="translate({x} {y}) scale({size / 512:g})"><rect width="512" height="512" rx="112" fill="url(#sc)" stroke="#fff" stroke-opacity=".14" stroke-width="6"/>'
        f'<path d="M327.4 154A76 76 0 1 0 256 256A76 76 0 1 1 184.6 358" fill="none" stroke="{GOLD}" stroke-width="56" stroke-linecap="round"/></g>'
    )


def ketikin_logo(s, x, y, size):
    s.add(
        f'<g transform="translate({x} {y}) scale({size / 16:g})"><rect width="16" height="16" rx="3.5" fill="#1a1c1f" stroke="#fff" stroke-opacity=".14" stroke-width=".2"/>'
        f'<rect x="2" y="2" width="12" height="12" rx="2.5" fill="{BRASS}"/><rect x="4" y="11" width="8" height="2" fill="#1a1c1f"/></g>'
    )


def monogram(letters, top, bottom):
    def draw(s, x, y, size):
        gid = f"mg{len(s.defs)}"
        s.defs.append(
            f'<linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/></linearGradient>'
        )
        s.add(f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="{size * .23:g}" fill="url(#{gid})"/>')
        fs = size * (.42 if len(letters) < 3 else .34)
        s.text(x + (size - width(letters, fs, 1, 700)) / 2, y + size / 2 + fs * .35, letters, round(fs, 1), mono=1, weight=700, fill="#fff")

    return draw


def shot(s, url, x, y, w, natural, edge, crop=None):
    """A framed screenshot with a soft shadow. crop is (x, y, w, h) in the image's own pixels."""
    cx, cy, cw, ch = crop or (0, 0, *natural)
    h = w * ch / cw
    cid = f"shot{len(s.defs)}"
    data = base64.b64encode(fetch(url)).decode()
    s.defs.append(f'<clipPath id="{cid}"><rect x="{x}" y="{y}" width="{w}" height="{h:.1f}" rx="14"/></clipPath>')
    s.add(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h:.1f}" rx="14" fill="#000" filter="url(#shadow)"/>',
        f'<g clip-path="url(#{cid})"><svg x="{x}" y="{y}" width="{w}" height="{h:.1f}" viewBox="{cx} {cy} {cw} {ch}">'
        f'<image href="data:image/webp;base64,{data}" width="{natural[0]}" height="{natural[1]}"/></svg></g>',
        f'<rect x="{x}" y="{y}" width="{w}" height="{h:.1f}" rx="14" fill="none" stroke="{edge}" stroke-width="1.5"/>',
    )


def rclone(s):
    """The Subclave site's sync figure: all a bucket holds is hashed names and ciphertext."""
    x, y, w, h = 48, 404, 272, 142
    s.add(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#0a1128" filter="url(#shadow)"/>',
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="#0a1128" stroke="#2a3868" stroke-width="1.5"/>',
    )
    s.text(x + 16, y + 32, [("$ ", GOLD), ("rclone ls nas:subclave/v1", INK)], 13, mono=1, weight=600, room=w - 32)
    for i, (size, name) in enumerate([("298", "keyfile"), ("911", "obj/f80aaa97db18…"), ("1204", "obj/6cfe7cfe3c8f…"), ("877", "obj/057719533092…")]):
        s.text(x + 16, y + 60 + 21 * i, [(f"{size:>5} ", DIM), (name, GOLD if name.startswith("obj") else BODY)], 13, mono=1, room=w - 32)


def flagship(name, file, label, theme, logo, sub, headline, facts, chips, shots, text_x, extra=None):
    top, bottom, edge, accent, glows = theme
    s = Svg(1200, 580, label)
    s.defs.append('<filter id="shadow" x="-20%" y="-20%" width="140%" height="150%"><feDropShadow dx="0" dy="20" stdDeviation="26" flood-color="#000" flood-opacity=".55"/></filter>')
    backdrop(s, top, bottom, glows, rx=28)
    for url, x, y, w, natural, *crop in shots:
        shot(s, url, x, y, w, natural, edge, *crop)
    if extra:
        extra(s)
    room = 1200 - 56 - text_x if text_x > 600 else 470
    logo(s, text_x, 60, 84)
    s.text(text_x + 108, 112, name, 56, weight=800, style="letter-spacing:-1px", room=room - 108)
    s.text(text_x + 110, 144, sub, 16, mono=1, fill=DIM, room=room - 110)
    for i, line in enumerate(headline):
        s.text(text_x, 222 + 42 * i, line, 35, weight=800, fill=INK, room=room)
    for i, fact in enumerate(facts):
        y = 330 + 40 * i
        s.add(f'<rect x="{text_x + 1}" y="{y - 13}" width="11" height="11" rx="3" fill="{accent}"/>')
        s.text(text_x + 26, y, fact, 21, fill=BODY, room=room - 26)
    x = text_x
    for chip in chips:
        w = width(chip, 15, 1) + 28
        s.add(f'<rect x="{x}" y="494" width="{w:.1f}" height="34" rx="10" fill="{accent}" fill-opacity=".1" stroke="{accent}" stroke-opacity=".35"/>')
        s.text(x + 14, 516, chip, 15, mono=1, fill=BODY)
        x += w + 10
    assert x - 10 - text_x <= room, f"{name} chips overflow"
    close(s, 28, edge)
    s.save(file)


def card(file, title, kind, lines, lang, lang_color, repo, icon, glow):
    s = Svg(600, 250, f"{title}, {kind}. {' '.join(lines)}")
    backdrop(s, "#131636", "#0c0e24", [(560, 10, 300, glow, .16)], rx=22)
    icon(s, 32, 32, 60)
    s.text(112, 66, title, 30, weight=800, room=456)
    s.text(113, 94, kind, 15, mono=1, fill=DIM, room=456)
    for i, line in enumerate(lines):
        s.text(32, 146 + 30 * i, line, 20, fill=BODY, room=536)
    s.add(f'<circle cx="39" cy="213" r="7" fill="{lang_color}"/>')
    s.text(56, 218, lang, 15, mono=1, fill=SLATE)
    s.text(568, 218, repo, 15, mono=1, fill=DIM, end=True)
    close(s, 22, RULE)
    s.save(file)


def footer():
    s = Svg(1200, 96, "rendy@homelab:~$ exit. Local-first, single binary, no telemetry, it works on my homelab.")
    backdrop(s, "#12153a", "#0b0d22", [(0, 0, 360, TEAL, .14), (1200, 96, 420, LINE, .18)], rx=22)
    prompt(s, 44, 55, 18, "exit", typed=False)
    s.text(1156, 55, "local-first · single binary · no telemetry · it works on my homelab", 15, mono=1, fill=DIM, end=True)
    close(s, 22, RULE)
    s.save("footer.svg")


def main():
    header()
    flagship(
        "Tervia",
        "tervia.svg",
        "Tervia: the machines you log into, in one window. SSH, RDP, SFTP and port forwarding, with a shared vault and encrypted sync.",
        ("#121536", "#0b0d22", "#34396b", TEAL, [(880, 330, 520, TEAL, .2), (1180, 600, 420, LINE, .28)]),
        tervia_logo,
        "desktop app · apache-2.0",
        ["The machines you log", "into, in one window."],
        ["SSH, RDP, SFTP and port forwarding", "Shared vault, end-to-end encrypted sync", "Rust and one webview, not Electron", "No account, no telemetry"],
        ["tauri 2", "rust", "react", "xterm.js"],
        [
            (TERVIA_SHOTS + "main.webp", 590, 56, 800, (1920, 1151)),
            # The host grid, without the file tree beside it or the empty space below.
            (TERVIA_SHOTS + "hosts.webp", 640, 342, 620, (1920, 1152), (499, 122, 1408, 422)),
        ],
        text_x=60,
    )
    flagship(
        "Subclave",
        "subclave.svg",
        "Subclave: your passwords live on your computer. One encrypted vault file, synced through storage you own, with browser fill.",
        ("#15204a", "#0c1430", "#2a3868", GOLD, [(300, 300, 480, GOLD, .14), (1150, 60, 420, "#4c6ef5", .2)]),
        subclave_logo,
        "password manager · apache-2.0",
        ["Your passwords live", "on your computer."],
        ["One encrypted vault file, no account", "Syncs through your own S3 or WebDAV", "Fills logins in Chrome and Firefox", "No server, no telemetry"],
        ["tauri 2", "rust", "argon2id", "aes-256-gcm"],
        [
            (SUBCLAVE_SHOTS + "main.webp", -80, 92, 700, (1020, 400)),
            (SUBCLAVE_SHOTS + "browser.webp", 340, 300, 300, (432, 345)),
        ],
        text_x=704,
        extra=rclone,
    )
    cards = [
        ("ketikin", "Ketikin", "desktop app · tauri 2",
         ["Types text as real keystrokes into consoles that", "refuse a paste: VM, KVM-over-IP, RDP, BIOS."],
         "Rust", "#dea584", ketikin_logo, BRASS),
        ("noa", "NOA", "mcp server · librechat",
         ["14 RBAC-gated infra tools for LibreChat. Changes", "wait until an operator approves them."],
         "Python", "#3572a5", monogram("noa", "#6a70e0", "#3a3fa6"), LINE),
        ("arknights-mcp", "arknights-mcp", "mcp server · sqlite",
         ["Arknights stage, enemy and operator intel over", "MCP, served from versioned SQLite snapshots."],
         "Python", "#3572a5", monogram("ak", "#8c92f0", "#4f55cf"), INDIGO),
        ("pve-balloon", "pve-balloon", "cli · proxmox ve",
         ["Which VMs actually balloon, for a whole cluster,", "in 1 + N API calls. Standard library only."],
         "Python", "#3572a5", monogram("pve", "#f08a24", "#b35400"), "#f08a24"),
        ("SillyTavern-SideThread", "Side Thread", "sillytavern extension",
         ["/btw for roleplay: ask about the story without", "writing a word of it into the chat."],
         "JavaScript", "#f1e05a", monogram("btw", "#c06ad8", "#6f3aa6"), "#c06ad8"),
        ("st-english-coach", "English Coach", "sillytavern extension",
         ["Learn English while you roleplay: corrections", "and vocabulary under each character reply."],
         "TypeScript", "#3178c6", monogram("ec", "#2bb5ae", "#1c6f8a"), TEAL),
    ]
    for repo, title, kind, lines, lang, color, icon, glow in cards:
        card(f"card-{repo.lower()}.svg", title, kind, lines, lang, color, f"rendyuwu/{repo}", icon, glow)
    footer()


if __name__ == "__main__":
    main()
