bl_info = {
    "name": "RouteRelief",
    "author": "RouteRelief contributors",
    "version": (1, 0, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > RouteRelief",
    "description": "Turn GPX or CSV tracks into watertight 3D-printable relief tiles",
    "category": "Add Mesh",
}
import os

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
from bpy.types import Operator, Panel, PropertyGroup

import relief_mesh
import track_io


class ROUTERELIEF_PG_settings(PropertyGroup):
    source: StringProperty(name="Track file", subtype="FILE_PATH", description="GPX or CSV track with lat, lon and elevation")
    width_mm: FloatProperty(name="Tile width (mm)", default=120.0, min=40.0, max=300.0)
    base_mm: FloatProperty(name="Base (mm)", default=1.6, min=0.6, max=10.0)
    relief_mm: FloatProperty(name="Relief (mm)", default=4.0, min=0.5, max=30.0)
    resolution: IntProperty(name="Grid resolution", default=49, min=9, max=201)
    ribbon_width_mm: FloatProperty(name="Route ribbon (mm)", default=2.4, min=0.8, max=12.0)
    export_stl: BoolProperty(name="Export STL on build", default=False)
    stl_path: StringProperty(name="STL path", subtype="FILE_PATH", default="//route_relief.stl")


def _make_object(name, mesh_data, collection):
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata([tuple(v) for v in mesh_data["vertices"]], [], [tuple(f) for f in mesh_data["faces"]])
    mesh.update(calc_edges=True)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def _export_stl(filepath, objects):
    for obj in list(bpy.context.selected_objects):
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_mesh.stl(filepath=filepath, use_selection=True, global_scale=1.0, use_mesh_modifiers=True)


class ROUTERELIEF_OT_build(Operator):
    bl_idname = "route_relief.build_tile"
    bl_label = "Build Relief Tile"
    bl_description = "Generate watertight terrain and draped route ribbon meshes from a GPX or CSV track"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = context.scene.route_relief_settings
        source = bpy.path.abspath(settings.source)
        if not settings.source or not os.path.isfile(source):
            self.report({"ERROR"}, "Select an existing GPX or CSV track file")
            return {"CANCELLED"}
        try:
            track = track_io.load_track(source)
            data = relief_mesh.build_relief(
                track, width_mm=settings.width_mm, base_mm=settings.base_mm, relief_mm=settings.relief_mm,
                resolution=settings.resolution, ribbon_width_mm=settings.ribbon_width_mm,
            )
        except (track_io.TrackError, relief_mesh.ReliefError, ValueError, OSError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        collection = context.collection or context.scene.collection
        terrain = _make_object("RouteRelief_Terrain", data["terrain"], collection)
        ribbon = _make_object("RouteRelief_Route", data["ribbon"], collection)
        terrain["route_length_m"] = data["meta"]["route_length_m"]
        terrain["tile_width_mm"] = data["meta"]["tile_width_mm"]
        for obj in list(context.selected_objects):
            obj.select_set(False)
        terrain.select_set(True)
        ribbon.select_set(True)
        context.view_layer.objects.active = terrain
        if settings.export_stl:
            target = bpy.path.abspath(settings.stl_path)
            if not target:
                self.report({"ERROR"}, "STL export path is empty")
                return {"CANCELLED"}
            try:
                _export_stl(target, [terrain, ribbon])
            except Exception as exc:
                self.report({"ERROR"}, "Tile built, STL export failed: " + str(exc))
                return {"CANCELLED"}
        self.report({"INFO"}, f"Built relief tile with {data['meta']['route_sections']} route sections")
        return {"FINISHED"}


class ROUTERELIEF_PT_panel(Panel):
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "RouteRelief"
    bl_label = "RouteRelief"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.route_relief_settings
        layout.prop(settings, "source")
        layout.prop(settings, "width_mm")
        layout.prop(settings, "base_mm")
        layout.prop(settings, "relief_mm")
        layout.prop(settings, "resolution")
        layout.prop(settings, "ribbon_width_mm")
        layout.prop(settings, "export_stl")
        layout.prop(settings, "stl_path")
        layout.operator("route_relief.build_tile", icon="MESH_GRID")


classes = (ROUTERELIEF_PG_settings, ROUTERELIEF_OT_build, ROUTERELIEF_PT_panel)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.route_relief_settings = PointerProperty(type=ROUTERELIEF_PG_settings)


def unregister():
    del bpy.types.Scene.route_relief_settings
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
