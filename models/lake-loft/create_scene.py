"""Build 松湾湖居 in Blender 5.1. Pass -- render to also write the camera views."""

import bpy
from math import cos, sin, pi, atan2, sqrt, exp, ceil, hypot
from mathutils import Vector as V, noise
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.name = "松湾湖居 · Pinewater"
sc.unit_settings.system = "METRIC"
rng = random.Random(4821)
U, pick = rng.uniform, rng.choice
X, Y, Z = V((1, 0, 0)), V((0, 1, 0)), V((0, 0, 1))
tau = 2 * pi


def sat(a):
    return min(max(a, 0), 1)


def ease(a):
    a = sat(a)
    return a * a * (3 - 2 * a)


def pol(a):
    return V((cos(a), sin(a), 0))


def jitter():
    return pol(U(0, tau))


def N(x, y, s=3.42):
    return noise.noise((x, y, s), noise_basis="PERLIN_NEW")


def collection(name):
    c = bpy.data.collections.new(name)
    sc.collection.children.link(c)
    return c


shell, glazing, roof, rooms, loft, veranda, pier, gear, garden, trees, lake, woods, alps, studio = [
    collection("%02d  %s" % (i + 1, n))
    for i, n in enumerate(
        [
            "雪松木屋 · 外墙与梁架",
            "落地窗与窗框",
            "折板屋顶与老虎窗",
            "起居室与楼梯",
            "阁楼卧室与阳台",
            "环廊与台阶",
            "湖边钓鱼台",
            "钓具与独木舟",
            "草坡与石径",
            "岸边大树与灌丛",
            "湖水与浅滩",
            "山麓森林",
            "远山与积雪",
            "相机与灯光",
        ]
    )
]


def obj(name, data, col):
    o = bpy.data.objects.new(name, data)
    col.objects.link(o)
    return o


def rgb(h):
    vals = (int(h[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


def put(m, src, dst):
    if isinstance(src, bpy.types.NodeSocket):
        m.node_tree.links.new(src, dst)
    else:
        dst.default_value = src


def node(m, t, *inputs):
    b = m.node_tree.nodes.new("ShaderNode" + t)
    for i, a in enumerate(inputs):
        put(m, a, b.inputs[i])
    return b


def bs(m):
    return m.node_tree.nodes["Principled BSDF"]


def mat(name, h, rough=0.72, metal=0, glow=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb(h), 1)
    p = bs(m)
    for key, v in [
        ("Base Color", m.diffuse_color),
        ("Roughness", rough),
        ("Metallic", metal),
        ("Emission Color", m.diffuse_color),
        ("Emission Strength", glow),
    ]:
        put(m, v, p.inputs[key])
    return m


def op(m, mode, *values, clamp=False):
    n = node(m, "Math", *values)
    n.operation = mode
    n.use_clamp = clamp
    return n.outputs[0]


def mix(m, f, a, b):
    return node(m, "MixRGB", f, a, b).outputs[0]


def ramp(m, v, steps):
    r = node(m, "ValToRGB", v)
    for i, (pos, col) in enumerate(steps):
        e = r.color_ramp.elements[i] if i < 2 else r.color_ramp.elements.new(pos)
        e.position = pos
        e.color = (*rgb(col), 1)
    return r.outputs[0]


def tex(m, scale, detail=3, stretch=None, vec=None, rough=0.57):
    if vec is None:
        vec = node(m, "TexCoord").outputs["Object"]
    if stretch:
        s = node(m, "VectorMath", vec, stretch)
        s.operation = "MULTIPLY"
        vec = s.outputs[0]
    n = node(m, "TexNoise", vec)
    for k, x in zip(("Scale", "Detail", "Roughness"), (scale, detail, rough)):
        n.inputs[k].default_value = x
    return n.outputs["Fac"]


def bump(m, t, d, strength=0.3):
    n = node(m, "Bump")
    for k, x in zip(("Height", "Distance", "Strength"), (t, d, strength)):
        put(m, x, n.inputs[k])
    put(m, n.outputs[0], bs(m).inputs["Normal"])


def grain(name, a, b, stretch=None, scale=3, rough=0.72, d=0.025):
    m = mat(name, a, rough)
    t = tex(m, scale, 4, stretch)
    put(m, ramp(m, t, [(0.21, a), (0.79, b)]), bs(m).inputs["Base Color"])
    if d:
        bump(m, t, d)
    return m


def timber(name, a, b, axis, aged=False):
    """Growth bands distorted by knots, finer fibres, and uneven oil absorption."""
    m = mat(name, a, 0.56)
    stretch = {"X": (0.32, 6, 5), "Y": (5, 0.32, 6), "Z": (6, 5, 0.32)}[axis]
    coord = node(m, "TexCoord").outputs["Object"]
    warp = node(m, "TexNoise", coord)
    warp.inputs["Scale"].default_value = 1.62
    warp.inputs["Detail"].default_value = 3.0
    offset = node(m, "VectorMath", warp.outputs["Color"])
    offset.operation = "SCALE"
    offset.inputs["Scale"].default_value = 0.052
    uv = node(m, "VectorMath", coord, offset.outputs[0]).outputs[0]
    wide = tex(m, 1.38, 3, stretch, uv)
    fibres = tex(m, 14, 3, stretch, uv)
    rings = op(m, "SINE", op(m, "MULTIPLY", wide, 64))
    t = op(m, "ADD", wide, op(m, "MULTIPLY", rings, 0.042))
    t = op(m, "ADD", t, op(m, "MULTIPLY", op(m, "SUBTRACT", fibres, 0.5), 0.68))
    wood = ramp(m, t, [(0.167, a), (0.79, b)])
    wear = tex(m, 0.8, 4, stretch)
    wash = op(m, "MULTIPLY", wear, 0.42 if aged else 0.11)
    put(m, mix(m, wash, wood, (*rgb("b5aea0" if aged else "ac956f"), 1)), bs(m).inputs["Base Color"])
    put(m, op(m, "ADD", 0.37 if aged else 0.26, op(m, "MULTIPLY", wear, 0.54)), bs(m).inputs["Roughness"])
    bump(m, op(m, "ADD", fibres, op(m, "MULTIPLY", rings, 0.08)), 0.0048 if aged else 0.0028, 0.25)
    return m


def gneiss(name, a, b):
    m = mat(name, a, 0.84)
    broad = tex(m, 2.9, 5, (1.12, 1, 2.33))
    crystalline = tex(m, 51, 4, rough=0.65)
    fracture = tex(m, 11, 3, (0.81, 1.02, 2.45))
    grain = op(m, "ADD", broad, op(m, "MULTIPLY", op(m, "SUBTRACT", crystalline, 0.5), 0.9))
    albedo = ramp(m, grain, [(0.214, a), (0.75, b)])
    vein = op(m, "ABSOLUTE", op(m, "SUBTRACT", fracture, 0.49))
    vein = op(m, "SUBTRACT", 0.28, op(m, "MULTIPLY", vein, 12), clamp=True)
    put(m, mix(m, vein, albedo, (*rgb("d7d3bd"), 1)), bs(m).inputs["Base Color"])
    bump(m, op(m, "ADD", fracture, op(m, "MULTIPLY", crystalline, 0.39)), 0.037, 0.58)
    return m


def air(m, distance):
    # A little more moist air in the valley, less on the exposed ridges.
    f = op(m, "DIVIDE", node(m, "CameraData").outputs["View Distance"], distance)
    z = node(m, "SeparateXYZ", node(m, "NewGeometry").outputs["Position"]).outputs[2]
    altitude = op(m, "DIVIDE", z, 96, clamp=True)
    f = op(m, "MULTIPLY", f, op(m, "SUBTRACT", 1.02, op(m, "MULTIPLY", altitude, 0.38)))
    f = op(m, "SUBTRACT", 1, op(m, "POWER", 0.368, f), clamp=True)
    sky = node(m, "Emission", (0.40, 0.595, 0.79, 1), 1.0)
    put(
        m,
        node(m, "MixShader", f, bs(m).outputs[0], sky.outputs[0]).outputs[0],
        m.node_tree.nodes["Material Output"].inputs["Surface"],
    )
    return m


def distribute_nodes(tree):
    levels = {}

    def branch(b, i):
        if b in levels and levels[b] >= i:
            return
        levels[b] = i
        for inp in b.inputs:
            for link in inp.links:
                branch(link.from_node, i + 1)

    for b in tree.nodes:
        if b.type.startswith("OUTPUT"):
            branch(b, 0)
    heights = {}
    for b, i in sorted(levels.items(), key=lambda p: -p[1]):
        b.location = (410 - i * 290, heights.get(i, 300))
        heights[i] = b.location.y - {"BSDF_PRINCIPLED": 760, "TEX_NOISE": 530, "VALTORGB": 330}.get(
            b.type, 305
        )


# Component meshes keep the house, dock, furniture and vegetation independently editable.
class Geo:
    def __init__(self):
        self.v = []
        self.f = []
        self.idx = []
        self.mats = {}

    def add(self, vs, fs, m):
        k = len(self.v)
        self.v.extend(vs)
        self.f.extend(tuple(j + k for j in f) for f in fs)
        self.idx.extend([self.mats.setdefault(m, len(self.mats))] * len(fs))

    def face(self, v, m):
        self.add(v, [tuple(range(len(v)))], m)

    def box(self, c, size, m, axes=(X, Y, Z)):
        c = V(c)
        x, y, z = [v * (d * 0.5) for v, d in zip(axes, size)]
        self.add(
            [
                c - x - y - z,
                c + x - y - z,
                c + x + y - z,
                c - x + y - z,
                c - x - y + z,
                c + x - y + z,
                c + x + y + z,
                c - x + y + z,
            ],
            [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
            m,
        )

    def bar(self, a, b, w, h, m, guide=Z):
        a, b = V(a), V(b)
        d = (b - a).normalized()
        n = (guide if abs(d.dot(guide)) < 0.999 else X).cross(d).normalized()
        self.box((a + b) / 2, ((b - a).length, w, h), m, (d, n, d.cross(n)))

    def tube(self, a, b, r, t, m, n=10, cap=True):
        a, b = V(a), V(b)
        d = (b - a).normalized()
        u = d.cross(Z if abs(d.z) < 0.94 else X).normalized()
        v = d.cross(u)
        dirs = [u * cos(i * tau / n) + v * sin(i * tau / n) for i in range(n)]
        f = [(i, (i + 1) % n, (i + 1) % n + n, i + n) for i in range(n)]
        if cap:
            f += [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
        self.add([a + q * r for q in dirs] + [b + q * t for q in dirs], f, m)

    def stem(self, ps, r0, r1, m, n=7):
        v = []
        f = []
        ref = X if abs((ps[-1] - ps[0]).normalized().x) < 0.88 else Y
        for j, p in enumerate(ps):
            d = (ps[min(len(ps) - 1, j + 1)] - ps[max(0, j - 1)]).normalized()
            a = d.cross(ref).normalized()
            b = d.cross(a)
            r = r0 + (r1 - r0) * j / (len(ps) - 1)
            for i in range(n):
                v.append(p + (a * cos(i * tau / n) + b * sin(i * tau / n)) * r * (1 + 0.042 * sin(17 * i)))
                k = j * n + i
                next_idx = j * n + (i + 1) % n
                if j:
                    f.append((k - n, next_idx - n, next_idx, k))
        self.add(v, f, m)

    def mesh(self, name, smooth=False):
        me = bpy.data.meshes.new(name)
        me.from_pydata(self.v, [], self.f)
        for m in self.mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", self.idx)
        if smooth:
            me.polygons.foreach_set("use_smooth", [True] * len(self.f))
        me.update()
        return me

    def finish(self, name, col, bevel=0, smooth=False, origin=None):
        if origin is not None:
            self.v = [V(v) - V(origin) for v in self.v]
        o = obj(name, self.mesh(name, smooth), col)
        if origin is not None:
            o.location = origin
        if bevel:
            b = o.modifiers.new("圆角", "BEVEL")
            b.width = bevel
            b.segments = 2
            b.harden_normals = True
        return o


def place(col, me, pos, scale=1, angle=0):
    o = obj(me.name, me, col)
    o.location = pos
    o.rotation_euler.z = angle
    o.scale = (scale,) * 3 if isinstance(scale, (float, int)) else scale
    return o


def light(name, k, loc, color, power, r):
    data = bpy.data.lights.new(name, k)
    o = obj(name, data, studio)
    o.location = loc
    data.energy = power
    data.color = color
    if k == "SUN":
        data.angle = r
    elif k == "AREA":
        data.shape = "DISK"
        data.size = r
    else:
        data.shadow_soft_size = r
        # Only the lamp geometry should appear in the glazing, not the fill-light sphere.
        o.visible_glossy = False
    return o


def camera(name, loc, aim, lens, shift=0):
    d = bpy.data.cameras.new(name)
    o = obj(name, d, studio)
    o.location = loc
    d.lens = lens
    d.clip_end = 4500
    d.clip_start = 0.075
    d.shift_y = shift
    o.rotation_euler = (V(aim) - V(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


cameras = [
    camera("01 · 湖湾全景", (30, -15, 10.4), (-1, -8.7, 6.3), 23.5, 0.049),
    camera("02 · 雪松木屋", (19, -16, 5.2), (0, 1.3, 5.4), 37),
    camera("03 · 钓鱼台", (6.5, -15.0, 3.16), (-0.45, -22.2, 1.65), 25, 0.055),
    camera("04 · 水上回望", (-3.1, -44, 6.35), (0, -8, 3.7), 35),
    camera("05 · 阁楼卧室", (4.98, 5.56, 6.85), (1.40, 2.76, 6.50), 22),
    camera("06 · 岸线俯瞰", (14, -10.3, 47), (0, -8, 0), 29),
]
sc.camera = cameras[0]
sun = light("阳光 · 湖面侧光", "SUN", (16, -22, 29), (1, 0.887, 0.712), 5.5, 0.049)
sun.rotation_euler = V((-0.52, 0.87, -0.74)).to_track_quat("-Z", "Y").to_euler()


def sky():
    m = bpy.data.worlds.new("晴空 · 卷云")
    sc.world = m
    # Direction-dependent sky and stretched, wispy, high clouds.
    d = node(m, "TexCoord").outputs["Generated"]
    z = node(m, "SeparateXYZ", d).outputs[2]
    t = op(m, "MULTIPLY", z, 2.05)
    base = ramp(m, t, [(0, "fff0d9"), (0.17, "a8cce2"), (0.5, "5896cb"), (1, "28649f")])
    div = op(m, "MAXIMUM", z, 0.065)
    v = node(m, "VectorMath", d)
    v.operation = "SCALE"
    put(m, op(m, "DIVIDE", 1, div), v.inputs["Scale"])
    cloud = tex(m, 0.79, 6, (0.66, 1.35, 1), v.outputs[0], 0.56)
    mask = op(m, "MULTIPLY", op(m, "SUBTRACT", cloud, 0.508), 6.6, clamp=True)
    mask = op(m, "MULTIPLY", mask, op(m, "MULTIPLY", z, 6, clamp=True))
    color = mix(m, mask, base, (1, 0.95, 0.87, 1))
    bg = m.node_tree.nodes["Background"]
    # Skylight for shaded objects can be adjusted independently of visible cloud brightness.
    bg.inputs[0].default_value = (0.62, 0.795, 1, 1)
    bg.inputs[1].default_value = 1.26
    path = node(m, "LightPath")
    seen = op(m, "MAXIMUM", path.outputs["Is Camera Ray"], path.outputs["Is Glossy Ray"])
    mixbg = node(m, "MixShader", seen, bg.outputs[0], node(m, "Background", color, 0.96).outputs[0])
    put(m, mixbg.outputs[0], m.node_tree.nodes["World Output"].inputs[0])
    distribute_nodes(m.node_tree)


sky()
sc.render.engine = "CYCLES"
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.cycles.diffuse_bounces = 2
sc.cycles.glossy_bounces = 3
sc.cycles.transparent_max_bounces = 12
sc.cycles.sample_clamp_indirect = 4
sc.render.resolution_x = 1920
sc.render.resolution_y = 1152
sc.render.resolution_percentage = 100
sc.render.image_settings.file_format = "PNG"
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
sc.view_settings.exposure = 1.0
sc.view_settings.gamma = 1.035


# Heights are relative to the still lake. y=0 is the outside of the lake facade.
def shore(x):
    u = max(0, abs(x) - 7)
    return -20 + 0.55 * u**1.43 + 0.52 * ease(u / 5) * sin(x * 1.6) + 0.28 * sin(x * 3.42) * ease(u / 3)


def ground(x, y):
    d = y - shore(x)
    far = ease((max(abs(x) - 7, y - 10) - 2) / 14)
    h = 0.34 * min(1, d / 1.65) + 1.12 * ease((d - 1) / 17) + 0.115 * min(0, d)
    h += 0.13 * ease(d / 1.8) * (N(x * 0.37, y * 0.37) + 0.32 * N(1.5 * x, 1.5 * y))
    return h + far * ease(d / 6) * (0.6 + 0.12 * max(0, y) + 0.066 * abs(x) + 1.8 * N(x * 0.072, y * 0.063))


def grid(g, vs, w, h, m):
    g.add(vs, [(i, i + 1, i + w + 1, i + w) for j in range(h - 1) for i in range(j * w, j * w + w - 1)], m)


def landscape():
    shoremat = grain("浅滩 · 砂砾", "655144", "ccb58d", None, 5, 0.8, 0.065)
    grass = grain("草甸 · 青苔", "2b3823", "838345", None, 1.31, 0.93, 0.13)
    g = Geo()
    xs = [i * 0.2 for i in range(-247, 248)]
    ds = [i * 0.18 for i in range(-20, 202)] + [36.36 + 0.78 * i for i in range(172)]
    vs = []
    for d in ds:
        for x in xs:
            y = shore(x) + d
            vs.append((x, y, ground(x, y)))
    # Keep the peninsula joined at the wet sand line.
    grid(g, vs, len(xs), len(ds), grass)
    g.mats[shoremat] = 1
    for i, f in enumerate(g.f):
        x, y, z = vs[f[0]]
        if z < 0.32 + 0.22 * N(x * 0.49, y * 0.52):
            g.idx[i] = 1
    g.finish("岬角 · 草坡与砂岸", garden, smooth=True)
    m = mat("松石湖 · 风纹", "135762", 0.063)
    p = bs(m)
    p.inputs["IOR"].default_value = 1.333
    # Intersecting ripples and patches of lighter wind. Shallows stay fixed to the shore.
    wind = tex(m, 0.074, 3, (0.6, 1.3, 1))
    ripples = tex(m, 3.4, 2, (0.54, 2.32, 1))
    chop = tex(m, 0.63, 3, (1.25, 2.72, 1))
    wind_strength = op(m, "MULTIPLY", 2.2, op(m, "SUBTRACT", wind, 0.29), clamp=True)
    amplitude = op(m, "ADD", 0.28, wind_strength)
    wave = op(m, "ADD", op(m, "MULTIPLY", ripples, 0.53), chop)
    bump(m, op(m, "MULTIPLY", wave, amplitude), 0.059, 0.52)
    vec = node(m, "SeparateXYZ", node(m, "NewGeometry").outputs["Position"])
    dx = op(m, "MAXIMUM", op(m, "SUBTRACT", op(m, "ABSOLUTE", vec.outputs[0]), 7), 0)
    dy = op(m, "MULTIPLY", op(m, "POWER", dx, 1.43), 0.55)
    depth = op(m, "SUBTRACT", dy, op(m, "ADD", vec.outputs[1], 20))
    fac = op(m, "DIVIDE", op(m, "ADD", depth, op(m, "MULTIPLY", wind, 2)), 17)
    put(
        m,
        ramp(m, fac, [(0, "495d4e"), (0.16, "294b45"), (0.47, "14363b"), (1, "112836")]),
        p.inputs["Base Color"],
    )
    shallow = op(m, "SUBTRACT", 1, op(m, "DIVIDE", depth, 3.24), clamp=True)
    put(m, op(m, "MULTIPLY", shallow, 0.82), p.inputs["Transmission Weight"])
    sc.cycles.transmission_bounces = 4
    g = Geo()
    g.face([(-780, -810, 0), (780, -810, 0), (780, 700, 0), (-780, 700, 0)], m)
    g.finish("湖面 · 水位 0.00 m", lake)


def mountain_mat():
    m = mat("花岗岩 · 雪线", "838688", 0.91)
    pos = node(m, "NewGeometry")
    z = node(m, "SeparateXYZ", pos.outputs["Position"]).outputs[2]
    nz = node(m, "SeparateXYZ", pos.outputs["Normal"]).outputs[2]
    t = tex(m, 0.19, 6, (1.14, 1.19, 0.75), rough=0.63)
    base = ramp(m, t, [(0.30, "242e3b"), (0.5, "535457"), (0.72, "938879")])
    t2 = tex(m, 0.047, 5)
    snow = op(m, "ADD", op(m, "DIVIDE", z, 246), op(m, "MULTIPLY", nz, 0.83))
    snow = op(m, "ADD", snow, op(m, "MULTIPLY", t2, 0.92))
    snow = op(m, "ADD", snow, op(m, "MULTIPLY", t, 0.58))
    snow = op(m, "MULTIPLY", op(m, "SUBTRACT", snow, 2.10), 14, clamp=True)
    put(m, mix(m, snow, base, (0.69, 0.75, 0.82, 1)), bs(m).inputs["Base Color"])
    bump(m, t, 1.35, 0.74)
    return air(m, 1890)


def ridge(a, layer):
    return (
        1
        + 0.158 * sin(5 * a + layer * 5)
        + 0.09 * cos(9 * a + 1)
        + 0.05 * sin(13 * a - 0.3)
        + 0.026 * sin(24 * a)
    )


def ringpos(a, r):
    return V((r * cos(a), r * sin(a) - 73, 0))


def foothill(a, t):
    q = ringpos(a, 255 * ridge(a, 0) + t)
    q.z = -2 + min(1, max(0, t / 56)) * (
        24 + 12 * cos(a * 7) + 13 * sin(a * 11) + 19 * N(q.x * 0.024, q.y * 0.024)
    )
    q.z += (
        max(0, t) * (0.15 + 0.10 * sin(6 * a))
        + 5 * N(q.x * 0.044, q.y * 0.044)
        + 1.7 * N(q.x * 0.131, q.y * 0.131)
    )
    return q


def mountains():
    g = Geo()
    m = air(grain("松林下的岩岸", "1b3028", "475138", None, 0.24, d=0.45), 1410)
    grid(g, [foothill(-tau * i / 640, t) for t in range(-18, 264, 3) for i in range(641)], 641, 94, m)
    g.finish("对岸 · 林下山坡", woods, smooth=True)
    stone = mountain_mat()
    for layer in (1, 2):
        vs = []
        g = Geo()
        steps = 1488 if layer == 1 else 1736
        rows = 154
        for j in range(rows):
            t = (j - 88) / 88
            for i in range(steps + 1):
                a = -tau * i / steps
                r = 610 if layer == 1 else 1040
                q = ringpos(a, r * (ridge(a, layer) * 0.53 + 0.47 + t * 0.39))
                u = q.x / (r * 0.165)
                v = q.y / (r * 0.165)
                # Warped, ridged fractal with successively finer rock spurs.
                u += 0.26 * N(u * 0.85, v * 0.85, 1.88)
                v += 0.25 * N(u * 0.85, v * 0.85, 5.07)
                val = 0
                weight = 1
                for k in range(6):
                    s = 1 - abs(N(u, v, layer * 9.33))
                    val += weight * (s * s - 0.52)
                    weight *= 0.54
                    u *= 2.13
                    v *= 2.13
                h = (
                    0.125
                    + 0.045 * sin(5 * a + layer * 6)
                    + 0.032 * sin(13 * a - layer * 1.7)
                    + 0.022 * cos(21 * a)
                )
                h += 0.103 * (layer - 1)
                q.z = 0.70 * r * (h * (1 - abs(t) * 1.34) + 0.094 * val * (1 - 0.45 * abs(t)))
                vs.append(q)
        grid(g, vs, steps + 1, rows, stone)
        g.finish("积雪主峰" if layer == 2 else "群山 · 岩脊", alps, smooth=True)


print("Lake and surrounding ranges", flush=True)
landscape()
mountains()
# Cedar joinery, split gneiss, bronze frames and low-reflection glazing.
rng.seed(83)
oak = timber("梁架 · 蜂蜜色花旗松", "623a23", "c89765", "X")
oakZ = timber("立柱 · 落叶松", "65422b", "c18f60", "Z")
siding = [
    timber("外墙 · 烘烤雪松 %d" % i, a, b, "Z")
    for i, (a, b) in enumerate(
        [("503422", "a57a4f"), ("4c3626", "b58558"), ("643d23", "c3986a"), ("463123", "946c48")]
    )
]
flooring = [
    timber("地板 · 柚木 %d" % i, a, b, "X")
    for i, (a, b) in enumerate([("624632", "b89065"), ("735139", "c59b70"), ("624932", "b68d64")])
]
shadow = mat("板缝", "271c17")
black = mat("石墨灰 · 金属", "242a2b", 0.36, 0.52)
zinc = grain("钛锌板 · 靛灰", "1d2329", "454d52", (3, 0.42, 0.52), 1.85, 0.375, 0.003)
bs(zinc).inputs["Metallic"].default_value = 0.56
put(
    zinc,
    op(zinc, "ADD", 0.22, op(zinc, "MULTIPLY", tex(zinc, 0.56, 4, (2.3, 0.32, 0.32)), 0.48)),
    bs(zinc).inputs["Roughness"],
)
zedge = mat("立边咬合 · 金属", "303b41", 0.39, 0.39)
linen = grain("亚麻帘", "bc985f", "ffeac2", None, 14, d=0.004)
wool = mat("羊毛布 · 奶油白", "ebd5ae")
moss = mat("橄榄绿软垫", "67704b")
clay = grain("赤陶", "733921", "bc8057", (1, 1, 3.6), 8, d=0.011)
brass = mat("古铜", "c28b4d", 0.32, 0.74)
lamp = mat("磨砂灯罩 · 琥珀", "ffdfa7", 0.43, 0, 1.42)
plaster = grain("白垩灰泥", "c6bca9", "f4ede2", None, 5, d=0.007)
stone = [
    gneiss("片麻岩 %d" % i, a, b)
    for i, (a, b) in enumerate(
        [
            ("2e302f", "857968"),
            ("3e3935", "958977"),
            ("3e3d3a", "796f64"),
            ("393a37", "7d7d77"),
            ("46403a", "a29989"),
        ]
    )
]
mortar = mat("深色灰浆", "453e36")
glass = mat("湖景窗 · 淡茶色", "608381", 0.034)
tr = node(glass, "BsdfTransparent", (0.93, 0.949, 0.952, 1))
fr = node(glass, "Fresnel", 1.515)
bs(glass).inputs["Metallic"].default_value = 1
bs(glass).inputs["Base Color"].default_value = (0.78, 0.89, 0.9, 1)
blend = op(glass, "ADD", fr.outputs[0], 0.118, clamp=True)
put(
    glass,
    node(glass, "MixShader", blend, tr.outputs[0], bs(glass).outputs[0]).outputs[0],
    glass.node_tree.nodes["Material Output"].inputs[0],
)
FF = 2.10
UP = FF + 3.22
RIDGE = FF + 7.65
EAVE = RIDGE - 3.6


def boards(g, x1, x2, y1, y2, z, w, th, mats):
    n = ceil((y2 - y1) / w)
    step = (y2 - y1) / n
    for i in range(n):
        g.box(((x1 + x2) * 0.5, y1 + (i + 0.5) * step, z - th / 2), (x2 - x1, step - 0.007, th), pick(mats))


def masonry(g, c, w, d, z0, z1, n):
    g.box((*c, (z0 + z1) / 2), (w - 0.095, d - 0.095, z1 - z0), mortar)
    h = (z1 - z0) / n
    for k in range(n):
        for side in (-1, 1):
            for a, length, offset in [(X, w, d), (Y, d - 0.22, w)]:
                v = (Y if a == X else X) * side
                t = -length / 2
                while t < length / 2 - 0.01:
                    b = min(length / 2, t + U(0.22, 0.62))
                    if length / 2 - b < 0.17:
                        b = length / 2
                    p = (
                        V((*c, z0 + (k + 0.5) * h))
                        + a * (t + b) / 2
                        + v * (offset / 2 - 0.045 + U(-0.016, 0.016))
                    )
                    g.box(p, (b - t - 0.012, 0.115, h - 0.014), pick(stone), (a, Z.cross(a), Z))
                    t = b


def window(g, x, y, u, w, lo, hi, n, transom=0):
    p = V((x, y, lo))
    v = Z.cross(u)
    for i in range(n + 1):
        g.box(p + u * w * i / n + Z * (hi - lo) / 2, (0.077, 0.135, hi - lo), black, (u, v, Z))
    for h in [lo, hi, transom] if transom else [lo, hi]:
        g.box(p + u * (w / 2) + Z * (h - lo), (w, 0.135, 0.084), black, (u, v, Z))
    g.face([p, p + u * w, p + u * w + Z * (hi - lo), p + Z * (hi - lo)], glass)


def panel(g, x, y, u, w, z, h):
    p = V((x, y, z))
    v = Z.cross(u)
    g.box(p + u * w / 2 + Z * h / 2 + v * 0.091, (w, 0.13, h), shadow, (u, v, Z))
    n = ceil(w / 0.161)
    for i in range(n):
        g.box(
            p + u * w * (i + 0.5) / n + Z * h / 2 + v * 0.02,
            (w / n - 0.009, 0.04, h),
            pick(siding),
            (u, v, Z),
        )


def curtain(g, base, u, w, h):
    p = V(base)
    v = Z.cross(u)
    vs = []
    for t in [0, 0.24, 0.75, 1]:
        for i in range(61):
            vs.append(
                p
                + u * (w * i / 60) * (1 - 0.22 * t)
                + Z * h * t
                + v * (0.079 * sin(i * 0.57 + t) + 0.016 * cos(i * 0.31))
            )
    grid(g, vs, 61, 4, linen)


def rail(g, a, b, h=1.01):
    a, b = V(a), V(b)
    L = (a - b).length
    for z in [0.105, h - 0.055]:
        g.bar(a + Z * z, b + Z * z, 0.036, 0.042, black)
    g.bar(a + Z * h, b + Z * h, 0.084, 0.061, oak)
    n = ceil(L / 1.52)
    for i in range(n + 1):
        p = a.lerp(b, i / n)
        g.box(p + Z * h / 2, (0.055, 0.055, h), black)
    n = ceil(L / 0.128)
    for i in range(1, n):
        p = a.lerp(b, i / n)
        g.box(p + Z * h / 2, (0.016, 0.016, h - 0.16), black)


def house():
    g = Geo()
    masonry(g, (0, 4), 10.74, 7.93, 0.99, FF - 0.07, 6)
    boards(g, -5.4, 5.4, 0, 8, FF, 0.205, 0.086, flooring)
    g.finish("石砌基座与室内地板", shell, 0.006)
    g = Geo()
    w = Geo()
    # Lake facade with three banks of full-height opening lights.
    for a, b in [(-5.4, -4.92), (-3.38, -1.65), (1.23, 1.52), (4.86, 5.4)]:
        panel(g, a, 0, X, b - a, FF, 3.1)
    for a, b, n in [(-4.92, -3.38, 2), (-1.65, 1.23, 3), (1.52, 4.86, 3)]:
        window(w, a, 0.085, X, b - a, FF + 0.025, UP - 0.194, n, FF + 2.37)
        curtain(w, (a + 0.02, 0.235, FF + 0.038), X, 0.4, 2.82)
        curtain(w, (b - 0.02, 0.235, FF + 0.038), -X, 0.39, 2.82)
        x = a + (b - a) / n
        w.bar((x, -0.025, FF + 0.78), (x, -0.025, FF + 1.35), 0.033, 0.036, brass)
        for h in [FF + 0.78, FF + 1.35]:
            w.bar((x, -0.025, h), (x, 0.042, h), 0.033, 0.036, brass)
    panel(g, -5.4, 0, X, 10.8, UP - 0.194, EAVE - UP + 0.194)
    panel(g, 5.4, 8, -X, 10.8, FF, EAVE - FF)
    panel(g, -5.4, 8, -Y, 8, FF, EAVE - FF)
    for i in range(50):
        y = (i + 0.5) * 0.16
        h = 0.9 * min(y, 8 - y)
        g.box((-5.32, y, EAVE + h * 0.5), (0.15, 0.157, h), pick(siding))
    # The eastern double-height glass end is split at the real attic floor.
    for y in [0, 7.54]:
        panel(g, 5.4, y, Y, 0.46, FF, 3.08)
    window(w, 5.33, 0.46, Y, 7.08, FF + 0.025, UP - 0.19, 6, FF + 2.37)
    for i in [0, 1, 3, 5]:
        curtain(w, (5.11, 0.49 + 1.18 * i, FF + 0.04), Y, 0.53, 2.82)
    for y in [0, 7.28]:
        panel(g, 5.4, y, Y, 0.72, UP, 0.87)
        for j in range(6):
            cy = y + (j + 0.5) * 0.12
            top = RIDGE - 0.90 * abs(cy - 4) - 0.08
            if top > UP + 0.87:
                g.box((5.323, cy, (UP + 0.87 + top) / 2), (0.15, 0.118, top - UP - 0.87), siding[j % 4])
    for i in range(6):
        y1 = 0.72 + i * 6.56 / 6
        y2 = y1 + 6.56 / 6
        h1 = RIDGE - 0.9 * abs(y1 - 4) - 0.15
        h2 = RIDGE - 0.9 * abs(y2 - 4) - 0.15
        w.face([(5.32, y1, UP), (5.32, y2, UP), (5.32, y2, h2), (5.32, y1, h1)], glass)
        w.bar((5.32, y1, h1), (5.32, y2, h2), 0.16, 0.105, black)
        for y, h in [(y1, h1), (y2, h2)]:
            w.box((5.32, y, (UP + h) / 2), (0.13, 0.074, h - UP), black)
    w.box((5.32, 4, UP + 0.04), (0.13, 6.64, 0.088), black)
    w.box((5.32, 4, UP + 2.33), (0.14, 4.20, 0.093), black)
    for side in [-1, 1]:
        w.box((5.32, 4 + side * 2.59, UP + 1.02), (0.13, 1.3, 0.07), black)
        curtain(w, (5.10, 4 + side * 2.04, UP + 0.05), -Y * side, 0.66, 2.36)
    g.box((5.33, 4, UP - 0.10), (0.19, 8, 0.22), oak)
    for x in [-5.35, 5.35]:
        for y in [0.08, 7.92]:
            g.box((x, y, (FF + EAVE) / 2), (0.2, 0.21, EAVE - FF), oakZ)
        for side in [-1, 1]:
            g.bar((x, 4, RIDGE - 0.1), (x, 4 + side * 4.43, EAVE - 0.49), 0.205, 0.21, oak)
    for y in [0, 8]:
        g.box((0, y, EAVE - 0.12), (12.88, 0.21, 0.24), oak)
    g.finish("竖向雪松挂板与山墙梁架", shell, 0.005)
    w.finish("通高玻璃与推拉窗 · 含亚麻帘", glazing, 0.004)
    g = Geo()
    masonry(g, (-2.55, -0.30), 1.32, 1.02, 1.29, 8.74, 37)
    g.box((-2.55, -0.30, 8.79), (1.47, 1.14, 0.13), stone[2])
    g.box((-2.55, -0.30, 8.99), (1.03, 0.69, 0.31), black)
    for i in range(4):
        g.box((-2.55, -0.30, 8.89 + 0.079 * i), (1.18, 0.79, 0.032), zinc)
    g.box((-2.55, -0.30, 9.18), (1.37, 1.02, 0.092), black)
    g.finish("壁炉烟囱 · 片麻岩", shell, 0.011)
    g = Geo()
    boards(g, -5.33, 5.38, 0.08, 5.80, UP, 0.164, 0.17, flooring)
    boards(g, -5.33, -2.15, 5.8, 7.92, UP, 0.164, 0.17, flooring)
    boards(g, 2.42, 5.38, 5.8, 7.92, UP, 0.164, 0.17, flooring)
    boards(g, -2.15, 2.42, 7.06, 7.92, UP, 0.164, 0.17, flooring)
    g.finish("阁楼楼板 · 楼梯洞口", loft, 0.004)
    g = Geo()
    boards(g, 5.39, 6.84, 0.48, 7.52, UP, 0.16, 0.097, flooring)
    g.box((6.76, 4, UP - 0.15), (0.15, 7.04, 0.22), oak)
    for y in [0.57, 1.69, 2.82, 4, 5.18, 6.31, 7.43]:
        g.box((6.07, y, UP - 0.18), (1.6, 0.14, 0.2), oak)
    rail(g, (6.72, 0.57, UP), (6.72, 7.43, UP))
    for y in [0.57, 7.43]:
        rail(g, (5.38, y, UP), (6.72, y, UP))
        g.box((6.64, y, (FF + EAVE) / 2), (0.18, 0.18, EAVE - FF), oakZ)
        g.bar((6.64, y, UP + 0.13), (6.64, 4, RIDGE - 0.14), 0.17, 0.18, oak)
    g.box((6.64, 4, UP + 2.27), (0.17, 4.19, 0.15), oak)
    g.box((6.64, 4, RIDGE - 1.09), (0.17, 0.16, 2.13), oakZ)
    g.finish("阁楼 · 悬挑观景阳台与木桁架", loft, 0.006)
    g = Geo()
    for i in range(18):
        x = -2.25 + (i + 0.5) * 0.26
        z = FF + (i + 1) * 3.22 / 18
        g.box((x, 6.43, z - 0.041), (0.281, 1.14, 0.082), oak)
        if i % 3 == 0:
            g.box((x, 5.88, z + 0.45), (0.04, 0.04, 0.9), black)
    for y in [6, 6.85]:
        g.bar((-2.22, y, FF - 0.09), (2.38, y, UP - 0.16), 0.1, 0.18, black)
    g.bar((-2.12, 5.88, FF + 1.09), (2.42, 5.88, UP + 0.97), 0.056, 0.062, oak)
    rail(g, (-2.15, 5.77, UP), (2.42, 5.77, UP), 0.89)
    rail(g, (-2.15, 7.1, UP), (2.42, 7.1, UP), 0.64)
    g.finish("十八级开放木梯", rooms, 0.007)


house()


def build_roof():
    # Each side is split at the actual openings around the flue and dormer.
    g = Geo()
    for side in [-1, 1]:
        u = (Y * side - 0.9 * Z).normalized()
        normal = (Z + Y * (0.9 * side)).normalized()

        def at(x, t):
            return V((x, 4 + side * t, RIDGE - 0.9 * t))

        def slab(a, b, left, r):
            center = at((a + b) / 2, (left + r) / 2)
            size = (b - a, (r - left) * hypot(1, 0.9))
            axes = (X * side, u, normal)
            g.box(center - normal * 0.09, (*size, 0.175), oak, axes)
            g.box(center + normal * 0.033, (*size, 0.069), zinc, axes)
            for i in range(34):
                x = -6.1 + 0.392 * i
                if a < x < b:
                    g.box(at(x, (left + r) / 2) + normal * 0.092, (0.03, size[1], 0.061), zedge, axes)

        if side == 1:
            slab(-6.1, 6.99, 0, 4.79)
        else:
            slab(-6.1, -3.21, 0, 4.79)
            slab(-3.21, -1.89, 0, 3.79)
            slab(-1.89, 0.32, 0, 4.79)
            slab(0.32, 3.94, 0, 1.32)
            slab(0.32, 3.94, 3.64, 4.79)
            slab(3.94, 6.99, 0, 4.79)
        for x in [-6.03, 6.93]:
            g.bar(at(x, 0), at(x, 4.8), 0.175, 0.36, oak)
            g.bar(at(x, 0) + normal * 0.065, at(x, 4.81) + normal * 0.065, 0.21, 0.18, zedge)
        g.box(at(0.445, 4.78), (13.21, 0.139, 0.265), zedge)
        for x in [-5.94, -4.56, -3.5, -1.61, -0.36, 4.37, 5.37, 6.6]:
            g.bar(at(x, 0.02) - normal * 0.24, at(x, 4.64) - normal * 0.24, 0.13, 0.19, oak)
    g.box((0.445, 4, RIDGE + 0.067), (13.16, 0.314, 0.164), zedge)
    # Low sloped dormer overlooking the water.
    for x in [0.32, 3.94]:
        g.bar((x, 2.78, 8.51), (x, 0.326, 6.303), 0.225, 0.169, oak)
        for i in range(18):
            t = 1.32 + (i + 0.5) * 2.32 / 18
            h0 = RIDGE - 0.90 * t - 0.19
            h1 = RIDGE - 1.188 - 0.155 * (t - 1.32)
            g.box((x, 4 - t, (h0 + h1) / 2), (0.147, 0.132, h1 - h0), pick(siding))
    window(g, 0.32, 0.39, X, 3.62, RIDGE - 0.9 * 3.64, 8.23, 4)
    g.box((2.13, 0.36, 6.51), (3.87, 0.25, 0.14), oak)
    g.bar((2.13, 2.72, 8.63), (2.13, 0.024, 8.21), 4.18, 0.18, oak)
    g.bar((2.13, 2.72, 8.74), (2.13, 0.024, 8.32), 4.26, 0.12, zedge)
    for i in range(11):
        x = 0.1 + i * 0.406
        g.bar((x, 2.72, 8.82), (x, 0.024, 8.40), 0.028, 0.054, zedge)
    # Folded standing-seam flashing, a thin drip edge and zinc rainwater goods.
    for x in (0.30, 3.96):
        g.bar((x, 2.72, 8.69), (x, 0.31, 6.526), 0.16, 0.081, zedge)
        g.box((x, 0.305, 7.37), (0.118, 0.14, 1.82), oakZ)
    g.box((2.13, 0.219, 6.493), (4.013, 0.24, 0.061), zedge)
    for x in (-3.27, -1.83):
        g.bar((x, 0.286, 6.52), (x, -0.84, 5.512), 0.157, 0.09, zedge)
    g.box((-2.55, -0.819, 5.58), (1.47, 0.08, 0.247), zedge)
    for side in [-1, 1]:
        y = 4 + side * 4.84
        g.tube((-6.17, y, 5.311), (7.04, y, 5.311), 0.085, 0.085, zedge, 20)
        for i in range(18):
            x = -5.93 + i * 0.74
            g.tube((x, y, 5.311), (x + 0.034, y, 5.311), 0.093, 0.093, black, 16)
        x = -5.30
        inset = y - side * 0.64
        g.stem(
            [
                V((x, y, 5.352)),
                V((x, y, 5.067)),
                V((x, inset, 4.63)),
                V((x, inset, 1.84)),
                V((x - 0.24, inset, 1.68)),
            ],
            0.058,
            0.058,
            zedge,
            18,
        )
        for h in [2.4, 3.48, 4.52]:
            g.tube((x, inset, h), (x, inset, h + 0.042), 0.07, 0.07, black, 16)
    g.finish("双坡金属屋面 · 挑檐与湖景老虎窗", roof, 0.006)


build_roof()


def terrace():
    g = Geo()
    boards(g, -5.95, 7.69, -2.68, 0, FF - 0.025, 0.156, 0.076, flooring)
    boards(g, 5.4, 7.69, 0, 8.65, FF - 0.025, 0.156, 0.076, flooring)
    for x in [-5.81, -3.26, -0.63, 2.23, 5.27, 7.55]:
        g.box((x, -2.51, 1.61), (0.17, 0.17, 0.83), oakZ)
        g.box((x, -1.25, 1.91), (0.145, 2.79, 0.23), oak)
    for y in [-2.61, 8.58]:
        g.box((0.87 if y < 0 else 6.55, y, 1.91), (13.64 if y < 0 else 2.28, 0.143, 0.268), oak)
    for y in [-0.18, 2.48, 5.22, 8.43]:
        g.box((7.51, y, 1.61), (0.17, 0.17, 0.83), oakZ)
        g.box((6.45, y, 1.91), (2.39, 0.145, 0.23), oak)
    g.box((7.62, 3, 1.91), (0.14, 11.17, 0.256), oak)
    rail(g, (7.58, 0.54, FF), (7.58, 8.54, FF), 0.85)
    rail(g, (-5.82, -2.55, FF), (-2.47, -2.55, FF), 0.85)
    for i in range(4):
        g.box((0.27, -2.85 - i * 0.36, FF - 0.214 - i * 0.17), (3.51, 0.369, 0.105), flooring[i % 3])
        g.box((0.27, -2.86 - i * 0.36, FF - 0.279 - i * 0.17), (3.43, 0.31, 0.145), oak)
    g.finish("环屋露台与四级宽踏步", veranda, 0.008)
    g = Geo()
    for y in [0.57, 7.43]:
        # Steel shoes and pinned knee braces supporting the balcony.
        x = 6.64
        g.box((x, y, FF + 0.08), (0.206, 0.206, 0.21), black)
        g.box((x, y, UP - 0.367), (0.199, 0.204, 0.167), black)
        for sign in [-1, 1]:
            for h in [FF + 0.105, UP - 0.38]:
                g.tube((x, y, h), (x + 0.112 * sign, y, h), 0.022, 0.022, brass, 6)
        g.bar((x, y, UP - 0.98), (x - 0.76, y, UP - 0.265), 0.141, 0.16, oak)
        g.bar((x, y, UP - 1.08), (x, y + (0.85 if y < 4 else -0.85), UP - 0.24), 0.14, 0.16, oak)
    g.finish("柱脚、支撑与穿栓", veranda, 0.004)


terrace()
# Fishing platform, deliberately separate from the raised veranda.
rng.seed(218)
hemp = grain("编织缆绳", "886643", "e3c385", None, 36, d=0.003)
weather = [
    timber("银灰落叶松 %d" % i, a, b, "X", aged=True)
    for i, (a, b) in enumerate(
        [("45392b", "a3855f"), ("4b3c30", "99795c"), ("4d4236", "b4a287"), ("51371e", "b08a62")]
    )
]
pile = timber("防腐松木桩", "342317", "866347", "Z")
red = grain("独木舟 · 朱红清漆", "772116", "b14327", (1, 0.56, 4), 6, 0.28, 0.0014)
bs(red).inputs["Coat Weight"].default_value = 0.42
red2 = mat("朱红 · 琺琅", "eb4f23", 0.32)
enamel = mat("深青色工具箱", "245056", 0.32, 0.16)
canvas = grain("棉帆布", "9d713d", "efc573", None, 12, d=0.004)
cream = mat("象牙白舷线", "ffedb2")
line = mat("钓线", "aababb")


def chair(col, name, p, a, cloth, scale=1):
    g = Geo()
    for s in (-1, 1):
        x = 0.316 * s
        g.bar((x, -0.39, 0), (x, 0.22, 0.7), 0.043, 0.061, oak)
        g.bar((x, 0.43, 0), (x, -0.31, 0.51), 0.042, 0.064, oak)
        g.bar((x, 0, 0.39), (x, 0.408, 1.04), 0.043, 0.061, oak)
        g.box((x, -0.024, 0.614), (0.081, 0.687, 0.045), oak)
        for y, z in [(0.04, 0.31), (0.16, 0.6)]:
            g.tube((x, y, z), (x + s * 0.037, y, z), 0.017, 0.017, brass)
    for y, z in [(-0.313, 0.49), (0.08, 0.343), (0.4, 1.04), (0.31, 0.16)]:
        g.bar((-0.337, y, z), (0.337, y, z), 0.043, 0.039, oak)
    for i in range(9):
        x = (i - 4) * 0.063
        for y0, z0, y1, z1 in [
            (-0.31, 0.49, -0.15, 0.406),
            (-0.15, 0.406, 0.087, 0.352),
            (0.087, 0.352, 0.20, 0.664),
            (0.2, 0.664, 0.402, 1.036),
        ]:
            g.bar((x, y0, z0), (x, y1, z1), 0.063, 0.017, cream if i in [1, 7] else cloth)
    o = g.finish(name, col, 0.005)
    o.location = p
    o.scale = (scale,) * 3
    o.rotation_euler.z = a


def lantern(g, p, size=1):
    p = V(p)
    h = Z * size
    g.tube(p, p + h * 0.048, 0.112 * size, 0.111 * size, black, 16)
    g.tube(p + h * 0.048, p + h * 0.263, 0.077 * size, 0.077 * size, lamp, 16)
    g.tube(p + h * 0.263, p + h * 0.34, 0.135 * size, 0.046 * size, black, 16)
    for i in range(4):
        q = p + pol(i * pi / 2) * 0.088 * size
        g.tube(q, q + h * 0.29, 0.007 * size, 0.007 * size, black, 6)
    g.stem(
        [p + h * (0.326 + 0.064 * sin(i * pi / 12)) + X * 0.055 * cos(i * pi / 12) * size for i in range(13)],
        0.006,
        0.006,
        black,
    )


def fishing():
    z = 0.57
    g = Geo()
    boards(g, -2.67, 2.67, -24.94, -20, z, 0.199, 0.09, weather)
    for x in [-2.51, -1.28, 0, 1.28, 2.51]:
        g.box((x, -22.47, 0.366), (0.167, 4.86, 0.233), pile)
    for y in [-24.86, -22.48, -20.09]:
        g.box((0, y, 0.339), (5.3, 0.155, 0.23), weather[0])
    for i in range(15):
        y = -19.91 + 0.178 * i
        h = z - 0.045 - 0.014 * i
        g.box((0, y, h), (1.91, 0.173, 0.09), pick(weather))
    for x in [-0.796, 0.796]:
        g.bar((x, -20.13, 0.406), (x, -17.44, 0.205), 0.136, 0.18, pile)
    g.finish("钓鱼台 · 5.34 × 4.94 m 与木引桥", pier, 0.007, origin=(0, -22.47, z))
    # Individual sunken fasteners and galvanised tie plates at the cross beams.
    g = Geo()
    fastener = mat("镀锌紧固件", "62605b", 0.43, 0.64)
    for i in range(25):
        y = -24.94 + 4.94 * (i + 0.5) / 25
        for x in [-2.51, -1.28, 0, 1.28, 2.51]:
            for offset in [-0.055, 0.055]:
                p = V((x, y + offset, z))
                g.tube(p - Z * 0.002, p + Z * 0.003, 0.012, 0.009, fastener, 10)
                g.tube(p + Z * 0.003, p + Z * 0.004, 0.004, 0.004, black, 6)
    for i in range(15):
        for sign in [-1, 1]:
            for off in [-0.043, 0.043]:
                p = V((0.797 * sign, -19.91 + 0.178 * i + off, z - 0.014 * i))
                g.tube(p, p + Z * 0.003, 0.011, 0.009, fastener, 10)
    for sign in [-1, 1]:
        for y in [-24.86, -22.48, -20.09]:
            x = 2.65 * sign
            g.box((x, y, 0.334), (0.015, 0.159, 0.151), fastener)
            for h in [0.298, 0.371]:
                g.tube((x, y, h), (x + 0.031 * sign, y, h), 0.027, 0.027, black, 6)
    g.finish("露台 · 木板固定件", pier, origin=(0, -22.47, z))
    g = Geo()
    for s in (-1, 1):
        for x, y, h in [
            (2.58, -24.81, 0.96),
            (2.58, -22.56, 1.19),
            (2.58, -20.14, 1.19),
            (1, -20.14, 1.19),
            (0.996, -18.04, 1.01),
        ]:
            a = V((s * x, y, h))
            g.tube(a - Z * (h + 0.77), a, 0.156, 0.123, pile, 16)
            g.tube(a, a + Z * 0.025, 0.133, 0.133, black, 16)
            for i in range(5):
                q = a - Z * (0.084 + 0.024 * i)
                g.tube(q, q + Z * 0.021, 0.134, 0.134, hemp, 16)
            if y == -20.14 and x > 2:
                lantern(g, a + Z * 0.026, 1.1)
        for p, q in [
            ((0.996, -18.04, 0.87), (1, -20.14, 1.06)),
            ((1, -20.14, 1.06), (2.58, -20.14, 1.06)),
            ((2.58, -20.14, 1.06), (2.58, -22.56, 1.06)),
            ((2.58, -22.56, 1.06), (2.58, -24.81, 0.83)),
        ]:
            g.stem(
                [
                    V((p[0] * s, p[1], p[2])).lerp(V((q[0] * s, q[1], q[2])), i / 20)
                    - Z * 0.217 * sin(pi * i / 20)
                    for i in range(21)
                ],
                0.021,
                0.021,
                hemp,
                9,
            )
    g.finish("系船柱 · 缆绳与风灯", pier, origin=(0, -22.47, z))
    g = Geo()
    wet = timber("水浸桩脚", "161d18", "564634", "Z")
    for sign in [-1, 1]:
        for y in [-24.81, -22.56, -20.14]:
            g.tube((sign * 2.58, y, -0.35), (sign * 2.58, y, 0.141), 0.156, 0.146, wet, 24)
        p = V((2.25 * sign, -23.6, 0.57))
        g.box(p + Z * 0.012, (0.099, 0.259, 0.024), fastener)
        for t in [-1, 1]:
            g.tube(p + Y * 0.062 * t, p + Y * 0.086 * t + Z * 0.09, 0.025, 0.017, fastener, 12)
        g.tube(p - Y * 0.177 + Z * 0.089, p + Y * 0.177 + Z * 0.089, 0.023, 0.023, fastener, 16)
    g.finish("桩脚水痕与系缆羊角", pier, 0.003, origin=(0, -22.47, z))
    chair(gear, "折叠钓椅 · 赭黄", (-0.94, -23.37, z), -0.25, canvas, 1.1)
    chair(gear, "折叠钓椅 · 松绿", (0.88, -23.08, z), 0.225, moss, 1.1)
    g = Geo()
    g.box((0.036, -23.36, z + 0.145), (0.61, 0.377, 0.29), enamel)
    g.box((0.036, -23.36, z + 0.306), (0.628, 0.39, 0.074), cream)
    g.box((0.036, -23.36, z + 0.357), (0.24, 0.055, 0.035), black)
    for x in [-0.172, 0.244]:
        g.box((x, -23.163, z + 0.26), (0.049, 0.025, 0.096), brass)
    g.tube((-1.76, -22.95, z), (-1.76, -22.95, z + 0.34), 0.142, 0.192, weather[1], 22, False)
    for h in [0.07, 0.29, 0.34]:
        g.tube(
            (-1.76, -22.95, z + h),
            (-1.76, -22.95, z + h + 0.021),
            0.158 + 0.13 * h,
            0.16 + 0.13 * h,
            black,
            22,
            False,
        )
    g.stem(
        [
            V((-1.76 + cos(i * pi / 20) * 0.191, -22.95, z + 0.31 + 0.206 * sin(pi * i / 20)))
            for i in range(21)
        ],
        0.009,
        0.009,
        black,
    )
    for i in range(4):
        g.stem(
            [
                V(
                    (
                        1.92 + 0.32 * cos(i + j * tau / 37),
                        -21.24 + 0.285 * sin(i + j * tau / 37),
                        z + 0.019 + 0.031 * i,
                    )
                )
                for j in range(38)
            ],
            0.018,
            0.018,
            hemp,
            9,
        )
    g.finish("渔具箱 · 木桶与绳圈", gear, 0.005, origin=(0, -23, z))
    for s in [-1, 1]:
        g = Geo()
        d = V((s * 0.32, -1, 0.63 if s < 0 else 0.82)).normalized()
        p = V((s * 1.02, -24.11, z + 0.41))
        q = p + d * 3.95 - Z * 0.235
        for x in [-0.23, 0.23]:
            g.tube((p.x + x, p.y, z), p, 0.022, 0.019, black)
        g.tube(p, p - Z * 0.038 - Y * 0.26, 0.028, 0.028, brass)
        g.tube(p - d * 0.41, p + d * 0.24, 0.039, 0.034, hemp)
        g.tube(p + d * 0.24, p + d * 0.64, 0.029, 0.024, red2)
        g.tube(p - X * 0.07 - Z * 0.079, p + X * 0.07 - Z * 0.079, 0.098, 0.098, black, 18)
        g.tube(p - X * 0.076 - Z * 0.079, p + X * 0.076 - Z * 0.079, 0.077, 0.077, brass, 18)
        g.stem([p + d * (3.95 * i / 18) - Z * 0.235 * (i / 18) ** 3 for i in range(19)], 0.024, 0.009, black)
        for i in range(1, 9):
            a = p + d * (3.95 * i / 9) - Z * 0.235 * (i / 9) ** 3
            g.tube(a, a + d * 0.049, 0.026 - 0.00155 * i, 0.026 - 0.00155 * i, brass)
        floatpos = V((s * 3, -30.4 - 0.41 * s, 0.024))
        g.tube(q, floatpos, 0.0024, 0.0024, line, 4)
        g.tube(floatpos, floatpos + Z * 0.116, 0.041, 0.022, red2)
        g.tube(floatpos + Z * 0.116, floatpos + Z * 0.201, 0.02, 0.01, cream)
        g.finish("溪流竿、卷线器与浮漂", gear, origin=p)


fishing()


def canoe():
    g = Geo()

    # Keel, flared sides and swept stems in local coordinates.
    def hull(t, s, h):
        return V(
            (
                s * (0.28 + 0.23 * h) * (1 - abs(t) ** 1.93) ** 0.82,
                2.46 * t,
                -0.184 + 0.505 * h + abs(t) ** 3 * (0.31 + 0.071 * h),
            )
        )

    for s in [-1, 1]:
        for h, k, m in [
            (0, 0.51, red),
            (0.51, 0.81, red),
            (0.81, 0.90, cream),
            (0.9, 1, red),
            (0.986, 1.05, oak),
        ]:
            vs = [hull(i / 20, s, z) for z in [h, k] for i in range(-20, 21)]
            grid(g, vs, 41, 2, m)
        g.stem([hull(i / 20, s, 1.049) for i in range(-20, 21)], 0.034, 0.034, oak, 8)
    grid(g, [hull(i / 20, s, 0) for s in [-1, 1] for i in range(-20, 21)], 41, 2, oak)
    # Above-water floorboards and bent ribs that follow the hull.
    for i in range(-7, 8):
        t = i * 0.112
        slats = [
            hull(t, s, h) - X * (s * 0.023)
            for s, h in [(-1, 0.93), (-1, 0.55), (-1, 0.437), (1, 0.437), (1, 0.55), (1, 0.93)]
        ]
        g.stem(slats, 0.018, 0.018, oak, 8)
    grid(g, [hull(i / 20, s, 0.417) for s in [-1, 1] for i in range(-20, 21)], 41, 2, oak)
    for t in [-0.42, 0, 0.42]:
        g.bar(hull(t, -1, 0.87), hull(t, 1, 0.87), 0.265 if t else 0.081, 0.047, oak)
    g.tube((-0.25, -1.4, 0.43), (0.27, 0.58, 0.41), 0.024, 0.024, flooring[1])
    g.bar((0.23, 0.43, 0.41), (0.349, 0.984, 0.41), 0.148, 0.034, oak)
    g.tube((-0.316, -1.385, 0.43), (-0.182, -1.42, 0.43), 0.025, 0.026, walnut_grip, 12)
    o = g.finish("赤红独木舟 · 桨与座板", gear, 0.004)
    o.location = (3.42, -22.86, 0)
    o.rotation_euler.z = 0.076
    g = Geo()
    g.stem([V((3.24, -20.41, 0.706)), V((2.92, -20.21, 0.76)), V((2.58, -20.14, 1.09))], 0.016, 0.016, hemp)
    g.finish("系舟短缆", gear)


walnut_grip = timber("艇桨握把", "502e1a", "995738", "Y")
canoe()


# A point mesh per species keeps tens of thousands of distant trees editable.
def scatter(me, col, points, lo=0.75, hi=1.25, tilt=0):
    if not points:
        return
    seed = obj(me.name + " · 原型", me, col)
    seed.hide_render = True
    seed.hide_set(True)
    data = bpy.data.meshes.new(me.name + " · 分布")
    data.from_pydata(points, [], [])
    carrier = obj(me.name + " × " + str(len(points)), data, col)
    ng = bpy.data.node_groups.new(me.name + " · 实例", "GeometryNodeTree")
    for io in ["INPUT", "OUTPUT"]:
        ng.interface.new_socket(name="Geometry", in_out=io, socket_type="NodeSocketGeometry")

    def gn(kind, x, y):
        n = ng.nodes.new(kind)
        n.location = (x, y)
        return n

    src = gn("NodeGroupInput", -630, 240)
    dst = gn("NodeGroupOutput", 410, 240)
    inst = gn("GeometryNodeInstanceOnPoints", 130, 240)
    oi = gn("GeometryNodeObjectInfo", -620, 110)
    oi.inputs["Object"].default_value = seed

    def rnd(x, typ, lo, hi, key):
        n = gn("FunctionNodeRandomValue", x, -150)
        n.data_type = typ
        p = 0 if typ == "FLOAT_VECTOR" else 2
        n.inputs[p].default_value = lo
        n.inputs[p + 1].default_value = hi
        n.inputs["Seed"].default_value = key
        return n.outputs[p // 2]

    link = ng.links.new
    link(oi.outputs["Geometry"], inst.inputs["Instance"])
    link(src.outputs[0], inst.inputs["Points"])
    link(rnd(-380, "FLOAT_VECTOR", (-tilt, -tilt, 0), (tilt, tilt, tau), 25), inst.inputs["Rotation"])
    link(rnd(-135, "FLOAT", lo, hi, 83), inst.inputs["Scale"])
    link(inst.outputs[0], dst.inputs[0])
    carrier.modifiers.new("林木分布", "NODES").node_group = ng


def taiga():
    rng.seed(1324)
    fpal = [
        air(mat("远林 · 云杉 " + str(i), c, 0.91), 1540)
        for i, c in enumerate(
            ["172924", "1d322e", "2d4239", "334231", "293a34", "455339", "586340", "676c38"]
        )
    ]
    trunk = air(mat("远林 · 树皮", "483627"), 1390)
    seeds = []
    coords = []
    for k in range(7):
        g = Geo()
        height = U(10.4, 14.2)
        g.tube((0, 0, -1.3), (0, 0, height), 0.208, 0.041, trunk, 6, False)
        # A spiral of irregular hanging boughs and side shoots breaks up the skyline.
        for j in range(112):
            t = 0.122 + 0.873 * (j + U(0.15, 0.85)) / 112
            a = j * 2.4 + U(-0.52, 0.52)
            d = pol(a)
            side = Z.cross(d)
            r = (0.15 + (3.0 + 0.17 * k) * (1 - t) ** U(0.57, 0.84)) * U(0.59, 1.23)
            base = Z * (t * height)
            tip = base + d * r + Z * (0.26 - r * U(0.12, 0.43))
            mid = base.lerp(tip, 0.52) - Z * r * 0.085
            width = 0.27 * r
            v = [base, mid + side * width, tip, mid - side * width, mid + Z * width]
            f = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
            for sign in [-1, 1]:
                for n in range(4):
                    u = 0.1 + n * 0.215
                    p = base.lerp(tip, u)
                    twig = p + d * (0.25 * r) + side * (sign * width * U(0.52, 1.42))
                    q = twig + Z * U(-0.54, 0.54) * (1 - t)
                    idx = len(v)
                    v.extend([p, p + d * (0.32 * r) - Z * (width * 0.3), q, q + Z * (width * 0.64)])
                    f.extend([(idx, idx + 1, idx + 2), (idx, idx + 2, idx + 3)])
            g.add(v, f, fpal[max(0, min(7, k + pick([-1, 0, 0, 0, 1])))])
        seeds.append(g.mesh("远林 · 山地冷杉 %d" % k))
        coords.append([])
    for i in range(39500):
        a = U(0, tau)
        t = U(1.5, 243)
        p = foothill(a, t)
        if p.z < 0.1 or p.z > 88 + 15 * sin(a * 8):
            continue
        # Broken stands, with pale larches around sunny inlets.
        patches = N(p.x * 0.037, p.y * 0.037)
        if patches > 0.63 and t > 48:
            continue
        k = min(6, max(0, int(2.91 + N(p.x * 0.021, p.y * 0.021) * 4 + U(-1.9, 1.9))))
        coords[k].append(p - Z * 0.55)
    for i in range(2700):
        x = U(-47, 47)
        y = U(65, 151)
        if y < shore(x) + 3:
            continue
        coords[rng.randrange(5)].append((x, y, ground(x, y) - 0.22))
    for me, pts in zip(seeds, coords):
        scatter(me, woods, pts, 0.55, 1.23, 0.06)


print("Instancing forest", flush=True)
taiga()
# Detailed trees at the lakeshore. Each crown is a complete, reusable mesh.
rng.seed(215)
bark = grain("树皮 · 榆树", "32271e", "8e775d", (7, 7, 0.65), 3, d=0.087)
silver = grain("树皮 · 白桦", "574f44", "c3bda9", (1, 1, 4), 3, d=0.043)
pinebark = grain("树皮 · 冷杉", "302623", "866843", (4, 4, 0.63), 3, d=0.071)


def leafmat(name, h):
    m = mat(name, h, 0.64, 0, 0.018)
    tr = node(m, "BsdfTranslucent", (*rgb(h), 1))
    put(
        m,
        node(m, "MixShader", 0.25, bs(m).outputs[0], tr.outputs[0]).outputs[0],
        m.node_tree.nodes["Material Output"].inputs[0],
    )
    return m


needles = [
    mat("针叶 %d" % i, c, 0.85, 0, 0.028)
    for i, c in enumerate(["192c26", "253a32", "334636", "41553b", "536545", "374839", "647047", "375041"])
]
leaves = [
    [leafmat("树冠 %s %d" % (species, j), c) for j, c in enumerate(cols)]
    for species, cols in [
        ("山榆", ["364920", "4d6226", "66782b", "88943f", "76843b", "9fa553"]),
        ("白桦", ["536f31", "798e3b", "8fa447", "a8a544", "b6b754", "c6af52"]),
        ("灌丛", ["294233", "354d2c", "4e642c", "637639", "859543", "667445"]),
    ]
]


def pine(k):
    g = Geo()

    def trunk(t):
        return V((0.16 * sin(t * 4.61), 0.18 * t * t, 15 * t))

    g.stem([trunk(i / 12) for i in range(13)], 0.285, 0.018, pinebark, 11)
    for i in range(96):
        t = 0.115 + 0.88 * (i + U(0, 1)) / 96
        a = i * 2.4 + U(-0.54, 0.54)
        d = pol(a)
        p = trunk(t)
        L = (0.19 + 3.48 * (1 - t) ** 0.68) * U(0.63, 1.27)
        mid = p + d * L * 0.53 - Z * L * 0.213
        q = p + d * L - Z * L * U(0.13, 0.31)
        if t < 0.21 and i % 4:
            g.tube(p, p.lerp(mid, 0.6), 0.044, 0.014, pinebark, 5)
            continue
        g.stem([p, mid, q], 0.061 * (1 - 0.7 * t), 0.009, pinebark, 5)
        for j in range(16):
            u = U(0.15, 0.99)
            base = p.lerp(mid, u * 2) if u < 0.5 else mid.lerp(q, u * 2 - 1)
            direction = pol(a + (-1) ** j * U(0.47, 1.41))
            side = Z.cross(direction)
            length = L * U(0.17, 0.32) * (1 - 0.62 * u) + 0.15
            tip = base + direction * length + Z * U(-0.29, 0.14)
            shade = pick(needles[:6] if k == 0 else needles[1:])
            v = []
            f = []
            for r in range(19):
                y = base.lerp(tip, r / 19)
                end = (
                    y
                    + direction * U(0.073, 0.237)
                    + side * ((-1) ** r * U(0.125, 0.344))
                    + Z * U(-0.19, 0.145)
                )
                w = direction * U(0.017, 0.037) + Z * U(-0.037, 0.025)
                n = len(v)
                v.extend([y - w, y + w, end, end - side * 0.053 + Z * 0.067])
                f.extend([(n, n + 1, n + 2), (n, n + 1, n + 3)])
            g.add(v, f, shade)
    return g.mesh("近林 · 冷杉 " + str(k))


def spray(g, p, axis, L, palette, basecolor):
    v = []
    f = []
    count = 13 if L > 0.32 else 10
    for i in range(count):
        o = p + axis * (i * L / count) + jitter() * U(0.005, 0.037)
        d = pol(atan2(axis.y, axis.x) + (-1) ** i * U(0.41, 1.61))
        t = U(0.068, 0.138) if L > 0.32 else U(0.052, 0.096)
        w = Z.cross(d) * (0.35 * t) + Z * U(-0.025, 0.027)
        tip = o + d * t + Z * U(-0.064, 0.053)
        mid = o.lerp(tip, 0.46)
        k = len(v)
        v.extend([o, mid - w, tip, mid + w + Z * 0.013])
        f.extend([(k, k + 1, k + 2), (k, k + 2, k + 3)])
    g.add(v, f, basecolor if U(0, 1) < 0.75 else pick(palette))


def tree(k):
    g = Geo()
    pal = leaves[k]
    m = bark if not k else silver

    def trunk(t):
        return V((0.54 * sin(t * 4.2) + t * 0.55, 0.303 * sin(t * 6), t * 13.2))

    g.stem([trunk(i / 18) for i in range(19)], 0.386 if not k else 0.235, 0.048, m, 19)
    for i in range(8):
        d = pol(i * tau / 8)
        g.stem([trunk(0.058), d * 0.32 + Z * 0.19, d * 0.91 - Z * 0.63], 0.138, 0.028, bark)
    for j in range(32):
        t = 0.19 + 0.785 * (j + 0.5) / 32
        a = j * 2.4 + U(-0.61, 0.61)
        R = U(0.68, 1.16) * (0.35 + 4.15 * sin(pi * t**1.35) ** 0.64) * (1 if not k else 0.76)
        d = pol(a)
        p = trunk(t)
        rise = U(1.9, 4.5) * (1 - 0.67 * t)
        coords = [
            p,
            p + d * R * 0.26 + Z * rise * 0.41,
            p + d * R * 0.68 + Z * rise * 0.6 + jitter() * 0.38,
            p + d * R + Z * rise,
        ]
        g.stem(coords, 0.169 * (1 - 0.79 * t), 0.029, m, 8)
        for i in range(8):
            f = U(0.55, 1) if i == 7 else 0.156 + 0.835 * (i + 0.5) / 8
            s = int(f * 3)
            base = coords[s].lerp(coords[s + 1], f * 3 - s)
            b = a + (-1) ** i * U(0.43, 1.56)
            end = base + pol(b) * U(0.93, 2.12) * (1 - 0.38 * t) + Z * U(0.49, 1.53)
            mid = base.lerp(end, 0.61) + jitter() * 0.23
            g.stem([base, mid, end], 0.046, 0.009, m, 5)
            color = pick(pal)
            for j2 in range(9):
                u = 0.13 + 0.86 * (j2 + 0.5) / 9
                p2 = base.lerp(mid, 2 * u) if u < 0.5 else mid.lerp(end, 2 * u - 1)
                a2 = b + (-1) ** j2 * U(0.55, 1.84)
                d2 = (pol(a2) + Z * U(-0.33, 1.19)).normalized()
                reach = U(0.46, 1.013)
                g.tube(p2, p2 + d2 * reach, 0.014, 0.003, m, 4, False)
                spray(g, p2, d2, reach, pal, color)
                for j3 in range(3):
                    v = pol(a2 + (-1) ** j3 * U(0.44, 1.65)) + Z * U(-0.88, 1)
                    spray(g, p2 + d2 * reach * (j3 + 0.62) / 3, v.normalized(), U(0.24, 0.64), pal, color)
    return g.mesh("岸边 · 山榆" if not k else "岸边 · 金桦")


def plant(me, x, y, h, a=None, col=trees):
    o = place(col, me, (x, y, ground(x, y) - 0.075), h, a if a is not None else U(0, tau))
    return o


print("Detailed canopies", flush=True)
firs = [pine(0), pine(1)]
elm, birch = tree(0), tree(1)
for me, x, y, s in [
    (elm, -7.75, -16.15, 0.825),
    (birch, -12.25, -11.5, 0.89),
    (elm, -14.7, -4.4, 0.77),
    (birch, 17.8, 7.89, 0.86),
    (elm, 20.76, 11.2, 1.082),
    (birch, -8.81, 3, 1.04),
    (elm, 10.7, 11.2, 0.92),
]:
    plant(me, x, y, s)
for x, y, h in [
    (-12.2, 3, 1.21),
    (-13.6, 1.1, 1.08),
    (-11.3, 9, 1.27),
    (-16.3, -3, 0.72),
    (8.6, 14, 1.14),
    (13.5, 8.7, 1.12),
    (16, 7.5, 1.23),
    (-6, 13, 0.78),
    (-10.2, -7.9, 0.62),
    (-11.4, -5.4, 0.855),
    (-17, 6, 1.34),
]:
    plant(pick(firs), x, y, h)
for i in range(170):
    x = U(-34, 34)
    y = U(9.9, 66)
    if y < shore(x) + 2 or (y < 14 and abs(x) < 9):
        continue
    plant(pick(firs), x, y, U(0.64, 1.38), col=woods)
for i in range(18):
    x = U(-24, 24)
    y = U(15, 42)
    if y > shore(x) + 1:
        plant(pick([birch, elm]), x, y, U(0.48, 1.08), col=woods)
# Meadow and shore. Use organic rounded profiles for erratics and broken flagstones.
rng.seed(341)
pathstone = [
    gneiss("踏石 · 浅灰砂岩 %d" % i, h, "bfb4a4") for i, h in enumerate(["675e52", "565045", "847461"])
]


def rock(g, p, scales, m, angle=0, square=False):
    u = pol(angle)
    v = Z.cross(u)
    n = 12 if square else 9
    shape = []
    for i in range(n):
        a = (i + U(-0.18, 0.18)) * tau / n
        r = U(0.79, 1.10) if square else U(0.81, 1.15)
        if square:
            r /= (abs(cos(a)) ** 5 + abs(sin(a)) ** 5) ** 0.2
        shape.append((u * (scales[0] * cos(a)) + v * (scales[1] * sin(a))) * r)
    vs = []
    fs = []
    for j, (z, frac) in enumerate(
        [(-1, 0.79), (-0.03, 1), (0.75, 0.972 if square else 0.72), (1, 0.89 if square else 0.47)]
    ):
        for i, d in enumerate(shape):
            vs.append(V(p) + d * frac + Z * scales[2] * (z + U(-0.09, 0.09)))
            if j:
                k = j * n + i
                next_idx = j * n + (i + 1) % n
                fs.append((k - n, next_idx - n, next_idx, k))
    fs.extend([tuple(reversed(range(n))), tuple(range(n * 3, n * 4))])
    g.add(vs, fs, m)


def pathx(y):
    t = sat((-y - 4) / 13.46)
    return 0.27 * (1 - t) + 1.46 * sin(t * tau) * sin(t * pi) - 0.48 * sin(t * pi)


def path():
    g = Geo()
    n = 25
    for i in range(n):
        y = -4.22 - i * 0.54
        x = pathx(y) + U(-0.105, 0.105)
        a = atan2(pathx(y - 0.2) - pathx(y + 0.2), 0.4) + U(-0.11, 0.11)
        rock(
            g, (x, y, ground(x, y) - 0.064), (U(0.52, 0.75), U(0.197, 0.247), 0.116), pick(pathstone), a, True
        )
    g.finish("蜿蜒踏石 · 屋前至引桥", garden, 0.012)
    g = Geo()
    for i in range(5):
        y = -5.03 - i * 2.95
        x = pathx(y) + (-1) ** i * 0.994
        p = V((x, y, ground(x, y)))
        g.box(p + Z * 0.203, (0.115, 0.115, 0.49), black)
        g.box(p + Z * 0.436, (0.127, 0.127, 0.117), lamp)
        g.box(p + Z * 0.51, (0.18, 0.18, 0.036), black)
    g.finish("步道灯", garden, 0.006)


path()


def boulders():
    g = Geo()
    for x, y, s in [
        (-5, -16.77, 1),
        (-10.6, -13, 0.92),
        (-7.9, -6.54, 0.85),
        (8.3, -13.6, 0.8),
        (7.3, -7.71, 0.79),
        (10, -2, 1.18),
        (-7.3, -2.9, 0.8),
        (4.1, -4, 0.42),
        (7.32, -18, 0.75),
        (-4.9, -8.31, 0.48),
        (-10, 2.55, 1.05),
    ]:
        for i in range(8):
            dx, dy = U(-1.26, 1.26) * s, U(-1.25, 1.25) * s
            r = s * U(0.36, 0.84)
            rock(
                g,
                (x + dx, y + dy, ground(x + dx, y + dy)),
                (r, r * U(0.53, 0.92), r * U(0.49, 0.95)),
                pick(stone),
                U(0, tau),
            )
    for i in range(1120):
        x = U(-17.6, 17.6)
        y = shore(x) + U(-1.21, 2)
        if abs(x) < 1.21:
            continue
        z = ground(x, y)
        r = 0.036 + 0.38 * rng.random() ** 3
        if abs(x) < 4.25:
            r *= 0.47
        if i % 38 == 2 and abs(x) > 5:
            r *= 3
        rock(g, (x, y, z - 0.015), (r, r * U(0.46, 0.95), r * U(0.39, 0.77)), pick(stone), U(0, tau))
    g.finish("浅滩卵石与坡地岩块", lake, smooth=True)


boulders()
grassmat = [
    leafmat("禾草 " + str(i), c)
    for i, c in enumerate(
        ["3b4e26", "586532", "5d702d", "757f32", "859447", "a59951", "b2a964", "5d752d", "436035"]
    )
]
rush = mat("香蒲 · 花序", "694122")
petal = [
    mat("野花 " + str(i), h, 0.68, 0, 0.16) for i, h in enumerate(["fff8dc", "ffb320", "e58148", "ac8adc"])
]


def tuft(g, p, scale, num, reed=False):
    for i in range(num):
        d = jitter()
        v = Z.cross(d) * U(0.004, 0.009) * scale**0.61
        h = scale * U(0.099, 0.265)
        b = V(p) + d * U(0, 0.064) * sqrt(scale) - Z * 0.031
        top = b + Z * h + d * U(0.14, 0.88) * h
        mid = b.lerp(top, 0.54) + Z * h * 0.215
        m = pick(grassmat[:5] if reed else grassmat)
        shoulder = mid.lerp(top, 0.6) + Z * 0.049 * h
        g.add(
            [b - v, b + v, mid + v * 0.75, mid - v * 0.75, shoulder + v * 0.38, shoulder - v * 0.38, top],
            [(0, 1, 2, 3), (3, 2, 4, 5), (5, 4, 6)],
            m,
        )
    if reed and U(0, 1) < 0.31:
        a = V(p)
        b = a + Z * scale * 0.277 + jitter() * U(0.06, 0.14)
        g.tube(a, b, 0.009, 0.007, grassmat[1], 5)
        g.tube(b, b + Z * 0.164, 0.023, 0.02, rush, 7)


def meadow():
    g = Geo()
    for i in range(1180):
        x = U(-16, 16)
        y = shore(x) + U(-0.59, 1.89)
        if abs(x) < 2 or (x > 0 and x < 4.31) or N(0.65 * x, 0.76 * y) < -0.11:
            continue
        tuft(g, (x, y, ground(x, y)), U(1.55, 4.07), 16, True)
    g.finish("湖畔 · 芦苇与香蒲", lake)
    points = [[] for i in range(3)]
    for i in range(16300):
        x = U(-19, 23)
        y = U(-19, 14)
        if y < shore(x) + 1.46 or abs(x - pathx(y)) < 0.82 and y < -3.65:
            continue
        if -6.15 < x < 7.94 and y > -2.87 and y < 8.82 or abs(x) < 2.1 and -4.2 < y < -2.65:
            continue
        s = N(x * 0.39, y * 0.42) + N(x * 0.15, y * 0.15) * 0.52
        k = 0 if s < -0.24 else 1 if s < 0.24 else 2
        if abs(x - pathx(y)) < 1.5:
            k = 0
        points[k].append((x, y, ground(x, y) - 0.02))
    for k, factor in enumerate([0.57, 0.88, 1.25]):
        g = Geo()
        for j in range(32):
            tuft(g, jitter() * sqrt(U(0, 1)) * 0.274, factor, 11)
        scatter(g.mesh("草甸 · 草簇 " + str(k)), garden, points[k], 0.73, 1.37, 0.068)
    for k in range(4):
        g = Geo()
        for i in range(7):
            p = jitter() * U(0.01, 0.25) - Z * 0.016
            q = p + jitter() * 0.105 + Z * U(0.195, 0.38)
            g.tube(p, q, 0.005, 0.003, grassmat[0], 4, False)
            for j in range(7):
                d = pol(j * tau / 7)
                w = Z.cross(d) * 0.012
                g.face([q, q + d * 0.023 - w, q + d * 0.041 + Z * 0.012, q + d * 0.023 + w], petal[k])
            g.tube(q, q + Z * 0.012, 0.014, 0.01, petal[1], 6)
        sites = []
        for i in range(340 if k == 0 else 149):
            x = U(-11.6, 14)
            y = U(-18, -2.84)
            if abs(x - pathx(y)) < 1.02 or y < shore(x) + 2:
                continue
            if N(x * 0.55, y * 0.46, 1.7 * k) < 0.06:
                continue
            if -4.6 < y and abs(x) < 2.22:
                continue
            sites.append((x, y, ground(x, y)))
        scatter(g.mesh("坡地野花 " + str(k)), garden, sites, 0.72, 1.18, 0.08)


print("Meadow and bank", flush=True)
meadow()


def shrub(index):
    g = Geo()
    pal = leaves[2 if index == 0 else 0]
    for i in range(52):
        p = jitter() * U(0, 0.21)
        d = jitter()
        tip = p + d * U(0.18, 0.72) + Z * U(0.29, 0.91)
        g.tube(p, tip, 0.021, 0.004, bark, 5)
        shade = pick(pal)
        for j in range(9):
            o = p.lerp(tip, 0.24 + 0.76 * j / 9)
            v = (d + jitter() + Z * 0.38).normalized()
            g.tube(o, o + v * 0.245, 0.004, 0.001, bark, 4, False)
            spray(g, o, v, U(0.18, 0.32), pal, shade)
            spray(g, o + v * 0.093, (v + jitter() + Z * 0.18).normalized(), U(0.15, 0.28), pal, shade)
    return g.mesh("矮灌木 " + str(index))


shrubs = [shrub(i) for i in range(2)]
for x, y, n in [
    (-6, -16.3, 9),
    (-11, -9, 17),
    (7.44, -16.96, 9),
    (8.9, -9.2, 14),
    (6.61, -3.3, 5),
    (-4.25, -3.8, 8),
    (9.38, 1.19, 8),
    (-7, -3, 7),
    (-4.4, -9.3, 4),
    (11.51, -4.78, 7),
    (9.62, 7, 9),
    (15.43, 5.7, 13),
    (17.69, 7.91, 18),
    (19, 10.44, 8),
    (-9.2, 0.17, 15),
    (-12, 1, 9),
    (-5.7, 8.3, 8),
]:
    for i in range(n):
        xx = x + U(-2.2, 2.2)
        yy = y + U(-1.31, 1.31)
        if yy < shore(xx) + 1.17 or (-6 < xx < 7.8 and yy > -3.25 and yy < 9):
            continue
        plant(pick(shrubs), xx, yy, U(0.46, 1.48))
# Furnish both floors and give the attic an inhabited, warm light after sunset.
rng.seed(44)
walnut = timber("黑胡桃木", "281c14", "835534", "Y")
teal = grain("灯芯绒 · 湖蓝", "17373b", "426263", (2.4, 1, 1), 58, d=0.002)
saffron = mat("芥末色细呢", "cb842f")
rust = mat("陶红毛毯", "a13d24")


def pendant(g, c, z, r):
    p = V(c)
    g.tube(p, (p.x, p.y, z), 0.012, 0.012, black)
    g.tube(p - Z * r * 0.59, p + Z * r * 0.32, r, r * 0.51, lamp, 28)
    g.tube(p + Z * r * 0.32, p + Z * r * 0.51, 0.079, 0.064, brass)
    for i in range(12):
        d = pol(i * tau / 12)
        g.tube(p - Z * r * 0.59 + d * r, p + Z * r * 0.32 + d * r * 0.51, 0.008, 0.008, walnut, 5)


def nightstand(g, x, y, z):
    g.box((x, y, z + 0.254), (0.54, 0.51, 0.5), walnut)
    g.box((x + 0.27, y, z + 0.358), (0.024, 0.44, 0.192), oak)
    g.box((x + 0.292, y, z + 0.363), (0.017, 0.16, 0.025), brass)
    g.tube((x, y, z + 0.49), (x, y, z + 0.81), 0.096, 0.069, brass, 20)
    g.tube((x, y, z + 0.739), (x, y, z + 0.995), 0.174, 0.124, lamp, 24)
    light("床头灯", "POINT", (x + 0.17, y, z + 0.864), (1, 0.64, 0.32), 24, 0.245)


def interiors():
    g = Geo()
    z = UP
    g.box((1.86, 3.58, z + 0.022), (3.19, 3.42, 0.04), teal)
    g.box((1.55, 3.58, z + 0.24), (2.24, 2.02, 0.33), walnut)
    g.box((0.461, 3.58, z + 0.655), (0.125, 2.29, 1.24), oakZ)
    for i in range(20):
        g.box((0.537, 3.58 + (i - 9.5) * 0.11, z + 0.794), (0.042, 0.092, 0.946), oakZ)
    g.box((1.57, 3.58, z + 0.519), (2.04, 1.98, 0.267), wool)
    for s in [-1, 1]:
        nightstand(g, 0.811, 3.58 + s * 1.49, z)
    g.finish("阁楼 · 双人床、床头灯与毯子", loft, 0.035)
    g = Geo()
    g.box((-0.069, 3.52, z + 1.375), (0.105, 3.86, 2.74), plaster)
    for y in [1.66, 5.38]:
        g.box((-0.123, y, z + 1.36), (0.156, 0.15, 2.73), oakZ)
    for k in range(6):
        g.box((-0.29, 3.51, z + 0.35 + k * 0.41), (0.404, 3.64, 0.045), oak)
        for j in range(35):
            if j % 11 in (0, 1, 2):
                continue
            h = U(0.19, 0.37)
            g.box(
                (-0.328, 1.91 + j * 0.091, z + 0.377 + k * 0.41 + h / 2),
                (0.226, 0.078, h),
                pick([teal, wool, clay, moss, saffron]),
            )
    g.box((2.14, 0.9, z + 0.778), (2.41, 0.639, 0.079), walnut)
    for x in [1.084, 3.18]:
        g.box((x, 0.9, z + 0.367), (0.11, 0.52, 0.735), oak)
    for sx in [-1, 1]:
        for sy in [-1, 1]:
            g.bar(
                (2.12 + sx * 0.224, 1.46 + sy * 0.171, z),
                (2.12 + sx * 0.177, 1.46 + sy * 0.146, z + 0.458),
                0.043,
                0.043,
                oakZ,
            )
        g.bar((2.12 + sx * 0.2, 1.3, z + 0.20), (2.12 + sx * 0.2, 1.62, z + 0.20), 0.028, 0.028, oak)
    g.box((2.12, 1.46, z + 0.445), (0.511, 0.414, 0.048), walnut)
    g.box((2.12, 1.46, z + 0.496), (0.53, 0.438, 0.072), moss)
    g.box((1.63, 0.942, z + 0.832), (0.347, 0.243, 0.026), wool)
    for h in [0.819, 0.849]:
        g.box((1.63, 0.942, z + h), (0.36, 0.249, 0.006), teal)
    g.tube((1.522, 0.976, z + 0.859), (1.656, 1.029, z + 0.859), 0.006, 0.006, brass)
    # Painted timber skirting below the window, with a shadow line at the sill.
    g.box((2.12, 0.215, z + 0.557), (3.56, 0.04, 1.11), walnut)
    g.box((2.12, 0.258, z + 0.069), (3.56, 0.05, 0.138), oak)
    for i in range(12):
        g.box((0.493 + i * 0.296, 0.244, z + 0.606), (0.287, 0.041, 0.934), siding[i % 4])
    lantern(g, (2.91, 0.94, z + 0.812), 1.32)
    pendant(g, (3.56, 3.36, z + 2.95), RIDGE - 0.158, 0.416)
    pendant(g, (1.32, 1.18, z + 2.087), 7.91, 0.221)
    g.finish("书架与老虎窗下的书桌", loft, 0.009)
    g = Geo()
    z = FF
    g.box((2.12, 2.77, z + 0.028), (3.49, 3.29, 0.053), moss)
    g.box((2.33, 3.672, z + 0.281), (3.19, 1.057, 0.388), wool)
    g.box((2.33, 4.114, z + 0.633), (3.19, 0.24, 0.797), wool)
    for j in range(3):
        g.box((1.367 + j * 0.961, 3.62, z + 0.53), (0.929, 0.738, 0.196), wool)
        g.box((1.367 + j * 0.961, 3.903, z + 0.836), (0.75, 0.26, 0.536), [saffron, wool, teal][j])
    for x in [0.83, 3.83]:
        g.box((x, 3.63, z + 0.547), (0.192, 1.03, 0.497), wool)
    g.tube((2.39, 2.111, z + 0.035), (2.39, 2.111, z + 0.448), 0.328, 0.241, walnut, 28)
    g.tube((2.39, 2.111, z + 0.448), (2.39, 2.111, z + 0.509), 0.676, 0.676, oak, 36)
    g.box((2.41, 2.179, z + 0.543), (0.291, 0.339, 0.059), teal)
    g.finish("客厅 · 沙发与圆几", rooms, 0.048)
    g = Geo()
    for x in [-4.82, -3.93, -3.04, -2.15, -1.26]:
        g.box((x, 7.431, z + 0.448), (0.873, 0.766, 0.897), teal)
        g.box((x, 7.026, z + 0.785), (0.24, 0.031, 0.027), brass)
    g.box((-3.06, 7.372, z + 0.94), (4.517, 0.91, 0.079), stone[4])
    g.box((-3.26, 4.127, z + 0.774), (1.163, 2.383, 0.074), oak)
    for i in [-1, 1]:
        for j in [-1, 1]:
            g.box((-3.26 + i * 0.426, 4.13 + j * 0.99, z + 0.378), (0.079, 0.079, 0.759), walnut)
            g.box((-3.26 + i * 0.793, 4.13 + j * 0.578, z + 0.444), (0.51, 0.503, 0.075), oak)
            g.box((-3.26 + i * 1.018, 4.13 + j * 0.578, z + 0.666), (0.059, 0.507, 0.527), teal)
            for q in [-0.19, 0.19]:
                for w in [-0.19, 0.19]:
                    g.box(
                        (-3.26 + i * 0.793 + q, 4.13 + j * 0.578 + w, z + 0.221),
                        (0.047, 0.047, 0.438),
                        walnut,
                    )
    g.box((-2.52, 0.445, z + 0.744), (1.34, 0.653, 1.49), stone[1])
    g.box((-2.52, 0.79, z + 0.588), (0.927, 0.057, 0.773), black)
    g.box((-2.52, 0.821, z + 0.599), (0.73, 0.032, 0.574), shadow)
    g.box((-2.52, 0.47, z + 1.545), (1.5, 0.905, 0.102), oak)
    for x, y, r in [(2.43, 2.115, 0.355), (-3.26, 4.13, 0.377), (4.29, 6.53, 0.209), (-0.52, 1.46, 0.216)]:
        pendant(g, (x, y, z + 2.224), UP - 0.158, r)
    g.finish("餐厨、灯具与壁炉", rooms, 0.012)
    for x, y, h, e in [
        (2.46, 2.12, 4.79, 510),
        (-0.32, 1.56, 4.78, 256),
        (-3.26, 4.13, 4.81, 422),
        (3.78, 3.98, 8.29, 310),
        (2.29, 1.12, 7.87, 119),
        (-2.45, 3, 7.43, 244),
    ]:
        light("室内暖光", "POINT", (x, y, h), (1, 0.765, 0.57), e * 0.54, 0.56)
    # Diffuse light entering through the dormer and the eastern picture window.
    for c, aim, w, h, power in [
        ((2.12, 0.52, 7.35), (1.24, 3.94, 5.9), 3.38, 1.42, 155),
        ((5.19, 3.78, 7.22), (0.63, 3.07, 5.78), 3.9, 2.56, 185),
        ((5.18, 4.1, 3.97), (0.28, 2.74, 2.1), 5.75, 2.3, 360),
    ]:
        fill = light("窗边漫射光", "AREA", c, (0.73, 0.86, 1), power, w)
        fill.data.shape = "RECTANGLE"
        fill.data.size_y = h
        fill.rotation_euler = (V(aim) - V(c)).to_track_quat("-Z", "Y").to_euler()
        fill.visible_glossy = False


interiors()


def planters():
    g = Geo()
    for x, y, h in [
        (4.91, -2.05, 0.76),
        (7.06, -1.71, 0.43),
        (-4.84, -1.04, 0.73),
        (-1.42, -0.695, 0.47),
        (5.94, 1.54, 0.44),
        (6.08, 6.51, 0.43),
        (2.058, -0.64, 0.35),
    ]:
        p = V((x, y, UP if y > 0 else FF - 0.025))
        g.tube(p, p + Z * h, h * 0.39, h * 0.546, clay if x < 5 else black, 48)
        g.tube(p + Z * h * 0.9, p + Z * h, h * 0.575, h * 0.575, clay if x < 5 else black, 48)
        g.tube(p + Z * h, p + Z * h * 1.01, h * 0.503, h * 0.503, shadow, 18)
        place(veranda if p.z < UP else loft, pick(shrubs), p + Z * h * 0.78, h * 0.89, U(0, tau))
    g.finish("陶盆", veranda, 0.007)
    g = Geo()
    for x in [-4.82, -3.43]:
        g.box((x, -2.46, FF + 0.234), (0.117, 0.143, 0.568), black)
    for k in range(5):
        for j in range(7 - k % 2):
            x = -4.719 + j * 0.197 + (k % 2) * 0.098
            p = V((x, -2.26, FF + 0.083 + k * 0.163))
            g.tube(p, p + Y * 0.452, 0.097, 0.091, bark, 10)
            g.tube(p - Y * 0.007, p - Y * 0.009, 0.082, 0.081, pick(flooring), 10)
    g.finish("廊下 · 劈柴架", veranda)
    g = Geo()
    p = V((3.447, -1.708, FF - 0.025))
    g.tube(p, p + Z * 0.412, 0.225, 0.124, black, 20)
    g.tube(p + Z * 0.412, p + Z * 0.469, 0.351, 0.351, oak, 24)
    lantern(g, p + Z * 0.469, 0.86)
    for x in [-5.09, -1.77, 1.37, 5.092]:
        p = V((x, -0.146, FF + 1.88))
        g.box(p + Y * 0.088, (0.153, 0.144, 0.361), black)
        g.tube(p, p + Z * 0.278, 0.078, 0.078, lamp, 12)
        g.tube(p + Z * 0.278, p + Z * 0.336, 0.123, 0.093, black, 12)
    for x in [-1.63, 2.133]:
        for y in [-2.6, -3.54]:
            p = V((x, y, ground(x, y)))
            if y > -3:
                p = V((x, y, FF - 0.025))
            else:
                p.x += 0.47 * (-1 if x < 0 else 1)
            lantern(g, p, 1.22)
    g.finish("户外小几与门廊灯", veranda, 0.004)
    chair(veranda, "休闲椅 · 米色", (2.602, -1.429, FF - 0.025), 0.41, cream)
    chair(veranda, "休闲椅 · 墨绿", (4.35, -1.39, FF - 0.025), -0.59, teal)


planters()


def textiles():
    g = Geo()
    # Fold the coverlet over both edges, with a striped throw over the foot.
    linenwhite = grain("棉被 · 本白", "aea48e", "efe9dc", None, 130, d=0.002)
    redcloth = grain("披毯 · 羊毛", "692b1c", "a14e33", None, 112, d=0.003)
    for throw in (False, True):
        w, h = 72, 94
        vs = []
        for j in range(h + 1):
            y = (j / h - 0.5) * 2.86
            side = max(0, abs(y) - 0.912)
            t = min(pi / 2, side / 0.149)
            drop = 0.149 * (1 - cos(t)) + max(0, side - 0.149 * pi / 2)
            for i in range(w + 1):
                x0 = (1.78 + 0.64 * i / w) if throw else (1.06 + 1.712 * i / w)
                dx = max(0, x0 - 2.51)
                v = N(x0 * 2, y * 2)
                shift = 0.028 if throw else 0
                x = min(x0, 2.51) + 0.129 * sin(min(pi / 2, dx / 0.129)) + 0.025 * v
                yy = (1 if y > 0 else -1) * (
                    min(0.912, abs(y)) + (0.139 + shift) * sin(t) + 0.048 * v * ease(t)
                )
                crease = 0.009 * sin(26 * x + v * 3) + 0.006 * sin(27 * y + v * 3)
                crease += 0.024 * N(x * 5, y * 2) + 0.009 * N(x * 19, y * 6)
                z = (
                    UP
                    + 0.793
                    + shift
                    - drop
                    - 0.153 * (1 - cos(min(pi / 2, dx / 0.129)))
                    - max(0, dx - 0.201)
                    + 0.067 * v
                    + crease
                )
                if not throw:
                    z += 0.058 * exp(-(((i - 4) / 4) ** 2))
                vs.append((x, 3.58 + yy, z))
        grid(g, vs, w + 1, h + 1, redcloth if throw else linenwhite)
        if throw:
            for j in range(h):
                for i in [4, 5, 10, 61, 66, 67]:
                    g.idx[-w * h + j * w + i] = 0
    o = g.finish("棉被与条纹羊毛披毯", loft, smooth=True)
    o.modifiers.new("织物厚度", "SOLIDIFY").thickness = 0.025
    g = Geo()
    for s in [-1, 1]:
        for sign in [-1, 1]:
            vs = []
            for j in range(30):
                v = (j / 29 - 0.5) * 2
                for i in range(30):
                    u = (i / 29 - 0.5) * 2
                    h = (max(0, 1 - abs(u) ** 2.5) * max(0, 1 - abs(v) ** 2.5)) ** 0.56
                    vs.append(
                        (
                            0.915 + 0.31 * u * (1 - 0.071 * v * v),
                            3.58 + s * 0.482 + 0.475 * v * (1 - 0.096 * u * u),
                            UP + 0.795 + 0.158 * sign * h - 0.102 * u + 0.017 * sin(16 * v) * u**4,
                        )
                    )
            if sign < 0:
                vs.reverse()
            grid(g, vs, 30, 30, linenwhite)
    g.finish("蓬松靠枕", loft, smooth=True)
    g = Geo()
    for k in [-1, 1]:
        for w in [1.42, 1.46, 1.53]:
            g.box((1.86 + k * w, 3.58, UP + 0.044), (0.023, w * 2 + 0.11, 0.004), canvas)
            g.box((1.86, 3.58 + k * (w + 0.055), UP + 0.044), (2 * w, 0.021, 0.004), canvas)
    for i in range(78):
        g.box((3.49, 1.919 + i * 0.043, UP + 0.031), (0.115, 0.016, 0.013), canvas)
    g.finish("床边地毯 · 编织镶边", loft)
    # A framed landscape in three tones, cut from painted wood.
    g = Geo()
    z = UP + 1.975
    g.box((0.025, 3.58, z), (0.065, 1.79, 0.956), walnut)
    g.box((0.064, 3.58, z), (0.025, 1.723, 0.886), cream)
    g.box((0.08, 3.58, z), (0.013, 1.59, 0.753), canvas)
    g.tube((0.089, 3.79, z + 0.165), (0.097, 3.79, z + 0.165), 0.12, 0.12, rust, 48)
    for k, m in enumerate([moss, teal, walnut]):
        vs = []
        for i in range(88):
            u = i / 87
            ht = 0.082 - 0.124 * k + 0.085 * sin(u * 8 + k * 3) + 0.114 * N(u * 6, 2 * k + 1)
            vs.extend([(0.105 + 0.005 * k, 2.79 + u * 1.58, z + v) for v in [-0.37, ht]])
        grid(g, vs, 2, 88, m)
    g.finish("床头画 · 远山", loft, 0.002)
    g = Geo()
    for i, m in enumerate([teal, cream, clay, moss]):
        a = [0.034, -0.025, 0.068, -0.087][i]
        axes = (pol(a), Z.cross(pol(a)), Z)
        p = V((2.586, 0.977, UP + 0.845 + i * 0.054))
        width = 0.235 - i * 0.008
        g.box(p, (width, 0.296, 0.045), wool, axes)
        for h in [-0.024, 0.024]:
            g.box(p + Z * h, (width + 0.015, 0.316, 0.006), m, axes)
        g.box(p + axes[1] * 0.152, (width + 0.014, 0.012, 0.054), m, axes)
        for side in [-1, 1]:
            g.box(p + axes[1] * 0.158 + axes[0] * side * 0.08, (0.005, 0.004, 0.045), brass, axes)
    p = V((1.133, 0.76, UP + 0.823))
    g.tube(p, p + Z * 0.202, 0.083, 0.109, teal, 22)
    g.tube(p + Z * 0.202, p + Z * 0.29, 0.112, 0.05, teal, 22)
    for i in range(9):
        q = p + Z * 0.21
        r = p + jitter() * 0.161 + Z * U(0.49, 0.835)
        g.tube(q, r, 0.006, 0.005, moss, 6)
        spray(g, q.lerp(r, 0.43), (r - q).normalized(), 0.22, leaves[2], moss)
    g.finish("陶瓶与书", loft, 0.003)


textiles()


def save_project():
    for m in bpy.data.materials:
        if m.node_tree:
            distribute_nodes(m.node_tree)
    sc["外墙至正前方水线（米）"] = -shore(0)
    sc["钓鱼平台（米）"] = "5.34 × 4.94"
    sc["一层 / 阁楼标高（米）"] = [FF, UP]
    sc["查看方式"] = "时间轴 1–6 切换六个静态机位"
    sc.frame_start = 1
    sc.frame_end = len(cameras)
    for i, cam in enumerate(cameras, 1):
        sc.timeline_markers.new(cam.name, frame=i).camera = cam
        cam.data.passepartout_alpha = 0.93
    sc.frame_set(1)
    sc.camera = cameras[0]
    sc.render.filepath = "//渲染/松湾湖居_"
    sc.cycles.samples = 16
    sc.cycles.adaptive_threshold = 0.045
    for screen in bpy.data.screens:
        for a in screen.areas:
            if a.type != "VIEW_3D":
                continue
            space = a.spaces.active
            space.clip_end = 4300
            space.clip_start = 0.05
            space.overlay.show_overlays = False
            space.shading.color_type = "MATERIAL"
            if space.shading.type == "SOLID" and space.shading.light == "STUDIO":
                space.shading.studio_light = "paint.sl"
            space.shading.show_cavity = True
            space.shading.cavity_type = "WORLD"
            space.shading.cavity_valley_factor = 0.48
            space.shading.show_specular_highlight = False
            space.region_3d.view_location = (0, -6, 2.7)
            space.region_3d.view_distance = 32
            space.region_3d.view_perspective = "CAMERA"
            space.region_3d.view_camera_zoom = 9
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "松湾湖居.blend"), compress=True)
    if "--" in sys.argv and "render" in sys.argv[sys.argv.index("--") + 1 :]:
        for index in [1, 3, 2, 4, 5, 6]:
            cam = cameras[index - 1]
            sc.frame_set(index)
            assert sc.camera == cam
            sc.render.filepath = str(ROOT / (cam.name.replace(" · ", "_") + ".png"))
            print("Rendering", cam.name, flush=True)
            bpy.ops.render.render(write_still=True)


save_project()
