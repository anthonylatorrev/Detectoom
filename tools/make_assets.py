"""Genera los recursos visuales de Detectoom (icono, logo e iconos de navegación)."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "assets" / "icons"
ICONS.mkdir(parents=True, exist_ok=True)


def lerp(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def rounded_mask(size: int, radius: int) -> Image.Image:
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def make_icon() -> Image.Image:
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    top = (20, 201, 173)
    bottom = (82, 112, 245)
    gradient = Image.new("RGBA", (size, size))
    gd = ImageDraw.Draw(gradient)
    for y in range(size):
        t = y / (size - 1)
        gd.line([(0, y), (size, y)], fill=lerp(top, bottom, t) + (255,))

    bg = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bg.paste(gradient, (0, 0), rounded_mask(size, 230))

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdr = ImageDraw.Draw(glow)
    gdr.ellipse((90, 60, 700, 670), fill=(255, 255, 255, 26))
    glow = glow.filter(ImageFilter.GaussianBlur(90))

    art = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ad = ImageDraw.Draw(art)
    white = (255, 255, 255, 245)
    white_soft = (255, 255, 255, 190)

    # Base de disco dentro de la lupa
    ad.ellipse((272, 370, 584, 470), fill=(8, 61, 79, 70))
    ad.ellipse((286, 354, 570, 438), fill=white_soft)
    ad.ellipse((286, 388, 570, 472), fill=(7, 55, 74, 95))
    ad.ellipse((286, 404, 570, 488), fill=white_soft)
    ad.ellipse((286, 438, 570, 522), fill=(7, 55, 74, 105))
    ad.ellipse((286, 454, 570, 538), fill=white)

    # Aro de la lupa
    ad.ellipse((160, 160, 700, 700), outline=white, width=76)
    # Reflejo del cristal
    ad.arc((210, 210, 650, 650), start=200, end=285, fill=(255, 255, 255, 185), width=26)
    # Mango
    ad.line((625, 625, 838, 838), fill=white, width=108)
    ad.ellipse((792, 792, 884, 884), fill=white)

    # Destellos
    ad.ellipse((812, 150, 878, 216), fill=(255, 255, 255, 230))
    ad.ellipse((878, 224, 918, 264), fill=(255, 255, 255, 180))
    ad.ellipse((760, 92, 790, 122), fill=(255, 255, 255, 160))

    composed = Image.alpha_composite(bg, glow)
    composed = Image.alpha_composite(composed, art)
    return composed


def main() -> None:
    icon = make_icon()
    icon.save(ICONS / "detectoom.png")
    icon.resize((512, 512), Image.LANCZOS).save(ICONS / "detectoom-512.png")
    icon.resize((256, 256), Image.LANCZOS).save(ICONS / "detectoom-256.png")
    icon.resize((128, 128), Image.LANCZOS).save(ICONS / "detectoom-128.png")
    icon.resize((64, 64), Image.LANCZOS).save(ICONS / "detectoom-64.png")
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    icon.save(ICONS / "detectoom.ico", sizes=sizes)

    logo_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#14c9ad"/><stop offset="1" stop-color="#526ff5"/>
    </linearGradient>
  </defs>
  <rect x="0" y="0" width="1024" height="1024" rx="230" fill="url(#g)"/>
  <circle cx="430" cy="430" r="232" fill="none" stroke="#ffffff" stroke-width="76" opacity="0.96"/>
  <path d="M625 625 L838 838" stroke="#ffffff" stroke-width="108" stroke-linecap="round"/>
  <ellipse cx="428" cy="398" rx="142" ry="42" fill="#ffffff" opacity="0.82"/>
  <ellipse cx="428" cy="450" rx="142" ry="42" fill="#ffffff" opacity="0.92"/>
  <ellipse cx="428" cy="502" rx="142" ry="42" fill="#ffffff" opacity="0.98"/>
  <circle cx="845" cy="183" r="33" fill="#ffffff" opacity="0.9"/>
  <circle cx="898" cy="242" r="20" fill="#ffffff" opacity="0.7"/>
</svg>
"""
    (ICONS / "logo.svg").write_text(logo_svg, encoding="utf-8")

    icons = {
        "home": '<path d="M4 11.2 12 4l8 7.2V20a1 1 0 0 1-1 1h-4.5v-5.5h-5V21H5a1 1 0 0 1-1-1z"/>',
        "explore": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/><path d="M8.5 11h5M11 8.5v5"/>',
        "files": '<path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z"/><path d="M14 3.5V8h4"/><path d="M9 13h6M9 16.5h4"/>',
        "apps": '<rect x="4" y="4" width="6" height="6" rx="1.5"/><rect x="14" y="4" width="6" height="6" rx="1.5"/><rect x="4" y="14" width="6" height="6" rx="1.5"/><rect x="14" y="14" width="6" height="6" rx="1.5"/>',
        "cleanup": '<path d="m12 3 1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6z"/><path d="m18.5 14 .8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
        "duplicates": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
        "history": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
        "settings": '<circle cx="12" cy="12" r="3.2"/><path d="M19 12a7 7 0 0 0-.1-1.2l2-1.5-2-3.4-2.3 1a7 7 0 0 0-2-1.2L14.2 3h-4.4l-.4 2.7a7 7 0 0 0-2 1.2l-2.3-1-2 3.4 2 1.5A7 7 0 0 0 5 12a7 7 0 0 0 .1 1.2l-2 1.5 2 3.4 2.3-1a7 7 0 0 0 2 1.2l.4 2.7h4.4l.4-2.7a7 7 0 0 0 2-1.2l2.3 1 2-3.4-2-1.5A7 7 0 0 0 19 12z"/>',
        "drive": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 14h18"/><circle cx="7" cy="16.5" r="0.8" fill="currentColor"/><circle cx="10" cy="16.5" r="0.8" fill="currentColor"/>',
        "trash": '<path d="M4 7h16"/><path d="M9 7V4.5h6V7"/><path d="m6.5 7 1 13h9l1-13"/><path d="M10 11v5M14 11v5"/>',
        "external": '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/>',
        "refresh": '<path d="M20 11a8 8 0 1 0-1 5"/><path d="M20 5v6h-6"/>',
        "stop": '<rect x="6" y="6" width="12" height="12" rx="2"/>',
        "folder": '<path d="M3.5 6.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
        "file": '<path d="M7 3.5h7l4 4V20a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z"/><path d="M14 3.5V8h4"/>',
        "warning": '<path d="M12 3 2.8 20h18.4z"/><path d="M12 9v5"/><circle cx="12" cy="17" r="0.6" fill="currentColor"/>',
        "search": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
        "close": '<path d="m6 6 12 12M18 6 6 18"/>',
        "chevron": '<path d="m9 6 6 6-6 6"/>',
        "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="8" r="0.7" fill="currentColor"/>',
        "shield": '<path d="M12 3 5 6v5c0 4.6 2.9 8 7 10 4.1-2 7-5.4 7-10V6z"/><path d="m9 12 2 2 4-4"/>',
        "copy": '<rect x="8" y="8" width="11" height="12" rx="2"/><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3"/>',
        "open": '<path d="M4 5.5h6l2 2h8V19a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/><path d="m12 12 4 0M12 12v-4"/>',
        "database": '<ellipse cx="12" cy="6" rx="7.5" ry="3"/><path d="M4.5 6v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V6"/><path d="M4.5 12v6c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-6"/>',
    }
    for name, body in icons.items():
        stroke = ' fill="currentColor" stroke="none"' if name == "apps" else ' fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"'
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"{stroke}>{body}</svg>\n'
        (ICONS / f"{name}.svg").write_text(svg, encoding="utf-8")

    print("Recursos generados en", ICONS)


if __name__ == "__main__":
    main()
