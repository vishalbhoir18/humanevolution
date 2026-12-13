"""glTF export and animation preview helpers."""
import bpy


def preview(arm, name):
    """Make the named action the active one (for renders)."""
    ad = arm.animation_data
    for tr in ad.nla_tracks:
        tr.mute = True
    act = bpy.data.actions.get(name)
    ad.action = act
    if act is not None:
        try:
            ad.action_slot = act.slots[0]
        except Exception:
            pass


def end_preview(arm):
    ad = arm.animation_data
    ad.action = None
    for tr in ad.nla_tracks:
        tr.mute = False
    for pb in arm.pose.bones:
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.location = (0, 0, 0)


def export_glb(path, objects, jpeg_quality=88):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objects:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", use_selection=True,
        export_apply=False, export_yup=True,
        export_texcoords=True, export_normals=True, export_tangents=False,
        export_materials="EXPORT", export_image_format="AUTO", export_jpeg_quality=jpeg_quality,
        export_skins=True, export_influence_nb=4, export_def_bones=False,
        export_rest_position_armature=True,
        export_animations=True, export_animation_mode="NLA_TRACKS",
        export_force_sampling=True, export_optimize_animation_size=True,
        export_morph=True, export_morph_normal=False, export_morph_tangent=False,
        export_cameras=False, export_lights=False, export_extras=False,
    )
    return path


def fix_quaternion_continuity(path):
    """Make consecutive rotation keys in a .glb take the short way round.

    q and -q are the same rotation, and the exporter may alternate between
    them from one sampled frame to the next.  Viewers that interpolate the
    raw components would then spin the joint through 360 degrees between two
    frames.  This flips signs in place so neighbouring keys always agree.
    """
    import json
    import struct

    import numpy as np
    with open(path, "rb") as f:
        blob = bytearray(f.read())
    jlen = struct.unpack_from("<I", blob, 12)[0]
    doc = json.loads(bytes(blob[20:20 + jlen]))
    base = 20 + jlen + 8
    done, flips = set(), 0
    for a in doc.get("animations", []):
        for ch in a["channels"]:
            if ch["target"]["path"] != "rotation":
                continue
            ai = a["samplers"][ch["sampler"]]["output"]
            if ai in done:
                continue
            done.add(ai)
            acc = doc["accessors"][ai]
            if acc["componentType"] != 5126 or acc["type"] != "VEC4":
                continue
            bv = doc["bufferViews"][acc["bufferView"]]
            off = base + bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
            q = np.frombuffer(bytes(blob[off:off + acc["count"] * 16]), dtype="<f4").reshape(-1, 4).copy()
            for i in range(1, len(q)):
                if float(np.dot(q[i], q[i - 1])) < 0:
                    q[i] = -q[i]
                    flips += 1
            blob[off:off + acc["count"] * 16] = q.astype("<f4").tobytes()
            if "min" in acc:
                acc["min"], acc["max"] = [float(v) for v in q.min(0)], [float(v) for v in q.max(0)]
    new_json = json.dumps(doc, separators=(",", ":")).encode()
    new_json += b" " * ((4 - len(new_json) % 4) % 4)
    out = bytearray(blob[:12])
    out += struct.pack("<I", len(new_json)) + b"JSON" + new_json + bytes(blob[20 + jlen:])
    struct.pack_into("<I", out, 8, len(out))
    with open(path, "wb") as f:
        f.write(out)
    return flips


def compact_glb(path):
    """Shrink a GLB without changing how it looks: skin weights become
    normalised bytes and texture coordinates that stay inside 0..1 become
    normalised 16-bit values (both allowed by core glTF 2.0, no extension).
    The binary chunk is repacked so the old float data is dropped."""
    import json
    import struct
    import numpy as np
    with open(path, "rb") as f:
        blob = f.read()
    jlen = struct.unpack_from("<I", blob, 12)[0]
    doc = json.loads(blob[20:20 + jlen])
    bin0 = 20 + jlen + 8
    binlen = struct.unpack_from("<I", blob, 20 + jlen)[0]
    data = blob[bin0:bin0 + binlen]
    views = [bytes(data[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]) for v in doc["bufferViews"]]
    NT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def read(acc):
        """Float accessor -> (count, components) array (handles byteStride)."""
        bv = doc["bufferViews"][acc["bufferView"]]
        n, k = acc["count"], NT[acc["type"]]
        stride = bv.get("byteStride", 4 * k)
        return np.ndarray((n, k), dtype="<f4", buffer=views[acc["bufferView"]],
                          offset=acc.get("byteOffset", 0), strides=(stride, 4)).astype(np.float32)

    def replace(ai, arr, ctype, normalized=True):
        acc = doc["accessors"][ai]
        views.append(arr.tobytes())
        doc["bufferViews"].append(dict(buffer=0, byteLength=len(views[-1]),
                                       target=doc["bufferViews"][acc["bufferView"]].get("target", 34962)))
        acc["bufferView"] = len(doc["bufferViews"]) - 1
        acc.pop("byteOffset", None)
        acc["componentType"] = ctype
        acc["normalized"] = normalized
        acc.pop("min", None)
        acc.pop("max", None)

    done = set()
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            for name, ai in prim["attributes"].items():
                if ai in done:
                    continue
                acc = doc["accessors"][ai]
                if acc.get("componentType") != 5126 or "bufferView" not in acc or "sparse" in acc:
                    continue
                if name.startswith("WEIGHTS_"):
                    w = read(acc)
                    w = w / np.maximum(w.sum(1, keepdims=True), 1e-9)
                    q = np.floor(w * 255 + 0.5).astype(np.int32)
                    err = 255 - q.sum(1)                       # make each row sum to exactly 255
                    q[np.arange(len(q)), np.argmax(q, axis=1)] += err
                    replace(ai, np.clip(q, 0, 255).astype(np.uint8), 5121)
                    done.add(ai)
                elif name.startswith("TEXCOORD_"):
                    uv = read(acc)
                    if uv.min() >= 0.0 and uv.max() <= 1.0:
                        replace(ai, np.floor(uv * 65535 + 0.5).astype(np.uint16), 5123)
                        done.add(ai)
    # repack: keep only referenced views, 4-byte aligned
    used = set()
    for acc in doc["accessors"]:
        if "bufferView" in acc:
            used.add(acc["bufferView"])
        sp = acc.get("sparse")
        if sp:
            used.update((sp["indices"]["bufferView"], sp["values"]["bufferView"]))
    for im in doc.get("images", []):
        if "bufferView" in im:
            used.add(im["bufferView"])
    order = sorted(used)
    remap = {old: new for new, old in enumerate(order)}
    out = bytearray()
    new_views = []
    for old in order:
        while len(out) % 4:
            out.append(0)
        v = dict(doc["bufferViews"][old])
        v["byteOffset"] = len(out)
        v["byteLength"] = len(views[old])
        new_views.append(v)
        out += views[old]
    while len(out) % 4:
        out.append(0)
    doc["bufferViews"] = new_views
    for acc in doc["accessors"]:
        if "bufferView" in acc:
            acc["bufferView"] = remap[acc["bufferView"]]
        sp = acc.get("sparse")
        if sp:
            sp["indices"]["bufferView"] = remap[sp["indices"]["bufferView"]]
            sp["values"]["bufferView"] = remap[sp["values"]["bufferView"]]
    for im in doc.get("images", []):
        if "bufferView" in im:
            im["bufferView"] = remap[im["bufferView"]]
    doc["buffers"] = [dict(byteLength=len(out))]
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(out)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A))
        f.write(js)
        f.write(struct.pack("<II", len(out), 0x004E4942))
        f.write(out)
    return path
