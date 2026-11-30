# fusion/lib/core.py -- prelude: names, units, parameters, components, bookkeeping. (Concatenated before your script.)
import adsk.core, adsk.fusion, math, traceback, json

app = adsk.core.Application.get()
VI = adsk.core.ValueInput
FO = adsk.fusion.FeatureOperations
_GUARD = None          # (attribute group, name): when set, design() refuses documents that lack this attribute


def set_guard(group, name):
    """Make design() refuse any document that does not carry the attribute (group, name).
    Stamp your own document once with mark_document(group, name). Protects other people's documents."""
    global _GUARD
    _GUARD = (group, name)


def mark_document(group, name, value='1'):
    d = adsk.fusion.Design.cast(app.activeProduct)
    d.attributes.add(group, name, value)


def design():
    d = adsk.fusion.Design.cast(app.activeProduct)
    if d is None:
        raise RuntimeError('active product is not a Fusion design')
    if _GUARD and d.attributes.itemByName(*_GUARD) is None:
        raise RuntimeError('active document %r lacks the guard attribute %r (refusing to touch it)' % (app.activeDocument.name, _GUARD))
    return d


def root():
    return design().rootComponent


def pt(x, y, z):                      # mm -> Point3D (cm)
    return adsk.core.Point3D.create(x / 10.0, y / 10.0, z / 10.0)


def vec(x, y, z):
    return adsk.core.Vector3D.create(x, y, z)


def mm(v_cm):
    return v_cm * 10.0


def pv(name):
    """numeric value of a user parameter: mm for lengths, radians for angles, plain for unitless"""
    p = design().userParameters.itemByName(name)
    if p is None:
        raise KeyError('no user parameter named %r' % name)
    return p.value * 10.0 if p.unit == 'mm' else p.value


def set_params(spec):
    """Create or update user parameters: {name: (expression, unit, comment)}; unit 'mm', 'deg' or '' (unitless).
    pi is NOT a constant in expressions (it evaluates to 0): write 3.14159265 yourself. ^, sqrt, sin, ceil work."""
    ups = design().userParameters
    for name, (expr, unit, *c) in spec.items():
        p = ups.itemByName(name)
        if p is None:
            ups.add(name, VI.createByString(expr), unit, c[0] if c else '')
        else:
            p.expression = expr


def ex(s):
    return VI.createByString(s)


def coll(items):
    c = adsk.core.ObjectCollection.create()
    for i in items:
        c.add(i)
    return c


def new_comp(name, replace=True):
    """Fresh component at identity. replace=True deletes existing components with that name FIRST, after deleting
    all joints and rigid groups (they pin occurrences, and deleteMe silently does nothing for pinned ones).
    NEVER call over a hand-edited model; it destroys the component (deleted names stay taken: 'Name (1)')."""
    r = root()
    if replace:
        for j in list(r.joints):
            j.deleteMe()
        for g in list(r.rigidGroups):
            g.deleteMe()
        for o in list(r.occurrences):
            if o.component.name == name or o.component.name.startswith(name + ' ('):
                o.deleteMe()
    occ = r.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    occ.component.name = name
    return occ.component, occ


def find_occ(name):
    for o in root().occurrences:
        if o.component.name == name:
            return o
    return None


def find_feature(comp, name):
    for f in comp.features:
        if f.name == name:
            return f
    return None


def find_param(name):
    return design().allParameters.itemByName(name)


def body_info(body):
    bb = body.boundingBox
    pr = body.physicalProperties
    return dict(name=body.name, vol=round(pr.volume, 4),
                bb=[round(v * 10, 2) for v in (bb.minPoint.x, bb.maxPoint.x, bb.minPoint.y, bb.maxPoint.y, bb.minPoint.z, bb.maxPoint.z)])


def timeline_report():
    """(count, [(index, name, health)]) of suppressed or unhealthy timeline items"""
    tl = design().timeline
    bad = []
    for i in range(tl.count):
        it = tl.item(i)
        if it.isSuppressed or it.healthState != adsk.fusion.FeatureHealthStates.HealthyFeatureHealthState:
            bad.append((i, it.name, str(it.healthState)))
    return tl.count, bad


def set_suppressed(group_or_feature_name, flag):
    """Suppress or unsuppress a timeline GROUP by name (e.g. a heavy 'Perforations' group). Suppress heavy groups
    while editing: a change that reaches them rebuilds in 0.5 s instead of ~45 s. Restore before inspecting/exporting."""
    for g in design().timeline.timelineGroups:
        if g.name == group_or_feature_name:
            g.isSuppressed = flag
            return True
    return False


def autosave(msg='step'):
    """Save a new version of the active document if it has been saved before (never opens a dialog)."""
    d = app.activeDocument
    if d.isSaved:
        d.save(msg)
        print('saved', d.name, 'timeline items', design().timeline.count)
        return True
    print('NOT saved: %r has never been saved (save it once by hand, or saveAs into a project)' % d.name)
    return False


def active_command():
    """'SelectCommand' when idle. Anything else means a dialog is open: modifying scripts are refused then;
    ask the user to close it. NEVER open or terminate commands from a script (probable crash trigger)."""
    return app.userInterface.activeCommand
# ---- end core.py ----
