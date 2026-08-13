from pathlib import Path

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
RESOURCE_DIR = ROOT / "h3_prompt_optimizer" / "resources"
CANVAS = 1024


def rounded_rectangle(draw, box, radius, fill, outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def build_icon() -> Image.Image:
    image = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Brand tile: dark navy, softly lifted from the desktop background.
    rounded_rectangle(draw, (56, 56, 968, 968), 224, "#111827")
    rounded_rectangle(draw, (82, 82, 942, 942), 198, "#172033", "#343BFF", 18)

    # Video frame with a clear play affordance.
    rounded_rectangle(draw, (210, 250, 814, 710), 84, "#F8FAFC")
    rounded_rectangle(draw, (254, 294, 770, 666), 56, "#202A44")
    draw.polygon(((446, 390), (446, 570), (602, 480)), fill="#FFFFFF")

    # Prompt sparkle: four-point diamond, readable even at taskbar size.
    sparkle = ((755, 155), (792, 250), (887, 287), (792, 324), (755, 419), (718, 324), (623, 287), (718, 250))
    draw.polygon(sparkle, fill="#8B83FF")
    draw.ellipse((742, 274, 768, 300), fill="#FFFFFF")

    # Prompt cursor / underscore anchors the AI-writing meaning.
    rounded_rectangle(draw, (292, 774, 700, 838), 32, "#635BFF")
    rounded_rectangle(draw, (716, 774, 794, 838), 32, "#C9C6FF")
    return image


def main() -> None:
    RESOURCE_DIR.mkdir(parents=True, exist_ok=True)
    icon = build_icon()
    png_path = RESOURCE_DIR / "app-icon.png"
    ico_path = RESOURCE_DIR / "app-icon.ico"
    icon.save(png_path, optimize=True)
    icon.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(png_path)
    print(ico_path)


if __name__ == "__main__":
    main()
