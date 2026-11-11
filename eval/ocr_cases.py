"""Make synthetic CV pages with a known text, to measure the OCR on.

A real scanned CV has no known text to compare with, so accuracy is
measured on pages drawn here from a text we hold. Everything is made up
(role titles, organisations and skills come from the fixed lists below);
nothing is read from a real person. The pages come in four conditions
that make reading harder in a controlled way:

- clean: one column, large text;
- small: one column, small text;
- columns: two columns, so the reading order differs from the line order;
- scan: clean, then rotated a little, blurred and noisy, like a scan.

The first pilot (CITE-172) scored 1.000 on those four, so they cannot
tell a good reader from a better one. Three harder conditions look for
where reading starts to fail:

- tiny: one column, very small text (about 5 pt);
- lowres: clean, then shrunk to a quarter of the pixels (75 dpi);
- rough: a strong version of scan (tilt up to 4 degrees, heavy blur and
  noise).

What this cannot tell: how the model does on the layouts and fonts of
real CVs. The real PDFs are measured for time and for empty answers only
(run_ocr.py), because they have no known text.
"""

import io
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

PAGE_SIZE = (1240, 1754)  # A4 at 150 dpi
FONT_PATHS = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
CONDITIONS = (
    "clean", "small", "columns", "scan", "tiny", "lowres", "rough"
)  # fmt: skip
FONT_SIZES = {
    "clean": 26,
    "small": 15,
    "columns": 22,
    "scan": 26,
    "tiny": 10,
    "lowres": 26,
    "rough": 26,
}
MARGIN = 80

ROLES = {
    "en": ["Backend Developer", "Data Analyst", "DevOps Engineer", "QA Lead"],
    "tr": ["Yazılım Geliştirici", "Veri Analisti", "Sistem Mühendisi"],
}
ORGS = ["Northwind Ltd", "Contoso", "Örnek Holding", "Mavi Yazılım"]
DEGREES = {
    "en": ["BSc Software Engineering", "MSc Statistics"],
    "tr": ["Lisans, Bilgisayar Mühendisliği", "Yüksek Lisans, İstatistik"],
}
SCHOOLS = ["Example Technical University", "Örnek Üniversitesi"]
SKILLS = [
    "Python", "SQL", "Go", "Docker", "Kubernetes", "PostgreSQL", "Airflow",
    "Terraform", "Power BI", "Excel", "Git", "Linux",
]  # fmt: skip
DUTIES = {
    "en": [
        "Built REST APIs and wrote unit tests.",
        "Automated weekly reports with SQL.",
        "Led the move to Kubernetes.",
        "Reduced the build time by 40%.",
    ],
    "tr": [
        "REST API geliştirdi ve birim testleri yazdı.",
        "Haftalık raporları SQL ile otomatikleştirdi.",
        "Derleme süresini %40 azalttı.",
        "Şirket içi panoları Power BI ile kurdu.",
    ],
}
HEADINGS = {
    "en": ("Work Experience", "Education", "Skills"),
    "tr": ("İş Deneyimi", "Eğitim", "Beceriler"),
}


@dataclass(frozen=True)
class Page:
    """A drawn page and the lines of text it was drawn from."""

    condition: str
    language: str
    lines: tuple[str, ...]
    png: bytes


def make_lines(seed: int, language: str) -> dict[str, list[str]]:
    """Make the text of one CV as lines per section, from a seed."""
    rng = random.Random(f"{seed}|{language}")
    experience = []
    for _ in range(2):
        year = rng.randint(2012, 2022)
        experience.append(
            f"{rng.choice(ROLES[language])}, {rng.choice(ORGS)}, "
            f"{year}-{year + rng.randint(1, 3)}"
        )
        experience.extend(rng.sample(DUTIES[language], 2))
    education = [
        f"{rng.choice(DEGREES[language])}, {rng.choice(SCHOOLS)}, "
        f"{rng.randint(2006, 2016)}-{rng.randint(2017, 2021)}"
    ]
    skills = [", ".join(rng.sample(SKILLS, 6))]
    return {
        "Experience": experience,
        "Education": education,
        "Skills": skills,
    }


def flat_lines(seed: int, language: str) -> list[str]:
    """Return every line of the CV, headings included, in reading order."""
    sections = make_lines(seed, language)
    names = dict(zip(sections, HEADINGS[language], strict=True))
    lines = [f"Candidate C-{1000 + seed}"]
    for key, body in sections.items():
        lines.append(names[key])
        lines.extend(body)
    return lines


def load_font(size: int) -> ImageFont.ImageFont:
    """Load a TrueType font that has the Turkish letters, else the default."""
    for path in FONT_PATHS:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)


def draw_column(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    left: int,
    font: ImageFont.ImageFont,
) -> None:
    """Draw lines top to bottom from a left edge."""
    step = int(font.size * 1.7)
    for number, line in enumerate(lines):
        draw.text(
            (left, MARGIN + step * number), line, fill="black", font=font
        )


def scan_effect(
    image: Image.Image,
    seed: int,
    tilt: float = 1.5,
    blur: float = 0.8,
    noise_share: float = 0.06,
) -> Image.Image:
    """Rotate, blur and add noise, like a scan; the numbers set how bad."""
    rng = random.Random(seed)
    tilted = image.rotate(
        rng.uniform(-tilt, tilt), fillcolor="white", resample=Image.BICUBIC
    )
    blurred = tilted.filter(ImageFilter.GaussianBlur(blur))
    # Drawn from the seeded generator so a page can be made again exactly.
    width, height = blurred.size
    noise = Image.frombytes("L", blurred.size, rng.randbytes(width * height))
    return Image.blend(blurred, noise.convert("RGB"), noise_share)


def render(seed: int, language: str, condition: str) -> Page:
    """Draw one CV page in a condition."""
    if condition not in CONDITIONS:
        raise ValueError(f"unknown condition: {condition}")
    lines = flat_lines(seed, language)
    font = load_font(FONT_SIZES[condition])
    image = Image.new("RGB", PAGE_SIZE, "white")
    draw = ImageDraw.Draw(image)
    if condition == "columns":
        # The first half of the lines goes left and the rest right, so
        # the reader has to follow the columns, not the rows.
        half = len(lines) // 2
        draw_column(draw, lines[:half], MARGIN, font)
        draw_column(draw, lines[half:], PAGE_SIZE[0] // 2 + 20, font)
    else:
        draw_column(draw, lines, MARGIN, font)
    if condition == "scan":
        image = scan_effect(image, seed)
    elif condition == "rough":
        image = scan_effect(image, seed, tilt=4.0, blur=1.6, noise_share=0.18)
    elif condition == "lowres":
        image = image.resize(
            (PAGE_SIZE[0] // 2, PAGE_SIZE[1] // 2), Image.LANCZOS
        )
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return Page(condition, language, tuple(lines), buffer.getvalue())
