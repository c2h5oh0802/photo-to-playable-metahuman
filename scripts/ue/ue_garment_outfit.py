"""Headless UE 5.8, garment stage "outfit": turn a garment GLB (already fitted on Epic's bodyShapeB source body) into a MetaHuman
parametric outfit. Run through garment.py.
GLB -> StaticMesh (materials made two-sided) -> Cloth Asset (copy of Epic's DF_DG_bodyShapeB graph: static mesh import + skin weights
transferred from bodyShapeB) -> Outfit Asset (copy of OA_DefaultGarment: MakeResizableOutfitTemplate) -> Wardrobe Item (copy of
WI_DefaultGarment, its body mask removed). Everything goes to <GARM_ROOT>/<GARM_NAME>/; an earlier folder of that name is deleted first.
env GARM_GLB, GARM_NAME (e.g. TechJacket), GARM_ROOT (default /Game/Garments), GARM_OUT (result json path)."""
import unreal, os, json, traceback

GLB = os.environ["GARM_GLB"]; NAME = os.environ["GARM_NAME"]; OUT = os.environ["GARM_OUT"]
DST = os.environ.get("GARM_ROOT", "/Game/Garments").rstrip("/") + f"/{NAME}"
EPIC = "/MetaHumanCharacter/Optional/Clothing"
EAL = unreal.EditorAssetLibrary
res = {"ok": False, "steps": {}}


def L(k, v):
    res["steps"][k] = v; unreal.log_warning(f"[GARM] {k}: {v}")


def dup(src, dst):
    if EAL.does_asset_exist(dst): EAL.delete_asset(dst)
    a = EAL.duplicate_asset(src, dst)
    if a is None: raise RuntimeError(f"duplicate failed {src} -> {dst}")
    return a


try:
    # 1. import the GLB as a static mesh (+ materials, textures)
    if EAL.does_directory_exist(DST): EAL.delete_directory(DST)
    t = unreal.AssetImportTask(); t.filename = GLB; t.destination_path = DST + "/Mesh"; t.automated = True; t.save = True; t.replace_existing = True
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    imported = [str(p) for p in t.get_editor_property("imported_object_paths")]
    L("import", imported)
    sms = [p for p in EAL.list_assets(DST + "/Mesh", recursive=True) if isinstance(EAL.load_asset(p), unreal.StaticMesh)]
    if not sms: raise RuntimeError("no StaticMesh imported")
    sm = EAL.load_asset(sms[0]); smp = sm.get_path_name()
    bb = sm.get_bounding_box()
    body = EAL.load_asset(f"{EPIC}/DefaultGarment/ClothAssets/bodyShapeB/Meshes/bodyShapeB_CombinedSkelMesh")
    bbb = body.get_bounds()
    L("static_mesh", {"path": smp, "bbox_min": [bb.min.x, bb.min.y, bb.min.z], "bbox_max": [bb.max.x, bb.max.y, bb.max.z],
                      "body_origin": [bbb.origin.x, bbb.origin.y, bbb.origin.z], "body_extent": [bbb.box_extent.x, bbb.box_extent.y, bbb.box_extent.z]})

    # 1b. two-sided material: the garment is a single sheet, so the inside of the collar and cuffs is its back face
    two = {}
    for p in EAL.list_assets(DST + "/Mesh", recursive=True):
        m = EAL.load_asset(p)
        if isinstance(m, unreal.MaterialInstanceConstant):
            o = m.get_editor_property("base_property_overrides")
            o.set_editor_property("override_two_sided", True); o.set_editor_property("two_sided", True)
            m.set_editor_property("base_property_overrides", o)
            unreal.MaterialEditingLibrary.update_material_instance(m)
            two[m.get_name()] = "MIC override"; EAL.save_loaded_asset(m)
        elif isinstance(m, unreal.Material):
            m.set_editor_property("two_sided", True); unreal.MaterialEditingLibrary.recompile_material(m)
            two[m.get_name()] = "Material"; EAL.save_loaded_asset(m)
    L("two_sided", two)
    if not two: raise RuntimeError("no material found to make two-sided")

    # 2. cloth asset from a copy of Epic's bodyShapeB graph, with every static mesh import node pointed at our mesh
    df = dup(f"{EPIC}/DefaultGarment/ClothAssets/DF_DG_bodyShapeB", f"{DST}/DF_{NAME}")
    ca = dup(f"{EPIC}/DefaultGarment/ClothAssets/CA_DG_bodyShapeB", f"{DST}/CA_{NAME}")
    lib = unreal.DataflowEditorBlueprintLibrary
    setn = {}
    for base in ("StaticMeshImport", "StaticMeshImport_v2"):
        for i in range(0, 9):
            n = base if i == 0 else f"{base}_{i}"
            for val in (smp, f"StaticMesh'{smp}'"):
                if lib.set_dataflow_node_property(df, n, "StaticMesh", val):
                    setn[n] = val; break
    L("set_static_mesh_nodes", setn)
    if not setn: raise RuntimeError("no StaticMeshImport node accepted the mesh")
    # point the cloth asset at the copied graph (DataflowInstance), then build it
    try:
        di = ca.get_editor_property("dataflow_instance"); di.set_editor_property("dataflow_asset", df); ca.set_editor_property("dataflow_instance", di)
        L("ca_dataflow_instance", "set")
    except Exception as e:
        L("ca_dataflow_instance", f"not settable: {e}")
    unreal.DataflowBlueprintLibrary.evaluate_terminal_node_by_name(df, "ClothAssetTerminal", ca)
    L("ca_built", {"path": ca.get_path_name()})
    EAL.save_loaded_asset(df); EAL.save_loaded_asset(ca)

    # 3. outfit asset: copy of OA_DefaultGarment, its cloth-asset variable overridden with ours
    oa = dup(f"{EPIC}/OA_DefaultGarment", f"{DST}/OA_{NAME}")
    # the variable "SizedOutfitSource" is an array of structs (cloth asset + the body it was fitted on): no Blueprint setter,
    # so edit it as text. One source: our cloth asset on bodyShapeB.
    import re
    di = oa.get_editor_property("dataflow_instance"); txt = di.export_text()
    body_b = f"{EPIC}/DefaultGarment/ClothAssets/bodyShapeB/Meshes/bodyShapeB_CombinedSkelMesh.bodyShapeB_CombinedSkelMesh"
    src = (f'SizedOutfitSource=((SourceAsset="/Script/ChaosClothAssetEngine.ChaosClothAsset\'{ca.get_path_name()}\'",SizeName="bodyShapeB",'
           f'SourceBodyParts=("/Script/Engine.SkeletalMesh\'{body_b}\'")))')
    a0 = txt.index("SizedOutfitSource=("); depth = 0
    for k in range(a0 + len("SizedOutfitSource="), len(txt)):
        depth += {"(": 1, ")": -1}.get(txt[k], 0)
        if depth == 0: a1 = k + 1; break
    new_txt = txt[:a0] + src + txt[a1:]
    new_txt = new_txt.replace("/MetaHumanCharacter/Optional/Clothing/OA_DefaultGarment.OA_DefaultGarment", oa.get_path_name())
    di.import_text(new_txt); oa.set_editor_property("dataflow_instance", di)
    after = oa.get_editor_property("dataflow_instance").export_text()
    L("oa_sources_after", re.findall(r'SourceAsset="[^"]+"', after))
    if ca.get_path_name() not in after: raise RuntimeError("outfit source not replaced")
    ok = unreal.DataflowBlueprintLibrary.regenerate_asset_from_dataflow(oa, False)
    L("oa_regenerate", ok)
    EAL.save_loaded_asset(oa)

    # 4. wardrobe item: copy of WI_DefaultGarment pointing at our outfit; drop the default garment's body mask (it hides a shirt+shorts area)
    wi = dup(f"{EPIC}/WI_DefaultGarment", f"{DST}/WI_{NAME}")
    pa = wi.get_editor_property("principal_asset")
    L("wi_principal_before", pa.export_text())
    pa.import_text(f'(Asset="{oa.get_path_name()}",AssetIdentifier="{oa.get_path_name()}")')
    wi.set_editor_property("principal_asset", pa)
    L("wi_principal_after", wi.get_editor_property("principal_asset").export_text())
    try:
        ep = wi.get_editor_property("pipeline").get_editor_property("editor_pipeline")
        hm = ep.get_editor_property("BodyHiddenFaceMapTexture")  # namespaced struct: only the C++ name works from Python
        L("wi_body_mask_before", hm.export_text())
        hm.import_text("(Texture=None)"); ep.set_editor_property("BodyHiddenFaceMapTexture", hm)
        L("wi_body_mask_after", ep.get_editor_property("BodyHiddenFaceMapTexture").export_text())
    except Exception as e:  # the default garment's mask would hide the body under a T-shirt and shorts outline
        raise RuntimeError(f"could not remove the wardrobe item's body mask: {e}")
    if "Texture=None" not in ep.get_editor_property("BodyHiddenFaceMapTexture").export_text():
        raise RuntimeError("the wardrobe item still has a body mask")
    try: wi.set_editor_property("thumbnail_name", unreal.Text(NAME))
    except Exception: pass
    EAL.save_loaded_asset(wi)
    res["ok"] = True; res["wardrobe_item"] = wi.get_path_name()
except Exception as e:
    res["error"] = str(e); res["trace"] = traceback.format_exc()
    unreal.log_error("[GARM] " + traceback.format_exc())
json.dump(res, open(OUT, "w"), indent=1)
unreal.SystemLibrary.quit_editor()
