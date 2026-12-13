"""UE 5.8, conform stage, first step when conform.from_character is set: start from a MetaHuman Character the user already edited in
MetaHuman Creator. Copies it to <root>/<name>/Src, exports its head skeletal mesh (export_geometry) to <work>/mh/char_head.glb (bl_char_head.py
keeps the skin and writes head_ue.txt), and renders <work>/mh/portrait.png + camera.json of that head with a scene capture, so the conform
stage can fit the copy to its own face (and, with conform.body_mesh, to a new body) the same way as a scanned head.
The capture waits until the picture stops changing (materials compile in the background in a fresh editor). Run through run.py."""
import unreal, os, sys, json, traceback
sys.path.insert(0, os.environ["MHP_SCRIPTS"])
import mhp_common as C

cfg = C.load(); P = C.derive(cfg)
S = C.Stage("char_head", P, unreal.log_warning)
L = S.L
EAL = unreal.EditorAssetLibrary
SRC = P["char_pkg"].rsplit("/", 1)[0] + "/Src"
st = {"n": 0, "shots": 0, "prev": None, "stable": 0}


def finish():
    try: unreal.unregister_slate_post_tick_callback(st["h"])
    except Exception: pass
    S.finish()
    unreal.SystemLibrary.quit_editor()


try:
    sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
    src = cfg["conform"]["from_character"]
    if not EAL.does_asset_exist(src): raise RuntimeError(f"conform.from_character not found: {src}")
    if EAL.does_directory_exist(SRC): EAL.delete_directory(SRC)
    dup = EAL.duplicate_asset(src, f"{SRC}/MHC_{P['name']}_Src")
    if not sub.try_add_object_to_edit(dup): raise RuntimeError("cannot edit the copy")
    g = unreal.MetaHumanGeometryExportParams(); g.project_path = SRC; g.head_skeletal_mesh = True; g.overwrite_existing_assets = True
    unreal.MetaHumanCharacterExportBlueprintLibrary.export_geometry(dup, g)
    sub.remove_object_to_edit(dup)
    head = None
    for a in EAL.list_assets(SRC, recursive=True):
        o = unreal.load_asset(a)
        if isinstance(o, unreal.SkeletalMesh) and "head" in a.lower(): head = o; S.info["head_mesh"] = a
    if head is None: raise RuntimeError(f"no head skeletal mesh exported into {SRC}: {list(EAL.list_assets(SRC, recursive=True))}")
    S.info["materials"] = [str(m.material_slot_name) for m in head.materials]
    os.makedirs(P["mh"], exist_ok=True)
    t = unreal.AssetExportTask(); t.object = head; t.filename = f"{P['mh']}/char_head.glb"; t.automated = True; t.prompt = False; t.replace_identical = True
    t.exporter = unreal.GLTFSkeletalMeshExporter()
    o = unreal.GLTFExportOptions(); o.default_level_of_detail = 0; o.bake_material_inputs = unreal.GLTFMaterialBakeMode.DISABLED
    o.export_morph_targets = False; o.export_animation_sequences = False; t.options = o
    if not unreal.Exporter.run_asset_export_task(t): raise RuntimeError("glb export failed")
    L(f"head {S.info['head_mesh']} materials {S.info['materials']} -> char_head.glb")
    # portrait: the head alone, soft even light, camera like the export stage's (yaw -90 looking at the face from +Y, fov 20, 1024 px)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level(f"{SRC}/L_Portrait")
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    act = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, unreal.Vector(0, 0, 0))
    act.skeletal_mesh_component.set_skeletal_mesh_asset(head)
    b = head.get_bounds(); top = b.origin.z + b.box_extent.z
    sky = eas.spawn_actor_from_class(unreal.SkyLight, unreal.Vector(0, 0, 300)); sky.light_component.set_editor_property("intensity", 1.5)
    key = eas.spawn_actor_from_class(unreal.DirectionalLight, unreal.Vector(0, 300, 200), unreal.Rotator(pitch=-15, yaw=-90, roll=0))
    key.light_component.set_editor_property("intensity", 3.0)
    loc = [b.origin.x, b.origin.y + 95.0, top - 11.0]  # the export stage's camera: about 91 cm in front of the head, 11 cm below the crown
    cam = eas.spawn_actor_from_class(unreal.SceneCapture2D, unreal.Vector(*loc), unreal.Rotator(pitch=0, yaw=-90, roll=0))
    W = unreal.EditorLevelLibrary.get_editor_world()
    rt = unreal.RenderingLibrary.create_render_target2d(W, 1024, 1024, unreal.TextureRenderTargetFormat.RTF_RGBA8)
    cc = cam.capture_component2d; cc.texture_target = rt; cc.fov_angle = 20.0; cc.capture_source = unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR
    unreal.SystemLibrary.execute_console_command(W, "r.Streaming.FullyLoadUsedTextures 1")
    json.dump({"location": loc, "rotation": {"pitch": 0, "yaw": -90, "roll": 0}, "fov": 20.0, "res": 1024, "from_character": src},
              open(f"{P['mh']}/camera.json", "w"), indent=1)
    S.info["camera"] = loc
    L(f"camera {loc}; waiting for a stable picture")

    def sample():
        px = []
        for y in range(200, 900, 70):
            for x in range(250, 800, 70):
                c = unreal.RenderingLibrary.read_render_target_pixel(W, rt, x, y); px.append((c.r, c.g, c.b))
        return px

    def tick(dt):
        try:
            st["n"] += 1
            if st["n"] % 90: return
            cc.capture_scene(); s = sample(); st["shots"] += 1
            if st["prev"] is not None:
                diff = max(abs(a - b) for p, q in zip(s, st["prev"]) for a, b in zip(p, q))
                st["stable"] = st["stable"] + 1 if diff <= 2 else 0
                L(f"capture {st['shots']}: max change {diff}")
            st["prev"] = s
            if (st["stable"] >= 3 and st["shots"] >= 6) or st["shots"] >= 60:
                unreal.RenderingLibrary.export_render_target(W, rt, P["mh"], "portrait.png")
                S.info["captures"] = st["shots"]; S.info["stable"] = st["stable"] >= 3
                S.ok = os.path.isfile(f"{P['mh']}/portrait.png")
                L(f"portrait saved after {st['shots']} captures (stable {S.info['stable']})")
                finish()
        except Exception:
            L("EXC " + traceback.format_exc()); finish()

    st["h"] = unreal.register_slate_post_tick_callback(tick)
except Exception:
    L("EXC " + traceback.format_exc())
    finish()
