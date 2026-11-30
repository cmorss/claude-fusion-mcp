# fusion/lib/view.py -- cameras, visibility, section views, export, document state helpers.
HIDDEN = 'ShadedWithHiddenEdgesVisualStyle'
SHADED = 'ShadedVisualStyle'
WIRE = 'WireframeWithHiddenEdgesVisualStyle'


def set_camera(eye_mm, target_mm, up=(0, 0, 1), extent_cm=15.0, ortho=True, style=SHADED):
    """Fixed, repeatable camera (mm in, Z up). Use the SAME presets for every review so before/after compare."""
    vp = app.activeViewport
    vp.visualStyle = getattr(adsk.core.VisualStyles, style)
    cam = vp.camera
    cam.isSmoothTransition = False
    cam.cameraType = adsk.core.CameraTypes.OrthographicCameraType if ortho else adsk.core.CameraTypes.PerspectiveCameraType
    cam.target = pt(*target_mm)
    cam.eye = pt(*eye_mm)
    cam.upVector = adsk.core.Vector3D.create(*up)
    if ortho:
        cam.viewExtents = extent_cm
    vp.camera = cam


def show_only(prefixes=None, keep=()):
    """light bulbs: show only components whose names start with one of prefixes (None = show all). The bulb state is
    SAVED with the document and a later STEP export then contains only the visible parts: call show_all() before exporting."""
    for o in root().occurrences:
        n = o.component.name
        o.isLightBulbOn = True if prefixes is None else (any(n.startswith(p) for p in prefixes) or n in keep)


def show_all():
    show_only(None)


def clear_sections():
    sa = design().analyses.sectionAnalyses
    for i in range(sa.count - 1, -1, -1):
        sa.item(i).deleteMe()


def section(axis, offset_mm=0.0, name=None):
    """section analysis through a world plane ('x' = YZ plane, 'y' = XZ, 'z' = XY) at an offset (mm). Replaces any earlier one.
    The offset goes in as a plain float in cm. Works headless; the viewport otherwise draws parts see-through."""
    clear_sections()
    r = root()
    pl = {'x': r.yZConstructionPlane, 'y': r.xZConstructionPlane, 'z': r.xYConstructionPlane}[axis]
    sa = design().analyses.sectionAnalyses
    s = sa.add(sa.createInput(pl, offset_mm / 10.0))
    if name:
        s.name = name
    return s


def export_dir(sub=''):
    import os
    p = os.path.expanduser('~/fusion-export' + ('/' + sub if sub else ''))
    os.makedirs(p, exist_ok=True)
    return p


def export_stl(body, path, high=True):
    em = design().exportManager
    o = em.createSTLExportOptions(body, path)
    o.meshRefinement = adsk.fusion.MeshRefinementSettings.MeshRefinementHigh if high else adsk.fusion.MeshRefinementSettings.MeshRefinementMedium
    o.isBinaryFormat = True
    return em.execute(o)


def export_step(path):
    em = design().exportManager
    return em.execute(em.createSTEPExportOptions(path, design().rootComponent))


def export_f3d(path):
    em = design().exportManager
    return em.execute(em.createFusionArchiveExportOptions(path, design().rootComponent))
# ---- end view.py ----
