# fusion/lib/joints.py -- joints made from circular EDGES (not points), rigid groups, pose.
def circle_edge(occ, radius_mm, center_axis_value_mm, axis='x', tol=0.05):
    """edge of a circle with this radius whose centre has the given coordinate on the given axis (component space);
    returned in assembly context, ready for a joint. Find hole edges this way, by geometry, never by index."""
    body = occ.component.bRepBodies.item(0)
    i = 'xyz'.index(axis)
    for e in body.edges:
        g = e.geometry
        if g.objectType == adsk.core.Circle3D.classType() and abs(g.radius * 10 - radius_mm) < 0.01 \
                and abs(g.center.asArray()[i] * 10 - center_axis_value_mm) < tol:
            return e.createForAssemblyContext(occ)
    raise RuntimeError('circle edge r=%s at %s=%s not found' % (radius_mm, axis, center_axis_value_mm))


def revolute_joint(comp, edge_a, edge_b, name, angle_expr=None, offset_expr=None, flipped=False, limits_deg=None):
    """Revolute joint between two circular edges. Joints made from two POINTS take their angle input about the joint Z
    axis, not the rotation axis; edges (axis along the hole) avoid that. isFlipped and the SIGN of angle_expr (e.g.
    '-tilt') are found by reading occurrence.transform2 back, not by looking. angle_expr may be a parameter expression
    so the joint follows it. limits_deg = (min, max) are PLAIN numbers measured from the pose at build time, so they go
    stale if the driving parameter changes. See examples/tablet-stand/09_joints.py for a worked case."""
    ji = comp.joints.createInput(adsk.fusion.JointGeometry.createByCurve(edge_a, adsk.fusion.JointKeyPointTypes.CenterKeyPoint),
                                 adsk.fusion.JointGeometry.createByCurve(edge_b, adsk.fusion.JointKeyPointTypes.CenterKeyPoint))
    ji.setAsRevoluteJointMotion(adsk.fusion.JointDirections.ZAxisJointDirection)
    if offset_expr:
        ji.offset = ex(offset_expr)
    ji.isFlipped = flipped
    if angle_expr:
        ji.angle = ex(angle_expr)
    j = comp.joints.add(ji)
    j.name = name
    if limits_deg:
        lim = j.jointMotion.rotationLimits
        lim.isMinimumValueEnabled, lim.minimumValue = True, math.radians(limits_deg[0])
        lim.isMaximumValueEnabled, lim.maximumValue = True, math.radians(limits_deg[1])
    return j


def rigid_group(comp, occs, name):
    """rigid group (one call per group). Occurrences pinned by joints/groups are NOT deleted by deleteMe: delete these first."""
    g = comp.rigidGroups.add(coll(occs), False)
    g.name = name
    return g


def interference(occs_bodies, min_mm3=0.0005):
    """interference between bodies of the given occurrences at the CURRENT pose -> [(nameA, nameB, mm3)]. Read-only."""
    d = design()
    bodies = [(o.name, b.createForAssemblyContext(o)) for o in occs_bodies for b in o.component.bRepBodies]
    inp = d.createInterferenceInput(coll([b for _, b in bodies]))
    inp.areCoincidentFacesIncluded = False
    res = d.analyzeInterference(inp)
    nm = lambda e: next((n for n, b in bodies if b.entityToken == e.entityToken), '?')
    out = []
    for i in range(res.count):
        r = res.item(i)
        v = r.interferenceBody.volume * 1000.0
        if v >= min_mm3:
            out.append((nm(r.entityOne), nm(r.entityTwo), round(v, 4)))
    return out


def sweep_joint(joint, base_value_rad, targets_deg, occs_bodies):
    """move a revolute joint through poses and report interference at each; restores the pose. rotationValue is
    measured from the pose the joint was built in (base_value_rad)."""
    m = joint.jointMotion
    res = {}
    try:
        for t in targets_deg:
            m.rotationValue = math.radians(t)
            res[t] = interference(occs_bodies)
    finally:
        m.rotationValue = base_value_rad
    return res
# ---- end joints.py ----
