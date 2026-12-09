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
  couleurs optionnelles : "panel2" (dégradé), "section_color", "desc_color", "alt_bg"/"alt_fg" (1re étiquette prix),
  "glow_color"/"glow", "shadow_color"/"shadow_alpha", "confetti_colors"
  "logo": "logo.png", "logo_h": 0.2   (logo PNG transparent en tête ; "title": "" pour masquer le titre)
  "layout": "cartes" | "detoure"   (detoure : produits PNG détourés posés sur le fond, nom + étiquettes prix au-dessus)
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


def cutout(src, w, h):
    """Produit détouré (PNG alpha) mis à l'échelle dans w×h + ombre portée douce."""
    im = src if isinstance(src, Image.Image) else ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    a = im.getchannel("A").point(lambda v: 0 if v < 40 else min(255, int((v - 40) * 255 / 175)))
    im.putalpha(a)  # supprime les résidus de fond quasi transparents
    bb = a.point(lambda v: 255 if v > 0 else 0).getbbox()
    if bb:
        im = im.crop(bb)
    im.thumbnail((w, h), Image.LANCZOS)
    if im.width < w and im.height < h:  # agrandir si besoin
        k = min(w / im.width, h / im.height)
        print(f"  ! produit agrandi x{k:.2f} ({im.width}x{im.height} -> {int(im.width*k)}x{int(im.height*k)}) : source un peu juste", file=sys.stderr)
        im = im.resize((int(im.width * k), int(im.height * k)), Image.LANCZOS)
    return im


def shadow_of(im, blur, alpha=110, color=(60, 10, 25)):
    a = im.getchannel("A").point(lambda v: int(v * alpha / 255))
    sh = Image.new("RGBA", im.size, color + (0,))
    sh.putalpha(a)
    pad = blur * 3
    big = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), color + (0,))
    big.alpha_composite(sh, (pad, pad))
    return big.filter(ImageFilter.GaussianBlur(blur)), pad


def confetti(canvas, U, colors, seed=7, count_per_u2=20):
    import random
    rnd = random.Random(seed)
    W, H = canvas.size
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(int(count_per_u2 * W * H / (U * U))):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        c = P.rgba(rnd.choice(colors), rnd.randint(90, 170))
        if rnd.random() < 0.5:
            r = rnd.uniform(U * .003, U * .006)
            d.ellipse((x - r, y - r, x + r, y + r), fill=c)
        else:
            import math
            L, t = rnd.uniform(U * .008, U * .016), rnd.uniform(0, math.pi)
            dx, dy = math.cos(t) * L / 2, math.sin(t) * L / 2
            d.line((x - dx, y - dy, x + dx, y + dy), fill=c, width=max(2, int(U * .004)))
    canvas.alpha_composite(layer)


def price_tags(canvas, cx, y, prices, st, h, max_w):
    """Étiquettes « LIBELLÉ  prix » façon flyer, centrées sur cx. Renvoie le bas."""
    d = ImageDraw.Draw(canvas)
    fl = P.font("Poppins-SemiBold.ttf", int(h * 0.30))
    fp = P.font(st["title"], int(h * 0.62))
    tags = []
    for i, pr in enumerate(prices):
        lab = (pr.get("label") or "").upper()
        lw = P.text_w(d, lab, fl) if lab else 0
        pw = P.text_w(d, pr["price"], fp)
        tags.append((lab, pr["price"], lw, pw, lw + pw + int(h * (0.9 if lab else 0.6))))
    gap = int(h * 0.3)
    tot = sum(t[4] for t in tags) + gap * (len(tags) - 1)
    if tot > max_w:  # empilées
        rows = [[t] for t in tags]
    else:
        rows = [tags]
    for row in rows:
        tot = sum(t[4] for t in row) + gap * (len(row) - 1)
        x = cx - tot // 2
        for k, (lab, price, lw, pw, tw) in enumerate(row):
            alt = len(prices) > 1 and price == prices[0]["price"] and lab == (prices[0].get("label") or "").upper()
            bg, fg = (st.get("alt_bg", st["text"]), st.get("alt_fg", st["panel"])) if alt else (st["accent"], st["on_accent"])
            d.rounded_rectangle((x, y, x + tw, y + h), radius=h // 2, fill=P.rgba(bg))
            tx = x + int(h * 0.3)
            if lab:
                lb = d.textbbox((0, 0), lab, font=fl)
                d.text((tx, y + (h - (lb[3] + lb[1])) // 2), lab, font=fl, fill=P.rgba(fg, 230))
                tx += lw + int(h * 0.3)
            pb = d.textbbox((0, 0), price, font=fp)
            d.text((tx, y + (h - (pb[3] + pb[1])) // 2), price, font=fp, fill=P.rgba(fg))
            x += tw + gap
        y += h + gap // 2
    return y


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
    sec = P.rgba(cfg.get("section_color", st["accent"]))
    dcol = P.rgba(cfg.get("desc_color", st["text"]), 230)
    st["alt_bg"], st["alt_fg"] = cfg.get("alt_bg", st["text"]), cfg.get("alt_fg", st["panel"])
    detoure = cfg.get("layout") == "detoure"
    if cfg.get("panel2"):  # dégradé vertical panel -> panel2
        g = Image.linear_gradient("L").resize((W, H))
        bot = Image.new("RGBA", (W, H), P.rgba(cfg["panel2"]))
        bot.putalpha(g)
        canvas.alpha_composite(bot)
    if cfg.get("confetti", detoure):
        confetti(canvas, U, cfg.get("confetti_colors", [st["accent"], "#FFFFFF", "#FFB703", st["text"], "#FF8FB1"]))

    # ---- en-tête
    y = m
    if cfg.get("logo"):  # logo à la place du titre
        lg = Image.open(base / cfg["logo"]).convert("RGBA")
        lh = int(U * cfg.get("logo_h", 0.2))
        lg = lg.resize((int(lg.width * lh / lg.height), lh), Image.LANCZOS)
        if lg.width > cw:
            lg = lg.resize((cw, int(lg.height * cw / lg.width)), Image.LANCZOS)
        canvas.alpha_composite(lg, ((W - lg.width) // 2, y - int(U * 0.01)))
        y += lg.height
    if cfg.get("kicker"):
        fk = P.font(st["script"], int(U * (0.026 if detoure else 0.032)))
        y = P.draw_lines(canvas, [cfg["kicker"]], fk, m, y, cw, acc, "center", 1.1)
    if cfg.get("title", "Notre Carte"):
        ft, tl = P.fit(d, cfg.get("title", "Notre Carte"), st["title"], cw, int(U * 0.11), int(U * (0.085 if detoure else 0.10)), int(U * 0.05), 1.0, max_lines=1)
        y = P.draw_lines(canvas, tl, ft, m, y, cw, txt, "center", 1.0) + int(U * (0.0 if detoure else 0.015))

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
    tag_h = int(U * 0.042)
    if detoure:
        sec_title_h = int(U * 0.05)
        desc_h = int(U * 0.03)
    text_h = name_h + desc_h + int(U * 0.01) + (tag_h + int(U * 0.012) if detoure else 0)
    rows = []
    for s in sections:
        n = len(s["items"])
        card_w = (cw - gap * (n - 1)) // n
        rows.append((s, n, card_w))
    avail = H - m - foot_h - y - len(rows) * (sec_title_h + text_h) - gap * (len(rows) - 1)
    # même hauteur de photo pour chaque rangée, plafonnée au ratio 0.9 de la carte
    wts = [cwid ** (0.3 if detoure else 0.8) for _, _, cwid in rows]   # cartes larges = un peu plus hautes
    cap = 1.1 if detoure else 0.9
    photo_hs = [min(int(cwid * cap), int(avail * wt / sum(wts))) for (_, _, cwid), wt in zip(rows, wts)]
    extra = (avail - sum(photo_hs)) // max(1, len(rows) + 1)   # air restant réparti
    y += extra // 2

    radius = int(U * 0.025)
    for (s, n, card_w), ph in zip(rows, photo_hs):
        # titre de section avec filets
        fs = P.font(st["title"], int(sec_title_h * 0.78))
        label = s["title"].upper() if st["upper"] else s["title"]
        tw = P.text_w(d, label, fs)
        ty = y + int(sec_title_h * 0.05)
        P.draw_lines(canvas, [label], fs, m, ty, cw, sec, "center", 1.0)
        ly = y + sec_title_h // 2
        lw = max(4, int(U * 0.004))
        d.line((m, ly, W // 2 - tw // 2 - int(U * 0.03), ly), fill=sec, width=lw)
        d.line((W // 2 + tw // 2 + int(U * 0.03), ly, W - m, ly), fill=sec, width=lw)
        y += sec_title_h
        for i, it in enumerate(s["items"]) if detoure else []:
            x = m + i * (card_w + gap)
            cx = x + card_w // 2
            ty = y + int(U * 0.008)
            fn, nl = P.fit(d, it["name"], st["title"], card_w, name_h, int(name_h * 0.95), int(name_h * 0.5), 1.0, max_lines=1)
            ty = P.draw_lines(canvas, nl, fn, x, ty, card_w, txt, "center", 1.0)
            if it.get("desc"):
                fd, dl = P.fit(d, it["desc"], st["body"], card_w, desc_h, int(U * 0.019), int(U * 0.013), 1.15, max_lines=1)
                ty = P.draw_lines(canvas, dl, fd, x, ty, card_w, dcol, "center", 1.2)
            ty = price_tags(canvas, cx, ty + int(U * 0.008), it.get("prices", []), st, tag_h, card_w) + int(U * 0.004)
            box_h = y + text_h + ph - ty
            sc = it.get("scale", cfg.get("product_scale", 1.0))
            src = base / it["image"]
            if it.get("rotate"):
                src = Image.open(src).convert("RGBA").rotate(it["rotate"], expand=True, resample=Image.BICUBIC)
            im = cutout(src, int(card_w * 0.98 * sc), int(box_h * 1.0 * sc))
            px, py = cx - im.width // 2, ty + (box_h - im.height) // 2
            # halo clair + ombre au sol
            gb = int(min(card_w, box_h) * .09)
            gp = gb * 3
            glow = Image.new("RGBA", (card_w + 2 * gp, box_h + 2 * gp), P.rgba(cfg.get("glow_color", "#FFFFFF"), 0))
            ImageDraw.Draw(glow).ellipse((gp + card_w * .12, gp + box_h * .12, gp + card_w * .88, gp + box_h * .92),
                                         fill=P.rgba(cfg.get("glow_color", "#FFFFFF"), cfg.get("glow", 120)))
            glow = glow.filter(ImageFilter.GaussianBlur(gb))
            canvas.alpha_composite(glow, (x - gp, ty - gp))
            sh, pad = shadow_of(im, max(4, int(U * 0.008)), cfg.get("shadow_alpha", 110),
                                tuple(P.rgba(cfg.get("shadow_color", "#3C0A19"))[:3]))
            canvas.alpha_composite(sh, (px - pad + int(U * .004), py - pad + int(U * .012)))
            canvas.alpha_composite(im, (px, py))
        for i, it in enumerate(s["items"]) if not detoure else []:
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
                P.draw_lines(canvas, dl, fd, x, ty, card_w, dcol, "center", 1.2)
        y += ph + text_h + gap + extra

    # ---- pied
    fy = H - m - foot_h
    if cfg.get("footer"):
        P.pill(canvas, W // 2, fy, cfg["footer"], st, int(U * 0.024), "center")
        fy += int(U * 0.05)
    if cfg.get("legal"):
        P.draw_lines(canvas, [cfg["legal"]], fl, m, fy, cw, P.rgba(cfg.get("desc_color", st["text"]), 200), "center", 1.1)

    out = Path(a.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    img = canvas.convert("RGB")
    img.save(out, dpi=(dpi, dpi) if dpi else None, optimize=True)
    print(f"{out}  ({W}x{H}px{f', {dpi} dpi' if dpi else ''})")
    if a.pdf:
        p = out.with_suffix(".pdf")
        try:  # JPEG qualité 95 embarqué sans recompression, taille de page exacte
            import img2pdf, io
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=95, subsampling=0, dpi=(dpi or 150, dpi or 150))
            p.write_bytes(img2pdf.convert(buf.getvalue()))
        except ImportError:
            img.save(p, resolution=dpi or 150, quality=95)
        print(p)


if __name__ == "__main__":
    main()
