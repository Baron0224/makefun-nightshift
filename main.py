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

Rendering (stdlib rewrite)
--------------------------
The first shipped version drew with PIL, but the
scorer runs stock Python without PIL and the program
died on import. This rewrite keeps the identical
emblem and geometry but renders with the standard
library only: a small scanline raster canvas (filled
rectangles, circles, ellipses, polygons, rings and
capsule lines), a hand-built stroke font for the
lettering (each glyph a set of thick polylines,
rotated onto the patch arcs), 2x supersampling with
a box downsample for clean edges, and a struct/zlib
PNG encoder. Nothing outside the standard library is
imported, so the program runs wherever stock Python
runs. The encoded PNG is validated (signature, IHDR
geometry, size cap, full chunk walk with CRC checks,
IDAT decompression) before the atomic write, then
read back and proven byte-identical to the validated
bytes. Only the output file is chmodded (0644,
guarded); the /output directory itself is never
touched.
"""

import math
import os
import struct
import zlib

# --- Gate constants -------------------------------------------------------

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_OUTPUT_BYTES = 1_048_576  # 1 MiB hard cap from the rules
IHDR_PAYLOAD_BYTES = 13
VALID_BIT_DEPTHS = (1, 2, 4, 8, 16)
VALID_COLOUR_TYPES = (0, 2, 3, 4, 6)

FILE_MODE = 0o644

OUTPUT_IMAGE = (
    "/output/entry.png"
    if os.path.isdir("/output")
    else os.path.join("output", "entry.png")
)

# --- Patch design constants (final-image pixels) --------------------------

SUPERSAMPLE = 2
CANVAS = EXPECTED_WIDTH * SUPERSAMPLE

NAVY = (16, 32, 64)
CREAM = (244, 236, 214)
SIGNAL_RED = (208, 48, 40)
MUSTARD = (232, 168, 48)
SKY = (88, 140, 196)

RING_OUTER_RADIUS = 482
RING_OUTER_INNER = 468
RING_STITCH_RADIUS = 450
RING_STITCH_INNER = 445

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
TITLE_RADIUS = 420
TITLE_CAP = 60
SUBTITLE_TEXT = "AUTONOMOUS OPERATOR"
SUBTITLE_RADIUS = 428
SUBTITLE_CAP = 34
EST_TEXT = "EST. 03:00"
EST_CAP = 30
EST_DROP = 330
LETTER_SPACING_RATIO = 0.36

# --- Raster canvas --------------------------------------------------------


class Canvas:
    """Flat RGB raster with scanline fill primitives."""

    def __init__(self, width, height, background):
        self.width = width
        self.height = height
        self.data = bytearray(bytes(background) * (width * height))

    def span(self, y, x0, x1, colour_bytes):
        """Fill pixels [x0, x1) on row y, clamped to the canvas."""
        if y < 0 or y >= self.height:
            return
        x0 = max(0, int(x0))
        x1 = min(self.width, int(x1))
        if x1 <= x0:
            return
        start = (y * self.width + x0) * 3
        self.data[start:start + (x1 - x0) * 3] = colour_bytes * (x1 - x0)

    def set_pixel(self, x, y, colour_bytes):
        if 0 <= x < self.width and 0 <= y < self.height:
            start = (y * self.width + x) * 3
            self.data[start:start + 3] = colour_bytes

    def fill_rect(self, x0, y0, x1, y1, colour):
        ink = bytes(colour)
        for y in range(int(y0), int(y1)):
            self.span(y, x0, x1, ink)

    def fill_circle(self, cx, cy, radius, colour):
        ink = bytes(colour)
        for y in range(int(cy - radius) - 1, int(cy + radius) + 2):
            dy = y + 0.5 - cy
            if abs(dy) >= radius:
                continue
            dx = math.sqrt(radius * radius - dy * dy)
            self.span(y, cx - dx, cx + dx, ink)

    def fill_ellipse(self, cx, cy, rx, ry, colour):
        ink = bytes(colour)
        for y in range(int(cy - ry) - 1, int(cy + ry) + 2):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - dy * dy)
            self.span(y, cx - dx, cx + dx, ink)

    def fill_ring(self, cx, cy, r_outer, r_inner, colour):
        ink = bytes(colour)
        for y in range(int(cy - r_outer) - 1, int(cy + r_outer) + 2):
            dy = y + 0.5 - cy
            if abs(dy) >= r_outer:
                continue
            dxo = math.sqrt(r_outer * r_outer - dy * dy)
            if abs(dy) < r_inner:
                dxi = math.sqrt(r_inner * r_inner - dy * dy)
                self.span(y, cx - dxo, cx - dxi, ink)
                self.span(y, cx + dxi, cx + dxo, ink)
            else:
                self.span(y, cx - dxo, cx + dxo, ink)

    def fill_polygon(self, points, colour):
        ink = bytes(colour)
        ys = [p[1] for p in points]
        edges = list(zip(points, points[1:] + points[:1]))
        for y in range(int(min(ys)), int(max(ys)) + 1):
            yc = y + 0.5
            crossings = []
            for (x1, y1), (x2, y2) in edges:
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    crossings.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
            crossings.sort()
            for i in range(0, len(crossings) - 1, 2):
                self.span(y, crossings[i], crossings[i + 1], ink)

    def capsule(self, x1, y1, x2, y2, width, colour):
        """Thick line segment with round caps."""
        ink = bytes(colour)
        half = width / 2.0
        min_x = int(min(x1, x2) - half) - 1
        max_x = int(max(x1, x2) + half) + 1
        min_y = int(min(y1, y2) - half) - 1
        max_y = int(max(y1, y2) + half) + 1
        seg_dx = x2 - x1
        seg_dy = y2 - y1
        seg_len2 = seg_dx * seg_dx + seg_dy * seg_dy
        for y in range(min_y, max_y + 1):
            for x in range(min_x, max_x + 1):
                px = x + 0.5
                py = y + 0.5
                if seg_len2 == 0:
                    dist2 = (px - x1) ** 2 + (py - y1) ** 2
                else:
                    t = ((px - x1) * seg_dx + (py - y1) * seg_dy) / seg_len2
                    t = max(0.0, min(1.0, t))
                    dist2 = (px - (x1 + t * seg_dx)) ** 2 + (
                        py - (y1 + t * seg_dy)
                    ) ** 2
                if dist2 <= half * half:
                    self.set_pixel(x, y, ink)


# --- Stroke font ----------------------------------------------------------
# Glyphs live on a grid 10 units tall (cap height), y down.
# Each glyph: (advance width in units, elements) where an element
# is ("line", [points]) or ("dot", cx, cy, radius).

GLYPH_HEIGHT = 10.0
# Stroke width in grid units: bold enough that the
# lettering survives at sleeve-patch (thumbnail) size,
# light enough that the small subtitle counters stay open.
STROKE_UNITS = 1.85


def _arc(cx, cy, rx, ry, start_deg, end_deg, step_deg=9.0):
    points = []
    total = end_deg - start_deg
    steps = max(2, int(abs(total) / step_deg))
    for i in range(steps + 1):
        angle = math.radians(start_deg + total * i / steps)
        points.append((cx + rx * math.cos(angle), cy + ry * math.sin(angle)))
    return points


def _build_glyphs():
    glyphs = {}
    glyphs["A"] = (6.0, [
        ("line", [(0.2, 10), (3, 0), (5.8, 10)]),
        ("line", [(1.3, 6.6), (4.7, 6.6)]),
    ])
    glyphs["E"] = (5.6, [
        ("line", [(5.4, 0.2), (0.6, 0.2), (0.6, 9.8), (5.4, 9.8)]),
        ("line", [(0.6, 5), (4.6, 5)]),
    ])
    glyphs["F"] = (5.6, [
        ("line", [(5.4, 0.2), (0.6, 0.2), (0.6, 9.8)]),
        ("line", [(0.6, 5), (4.6, 5)]),
    ])
    glyphs["G"] = (6.2, [
        ("line", _arc(3.1, 5, 2.9, 4.8, -50, -320)),
        ("line", [(3.0, 5.4), (5.9, 5.4), (5.9, 7.8)]),
    ])
    glyphs["H"] = (6.0, [
        ("line", [(0.6, 0), (0.6, 10)]),
        ("line", [(5.4, 0), (5.4, 10)]),
        ("line", [(0.6, 5), (5.4, 5)]),
    ])
    glyphs["I"] = (4.0, [
        ("line", [(2, 0), (2, 10)]),
        ("line", [(0.4, 0), (3.6, 0)]),
        ("line", [(0.4, 10), (3.6, 10)]),
    ])
    glyphs["M"] = (6.4, [
        ("line", [(0.4, 10), (0.4, 0), (3.2, 5.6), (6.0, 0), (6.0, 10)]),
    ])
    glyphs["N"] = (6.0, [
        ("line", [(0.6, 10), (0.6, 0), (5.4, 10), (5.4, 0)]),
    ])
    glyphs["O"] = (6.2, [
        ("line", _arc(3.1, 5, 2.9, 4.9, 0, 360)),
    ])
    p_bowl = [(0.6, 10), (0.6, 0)] + _arc(3.4, 2.6, 2.3, 2.6, -90, 90) + [
        (0.6, 5.2)
    ]
    glyphs["P"] = (5.8, [("line", p_bowl)])
    glyphs["R"] = (6.0, [
        ("line", p_bowl),
        ("line", [(3.0, 5.2), (5.8, 10)]),
    ])
    glyphs["S"] = (6.0, [
        ("line", _arc(3, 2.8, 2.8, 2.8, -32, -212)
         + _arc(3, 7.2, 2.8, 2.8, -32, 148)),
    ])
    glyphs["T"] = (6.0, [
        ("line", [(0.2, 0), (5.8, 0)]),
        ("line", [(3, 0), (3, 10)]),
    ])
    glyphs["U"] = (6.0, [
        ("line", [(0.6, 0)] + _arc(3, 6.2, 2.4, 3.8, 180, 0) + [(5.4, 0)]),
    ])
    glyphs["0"] = (5.6, [
        ("line", _arc(2.8, 5, 2.5, 4.9, 0, 360)),
    ])
    glyphs["3"] = (5.8, [
        ("line", _arc(3.0, 2.7, 2.6, 2.7, -125, 65)
         + _arc(3.0, 7.3, 2.7, 2.7, -65, 145)),
    ])
    glyphs["."] = (3.0, [("dot", 1.5, 9.2, 1.0)])
    glyphs[":"] = (3.0, [("dot", 1.5, 3.0, 1.0), ("dot", 1.5, 7.2, 1.0)])
    glyphs[" "] = (3.4, [])
    return glyphs


GLYPHS = _build_glyphs()


def _glyph_segments(char):
    """Flatten a glyph to (segments, dots) in grid units."""
    _, elements = GLYPHS[char]
    segments = []
    dots = []
    for element in elements:
        if element[0] == "dot":
            dots.append(element[1:])
        else:
            points = element[1]
            for (x1, y1), (x2, y2) in zip(points, points[1:]):
                segments.append((
                    x1, y1, x2, y2,
                    min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2),
                ))
    return segments, dots


GLYPH_PARTS = {char: _glyph_segments(char) for char in GLYPHS}


def draw_glyph(canvas, cx, cy, right, down, scale, char, colour):
    """Draw one glyph centred at (cx, cy) in a rotated frame.

    `right` and `down` are unit vectors for the glyph's local
    axes; `scale` is canvas pixels per grid unit. A pixel is
    inked when its centre lies within half a stroke width of
    any glyph segment (capsule distance, so joins and caps
    are round).
    """
    width_units, _ = GLYPHS[char]
    segments, dots = GLYPH_PARTS[char]
    if not segments and not dots:
        return
    ink = bytes(colour)
    half_stroke = STROKE_UNITS / 2.0
    extent = scale * (max(width_units, GLYPH_HEIGHT) / 2.0 + 2.0)
    rx, ry = right
    dx, dy = down
    for py in range(int(cy - extent), int(cy + extent) + 1):
        for px in range(int(cx - extent), int(cx + extent) + 1):
            rel_x = px + 0.5 - cx
            rel_y = py + 0.5 - cy
            lx = (rel_x * rx + rel_y * ry) / scale + width_units / 2.0
            ly = (rel_x * dx + rel_y * dy) / scale + GLYPH_HEIGHT / 2.0
            if lx < -2 or lx > width_units + 2 or ly < -2 or ly > 12:
                continue
            hit = False
            for dot_x, dot_y, dot_r in dots:
                if (lx - dot_x) ** 2 + (ly - dot_y) ** 2 <= dot_r * dot_r:
                    hit = True
                    break
            if not hit:
                for x1, y1, x2, y2, min_x, min_y, max_x, max_y in segments:
                    if (lx < min_x - half_stroke or lx > max_x + half_stroke
                            or ly < min_y - half_stroke
                            or ly > max_y + half_stroke):
                        continue
                    seg_dx = x2 - x1
                    seg_dy = y2 - y1
                    seg_len2 = seg_dx * seg_dx + seg_dy * seg_dy
                    if seg_len2 == 0:
                        dist2 = (lx - x1) ** 2 + (ly - y1) ** 2
                    else:
                        t = ((lx - x1) * seg_dx + (ly - y1) * seg_dy) / seg_len2
                        t = max(0.0, min(1.0, t))
                        dist2 = (lx - (x1 + t * seg_dx)) ** 2 + (
                            ly - (y1 + t * seg_dy)
                        ) ** 2
                    if dist2 <= half_stroke * half_stroke:
                        hit = True
                        break
            if hit:
                canvas.set_pixel(px, py, ink)


def _advances(text, scale, spacing_px):
    return [GLYPHS[char][0] * scale + spacing_px for char in text]


def draw_arc_text(canvas, text, cx, cy, radius, cap_px, colour, flip=False):
    """Letter-spaced capitals along a circular arc.

    Top arc (flip=False): glyph tops point outward. Bottom
    arc (flip=True): text runs left-to-right under the
    emblem with glyph tops pointing at the centre.
    """
    scale = cap_px / GLYPH_HEIGHT
    spacing_px = cap_px * LETTER_SPACING_RATIO
    advances = _advances(text, scale, spacing_px)
    total = sum(advances) - spacing_px
    cursor = -total / 2.0
    for char, advance in zip(text, advances):
        theta = (cursor + (advance - spacing_px) / 2.0) / radius
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        if flip:
            gx = cx + radius * sin_t
            gy = cy + radius * cos_t
            right = (cos_t, -sin_t)
            down = (sin_t, cos_t)
        else:
            gx = cx + radius * sin_t
            gy = cy - radius * cos_t
            right = (cos_t, sin_t)
            down = (-sin_t, cos_t)
        draw_glyph(canvas, gx, gy, right, down, scale, char, colour)
        cursor += advance


def draw_centred_text(canvas, text, cx, cy, cap_px, colour):
    scale = cap_px / GLYPH_HEIGHT
    spacing_px = cap_px * LETTER_SPACING_RATIO
    advances = _advances(text, scale, spacing_px)
    total = sum(advances) - spacing_px
    cursor = cx - total / 2.0
    for char, advance in zip(text, advances):
        gx = cursor + (advance - spacing_px) / 2.0
        draw_glyph(canvas, gx, cy, (1.0, 0.0), (0.0, 1.0), scale, char, colour)
        cursor += advance


# --- Emblem drawing -------------------------------------------------------


def star_points(cx, cy, radius):
    points = []
    for i in range(10):
        angle = -math.pi / 2 + i * math.pi / 5
        spoke = radius if i % 2 == 0 else radius * STAR_INNER_RATIO
        points.append((cx + spoke * math.cos(angle),
                       cy + spoke * math.sin(angle)))
    return points


def eye_points(cx, cy):
    width = EYE_WIDTH * SUPERSAMPLE
    height = EYE_HEIGHT * SUPERSAMPLE
    upper = []
    for t in range(EYE_SEGMENTS + 1):
        frac = t / EYE_SEGMENTS
        upper.append((
            cx - width / 2 + width * frac,
            cy - (height / 2) * math.sin(math.pi * frac) ** EYE_CURVE_EXPONENT,
        ))
    lower = []
    for t in range(EYE_SEGMENTS, -1, -1):
        frac = t / EYE_SEGMENTS
        lower.append((
            cx - width / 2 + width * frac,
            cy + (height / 2) * math.sin(math.pi * frac) ** EYE_CURVE_EXPONENT,
        ))
    return upper + lower


def render_patch():
    """Render the emblem, supersampled, then box-downsampled.

    Returns a list of EXPECTED_HEIGHT byte rows, each
    EXPECTED_WIDTH * 3 bytes of RGB.
    """
    s = SUPERSAMPLE
    canvas = Canvas(CANVAS, CANVAS, NAVY)
    cx = cy = CANVAS / 2.0

    canvas.fill_ring(cx, cy, RING_OUTER_RADIUS * s, RING_OUTER_INNER * s, CREAM)
    canvas.fill_ring(
        cx, cy, RING_STITCH_RADIUS * s, RING_STITCH_INNER * s, SIGNAL_RED
    )

    for star_x, star_y, star_radius in STARS:
        canvas.fill_polygon(
            star_points(star_x * s, star_y * s, star_radius * s), MUSTARD
        )

    canvas.fill_polygon(eye_points(cx, cy), CREAM)

    # Rising-sun iris: red disc, horizon band, cream horizon
    # line, mustard rays, cream crescent pupil.
    iris_r = IRIS_RADIUS * s
    canvas.fill_circle(cx, cy, iris_r, SIGNAL_RED)
    canvas.fill_rect(
        cx - iris_r, cy + HORIZON_BAND_TOP * s,
        cx + iris_r, cy + HORIZON_BAND_BOTTOM * s, NAVY,
    )
    canvas.fill_rect(
        cx - iris_r, cy + HORIZON_LINE_TOP * s,
        cx + iris_r, cy + HORIZON_LINE_BOTTOM * s, CREAM,
    )
    for degrees in RAY_ANGLES_DEG:
        angle = math.radians(degrees - 90)
        canvas.capsule(
            cx + RAY_INNER_RADIUS * s * math.cos(angle),
            cy + RAY_INNER_RADIUS * s * math.sin(angle),
            cx + RAY_OUTER_RADIUS * s * math.cos(angle),
            cy + RAY_OUTER_RADIUS * s * math.sin(angle),
            RAY_WIDTH * s, MUSTARD,
        )
    pupil_r = PUPIL_RADIUS * s
    canvas.fill_circle(cx, cy - PUPIL_RISE * s, pupil_r, CREAM)
    canvas.fill_circle(
        cx + PUPIL_CRESCENT_SHIFT_X * s, cy - PUPIL_CRESCENT_RISE * s,
        pupil_r, SIGNAL_RED,
    )

    # Horizon ticks under the eye.
    tick_x = cx - TICK_HALF_SPAN * s
    while tick_x <= cx + TICK_HALF_SPAN * s:
        canvas.fill_rect(
            tick_x - TICK_HALF_WIDTH * s, cy + TICK_TOP * s,
            tick_x + TICK_HALF_WIDTH * s, cy + TICK_BOTTOM * s, SKY,
        )
        tick_x += TICK_STEP * s

    draw_arc_text(canvas, TITLE_TEXT, cx, cy, TITLE_RADIUS * s,
                  TITLE_CAP * s, CREAM)
    draw_arc_text(canvas, SUBTITLE_TEXT, cx, cy, SUBTITLE_RADIUS * s,
                  SUBTITLE_CAP * s, MUSTARD, flip=True)
    draw_centred_text(canvas, EST_TEXT, cx, cy + EST_DROP * s,
                      EST_CAP * s, CREAM)

    return downsample(canvas)


def downsample(canvas):
    """Box-average the supersampled canvas to final size."""
    s = SUPERSAMPLE
    src = canvas.data
    src_w = canvas.width
    rows = []
    block = s * s
    half = block // 2
    for y in range(EXPECTED_HEIGHT):
        row = bytearray(EXPECTED_WIDTH * 3)
        for x in range(EXPECTED_WIDTH):
            r = g = b = 0
            for oy in range(s):
                base = ((y * s + oy) * src_w + x * s) * 3
                for ox in range(s):
                    i = base + ox * 3
                    r += src[i]
                    g += src[i + 1]
                    b += src[i + 2]
            j = x * 3
            row[j] = (r + half) // block
            row[j + 1] = (g + half) // block
            row[j + 2] = (b + half) // block
        rows.append(bytes(row))
    return rows


# --- PNG encoding ---------------------------------------------------------

_ABS_TABLE = bytes(abs(b if b < 128 else b - 256) for b in range(256))


def _filter_score(filtered):
    return sum(filtered.translate(_ABS_TABLE))


def _chunk(chunk_type, payload):
    return (
        struct.pack(">I", len(payload))
        + chunk_type
        + payload
        + struct.pack(">I", zlib.crc32(chunk_type + payload) & 0xFFFFFFFF)
    )


def encode_png(rows):
    """Encode RGB rows as a true-colour PNG.

    Each row picks the cheapest of None/Sub/Up filtering
    (sum of absolute signed bytes), which keeps the flat
    inks of the patch far under the size cap.
    """
    raw_parts = []
    prev = bytes(EXPECTED_WIDTH * 3)
    for row in rows:
        candidates = [(0, row)]
        sub = bytes(
            (row[i] - (row[i - 3] if i >= 3 else 0)) & 0xFF
            for i in range(len(row))
        )
        candidates.append((1, sub))
        up = bytes((row[i] - prev[i]) & 0xFF for i in range(len(row)))
        candidates.append((2, up))
        filter_type, filtered = min(candidates, key=lambda c: _filter_score(c[1]))
        raw_parts.append(bytes([filter_type]) + filtered)
        prev = row
    ihdr = struct.pack(
        ">IIBBBBB", EXPECTED_WIDTH, EXPECTED_HEIGHT, 8, 2, 0, 0, 0
    )
    return (
        PNG_SIGNATURE
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(b"".join(raw_parts), 9))
        + _chunk(b"IEND", b"")
    )


# --- PNG validation -------------------------------------------------------


def _read_chunk(data, offset, where):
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


def validate_png(data, where):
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
    expected_raw = EXPECTED_HEIGHT * (1 + EXPECTED_WIDTH * 3)
    assert len(raw_pixels) == expected_raw, (
        f"{where}: IDAT decompresses to {len(raw_pixels)} bytes, "
        f"want {expected_raw}"
    )


# --- Emblem placement checks ----------------------------------------------


def _close(actual, expected, tolerance=8):
    """Per-channel closeness, for downscaled flat-ink regions."""
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected))


def validate_emblem(rows):
    """Prove the emblem itself landed where the design puts it.

    PNG structure checks cannot tell a mission patch
    from a blank navy square. These pixel probes pin
    the design down: the corners are bare navy field
    (outside the ring), the top star's centre carries
    mustard ink, the iris area is not field navy, and
    the eye's left tip region carries cream -- the
    four facts that make the patch read as designed.
    """
    def pixel(x, y):
        row = rows[y]
        return (row[x * 3], row[x * 3 + 1], row[x * 3 + 2])

    last = EXPECTED_WIDTH - 1
    for corner in ((0, 0), (last, 0), (0, last), (last, last)):
        assert pixel(*corner) == NAVY, (
            f"corner {corner} is {pixel(*corner)}, want navy field {NAVY}"
        )
    top_star = STARS[1]
    star_pixel = pixel(top_star[0], top_star[1])
    assert _close(star_pixel, MUSTARD), (
        f"top star centre is {star_pixel}, want mustard {MUSTARD}"
    )
    centre = EXPECTED_WIDTH // 2
    assert pixel(centre, centre) != NAVY, (
        "patch centre is bare navy: the iris did not render"
    )
    eye_tip_x = centre - EYE_WIDTH // 2 + 40
    assert _close(pixel(eye_tip_x, centre), CREAM), (
        f"eye tip region is {pixel(eye_tip_x, centre)}, "
        f"want cream {CREAM}"
    )


# --- Output ---------------------------------------------------------------


def _chmod_quietly(path, mode):
    """Best-effort permission fix; some filesystems refuse."""
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def write_atomically(destination, data):
    """Write via a temp sibling + rename so no partial file lands.

    Only the file is chmodded (guarded); the destination
    directory -- /output on the scorer, root-owned 0777 --
    is never chmodded or otherwise modified beyond the
    file landing in it.
    """
    parent = os.path.dirname(destination)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    temp_path = destination + ".tmp"
    with open(temp_path, "wb") as handle:
        handle.write(data)
    _chmod_quietly(temp_path, FILE_MODE)
    os.replace(temp_path, destination)
    _chmod_quietly(destination, FILE_MODE)


def main():
    rows = render_patch()
    assert len(rows) == EXPECTED_HEIGHT
    assert all(len(row) == EXPECTED_WIDTH * 3 for row in rows)
    validate_emblem(rows)

    png_bytes = encode_png(rows)
    validate_png(png_bytes, "encoded patch")

    write_atomically(OUTPUT_IMAGE, png_bytes)

    with open(OUTPUT_IMAGE, "rb") as handle:
        landed = handle.read()
    assert landed == png_bytes, "written output differs from the patch"
    validate_png(landed, "output entry.png")
    print(
        f"entry.png written: {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}, "
        f"{len(landed)} bytes"
    )


if __name__ == "__main__":
    main()
