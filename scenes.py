"""Eigen ruimte-animaties (geen downloads nodig). Rendert op 540x960; ffmpeg schaalt op naar 1080x1920."""
import numpy as np, cv2, math, subprocess

W, H = 540, 960
# palet: (donker, midden, licht) in BGR
PAL = {
    "blue":   ((40, 14, 6), (200, 110, 40), (255, 215, 150)),
    "purple": ((45, 10, 25), (190, 70, 150), (255, 170, 230)),
    "orange": ((10, 20, 50), (40, 120, 230), (130, 220, 255)),
    "green":  ((18, 30, 10), (110, 180, 60), (200, 255, 150)),
    "red":    ((10, 10, 45), (50, 60, 220), (150, 170, 255)),
    "gray":   ((25, 25, 28), (130, 130, 140), (230, 230, 240)),
}
def pal(name): return [np.array(c, np.float32) for c in PAL.get(name, PAL["blue"])]

def fbm(h, w, seed, octaves=5):
    rng = np.random.default_rng(seed); out = np.zeros((h, w), np.float32); amp, tot = 1.0, 0.0
    for o in range(octaves):
        s = 2 ** (o + 1)
        n = rng.random((max(2, h // (64 // s + 1) // 1), max(2, w // (64 // s + 1)))).astype(np.float32) if False else rng.random((s * 2, s * 4)).astype(np.float32)
        out += cv2.resize(n, (w, h), interpolation=cv2.INTER_CUBIC) * amp; tot += amp; amp *= 0.5
    out /= tot; return (out - out.min()) / (out.max() - out.min() + 1e-6)

class Stars:
    def __init__(self, seed, n=260):
        r = np.random.default_rng(seed); self.x = r.uniform(-1, 1, n); self.y = r.uniform(-1.8, 1.8, n); self.z = r.uniform(0.05, 1, n)
        self.tw = r.uniform(0, 6.28, n); self.n = n
    def draw(self, f, t, speed, col):
        z = (self.z - speed * t) % 1.0 + 0.04
        for i in range(self.n):
            zi = z[i]; sx = W / 2 + self.x[i] * W * 0.5 / zi * 0.35; sy = H / 2 + self.y[i] * W * 0.5 / zi * 0.35
            if not (0 <= sx < W and 0 <= sy < H): continue
            b = max(0.0, 1 - zi) ** 1.2 * (0.7 + 0.3 * math.sin(t * 3 + self.tw[i]))
            z2 = zi + speed * 0.06 + 0.002
            ex = W / 2 + self.x[i] * W * 0.5 / z2 * 0.35; ey = H / 2 + self.y[i] * W * 0.5 / z2 * 0.35
            c = tuple(float(v) for v in (col * b + 255 * b * 0.5).clip(0, 255))
            if speed > 0.08: cv2.line(f, (int(ex), int(ey)), (int(sx), int(sy)), c, 1, cv2.LINE_AA)
            else: cv2.circle(f, (int(sx), int(sy)), 1 if zi > 0.35 else 2, c, -1, cv2.LINE_AA)

def background(p, t, seed):
    f = np.zeros((H, W, 3), np.float32); f[:] = p[0] * 0.35
    yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
    f += p[0] * 0.9 * (1 - yy) * 0.6
    return f

def glow(f, x, y, rad, col, k):
    yy, xx = np.ogrid[max(0, int(y - rad * 3)):min(H, int(y + rad * 3)), max(0, int(x - rad * 3)):min(W, int(x + rad * 3))]
    g = np.exp(-(((xx - x) ** 2 + (yy - y) ** 2) / (2 * rad ** 2))).astype(np.float32)
    f[max(0, int(y - rad * 3)):min(H, int(y + rad * 3)), max(0, int(x - rad * 3)):min(W, int(x + rad * 3))] += g[..., None] * col * k

# ---------- scenes ----------
def tileable(a):
    x = np.arange(a.shape[1], dtype=np.float32)[None, :]; w = np.sin(np.pi * x / a.shape[1]) ** 2
    return a * w + np.roll(a, a.shape[1] // 2, axis=1) * (1 - w)

class Planet:
    def __init__(self, seed, p, kind):
        self.p, self.kind = p, kind; r = np.random.default_rng(seed)
        n = tileable(fbm(256, 512, seed, 5)); lat = np.linspace(0, 1, 256, dtype=np.float32)[:, None]
        if kind == "moon":
            tex = 0.5 + 0.35 * n
            for _ in range(70):
                cx, cy, rr = r.integers(0, 512), r.integers(20, 236), r.integers(4, 22)
                cv2.circle(tex, (int(cx), int(cy)), int(rr), 0.28 + 0.2 * r.random(), -1, cv2.LINE_AA)
                cv2.circle(tex, (int(cx), int(cy)), int(rr), 0.85, 1, cv2.LINE_AA)
            self.tex = cv2.GaussianBlur(tex, (0, 0), 1.3); self.p = pal("gray")
        elif kind == "star":
            self.tex = 0.55 + 0.45 * tileable(cv2.resize(fbm(64, 128, seed, 5), (512, 256)))
        elif kind == "venus":
            self.tex = 0.5 + 0.5 * np.sin(lat * 10 + n * 6)
        else:
            self.tex = np.clip(0.5 + 0.5 * np.sin(lat * (10 + r.integers(0, 8)) * 3.14 + n * 5), 0, 1)
        self.tex = self.tex.astype(np.float32)
    def draw(self, f, t, dur):
        p = self.p; zoom = 1 + 0.12 * t / dur; R = int(W * 0.34 * zoom); cx, cy = int(W / 2), int(H * 0.40 + 8 * math.sin(t * 0.8))
        ys, xs = np.mgrid[-R:R, -R:R].astype(np.float32) / R; rr2 = xs ** 2 + ys ** 2
        mask = np.clip((1 - rr2) * R * 0.5, 0, 1); z = np.sqrt(np.clip(1 - rr2, 0, 1))
        lon = np.arctan2(xs, z) + t * 0.25; lat = np.arcsin(np.clip(ys, -1, 1))
        u = ((lon / (2 * np.pi)) % 1.0 * 512).astype(np.float32); v = ((lat / np.pi + 0.5) * 255).astype(np.float32)
        s = cv2.remap(self.tex, u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)[..., None]
        base = p[0] * 1.8 * (1 - s) + p[1] * s
        diff = np.clip(xs * -0.55 + ys * -0.45 + z * 0.7, 0, 1)[..., None]
        if self.kind == "star": col = base * 1.1 + p[2] * 0.5 * s
        else: col = base * (0.10 + 1.0 * diff ** 0.85) + p[2] * 0.55 * ((1 - z) ** 2.4)[..., None] * (0.35 + diff)
        glow(f, cx, cy, R * 0.55, p[1], 0.55 if self.kind != "star" else 1.1)
        y0, x0 = cy - R, cx - R
        ys0, ys1, xs0, xs1 = max(0, y0), min(H, y0 + 2 * R), max(0, x0), min(W, x0 + 2 * R)
        m = mask[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0, None]
        f[ys0:ys1, xs0:xs1] = f[ys0:ys1, xs0:xs1] * (1 - m) + col[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0] * m
        if self.kind == "star":
            for k in range(14):
                a = k * 0.45 + t * 0.2; ln = R * (0.25 + 0.2 * math.sin(t * 2 + k))
                cv2.line(f, (int(cx + R * math.cos(a)), int(cy + R * math.sin(a))), (int(cx + (R + ln) * math.cos(a)), int(cy + (R + ln) * math.sin(a))), tuple(float(c) for c in p[2] * 0.8), 2, cv2.LINE_AA)

class Galaxy:
    def __init__(self, seed, p):
        r = np.random.default_rng(seed); n = 6000; self.p = p
        rad = r.random(n) ** 0.65; arm = r.integers(0, 3, n); self.th = rad * 7 + arm * 2.094 + r.normal(0, 0.22, n) * (0.4 + rad)
        self.r = rad; self.col = (p[1][None] * (rad[:, None]) + p[2][None] * (1 - rad[:, None]) * 1.2).astype(np.float32); self.br = (0.25 + 0.75 * r.random(n)).astype(np.float32)
    def draw(self, f, t, dur):
        Rg = W * (0.42 + 0.1 * t / dur); rot = t * 0.35; cx, cy = W / 2, H * 0.42
        th = self.th + rot; x = self.r * np.cos(th); y = self.r * np.sin(th) * 0.48
        tilt = -0.45; X = cx + (x * math.cos(tilt) - y * math.sin(tilt)) * Rg; Y = cy + (x * math.sin(tilt) + y * math.cos(tilt)) * Rg
        c = np.zeros((H, W, 3), np.float32); xi, yi = X.astype(int), Y.astype(int); ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
        np.add.at(c, (yi[ok], xi[ok]), self.col[ok] * self.br[ok, None] * 0.9)
        f += cv2.GaussianBlur(c, (0, 0), 1.0) * 1.6 + cv2.GaussianBlur(c, (0, 0), 7) * 4.5
        glow(f, cx, cy, Rg * 0.14, self.p[2], 1.0)

class Nebula:
    def __init__(self, seed, p):
        self.p = p; self.a = fbm(H // 2 + 200, W // 2 + 200, seed, 5); self.b = fbm(H // 2 + 200, W // 2 + 200, seed + 7, 5); self.c = fbm(H // 2 + 200, W // 2 + 200, seed + 13, 6)
    def draw(self, f, t, dur):
        def sc(layer, dx, dy, ang):
            M = cv2.getRotationMatrix2D((layer.shape[1] / 2, layer.shape[0] / 2), ang, 1.0); M[0, 2] += dx; M[1, 2] += dy
            L = cv2.warpAffine(layer, M, (layer.shape[1], layer.shape[0]), borderMode=cv2.BORDER_WRAP)[100:100 + H // 2, 100:100 + W // 2]
            return cv2.resize(L, (W, H), interpolation=cv2.INTER_CUBIC)
        a = sc(self.a, 14 * t, 8 * t, 1.2 * t); b = sc(self.b, -10 * t, 12 * t, -1.5 * t); c = sc(self.c, 6 * t, -9 * t, 0.8 * t)
        p = self.p
        f += p[1][None, None] * (np.clip(a - 0.35, 0, 1) ** 1.3 * 2.1)[..., None] + p[2][None, None] * (np.clip(b - 0.5, 0, 1) ** 2 * 3.0)[..., None] + p[0][None, None] * 2.2 * c[..., None]

class Hole:
    def __init__(self, seed, p): self.p = p
    def draw(self, f, t, dur):
        p = self.p; Rh = 60 * (1 + 0.15 * t / dur); cx, cy = W / 2, H * 0.40
        A = int(Rh * 4.2); ys, xs = np.mgrid[-A:A, -A:A].astype(np.float32)
        r2 = np.hypot(xs, ys); u, v = xs, ys * 3.4; rd = np.hypot(u, v); ang = np.arctan2(v, u)
        disk = np.exp(-((rd - 2.0 * Rh) / (0.7 * Rh)) ** 2) * (0.55 + 0.45 * np.cos(ang - t * 2.2 + 2 * np.sin(rd / 14 - t * 3)))
        disk *= (0.75 + 0.25 * np.sin(rd / 6 - t * 9))
        lens = np.exp(-((r2 - 1.35 * Rh) / (0.11 * Rh)) ** 2) * 1.2
        col = (disk[..., None] * (p[1] * 1.5 + p[2] * 0.6) + lens[..., None] * p[2]) * (r2 > Rh)[..., None]
        y0, x0 = int(cy) - A, int(cx) - A; ys0, ys1, xs0, xs1 = max(0, y0), min(H, y0 + 2 * A), max(0, x0), min(W, x0 + 2 * A)
        f[ys0:ys1, xs0:xs1] += col[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]
        glow(f, cx, cy, Rh * 2.2, p[1], 0.5)
        m = np.clip((r2 - Rh + 2) / 3, 0, 1)[..., None]
        sub = f[ys0:ys1, xs0:xs1]; sub[:] = sub * m[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0] if False else sub
        f2 = f[ys0:ys1, xs0:xs1]; mm = m[ys0 - y0:ys1 - y0, xs0 - x0:xs1 - x0]; f[ys0:ys1, xs0:xs1] = f2 * mm

def make_scene(spec, seed):
    kind, _, pname = spec.partition(":"); p = pal(pname or "blue")
    if kind in ("planet", "moon", "star", "venus"): return Planet(seed, p, kind if kind != "planet" else "planet")
    if kind == "galaxy": return Galaxy(seed, p)
    if kind == "nebula": return Nebula(seed, p)
    if kind == "hole": return Hole(seed, p)
    return Nebula(seed, p)

def render_scene(spec, seed, dur, t0, total, fps, out_path, vignette=None):
    sc = make_scene(spec, seed); p = sc.p if hasattr(sc, "p") else pal("blue"); stars = Stars(seed, 240)
    n = int(round(dur * fps))
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M", str(out_path)], stdin=subprocess.PIPE)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = np.clip(1 - 0.75 * (((xx - W / 2) / (W * 0.8)) ** 2 + ((yy - H / 2) / (H * 0.7)) ** 2), 0.15, 1)[..., None]
    rng = np.random.default_rng(seed + 99)
    for i in range(n):
        t = i / fps; g = (t0 + t)
        f = background(p, t, seed)
        stars.draw(f, t, 0.02 if isinstance(sc, (Nebula,)) else 0.012, p[2])
        if isinstance(sc, Nebula): stars.draw(f, t * 0.5, 0.06, p[2])
        sc.draw(f, t, dur)
        # stofdeeltjes
        for k in range(26):
            px = (k * 97 + 40 * math.sin(g * 0.6 + k)) % W; py = (H - ((k * 211 + g * (22 + k)) % H))
            cv2.circle(f, (int(px), int(py)), 1 + k % 2, tuple(float(c) for c in p[2] * 0.7), -1, cv2.LINE_AA)
        # flits-overgang + zoom-punch
        fl = max(0.0, 1 - t / 0.2)
        if fl > 0:
            f += p[2] * 0.55 * fl
            M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, 1 + 0.07 * fl); f = cv2.warpAffine(f, M, (W, H), borderMode=cv2.BORDER_REPLICATE)
        f *= vig
        # voortgangsbalk
        prog = min(1.0, g / total); cv2.rectangle(f, (40, H - 46), (W - 40, H - 40), (40, 40, 40), -1); cv2.rectangle(f, (40, H - 46), (40 + int((W - 80) * prog), H - 40), tuple(float(c) for c in p[2]), -1)
        f += rng.normal(0, 2.0, (H, W, 1)).astype(np.float32)
        ff.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    ff.stdin.close(); ff.wait()


def render_photo(path, seed, dur, t0, total, fps, out_path, mood="noir"):
    img = cv2.imread(str(path))
    if img is None: raise RuntimeError("foto niet leesbaar")
    h0, w0 = img.shape[:2]; tgt = W / H
    cw, ch = (h0 * tgt, h0) if w0 / h0 > tgt else (w0, w0 / tgt)
    k0 = (2 * W) / cw; img = cv2.resize(img, None, fx=k0, fy=k0, interpolation=cv2.INTER_AREA if k0 < 1 else cv2.INTER_CUBIC)
    h0, w0 = img.shape[:2]; cw, ch = cw * k0, ch * k0
    r = np.random.default_rng(seed); zin = seed % 2 == 0; z0, z1 = (1.0, 1.22) if zin else (1.22, 1.0)
    p0, p1 = (0.2, 0.8) if r.random() < 0.5 else (0.8, 0.2); q0, q1 = r.uniform(0.35, 0.65), r.uniform(0.35, 0.65)
    n = int(round(dur * fps)); tint = np.array((1.12, 1.0, 0.80) if mood == "noir" else (0.8, 0.85, 1.12), np.float32)
    fog = fbm(H // 4 + 80, W // 4 + 80, seed + 5, 5)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = np.clip(1 - 0.95 * (((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.58)) ** 2), 0.04, 1)[..., None]
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
        "-vf", "scale=1080:1920:flags=lanczos,format=yuv420p", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M", str(out_path)], stdin=subprocess.PIPE)
    rr = np.random.default_rng(seed + 7); flick = 1.0
    for i in range(n):
        t = i / fps; e = i / max(1, n - 1); e = e * e * (3 - 2 * e)
        z = z0 + (z1 - z0) * e; cwi, chi = cw / z, ch / z
        cx = cwi / 2 + (w0 - cwi) * (p0 + (p1 - p0) * e); cy = chi / 2 + (h0 - chi) * (q0 + (q1 - q0) * e)
        sc = W / cwi; M = np.float32([[sc, 0, -(cx - cwi / 2) * sc], [0, sc, -(cy - chi / 2) * sc]])
        f = cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).astype(np.float32)
        g = f.mean(axis=2, keepdims=True); f = g + (f - g) * 0.42            # minder kleur
        f = ((f - 110) * 1.22 + 110) * tint * 0.80                            # contrast, donker, koude tint
        fg = cv2.resize(fog, (W + 0, H + 0))[:H, :W] if False else cv2.resize(np.roll(fog, int(t * 6), axis=1)[40:40 + H // 4, 40:40 + W // 4], (W, H), interpolation=cv2.INTER_CUBIC)
        f += (fg[..., None] ** 2) * 38 * tint
        if rr.random() < 0.05: flick = rr.uniform(0.72, 0.92)
        flick += (1 - flick) * 0.35; f *= flick
        f *= vig
        if rr.random() < 0.02: cv2.line(f, (int(rr.integers(0, W)), 0), (int(rr.integers(0, W)), H), (120, 120, 120), 1)
        f += rr.normal(0, 3.2, (H, W, 1)).astype(np.float32)
        # flits/zoom bij scenewissel + fade
        fl = max(0.0, 1 - t / 0.14); f *= (1 + 0.5 * fl)
        if t0 + t < 0.4: f *= (t0 + t) / 0.4
        g2 = t0 + t; prog = min(1.0, g2 / total)
        cv2.rectangle(f, (40, H - 46), (W - 40, H - 41), (35, 35, 35), -1); cv2.rectangle(f, (40, H - 46), (40 + int((W - 80) * prog), H - 41), (70, 70, 230) if mood == "noir" else (60, 60, 240), -1)
        ff.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
    ff.stdin.close(); ff.wait()
