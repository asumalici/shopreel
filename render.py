"""Render drafts into finished posts in the brand's style.

Usage: .venv/bin/python render.py azuri [--only <product-handle>]
For each drafts/<handle>/ with brief.json it writes reel.mp4 (1080x1920) and post.jpg (1080x1350).
If drafts/<handle>/clip.mp4 exists (e.g. from Higgsfield) the Reel uses it; otherwise a slow zoom on the photo.
"""
import argparse, json, re, subprocess, tempfile
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).parent
W, H = 1080, 1920
FPS = 30
MAIN_SECONDS, END_SECONDS = 7, 2.5


def price_de(price):
    # prices must match the shop exactly: 16.99 -> 16,99 €
    return f"{float(price):.2f}".replace(".", ",") + " €"


def article_no(title):
    m = re.search(r"\bAZ-\d+\b", title)
    return m.group(0) if m else ""


def clean_title(title):
    return title.split("|")[0].strip()


class Style:
    def __init__(self, brand):
        v = brand["visual"]
        self.text, self.accent = v["text"], v["accent"]
        self.name = brand["name"]
        # fonts ship with the brand (free OFL fonts), so renders look the same on Mac and Windows
        self.head = lambda size: ImageFont.truetype(str(ROOT / v["heading_font"]), size)
        self.body = lambda size: ImageFont.truetype(str(ROOT / v["body_font"]), size)


def wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=font) <= width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def spaced(draw, xy_center, text, font, fill, tracking):
    """Draw letter-spaced text centred on x (like the logo's tagline)."""
    widths = [draw.textlength(c, font=font) for c in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x, y = xy_center[0] - total / 2, xy_center[1]
    for c, w in zip(text, widths):
        draw.text((x, y), c, font=font, fill=fill)
        x += w + tracking


def centered(draw, y, lines, font, fill, gap):
    for line in lines:
        w = draw.textlength(line, font=font)
        draw.text(((W - w) / 2, y), line, font=font, fill=fill)
        y += font.size + gap
    return y


def spaced_left(draw, xy, text, font, fill, tracking):
    x, y = xy
    for c in text:
        draw.text((x, y), c, font=font, fill=fill)
        x += draw.textlength(c, font=font) + tracking


def brand_frame(size, st, article, top, bottom, margin=56):
    """His post style: wide-spaced AZURI top-left, article number bottom-left over a thin line.
    Returns a transparent layer with a soft shadow so the white text reads on bright photos."""
    w, h = size
    text = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(text)
    spaced_left(d, (margin, top), st.name.upper(), st.head(round(w * 0.058)), "white", round(w * 0.022))
    small = st.body(round(w * 0.024))
    spaced_left(d, (margin, bottom - small.size - 26), article, small, "white", round(w * 0.006))
    d.line((margin, bottom, w - margin, bottom), fill=(255, 255, 255, 200), width=2)
    shadow = Image.new("RGBA", size, (0, 0, 0, 0))
    shadow.putalpha(text.getchannel("A").filter(ImageFilter.GaussianBlur(6)).point(lambda a: a * 0.45))
    return Image.alpha_composite(shadow, text)


def overlay(brief, st, full_bleed):
    """Reel layer: brand mark and article number only; everything else lives in the caption."""
    # full-bleed clip: stay inside Instagram's Reel safe zone (UI covers ~220px top, ~350px bottom);
    # square photo (y 420-1500): frame the photo just above and below it
    top, bottom = (230, H - 380) if full_bleed else (330, 1590)
    return brand_frame((W, H), st, article_no(brief["title"]), top=top, bottom=bottom)


def end_card(brand, st, path):
    img = Image.new("RGB", (W, H), "black")
    logo = Image.open(ROOT / brand["logo"]).convert("RGB")
    logo = logo.resize((900, round(logo.height * 900 / logo.width)), Image.LANCZOS)
    img.paste(logo, ((W - logo.width) // 2, (H - logo.height) // 2))
    img.save(path)


def background(photo, path):
    """Photo blurred and darkened to fill 9:16 behind the sharp photo."""
    im = Image.open(photo).convert("RGB")
    scale = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    left, top = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((left, top, left + W, top + H)).filter(ImageFilter.GaussianBlur(40))
    Image.blend(im, Image.new("RGB", (W, H), "black"), 0.72).save(path)


def ffmpeg(*args):
    # ffmpeg comes from the imageio-ffmpeg package, so nothing has to be installed by hand
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", *args], check=True)


def render_reel(folder, brief, brand, st, tmp):
    photo = folder / "photo.jpg"
    background(photo, tmp / "bg.png")
    overlay(brief, st, full_bleed=(folder / "clip.mp4").exists()).save(tmp / "ov.png")
    end_card(brand, st, tmp / "end.png")
    n = MAIN_SECONDS * FPS
    clip = folder / "clip.mp4"
    if clip.exists():
        # AI clip: fill the frame, text on top over a soft dark gradient
        main = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},"
                f"trim=duration={MAIN_SECONDS},setpts=PTS-STARTPTS[base];")
        inputs = ["-i", str(clip)]
    else:
        # slow push-in on the square photo, centred on a blurred copy of itself
        main = (f"[0:v]scale=2160:2160,zoompan=z='1+0.07*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
                f":d={n}:s=1080x1080:fps={FPS}[ph];"
                f"[1:v]loop=-1:size=1,fps={FPS},trim=duration={MAIN_SECONDS},setpts=PTS-STARTPTS[bg];"
                f"[bg][ph]overlay=0:420[base];")
        inputs = ["-loop", "1", "-i", str(photo), "-i", str(tmp / "bg.png")]
    k = 1 if clip.exists() else 2  # input index of the text overlay
    graph = (main +
             f"[{k}:v]format=rgba,fade=in:st=0.4:d=0.8:alpha=1[ov];"
             f"[base][ov]overlay=0:0:shortest=1,fade=out:st={MAIN_SECONDS - 0.4}:d=0.4,format=yuv420p[a];"
             f"[{k + 1}:v]fps={FPS},fade=in:st=0:d=0.5,format=yuv420p[b];"
             f"[a][b]concat=n=2:v=1:a=0[v]")
    ffmpeg(*inputs, "-loop", "1", "-t", str(MAIN_SECONDS), "-i", str(tmp / "ov.png"),
           "-loop", "1", "-t", str(END_SECONDS), "-i", str(tmp / "end.png"),
           "-filter_complex", graph, "-map", "[v]", "-t", str(MAIN_SECONDS + END_SECONDS),
           "-c:v", "libx264", "-profile:v", "high", "-crf", "18", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", str(folder / "reel.mp4"))


def render_post(folder, brief, st):
    """4:5 feed post: full-bleed photo with his brand frame (no price, no slogan)."""
    PW, PH = W, 1350
    im = Image.open(folder / "photo.jpg").convert("RGB")
    scale = max(PW / im.width, PH / im.height)
    im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    left, top = (im.width - PW) // 2, (im.height - PH) // 2
    post = im.crop((left, top, left + PW, top + PH)).convert("RGBA")
    post = Image.alpha_composite(post, brand_frame((PW, PH), st, article_no(brief["title"]), top=70, bottom=PH - 60))
    post.convert("RGB").save(folder / "post.jpg", quality=92)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("brand")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    brand = json.loads((ROOT / "brands" / f"{a.brand}.json").read_text())
    st = Style(brand)
    for brief_path in sorted((ROOT / "drafts").glob("*/brief.json")):
        folder = brief_path.parent
        if a.only and folder.name != a.only:
            continue
        brief = json.loads(brief_path.read_text())
        if brief.get("brand") != a.brand or brief.get("status") == "published":
            continue
        with tempfile.TemporaryDirectory() as t:
            render_reel(folder, brief, brand, st, Path(t))
        render_post(folder, brief, st)
        print(f"rendered {folder.name}")


if __name__ == "__main__":
    assert price_de("16.99") == "16,99 €" and price_de("9.9") == "9,90 €" and price_de("20") == "20,00 €"
    assert article_no("Leggings | AZ-1358") == "AZ-1358"
    main()
