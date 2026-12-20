"""Cells: a clean pixel grid from a model that only paints the LOOK of pixels.

FLUX.2 klein draws blocks of about 5-7 px at 1024, but they drift: no fixed grid fits them, so a plain resize
samples some blocks on their edges. Here the grid's lines move onto the edges that are really in the picture
(drifting up to 2.5 cells from an even grid, as long as the cells stay about the same size), and each cell becomes the colour most of it has - never a blend, never a new colour mix.

auto_palette: the N colours a picture is best drawn with, so a render with no palette still comes out with a
small, deliberate set of colours instead of thousands of near-identical ones.
"""
import numpy as np
from PIL import Image

SAMPLES = 8            # a cell is read at up to 8 x 8 points


def _lines(a, n, reach=2.5, tether=0.03, even_size=0.5):
    """n cells across axis 1 of a (H, W, 3): the n+1 boundaries, on the picture's own edges where it has them.
    The best set of lines overall (dynamic programming): edge strength, minus how uneven the cells get (even_size),
    minus how far lines sit from an even grid (tether - light: a small drift per pixel adds up across a picture).
    The numbers were picked on drawings with random 5-7 px pixels (all recovered exactly) and klein renders."""
    width = a.shape[1]
    step = width / n
    even = np.arange(n + 1) * step
    R = int(step * reach)
    if n < 2 or R < 1:
        return np.round(even).astype(int)
    edge = np.zeros(width + 1)
    edge[1:-1] = np.abs(np.diff(a.astype(np.float32), axis=1)).sum((0, 2))
    if edge.max() <= 0:                                        # one flat colour
        return np.round(even).astype(int)
    edge /= edge.max()
    off = np.arange(-R, R + 1)
    pos = np.clip(np.round(even[1:-1, None]).astype(int) + off, 1, width - 1)
    cost = -edge[pos] + tether * (off / R) ** 2

    def uneven(gap):
        return np.where(gap < max(1, step * 0.5), 1e9, even_size * ((gap - step) / step) ** 2)
    cost[0] += uneven(pos[0])                                  # the first and last cells count too
    cost[-1] += uneven(width - pos[-1])
    best, back = cost[0].copy(), []
    for i in range(1, len(pos)):
        total = best[None, :] + uneven(pos[i][:, None] - pos[i - 1][None, :])
        j = total.argmin(1)
        back.append(j)
        best = cost[i] + total[np.arange(len(off)), j]
    k = int(best.argmin())
    path = [k]
    for j in reversed(back):
        k = int(j[k])
        path.append(k)
    return np.array([0] + [int(pos[i][k]) for i, k in enumerate(reversed(path))] + [width])


def _majority(c, use=None):
    """(cells, points, 3) -> each cell's main colour: split its points in two groups, the bigger one's mean.
    use (cells, points): which points count (at least one per cell); None = all."""
    use = np.ones(c.shape[:2], bool) if use is None else use
    lum = c @ np.array([.3, .59, .11], np.float32)
    idx = np.arange(len(c))
    c0, c1 = c[idx, np.where(use, lum, np.inf).argmin(1)], c[idx, np.where(use, lum, -np.inf).argmax(1)]
    for _ in range(4):
        near0 = ((c - c0[:, None]) ** 2).sum(2) <= ((c - c1[:, None]) ** 2).sum(2)
        m, other = near0 & use, ~near0 & use
        n0, n1 = m.sum(1, keepdims=True), other.sum(1, keepdims=True)
        c0 = np.where(n0 > 0, (c * m[..., None]).sum(1) / np.maximum(n0, 1), c0)
        c1 = np.where(n1 > 0, (c * other[..., None]).sum(1) / np.maximum(n1, 1), c1)
    return np.where(n0 >= n1, c0, c1)


def grid(pil, w, h):
    """The fitted grid's lines (xs, ys), to read another version of the same picture on the same cells."""
    a = np.asarray(pil.convert("RGB"))
    return _lines(a, w), _lines(a.transpose(1, 0, 2), h)


def cells(pil, w, h, mask=None, lines=None):
    """pil reduced to w x h, one clean colour per cell.
    With mask (a cut-out's, white = subject): -> (picture, mask), both on the same moved grid, and a cell on the
    subject's edge takes its colour from its own side only, so no backdrop colour is left round the cut-out.
    lines: grid() of another picture, used instead of fitting one."""
    a = np.asarray(pil.convert("RGB"))
    if w >= a.shape[1] or h >= a.shape[0]:                     # nothing to reduce
        small = pil.convert("RGB").resize((w, h), Image.NEAREST)
        return small if mask is None else (small, mask.convert("L").resize((w, h), Image.NEAREST))
    on = None if mask is None else np.asarray(mask.convert("L").resize(pil.size, Image.BILINEAR)) >= 128
    xs, ys = lines or grid(pil, w, h)
    s = max(2, min(SAMPLES, int(np.ceil(max(a.shape[1] / w, a.shape[0] / h)))))
    t = (np.arange(s) + 0.5) / s
    sx = (xs[:-1, None] + np.diff(xs)[:, None] * t).astype(int)
    sy = (ys[:-1, None] + np.diff(ys)[:, None] * t).astype(int)
    out, solid = np.empty((h, w, 3), np.uint8), np.empty((h, w), np.uint8)
    for y in range(0, h, 64):                                  # in strips: a 1024 canvas would need gigabytes at once
        c = a[sy[y:y + 64][:, None, :, None], sx[None, :, None, :]]
        c, use = c.reshape(-1, s * s, 3).astype(np.float32), None
        if on is not None:
            m = on[sy[y:y + 64][:, None, :, None], sx[None, :, None, :]].reshape(-1, s * s)
            inside = m.mean(1) >= 0.5
            use = m == inside[:, None]
            solid[y:y + 64] = inside.reshape(-1, w) * 255
        out[y:y + 64] = np.clip(np.round(_majority(c, use)), 0, 255).reshape(-1, w, 3)
    return Image.fromarray(out) if on is None else (Image.fromarray(out), Image.fromarray(solid))


def auto_palette(pil, k, oklab):
    """The k (or fewer) colours that draw pil best, as [(r, g, b)]: k-means in OKLab (oklab = rgb array -> lab).
    A colour counts by the square root of its area, so a small accent (a gem, an eye) keeps one of its own."""
    a = np.asarray(pil.convert("RGB")).reshape(-1, 3)
    q = (a >> 2).astype(np.int64)
    _, inv, n = np.unique((q[:, 0] << 12) | (q[:, 1] << 6) | q[:, 2], return_inverse=True, return_counts=True)
    inv = inv.reshape(-1)
    rgb = np.stack([np.bincount(inv, a[:, i]) / n for i in range(3)], 1)
    lab, w = np.asarray(oklab(rgb), dtype=np.float64), np.sqrt(n)
    centre = [lab[n.argmax()]]
    d = ((lab - centre[0]) ** 2).sum(1)
    while len(centre) < min(k, len(n)):
        j = int((d * w).argmax())
        if d[j] <= 1e-9:
            break
        centre.append(lab[j])
        d = np.minimum(d, ((lab - lab[j]) ** 2).sum(1))
    centre = np.array(centre)

    def nearest():
        return np.concatenate([((lab[i:i + 4096, None] - centre[None]) ** 2).sum(2).argmin(1)
                               for i in range(0, len(lab), 4096)])
    for _ in range(20):
        label = nearest()
        s = np.bincount(label, w, len(centre))
        new = np.stack([np.bincount(label, w * lab[:, i], len(centre)) for i in range(3)], 1)
        new = np.where(s[:, None] > 0, new / np.maximum(s, 1e-12)[:, None], centre)
        done = np.abs(new - centre).max() < 1e-4
        centre = new
        if done:
            break
    label = nearest()
    area = np.bincount(label, n, len(centre))
    pal = np.stack([np.bincount(label, n * rgb[:, i], len(centre)) / np.maximum(area, 1) for i in range(3)], 1)
    return sorted({tuple(int(v) for v in np.round(c)) for c, s in zip(pal, area) if s > 0})
