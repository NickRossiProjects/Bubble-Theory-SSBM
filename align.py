"""Work out the shape of the game picture from the black bars around it."""
import numpy as np

SHAPES = {"73:60": 73 / 60, "4:3": 4 / 3, "16:10": 16 / 10, "16:9": 16 / 9}


def detect_shape(pixels):
    """pixels: (height, width, 3) of the game window. Returns its aspect ratio, or None.

    Only answers when the lit area is centred and matches a known shape, so a dark
    stage or a window covering part of the game is ignored rather than guessed at.
    With no bars at all, the picture is stretched to the window, whatever shape that is.
    """
    height, width = pixels.shape[:2]
    lit = pixels[..., :3].max(axis=2) > 8
    cols = np.flatnonzero(lit.mean(axis=0) > 0.02)
    rows = np.flatnonzero(lit.mean(axis=1) > 0.02)
    if not len(cols) or not len(rows):
        return None
    left, right = cols[0], width - 1 - cols[-1]
    top, bottom = rows[0], height - 1 - rows[-1]
    if abs(left - right) > 0.015 * width or abs(top - bottom) > 0.015 * height:
        return None
    w, h = width - left - right, height - top - bottom
    best = None
    for aspect in SHAPES.values():
        fit_w, fit_h = min(width, height * aspect), min(height, width / aspect)
        error = max(abs(w - fit_w) / width, abs(h - fit_h) / height)
        if error < 0.015 and (best is None or error < best[0]):
            best = (error, aspect)
    if best:
        return best[1]
    return width / height if max(left, right, top, bottom) <= 2 else None
