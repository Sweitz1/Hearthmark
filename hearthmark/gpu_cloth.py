"""See it move on the graphics card: the same cloth method as motion.Simulation (position-based
links, tethers, body capsules, air drag across the surface), written as NVIDIA Warp kernels.

Warp (Apache-2.0, github.com/NVIDIA/warp) is one of the Studio engines. With an NVIDIA card the
kernels run there; without one they can still run on the processor (used by the tests), but then
the numpy method in motion.py is used by default because it is just as quick.
"""
import numpy as np

_wp = None
_kernels = None


def warp():
    """The warp module, or None when it is not installed."""
    global _wp
    if _wp is None:
        from . import stack
        stack.enable_engines()
        import contextlib
        import io as _io
        try:
            with contextlib.redirect_stdout(_io.StringIO()), contextlib.redirect_stderr(_io.StringIO()):
                import warp as wp
                wp.config.quiet = True
                wp.init()
            _wp = wp
        except Exception:  # noqa: BLE001
            _wp = False
    return _wp or None


def has_card():
    wp = warp()
    try:
        return bool(wp and wp.is_cuda_available())
    except Exception:  # noqa: BLE001
        return False


def device_name():
    wp = warp()
    if not wp:
        return ""
    try:
        return wp.get_device("cuda:0").name if wp.is_cuda_available() else "processor (no graphics card)"
    except Exception:  # noqa: BLE001
        return ""


def _build():
    global _kernels
    if _kernels:
        return _kernels
    wp = warp()

    @wp.kernel
    def zero3(a: wp.array(dtype=wp.vec3)):
        a[wp.tid()] = wp.vec3(0.0, 0.0, 0.0)

    @wp.kernel
    def tri_normals(x: wp.array(dtype=wp.vec3), tris: wp.array(dtype=wp.int32, ndim=2),
                    vn: wp.array(dtype=wp.vec3)):
        t = wp.tid()
        a = tris[t, 0]
        b = tris[t, 1]
        c = tris[t, 2]
        fn = wp.cross(x[b] - x[a], x[c] - x[a])
        wp.atomic_add(vn, a, fn)
        wp.atomic_add(vn, b, fn)
        wp.atomic_add(vn, c, fn)

    @wp.kernel
    def integrate(x: wp.array(dtype=wp.vec3), v: wp.array(dtype=wp.vec3), vn: wp.array(dtype=wp.vec3),
                  kdrag: wp.array(dtype=float), wind: wp.vec3, dt: float, p: wp.array(dtype=wp.vec3)):
        i = wp.tid()
        n = vn[i]
        ln = wp.length(n)
        if ln > 1.0e-12:
            n = n / ln
        rel = v[i] - wind
        vnn = wp.dot(rel, n)
        vt = rel - vnn * n
        k = kdrag[i]
        a = -(k * vnn * wp.abs(vnn)) * n - 0.03 * k * wp.length(vt) * vt + wp.vec3(0.0, 0.0, -9.81)
        vv = v[i] + dt * a
        v[i] = vv
        p[i] = x[i] + vv * dt

    @wp.kernel
    def set_pins(p: wp.array(dtype=wp.vec3), pins: wp.array(dtype=wp.int32), targets: wp.array(dtype=wp.vec3)):
        k = wp.tid()
        p[pins[k]] = targets[k]

    @wp.kernel
    def solve_links(p: wp.array(dtype=wp.vec3), li: wp.array(dtype=wp.int32), lj: wp.array(dtype=wp.int32),
                    rest: wp.array(dtype=float), kk: wp.array(dtype=float), w: wp.array(dtype=float),
                    dp: wp.array(dtype=wp.vec3)):
        e = wp.tid()
        i = li[e]
        j = lj[e]
        d = p[j] - p[i]
        L = wp.max(wp.length(d), 1.0e-9)
        corr = d * ((L - rest[e]) / L * kk[e])
        wp.atomic_add(dp, i, corr * w[i])
        wp.atomic_sub(dp, j, corr * w[j])

    @wp.kernel
    def apply_dp(p: wp.array(dtype=wp.vec3), dp: wp.array(dtype=wp.vec3), cnt_inv: wp.array(dtype=float)):
        i = wp.tid()
        p[i] = p[i] + 1.5 * dp[i] * cnt_inv[i]
        dp[i] = wp.vec3(0.0, 0.0, 0.0)

    @wp.kernel
    def tether(p: wp.array(dtype=wp.vec3), tops: wp.array(dtype=wp.int32), tlen: wp.array(dtype=float)):
        i = wp.tid()
        top = p[tops[i]]
        d = p[i] - top
        L = wp.length(d)
        if L > tlen[i]:
            p[i] = top + d * (tlen[i] / L)

    @wp.kernel
    def collide(p: wp.array(dtype=wp.vec3), ca: wp.array(dtype=wp.vec3), cb: wp.array(dtype=wp.vec3),
                crad: wp.array(dtype=wp.vec4), cax: wp.array(dtype=wp.vec3), cay: wp.array(dtype=wp.vec3),
                ncaps: int, margin: float):
        i = wp.tid()
        q0 = p[i]
        for c in range(ncaps):
            a = ca[c]
            ab = cb[c] - a
            L2 = wp.max(wp.dot(ab, ab), 1.0e-9)
            u = wp.clamp(wp.dot(q0 - a, ab) / L2, 0.0, 1.0)
            r = crad[c]
            rxu = r[0] + (r[1] - r[0]) * u + margin
            ryu = r[2] + (r[3] - r[2]) * u + margin
            foot = a + u * ab
            q = q0 - foot
            qx = wp.dot(q, cax[c])
            qy = wp.dot(q, cay[c])
            qz = q - qx * cax[c] - qy * cay[c]
            e = wp.sqrt((qx / rxu) * (qx / rxu) + (qy / ryu) * (qy / ryu) +
                        wp.length_sq(qz) / (wp.min(rxu, ryu) * wp.min(rxu, ryu)))
            if e < 1.0:
                q0 = foot + q * (1.0 / wp.max(e, 1.0e-6))
        if q0[2] < 0.0:
            q0 = wp.vec3(q0[0], q0[1], 0.0)
        p[i] = q0

    @wp.kernel
    def floor(p: wp.array(dtype=wp.vec3)):
        i = wp.tid()
        q = p[i]
        if q[2] < 0.0:
            p[i] = wp.vec3(q[0], q[1], 0.0)

    @wp.kernel
    def finish(x: wp.array(dtype=wp.vec3), v: wp.array(dtype=wp.vec3), p: wp.array(dtype=wp.vec3), dt: float):
        i = wp.tid()
        v[i] = (p[i] - x[i]) / dt * 0.998
        x[i] = p[i]

    _kernels = dict(zero3=zero3, tri_normals=tri_normals, integrate=integrate, set_pins=set_pins,
                    solve_links=solve_links, apply_dp=apply_dp, tether=tether, collide=collide, floor=floor,
                    finish=finish)
    return _kernels


MAX_CAPS = 24


class WarpCloth:
    """Holds a Cloth's arrays on the device and runs one frame of substeps."""

    def __init__(self, cloth, device=None):
        wp = warp()
        if not wp:
            raise RuntimeError("NVIDIA Warp is not installed (Studio engines).")
        self.wp, self.K = wp, _build()
        self.dev = device or ("cuda:0" if has_card() else "cpu")
        c = cloth
        self.N = len(c.x)
        f32 = np.float32
        w = c.inv.astype(f32)
        i, j = c.links[:, 0], c.links[:, 1]
        wsum = w[i] + w[j]
        kk = np.where(wsum > 0, c.stiff / np.where(wsum > 0, wsum, 1.0), 0.0).astype(f32)
        cnt = np.bincount(i, minlength=self.N) + np.bincount(j, minlength=self.N)
        A = lambda a, dt=float: wp.array(a, dtype=dt, device=self.dev)  # noqa: E731
        self.x = A(c.x.astype(f32), wp.vec3)
        self.v = A(c.v.astype(f32), wp.vec3)
        self.p = wp.zeros(self.N, dtype=wp.vec3, device=self.dev)
        self.dp = wp.zeros(self.N, dtype=wp.vec3, device=self.dev)
        self.vn = wp.zeros(self.N, dtype=wp.vec3, device=self.dev)
        self.kdrag = A((0.6 * c.area / c.mass).astype(f32))
        self.w = A(w)
        self.li, self.lj = A(i.astype(np.int32), wp.int32), A(j.astype(np.int32), wp.int32)
        self.rest, self.kk = A(c.rest.astype(f32)), A(kk)
        self.cnt_inv = A((1.0 / np.maximum(cnt, 1)).astype(f32))
        self.tris = wp.array(c.tris.astype(np.int32), dtype=wp.int32, ndim=2, device=self.dev)
        self.pins = A(c.pins.astype(np.int32), wp.int32)
        self.targets = wp.zeros(len(c.pins), dtype=wp.vec3, device=self.dev)
        self.tlen = A(c.tether_len.astype(f32)) if c.tether_len is not None else None
        self.tops = A(c.tops().astype(np.int32), wp.int32)
        z = np.zeros((MAX_CAPS, 3), f32)
        self.ca, self.cb, self.cax, self.cay = (A(z, wp.vec3) for _ in range(4))
        self.crad = A(np.zeros((MAX_CAPS, 4), f32), wp.vec4)
        self.ncaps = 0

    def set_caps(self, caps):
        caps = caps[:MAX_CAPS]
        self.ncaps = len(caps)
        if not caps:
            return
        f32 = np.float32
        pad = lambda rows, k: np.vstack([np.array(rows, f32).reshape(len(rows), k),  # noqa: E731
                                         np.zeros((MAX_CAPS - len(rows), k), f32)])
        self.ca.assign(pad([c[0] for c in caps], 3))
        self.cb.assign(pad([c[1] for c in caps], 3))
        self.crad.assign(pad([(c[2][0], c[2][1], c[3][0], c[3][1]) for c in caps], 4))
        self.cax.assign(pad([c[4] for c in caps], 3))
        self.cay.assign(pad([c[5] for c in caps], 3))

    def substep(self, dt, wind, targets, iters):
        wp, K, dev, N = self.wp, self.K, self.dev, self.N
        wp.launch(K["zero3"], N, inputs=[self.vn], device=dev)
        wp.launch(K["tri_normals"], self.tris.shape[0], inputs=[self.x, self.tris, self.vn], device=dev)
        wp.launch(K["integrate"], N, inputs=[self.x, self.v, self.vn, self.kdrag, wp.vec3(*map(float, wind)),
                                             float(dt), self.p], device=dev)
        self.targets.assign(np.asarray(targets, np.float32))
        npins = len(targets)
        if npins:
            wp.launch(K["set_pins"], npins, inputs=[self.p, self.pins, self.targets], device=dev)
        for it in range(iters):
            wp.launch(K["solve_links"], self.li.shape[0], inputs=[self.p, self.li, self.lj, self.rest, self.kk,
                                                                  self.w, self.dp], device=dev)
            wp.launch(K["apply_dp"], N, inputs=[self.p, self.dp, self.cnt_inv], device=dev)
            if self.tlen is not None:
                wp.launch(K["tether"], N, inputs=[self.p, self.tops, self.tlen], device=dev)
            if self.ncaps and (it % 2 == 1 or it == iters - 1):
                wp.launch(K["collide"], N, inputs=[self.p, self.ca, self.cb, self.crad, self.cax, self.cay,
                                                   self.ncaps, 0.004], device=dev)
            else:
                wp.launch(K["floor"], N, inputs=[self.p], device=dev)
            if npins:
                wp.launch(K["set_pins"], npins, inputs=[self.p, self.pins, self.targets], device=dev)
        wp.launch(K["finish"], N, inputs=[self.x, self.v, self.p, float(dt)], device=dev)

    def read(self):
        return self.x.numpy().astype(float), self.v.numpy().astype(float)
