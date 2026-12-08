#!/usr/bin/env python3
"""Panneau menu multi-produits (A1, A2, écran…) à partir d'une config JSON.

Usage : menu_board.py config.json [-o sortie.png] [--pdf]

Config :
{
  "format": "a1", "dpi": 150, "bleed": 3,
  "style": "fun", "panel": "#FFC4D4", "text": "#7A1030", "accent": "#E63946", "on_accent": "#FFFFFF",
  "kicker": "Gourmandises & street-food", "title": "Notre Carte",
  "sections": [
    {"title": "Salé", "items": [
      {"name": "Hot-Dog", "desc": "…", "image": "hotdog.png", "fit": "cover", "focus": [0.5, 0.5],
       "prices": [{"label": "menu enfant", "price": "7,50 €"}, {"label": "menu adulte", "price": "12 €"}]}
    ]}
  ],
  "footer": "Sur place ou à emporter", "legal": "Liste des allergènes disponible sur demande."
}
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import poster as P  # noqa: E402


def photo_card(src, w, h, fit, focus, bg_top, bg_bottom, radius):
    im = Image.open(src)
    im = ImageOps.exif_transpose(im).convert("RGBA")
    if fit == "contain":  # produit détouré : fond dégradé + halo
        g =Image.new("L", (1, h))
        for y in range(h):
            g.putpixel((0, y), int(255 * y / max(1, h - 1)))
        bot = Image.new("RGBA", (w, h), P.rgba(bg_bottom))
        bot.putalpha(g.resize((w, h)))
        card = Image.alpha_composite(Image.new("RGBA", (w, h), P.rgba(bg_top)), bot)
        glow = Image.new("RGBA", (w, h), (255, 255, 255, 0))
        ImageDraw.Draw(glow).ellipse((w * .2, h * .1, w * .8, h * .9), fill=(255, 255, 255, 150))
        card.alpha_composite(glow.filter(ImageFilter.GaussianBlur(min(w, h) * .08)))
        im.thumbnail((int(w * .9), int(h * .92)), Image.LANCZOS)
        card.alpha_composite(im, ((w - im.width) // 2, h - im.height - int(h * .03)))
    else:
        card = ImageOps.fit(im, (w, h), Image.LANCZOS, centering=tuple(focus))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=radius, fill=255)
    return card, mask


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config")
    ap.add_argument("-o", "--output", default="outputs/menu_board.png")
    ap.add_argument("--pdf", action="store_true")
    a = ap.parse_args()
    cfg = json.loads(Path(a.config).read_text())
    base = Path(a.config).resolve().parent

    fmt = cfg.get("format", "a1").lower()
    dpi = cfg.get("dpi", 150)
    land = fmt.endswith("-paysage")
    fmt0 = fmt[:-8] if land else fmt
    if fmt0 in P.PRINT_MM:
        wmm, hmm = P.PRINT_MM[fmt0]
        if land:
            wmm, hmm = hmm, wmm
        bl = round(cfg.get("bleed", 0) / P.MM_PER_IN * dpi)
        W, H = round(wmm / P.MM_PER_IN * dpi) + 2 * bl, round(hmm / P.MM_PER_IN * dpi) + 2 * bl
    else:
        W, H = P.SCREEN_PX[fmt0]
        bl, dpi = 0, None

    st = dict(P.STYLES[cfg.get("style", "fun")])
    for k in ("panel", "text", "accent", "on_accent"):
        if cfg.get(k):
            st[k] = cfg[k]
    canvas = Image.new("RGBA", (W, H), P.rgba(st["panel"]))
    d = ImageDraw.Draw(canvas)
    U = min(W, H)
    m = bl + int(U * 0.05)
    cw = W - 2 * m
    gap = int(U * 0.022)
    txt, acc = P.rgba(st["text"]), P.rgba(st["accent"])

    # ---- en-tête
    y = m
    if cfg.get("kicker"):
        fk = P.font(st["script"], int(U * 0.032))
        y = P.draw_lines(canvas, [cfg["kicker"]], fk, m, y, cw, acc, "center", 1.1)
    ft, tl = P.fit(d, cfg.get("title", "Notre Carte"), st["title"], cw, int(U * 0.11), int(U * 0.10), int(U * 0.05), 1.0, max_lines=1)
    y = P.draw_lines(canvas, tl, ft, m, y, cw, txt, "center", 1.0) + int(U * 0.015)

    # ---- pied (calculé d'abord pour réserver la place)
    foot_h = 0
    ff = P.font(st["body"].replace("Regular", "SemiBold"), int(U * 0.026))
    fl = P.font(st["body"], int(U * 0.016))
    if cfg.get("footer"):
        foot_h += int(U * 0.05)
    if cfg.get("legal"):
        foot_h += int(U * 0.025)

    # ---- répartition des hauteurs
    sections = cfg["sections"]
    sec_title_h = int(U * 0.058)
    name_h, desc_h = int(U * 0.046), int(U * 0.048)
    text_h = name_h + desc_h + int(U * 0.01)
    rows = []
    for s in sections:
        n = len(s["items"])
        card_w = (cw - gap * (n - 1)) // n
        rows.append((s, n, card_w))
    avail = H - m - foot_h - y - len(rows) * (sec_title_h + text_h) - gap * (len(rows) - 1)
    # même hauteur de photo pour chaque rangée, plafonnée au ratio 0.9 de la carte
    wts = [cwid ** 0.8 for _, _, cwid in rows]   # cartes larges = un peu plus hautes
    photo_hs = [min(int(cwid * 0.9), int(avail * wt / sum(wts))) for (_, _, cwid), wt in zip(rows, wts)]
    extra = (avail - sum(photo_hs)) // max(1, len(rows) + 1)   # air restant réparti
    y += extra // 2

    radius = int(U * 0.025)
    for (s, n, card_w), ph in zip(rows, photo_hs):
        # titre de section avec filets
        fs = P.font(st["title"], int(sec_title_h * 0.78))
        label = s["title"].upper() if st["upper"] else s["title"]
        tw = P.text_w(d, label, fs)
        ty = y + int(sec_title_h * 0.05)
        P.draw_lines(canvas, [label], fs, m, ty, cw, acc, "center", 1.0)
        ly = y + sec_title_h // 2
        lw = max(4, int(U * 0.004))
        d.line((m, ly, W // 2 - tw // 2 - int(U * 0.03), ly), fill=acc, width=lw)
        d.line((W // 2 + tw // 2 + int(U * 0.03), ly, W - m, ly), fill=acc, width=lw)
        y += sec_title_h
        for i, it in enumerate(s["items"]):
            x = m + i * (card_w + gap)
            card, mask = photo_card(base / it["image"], card_w, ph, it.get("fit", "cover"),
                                    it.get("focus", [0.5, 0.5]), "#FFF1F5", "#FFD3DF", radius)
            canvas.paste(card, (x, y), mask)
            # prix
            prices = it.get("prices", [])
            r = min(int(U * 0.058), int(ph * 0.3), int(card_w * (0.2 if len(prices) > 1 else 0.24)))
            left = it.get("price_side") == "gauche"
            for j, pr in enumerate(prices if left else list(reversed(prices))):
                cx = (x + r + int(r * 0.15) + j * int(r * 2.1)) if left else (x + card_w - r - int(r * 0.15) - j * int(r * 2.1))
                cy = y + ph - r - int(r * 0.15)
                P.price_badge(canvas, cx, cy, r, pr["price"], pr.get("label"), st, st["title"],
                              alt=(len(prices) > 1 and pr is prices[0]))
            # nom + description
            ty = y + ph + int(U * 0.012)
            fn, nl = P.fit(d, it["name"], st["title"], card_w, name_h, int(name_h * 0.95), int(name_h * 0.5), 1.0, max_lines=1)
            ty = P.draw_lines(canvas, nl, fn, x, ty, card_w, txt, "center", 1.0)
            if it.get("desc"):
                fd, dl = P.fit(d, it["desc"], st["body"], card_w, desc_h, int(U * 0.022), int(U * 0.015), 1.2, max_lines=2)
                P.draw_lines(canvas, dl, fd, x, ty, card_w, P.rgba(st["text"], 230), "center", 1.2)
        y += ph + text_h + gap + extra

    # ---- pied
    fy = H - m - foot_h
    if cfg.get("footer"):
        P.pill(canvas, W // 2, fy, cfg["footer"], st, int(U * 0.024), "center")
        fy += int(U * 0.05)
    if cfg.get("legal"):
        P.draw_lines(canvas, [cfg["legal"]], fl, m, fy, cw, P.rgba(st["text"], 200), "center", 1.1)

    out = Path(a.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    img = canvas.convert("RGB")
    img.save(out, dpi=(dpi, dpi) if dpi else None, optimize=True)
    print(f"{out}  ({W}x{H}px{f', {dpi} dpi' if dpi else ''})")
    if a.pdf:
        p = out.with_suffix(".pdf")
        img.save(p, resolution=dpi or 150)
        print(p)


if __name__ == "__main__":
    main()
