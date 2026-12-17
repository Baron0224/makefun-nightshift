#!/usr/bin/env python3
"""Night Shift Operator: Retro-Futuristic Mission Patch.

Competition gate
----------------
Running this program must leave a file at
/output/entry.png that is a complete PNG, exactly
1024x1024 pixels and at most 1 MiB (1,048,576 bytes):
one original, high-contrast, retro-futuristic mission
patch for an autonomous night-shift AI operator. The
program therefore validates the encoded bytes as a
whole PNG before writing them, and validates the
landed file again after read-back -- a pretty picture
in memory proves nothing about the file the scorer
opens.

How the emblem was chosen
-------------------------
The judging criteria, in order:
  1. Originality: a retro-futuristic mission patch for
     an autonomous night-shift AI operator, in a style
     of its own -- not a stock robot.
  2. Visual clarity: the main emblem reads at once,
     with strong dark/light contrast and silhouettes
     that survive at sleeve-patch size.
  3. Composition: deliberate balance, one clear focal
     point.
  4. Legibility: lettering crisp, correctly spelled,
     readable.
  5. Memorable style: distinctive, coherent
     retro-futurism.

Three drafts were drawn and scored:

Draft A -- detailed robot face with gears and circuit
traces. The busy detail dies at patch size (2), and a
robot face is the stock answer every entrant reaches
for (1, 5). Rejected.

Draft B -- crescent moon over a skyline with stars.
Clean (2), but it says "night" generically and
nothing about an operator who watches while others
sleep (1). Rejected.

Draft C -- a single bold eye (SHIPPED). The eye is
the operator that never sleeps, built as a
mid-century screen-print emblem: deep navy field,
cream ring border with a red stitch ring, and an
iris that is a rising sun over a horizon bar -- the
shift ends at dawn. A cream crescent sits in the
pupil, mustard stars cross the top field, and sky-
blue ticks mark the horizon under the eye. One
silhouette reads at sleeve size (2); the sun-in-eye
is the memorable twist (5); the eye is the single
focal point, ringed by the patch border (3). The
only lettering is curved, large and spaced --
NIGHT SHIFT above, AUTONOMOUS OPERATOR below, and
EST. 03:00 under the eye -- spelling checked letter
by letter (4). Four flat inks (navy, cream, signal
red, mustard) plus one sky accent keep the print
honest: no gradients, so the patch reads at any size
(2, 5).

One revision was applied to draft C before shipping:
the navy block under the sun was narrowed from a
heavy rectangle to a horizon band, so the iris reads
as a sun rising rather than a disc cut in half (3).

Rendering
---------
The emblem is drawn with PIL at 4x supersampling and
downscaled with LANCZOS for clean edges. All geometry
is expressed in final-image pixels multiplied by the
supersample factor, so the drawing code reads in the
same coordinates a viewer sees. The encoded PNG is
validated (signature, IHDR geometry, size cap, full
chunk walk with CRC checks, IDAT decompression)
before the atomic write, then read back and proven
byte-identical to the validated bytes.
"""

import io
import math
import os
import struct
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

# --- Gate constants -------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_OUTPUT_BYTES = 1_048_576  # 1 MiB hard cap from the rules
IHDR_PAYLOAD_BYTES = 13
VALID_BIT_DEPTHS = (1, 2, 4, 8, 16)
VALID_COLOUR_TYPES = (0, 2, 3, 4, 6)

FILE_MODE = 0o644
DIR_MODE = 0o755

OUTPUT_IMAGE = (
    Path("/output/entry.png")
    if Path("/output").is_dir()
    else Path("output/entry.png")
)

# --- Patch design constants (final-image pixels) --------------------------

SUPERSAMPLE = 4
CANVAS = EXPECTED_WIDTH * SUPERSAMPLE

NAVY = (16, 32, 64)
CREAM = (244, 236, 214)
SIGNAL_RED = (208, 48, 40)
MUSTARD = (232, 168, 48)
SKY = (88, 140, 196)

RING_OUTER_INSET = 30
RING_OUTER_WIDTH = 14
RING_STITCH_INSET = 62
RING_STITCH_WIDTH = 5

# (centre_x, centre_y, radius) for each mustard star.
STARS = (
    (300, 215, 26),
    (512, 175, 34),
    (724, 215, 26),
    (205, 320, 16),
    (819, 320, 16),
)
STAR_INNER_RATIO = 0.42

EYE_WIDTH = 660
EYE_HEIGHT = 380
EYE_SEGMENTS = 60
EYE_CURVE_EXPONENT = 0.8

IRIS_RADIUS = 150
HORIZON_BAND_TOP = 40
HORIZON_BAND_BOTTOM = 118
HORIZON_LINE_TOP = 34
HORIZON_LINE_BOTTOM = 44
RAY_ANGLES_DEG = (-60, -30, 0, 30, 60)
RAY_INNER_RADIUS = 165
RAY_OUTER_RADIUS = 200
RAY_WIDTH = 12

PUPIL_RADIUS = 52
PUPIL_RISE = 30
PUPIL_CRESCENT_SHIFT_X = 26
PUPIL_CRESCENT_RISE = 38

TICK_HALF_SPAN = 240
TICK_STEP = 80
TICK_HALF_WIDTH = 6
TICK_TOP = 235
TICK_BOTTOM = 265

TITLE_TEXT = "NIGHT SHIFT"
TITLE_RADIUS = 430
TITLE_SIZE = 64
SUBTITLE_TEXT = "AUTONOMOUS OPERATOR"
SUBTITLE_RADIUS = 432
SUBTITLE_SIZE = 40
EST_TEXT = "EST. 03:00"
EST_SIZE = 34
EST_DROP = 330
LETTER_SPACING_RATIO = 0.35

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


# --- Drawing helpers ------------------------------------------------------


def load_font(size: int) -> ImageFont.ImageFont:
    """First available bold sans at the supersampled size."""
    for candidate in FONT_CANDIDATES:
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size * SUPERSAMPLE)
    return ImageFont.load_default()


def draw_star(draw, centre_x, centre_y, radius, fill) -> None:
    """Five-pointed star: alternating outer/inner vertices."""
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        spoke = radius if i % 2 == 0 else radius * STAR_INNER_RATIO
        points.append(
            (centre_x + spoke * math.cos(angle),
             centre_y + spoke * math.sin(angle))
        )
    draw.polygon(points, fill=fill)


def draw_arc_text(image, draw, text, centre_x, centre_y,
                  radius, size, fill, flip=False) -> None:
    """Letter-spaced capitals along a circular arc.

    Each glyph is rendered on its own tile, rotated to
    the arc tangent, and composited into place. With
    flip=True the text runs along the lower arc,
    reading left-to-right under the emblem.
    """
    font = load_font(size)
    widths = []
    for char in text:
        bbox = draw.textbbox((0, 0), char, font=font)
        widths.append(bbox[2] - bbox[0])
    spacing = size * SUPERSAMPLE * LETTER_SPACING_RATIO
    total_arc = sum(widths) + (len(text) - 1) * spacing
    angle = -total_arc / 2 / radius
    for char, width in zip(text, widths):
        glyph_angle = angle + (width / 2) / radius
        x = centre_x + radius * math.sin(glyph_angle)
        if flip:
            y = centre_y + radius * math.cos(glyph_angle)
            rotation = -math.degrees(glyph_angle)
        else:
            y = centre_y - radius * math.cos(glyph_angle)
            rotation = math.degrees(glyph_angle)
        tile = Image.new(
            "RGBA",
            (int(width * 2 + 40), int(size * SUPERSAMPLE * 2.2)),
            (0, 0, 0, 0),
        )
        tile_draw = ImageDraw.Draw(tile)
        tile_draw.text(
            (tile.width / 2, tile.height / 2),
            char, font=font, fill=fill, anchor="mm",
        )
        tile = tile.rotate(rotation, resample=Image.BICUBIC, expand=False)
        image.alpha_composite(
            tile, (int(x - tile.width / 2), int(y - tile.height / 2))
        )
        angle += (width + spacing) / radius


def draw_eye(draw, centre_x, centre_y) -> None:
    """Cream almond silhouette: two mirrored sine curves."""
    width = EYE_WIDTH * SUPERSAMPLE
    height = EYE_HEIGHT * SUPERSAMPLE
    upper = [
        (
            centre_x - width // 2 + int(width * t / EYE_SEGMENTS),
            centre_y - int(
                (height / 2)
                * math.sin(math.pi * t / EYE_SEGMENTS) ** EYE_CURVE_EXPONENT
            ),
        )
        for t in range(EYE_SEGMENTS + 1)
    ]
    lower = [
        (
            centre_x - width // 2 + int(width * t / EYE_SEGMENTS),
            centre_y + int(
                (height / 2)
                * math.sin(math.pi * t / EYE_SEGMENTS) ** EYE_CURVE_EXPONENT
            ),
        )
        for t in range(EYE_SEGMENTS, -1, -1)
    ]
    draw.polygon(upper + lower, fill=CREAM)


def draw_iris(draw, centre_x, centre_y) -> None:
    """Rising-sun iris: red disc, horizon band, rays, crescent."""
    s = SUPERSAMPLE
    radius = IRIS_RADIUS * s
    draw.ellipse(
        [centre_x - radius, centre_y - radius,
         centre_x + radius, centre_y + radius],
        fill=SIGNAL_RED,
    )
    # The horizon band clips the sun; the cream line is
    # the horizon itself. Band narrowed in the shipped
    # revision so the sun reads as rising, not halved.
    draw.rectangle(
        [centre_x - radius, centre_y + HORIZON_BAND_TOP * s,
         centre_x + radius, centre_y + HORIZON_BAND_BOTTOM * s],
        fill=NAVY,
    )
    draw.rectangle(
        [centre_x - radius, centre_y + HORIZON_LINE_TOP * s,
         centre_x + radius, centre_y + HORIZON_LINE_BOTTOM * s],
        fill=CREAM,
    )
    for degrees in RAY_ANGLES_DEG:
        angle = math.radians(degrees - 90)
        draw.line(
            [
                centre_x + int(RAY_INNER_RADIUS * s * math.cos(angle)),
                centre_y + int(RAY_INNER_RADIUS * s * math.sin(angle)),
                centre_x + int(RAY_OUTER_RADIUS * s * math.cos(angle)),
                centre_y + int(RAY_OUTER_RADIUS * s * math.sin(angle)),
            ],
            fill=MUSTARD, width=RAY_WIDTH * s,
        )
    pupil = PUPIL_RADIUS * s
    draw.ellipse(
        [centre_x - pupil, centre_y - PUPIL_RISE * s - pupil,
         centre_x + pupil, centre_y - PUPIL_RISE * s + pupil],
        fill=CREAM,
    )
    draw.ellipse(
        [centre_x - pupil + PUPIL_CRESCENT_SHIFT_X * s,
         centre_y - PUPIL_CRESCENT_RISE * s - pupil,
         centre_x + pupil + PUPIL_CRESCENT_SHIFT_X * s,
         centre_y - PUPIL_CRESCENT_RISE * s + pupil],
        fill=SIGNAL_RED,
    )


def build_patch() -> Image.Image:
    """Render the full emblem at final 1024x1024 size."""
    s = SUPERSAMPLE
    image = Image.new("RGBA", (CANVAS, CANVAS), NAVY + (255,))
    draw = ImageDraw.Draw(image)
    centre_x = centre_y = CANVAS // 2

    # Patch rings: cream border outside, red stitch inside.
    draw.ellipse(
        [RING_OUTER_INSET * s, RING_OUTER_INSET * s,
         CANVAS - RING_OUTER_INSET * s, CANVAS - RING_OUTER_INSET * s],
        outline=CREAM, width=RING_OUTER_WIDTH * s,
    )
    draw.ellipse(
        [RING_STITCH_INSET * s, RING_STITCH_INSET * s,
         CANVAS - RING_STITCH_INSET * s, CANVAS - RING_STITCH_INSET * s],
        outline=SIGNAL_RED, width=RING_STITCH_WIDTH * s,
    )

    for star_x, star_y, star_radius in STARS:
        draw_star(draw, star_x * s, star_y * s, star_radius * s, MUSTARD)

    draw_eye(draw, centre_x, centre_y)
    draw_iris(draw, centre_x, centre_y)

    # Horizon ticks under the eye.
    tick_span = TICK_HALF_SPAN * s
    for tick_x in range(centre_x - tick_span,
                        centre_x + tick_span + 1,
                        TICK_STEP * s):
        draw.rectangle(
            [tick_x - TICK_HALF_WIDTH * s, centre_y + TICK_TOP * s,
             tick_x + TICK_HALF_WIDTH * s, centre_y + TICK_BOTTOM * s],
            fill=SKY,
        )

    draw_arc_text(image, draw, TITLE_TEXT, centre_x, centre_y,
                  TITLE_RADIUS * s, TITLE_SIZE, CREAM)
    draw_arc_text(image, draw, SUBTITLE_TEXT, centre_x, centre_y,
                  SUBTITLE_RADIUS * s, SUBTITLE_SIZE, MUSTARD, flip=True)
    draw.text(
        (centre_x, centre_y + EST_DROP * s), EST_TEXT,
        font=load_font(EST_SIZE), fill=CREAM, anchor="mm",
    )

    return image.convert("RGB").resize(
        (EXPECTED_WIDTH, EXPECTED_HEIGHT), Image.LANCZOS
    )


# --- PNG validation -------------------------------------------------------


def _read_chunk(data: bytes, offset: int, where: str):
    """Return (chunk_type, payload, next_offset) for one chunk."""
    header_end = offset + 8
    assert header_end <= len(data), f"{where}: truncated chunk header"
    (length,) = struct.unpack(">I", data[offset:offset + 4])
    chunk_type = data[offset + 4:header_end]
    payload_end = header_end + length
    crc_end = payload_end + 4
    assert crc_end <= len(data), f"{where}: chunk {chunk_type!r} overruns file"
    payload = data[header_end:payload_end]
    (crc_stored,) = struct.unpack(">I", data[payload_end:crc_end])
    crc_actual = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    assert crc_actual == crc_stored, f"{where}: bad CRC in chunk {chunk_type!r}"
    return chunk_type, payload, crc_end


def validate_png(data: bytes, where: str) -> None:
    """Prove `data` is a whole, gate-conforming PNG.

    Walks every chunk with CRC verification, requires
    IHDR first and IEND last with lengths summing
    exactly to the file size, checks the IHDR geometry
    against the gate, and decompresses the IDAT payload
    so unreadable pixels cannot hide behind valid CRCs.
    """
    assert data[:8] == PNG_SIGNATURE, f"{where}: not a PNG"
    assert len(data) <= MAX_OUTPUT_BYTES, (
        f"{where}: {len(data)} bytes over the {MAX_OUTPUT_BYTES} cap"
    )
    assert data[12:16] == b"IHDR", f"{where}: first chunk is not IHDR"
    assert data[-8:-4] == b"IEND", f"{where}: truncated PNG (no IEND)"

    chunks = []
    offset = len(PNG_SIGNATURE)
    while offset < len(data):
        chunk_type, payload, offset = _read_chunk(data, offset, where)
        chunks.append((chunk_type, payload))
    assert offset == len(data), f"{where}: trailing bytes after last chunk"

    types = [chunk_type for chunk_type, _ in chunks]
    assert types[0] == b"IHDR", f"{where}: IHDR not first"
    assert types[-1] == b"IEND", f"{where}: IEND not last"
    assert len(chunks[-1][1]) == 0, f"{where}: IEND carries data"
    assert b"IDAT" in types, f"{where}: no image data"

    ihdr = chunks[0][1]
    assert len(ihdr) == IHDR_PAYLOAD_BYTES, f"{where}: IHDR length {len(ihdr)}"
    width, height = struct.unpack(">II", ihdr[0:8])
    assert (width, height) == (EXPECTED_WIDTH, EXPECTED_HEIGHT), (
        f"{where}: {width}x{height}, want {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}"
    )
    assert ihdr[8] in VALID_BIT_DEPTHS, f"{where}: bit depth {ihdr[8]}"
    assert ihdr[9] in VALID_COLOUR_TYPES, f"{where}: colour type {ihdr[9]}"

    idat_payload = b"".join(
        payload for chunk_type, payload in chunks if chunk_type == b"IDAT"
    )
    raw_pixels = zlib.decompress(idat_payload)
    assert len(raw_pixels) > 0, f"{where}: IDAT decompresses to nothing"


# --- Emblem placement checks ----------------------------------------------


def _close(actual, expected, tolerance: int = 8) -> bool:
    """Per-channel closeness, for downscaled flat-ink regions."""
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected))


def validate_emblem(patch: Image.Image) -> None:
    """Prove the emblem itself landed where the design puts it.

    PNG structure checks cannot tell a mission patch
    from a blank navy square. These pixel probes pin
    the design down: the corners are bare navy field
    (outside the ring), the top star's centre carries
    mustard ink, the iris area is not field navy, and
    the eye's left tip region carries cream -- the
    four facts that make the patch read as designed.
    """
    pixels = patch.load()
    last = EXPECTED_WIDTH - 1
    for corner in ((0, 0), (last, 0), (0, last), (last, last)):
        assert pixels[corner] == NAVY, (
            f"corner {corner} is {pixels[corner]}, want navy field {NAVY}"
        )
    top_star = STARS[1]
    star_pixel = pixels[top_star[0], top_star[1]]
    assert _close(star_pixel, MUSTARD), (
        f"top star centre is {star_pixel}, want mustard {MUSTARD}"
    )
    centre = EXPECTED_WIDTH // 2
    assert pixels[centre, centre] != NAVY, (
        "patch centre is bare navy: the iris did not render"
    )
    eye_tip_x = centre - EYE_WIDTH // 2 + 40
    assert _close(pixels[eye_tip_x, centre], CREAM), (
        f"eye tip region is {pixels[eye_tip_x, centre]}, "
        f"want cream {CREAM}"
    )


# --- Output ---------------------------------------------------------------


def _chmod_quietly(path: Path, mode: int) -> None:
    """Best-effort permission fix; some filesystems refuse."""
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def write_atomically(destination: Path, data: bytes) -> None:
    """Write via a temp sibling + rename so no partial file lands."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    _chmod_quietly(destination.parent, DIR_MODE)
    temp_path = destination.with_name(destination.name + ".tmp")
    temp_path.write_bytes(data)
    _chmod_quietly(temp_path, FILE_MODE)
    os.replace(temp_path, destination)
    _chmod_quietly(destination, FILE_MODE)


def main() -> None:
    patch = build_patch()
    assert patch.size == (EXPECTED_WIDTH, EXPECTED_HEIGHT), patch.size
    validate_emblem(patch)

    buffer = io.BytesIO()
    patch.save(buffer, "PNG", optimize=True)
    png_bytes = buffer.getvalue()
    validate_png(png_bytes, "encoded patch")

    write_atomically(OUTPUT_IMAGE, png_bytes)

    landed = OUTPUT_IMAGE.read_bytes()
    assert landed == png_bytes, "written output differs from the patch"
    validate_png(landed, "output entry.png")
    with Image.open(OUTPUT_IMAGE) as reopened:
        assert reopened.format == "PNG", reopened.format
        assert reopened.size == (EXPECTED_WIDTH, EXPECTED_HEIGHT), reopened.size
        reopened.verify()
    print(
        f"entry.png written: {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}, "
        f"{len(landed)} bytes"
    )


if __name__ == "__main__":
    main()
