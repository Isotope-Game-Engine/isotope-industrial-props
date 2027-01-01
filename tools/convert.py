"""Makes one light model for Isotope from a SimReady asset.

    python3 convert.py ASSET_FOLDER OUTPUT.glb TRIANGLES TEXTURE_SIZE [TURN] [ORIGIN] [PARTS] [WITHOUT]

Needs the Python packages bpy (Blender 5.3) and usd-core, and `isotope-editor`,
named by the variable ISOTOPE_EDITOR. TURN is in degrees around Z, so that the
front looks along -Y. ORIGIN is floor, wall (the middle of the back) or ceiling.
Parts shorter than the share PARTS of the whole, 0.025 unless given, are left out.
WITHOUT names materials to leave out, with commas, such as those of brand names.
"""
import bpy, bmesh, glob, json, math, os, random, shutil, subprocess, sys, tempfile, time
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

asset, out, target, tex = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
turn = float(sys.argv[5]) if len(sys.argv) > 5 else 0
origin = sys.argv[6] if len(sys.argv) > 6 else "floor"
smallest = float(sys.argv[7]) if len(sys.argv) > 7 else 0.025
leave_out = sys.argv[8].split(",") if len(sys.argv) > 8 else []
EDITOR = os.environ.get("ISOTOPE_EDITOR", "isotope-editor")
name = os.path.splitext(os.path.basename(out))[0]
start = time.time()

bpy.ops.wm.read_factory_settings(use_empty=True)
source = glob.glob(f"{asset}/simready_usd/*.usd*")[0]
# Without instancing, or meshes lose their place.
bpy.ops.wm.usd_import(filepath=source, import_guide=False, import_proxy=False, import_lights=False,
                      import_cameras=False, import_visible_only=True, support_scene_instancing=False)
# Some colors are only in the other kind of material, which Blender doesn't read.
here = os.path.dirname(os.path.abspath(__file__))
tints = json.loads(subprocess.run([sys.executable, "-I", f"{here}/tint.py", source], capture_output=True, text=True,
                                  check=True).stdout.strip().split("\n")[-1])

def image_behind(socket, depth=0):
    if not socket.is_linked or depth > 6:
        return None
    node = socket.links[0].from_node
    if node.type == "TEX_IMAGE":
        return node.image
    return next((i for s in node.inputs for i in [image_behind(s, depth + 1)] if i), None)

known = {}

def see_through(material):
    """Glass is left out, and stickers are baked on top of the rest."""
    shader = next((n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if not shader:
        return "solid"
    alpha = shader.inputs["Alpha"]
    if not alpha.is_linked:
        return "glass" if alpha.default_value < 0.6 or shader.inputs["Transmission Weight"].default_value > 0.5 else "solid"
    image = image_behind(alpha)
    if not image or not image.has_data and not image.pixels:
        return "solid"
    channel = 3 if alpha.links[0].from_socket.name == "Alpha" else 0
    if (image.name, channel) not in known:
        values = np.empty(len(image.pixels), dtype=np.float32)
        image.pixels.foreach_get(values)
        known[image.name, channel] = "sticker" if (values[channel::4] < 0.5).mean() > 0.03 else "solid"
    return known[image.name, channel]

kinds, switches, missing = {}, [], set()
for m in bpy.data.materials:
    if not m.node_tree:
        continue
    tree = m.node_tree
    shader = next((n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    end = next((n for n in tree.nodes if n.type == "OUTPUT_MATERIAL"), None)
    if not (shader and end):
        continue
    kinds[m.name] = "glass" if any(k in m.name for k in leave_out) else see_through(m)
    shows = tree.nodes.new("ShaderNodeEmission")
    base, color = shader.inputs["Base Color"], shows.inputs["Color"]
    if base.is_linked and not image_behind(base):
        missing.add(m.name)
    if base.is_linked:
        tree.links.new(base.links[0].from_socket, color)
        tint = tints.get(m.name.split(".")[0])
        if tint:
            times = tree.nodes.new("ShaderNodeVectorMath")
            times.operation = "MULTIPLY"
            tree.links.new(base.links[0].from_socket, times.inputs[0])
            times.inputs[1].default_value = tint
            tree.links.new(times.outputs[0], color)
    else:
        color.default_value = base.default_value
    if "glass" in m.name and kinds[m.name] == "solid":
        # Windows that the file calls solid would be white.
        for link in list(color.links):
            tree.links.remove(link)
        color.default_value = (0.02, 0.03, 0.035, 1)
    tree.links.new(shows.outputs[0], end.inputs["Surface"])
    if kinds[m.name] == "sticker":
        alpha = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(shader.inputs["Alpha"].links[0].from_socket, alpha.inputs["Color"])
        switches.append((tree, alpha, end))

if missing:
    sys.exit("Error: a picture is missing for " + ", ".join(sorted(missing)))

meshes = [o for o in bpy.data.objects if o.type == "MESH"]
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    if o.data.users > 1:
        o.data = o.data.copy()
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
if len(meshes) > 1:
    bpy.ops.object.join()
full = bpy.context.object
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
full.data.transform(Matrix.Rotation(math.radians(turn), 4, "Z"))
size = max(full.dimensions)
triangles = lambda o: sum(len(p.vertices) - 2 for p in o.data.polygons)
before, materials = triangles(full), len(full.data.materials)

def only(kind, keep_shape=True):
    copy = full.copy()
    copy.data = full.data.copy()
    bpy.context.collection.objects.link(copy)
    slots = [kinds.get(m.name, "solid") if m else "solid" for m in copy.data.materials]
    bm = bmesh.new()
    bm.from_mesh(copy.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if (slots[f.material_index] if slots else "solid") != kind], context="FACES")
    bm.to_mesh(copy.data)
    bm.free()
    return copy

solid, stickers = only("solid"), only("sticker")
if not len(solid.data.polygons):
    sys.exit("Error: nothing solid")
bpy.data.objects.remove(full)

low = solid.copy()
bm = bmesh.new()
bm.from_mesh(solid.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=min(0.0005, size * 0.0005))
bmesh.ops.triangulate(bm, faces=bm.faces)
bm.normal_update()
# What nobody can see from outside goes first.
space, rays = BVHTree.FromBMesh(bm), []
random.seed(1)
while len(rays) < (32 if len(bm.faces) < 200000 else 10):
    rays.append(Vector([random.gauss(0, 1) for _ in range(3)]).normalized())
hidden = []
for f in bm.faces:
    middle, up = f.calc_center_median(), f.normal
    # The corners count too: the middle of a long face may be inside something.
    points = [middle] + [middle.lerp(v.co, 0.9) for v in f.verts]
    if up.length < 0.5 or all(
            space.ray_cast(p + up * size * 2e-4, r if r.dot(up) > 0 else -r)[0] for p in points for r in rays):
        hidden.append(f)
bmesh.ops.delete(bm, geom=hidden, context="FACES")
# Then parts that are too small to matter, such as screws.
seen, drop = set(), []
for first in bm.verts:
    if first in seen:
        continue
    seen.add(first)
    todo, part = [first], []
    while todo:
        v = todo.pop()
        part.append(v)
        for e in v.link_edges:
            w = e.other_vert(v)
            if w not in seen:
                seen.add(w)
                todo.append(w)
    if not first.link_faces or max(max(v.co[i] for v in part) - min(v.co[i] for v in part) for i in range(3)) < size * smallest:
        drop += part
bmesh.ops.delete(bm, geom=drop, context="VERTS")
bare = bpy.data.meshes.new("bare")
bm.to_mesh(bare)
low.data = bpy.data.meshes.new("low")
low.data.from_pydata([v.co[:] for v in bare.vertices], [], [p.vertices[:] for p in bare.polygons])
bm.free()
bpy.context.collection.objects.link(low)

if triangles(low) > target:
    # Isotope's own reduction, on the shape alone: edges of textures would only be in its way.
    with tempfile.TemporaryDirectory() as folder:
        run = lambda *a: subprocess.run([EDITOR, "--workspace", folder, *a], capture_output=True, text=True)
        made = run("create-project", "--folder", "p", "--author", "nobody")
        with open(f"{folder}/p/isotope.toml", "a") as f:
            f.write(f'\n[models.large_object]\ntriangles = {target}\n[model_types]\n"models/o.glb" = "large_object"\n')
        bpy.ops.object.select_all(action="DESELECT")
        low.select_set(True)
        low.data.shade_smooth()
        bpy.ops.export_scene.gltf(filepath=f"{folder}/p/in.glb", use_selection=True, export_format="GLB", export_materials="NONE")
        result = run("reduce-model", "--folder", "p", "--model", "in.glb", "--output", "p/models/o.glb")
        if result.returncode:
            sys.exit("Error: " + made.stderr + result.stderr)
        old = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=f"{folder}/p/models/o.glb")
    new = [o for o in bpy.data.objects if o not in old]
    mesh = next(o for o in new if o.type == "MESH")
    mesh.data.transform(mesh.matrix_world)
    low.data = mesh.data.copy()
    for o in new:
        bpy.data.objects.remove(o)
    bm = bmesh.new()
    bm.from_mesh(low.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(low.data)
    bm.free()

bpy.ops.object.select_all(action="DESELECT")
low.select_set(True)
bpy.context.view_layer.objects.active = low
while low.data.uv_layers:
    low.data.uv_layers.remove(low.data.uv_layers[0])
low.data.uv_layers.new(name="UVMap")
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=3 / tex, rotate_method="AXIS_ALIGNED")
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
# Large flat sides stay flat, although they share points with round edges.
flat = low.modifiers.new("flat", "WEIGHTED_NORMAL")
flat.keep_sharp, flat.weight = True, 100
bpy.ops.object.modifier_apply(modifier="flat")

low.data.materials.clear()
material = bpy.data.materials.new(name)
material.use_nodes = True
low.data.materials.append(material)
picture = material.node_tree.nodes.new("ShaderNodeTexImage")
material.node_tree.nodes.active = picture
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.world = scene.world or bpy.data.worlds.new("world")
scene.world.light_settings.distance = size * 0.15

def bake(kind, samples, space, sources, clear=0.0):
    image = bpy.data.images.new(kind, tex, tex, alpha=True)
    image.generated_color = (0, 0, 0, clear)
    image.colorspace_settings.name = space
    picture.image = image
    scene.cycles.samples = samples
    bpy.ops.object.select_all(action="DESELECT")
    for o in (solid, stickers):
        o.hide_render = o is not sources
    sources.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low
    bpy.ops.object.bake(type=kind, use_selected_to_active=True, cage_extrusion=size * 0.025, max_ray_distance=size * 0.08, margin=4)
    return np.array(image.pixels[:]).reshape(-1, 4)

color = bake("EMIT", 4, "sRGB", solid)
print("MISS", name, round(float((color[:, 3] < 0.5).mean()), 3), round(float(color[:, 3].max()), 2))
color = color[:, :3]
shadow = bake("AO", 24, "Non-Color", solid)[:, :3]
if len(stickers.data.polygons):
    over = bake("EMIT", 4, "sRGB", stickers)
    for tree, alpha, end in switches:
        tree.links.new(alpha.outputs[0], end.inputs["Surface"])
    share = bake("EMIT", 4, "Non-Color", stickers)[:, :1]
    color = color * (1 - share) + over[:, :3] * share
# The engine shows no reflections, so what is black would look like a hole. Lift it a little.
color = 0.09 + 0.91 * color * (0.45 + 0.55 * shadow)
final = bpy.data.images.new(name, tex, tex)
final.pixels = np.concatenate([color, np.ones((len(color), 1))], axis=1).clip(0, 1).ravel().tolist()
final.pack()
picture.image = final
shader = next(n for n in material.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
material.node_tree.links.new(picture.outputs["Color"], shader.inputs["Base Color"])

ends = [(min(v.co[i] for v in low.data.vertices), max(v.co[i] for v in low.data.vertices)) for i in range(3)]
middle = [(a + b) / 2 for a, b in ends]
place = {"floor": (middle[0], middle[1], ends[2][0]), "wall": (middle[0], ends[1][1], middle[2]),
         "ceiling": (middle[0], middle[1], ends[2][1])}[origin]
low.data.transform(Matrix.Translation(-Vector(place)))
bpy.data.objects.remove(solid)
bpy.data.objects.remove(stickers)
bpy.ops.object.select_all(action="DESELECT")
low.select_set(True)
low.name = name
bpy.ops.export_scene.gltf(filepath=out, use_selection=True, export_format="GLB", export_image_format="JPEG", export_jpeg_quality=88)
count = {k: list(kinds.values()).count(k) for k in ("glass", "sticker")}
print(f"DONE {name}: {before} -> {triangles(low)} triangles, {materials} -> 1 materials, {count}, "
      f"{os.path.getsize(out) // 1024} KB, {time.time() - start:.0f} s")
