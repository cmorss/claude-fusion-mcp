# fusion/lib/features.py -- planes, extrude, revolve, loft, patterns (VERIFIED compute types), mirror, fillet/chamfer.
def offset_plane(comp, base, expr, name=None):
    pi = comp.constructionPlanes.createInput()
    pi.setByOffset(base, ex(expr))
    p = comp.constructionPlanes.add(pi)
    if name:
        p.name = name
    return p


def axis_between_planes(comp, plane_a, plane_b, name=None):
    ai = comp.constructionAxes.createInput()
    ai.setByTwoPlanes(plane_a, plane_b)
    a = comp.constructionAxes.add(ai)
    if name:
        a.name = name
    return a


def plane_at_angle(comp, axis, angle_expr, ref_plane, name=None):
    """plane through an axis at an angle to a reference plane. Check the sense by reading plane.geometry.normal
    back: if it points the wrong way, delete it and use the opposite sign (see FUSION notes: setByAngle sign)."""
    pin = comp.constructionPlanes.createInput()
    pin.setByAngle(axis, ex(angle_expr), ref_plane)
    p = comp.constructionPlanes.add(pin)
    if name:
        p.name = name
    return p


def extrude(comp, profiles, dist, op=FO.NewBodyFeatureOperation, name=None, sym=False, participants=None, start=None):
    """dist: mm number or an expression string. sym=True: dist is the HALF length each side (not the total)."""
    if not isinstance(profiles, (list, tuple)):
        profiles = [profiles]
    inp = comp.features.extrudeFeatures.createInput(coll(profiles), op)
    inp.setDistanceExtent(sym, ex(dist) if isinstance(dist, str) else VI.createByReal(dist / 10.0))
    if start is not None:
        inp.startExtent = adsk.fusion.OffsetStartDefinition.create(ex(start))
    if participants is not None:
        inp.participantBodies = participants
    f = comp.features.extrudeFeatures.add(inp)
    if name:
        f.name = name
    return f


def revolve(comp, profile, axis, angle='360 deg', op=FO.NewBodyFeatureOperation, name=None, participants=None):
    inp = comp.features.revolveFeatures.createInput(profile, axis, op)
    inp.setAngleExtent(False, ex(angle))
    if participants is not None:
        inp.participantBodies = participants
    f = comp.features.revolveFeatures.add(inp)
    if name:
        f.name = name
    return f


def loft(comp, sections, op=FO.NewBodyFeatureOperation, name=None, solid=True, ruled=False):
    """loft through profiles (a list of Profile objects, in order). Worked for an elliptical arm; sections need
    construction planes normal to the path, built with offset_plane/plane_at_angle (Path.create fails outside root)."""
    inp = comp.features.loftFeatures.createInput(op)
    for s in sections:
        inp.loftSections.add(s)
    inp.isSolid = solid
    inp.isClosed = False
    inp.isTangentEdgesMerged = False
    f = comp.features.loftFeatures.add(inp)
    if name:
        f.name = name
    return f


# Pattern compute types (VERIFIED on a 3,000-hole perforation, 2026-11-30):
#   * Circular patterns:   IdenticalPatternCompute is correct. Optimized silently DROPS holes (no error).
#   * Rectangular:         OptimizedPatternCompute is correct and fast; Identical fails ("no instances could be intersected").
#   * AdjustPatternCompute is always correct but 2-5x slower.
# A bad compute type fails SILENTLY: check the removed volume against the expected volume after every pattern.
def circ_pattern(comp, feats, axis, qty, name, compute='identical', total='360 deg'):
    pin = comp.features.circularPatternFeatures.createInput(coll(feats), axis)
    pin.quantity = ex(qty) if isinstance(qty, str) else VI.createByReal(qty)
    pin.totalAngle = ex(total)
    pin.isSymmetric = False
    pin.patternComputeOption = {'identical': adsk.fusion.PatternComputeOptions.IdenticalPatternCompute,
                                'optimized': adsk.fusion.PatternComputeOptions.OptimizedPatternCompute,
                                'adjust': adsk.fusion.PatternComputeOptions.AdjustPatternCompute}[compute]
    f = comp.features.circularPatternFeatures.add(pin)
    f.name = name
    return f


def rect_pattern(comp, feats, axis_one, qty_one, dist_one, name, compute='optimized', axis_two=None, qty_two=None, dist_two=None):
    """rectangular pattern; dist_* are expression strings or mm numbers (spacing). A rectangular pattern OF a circular
    one fails; a circular pattern OF a rectangular one works. Don't mix join and cut features in one pattern."""
    d1 = ex(dist_one) if isinstance(dist_one, str) else VI.createByReal(dist_one / 10.0)
    pin = comp.features.rectangularPatternFeatures.createInput(coll(feats), axis_one, ex(qty_one) if isinstance(qty_one, str) else VI.createByReal(qty_one), d1,
                                                              adsk.fusion.PatternDistanceType.SpacingPatternDistanceType)
    if axis_two is not None:
        d2 = ex(dist_two) if isinstance(dist_two, str) else VI.createByReal(dist_two / 10.0)
        pin.setDirectionTwo(axis_two, ex(qty_two) if isinstance(qty_two, str) else VI.createByReal(qty_two), d2)
    pin.patternComputeOption = {'identical': adsk.fusion.PatternComputeOptions.IdenticalPatternCompute,
                                'optimized': adsk.fusion.PatternComputeOptions.OptimizedPatternCompute,
                                'adjust': adsk.fusion.PatternComputeOptions.AdjustPatternCompute}[compute]
    f = comp.features.rectangularPatternFeatures.add(pin)
    f.name = name
    return f


def mirror(comp, feats, plane, name):
    mi = comp.features.mirrorFeatures.createInput(coll(feats), plane)
    f = comp.features.mirrorFeatures.add(mi)
    f.name = name
    return f


def edges_where(body, pred):
    """edges of a body for which pred(edge) is true, e.g. by position and length; the robust way to pick edges for a fillet"""
    return [e for e in body.edges if pred(e)]


def fillet(comp, edges, radius_expr, name=None):
    inp = comp.features.filletFeatures.createInput()
    inp.addConstantRadiusEdgeSet(coll(edges), ex(radius_expr), True)
    f = comp.features.filletFeatures.add(inp)
    if name:
        f.name = name
    return f


def chamfer(comp, edges, dist_expr, name=None):
    """equal-distance chamfer. The API spells it addEqualDistanceChamferEdgeSet (the error message suggests it if you typo)."""
    inp = comp.features.chamferFeatures.createInput2()
    inp.chamferEdgeSets.addEqualDistanceChamferEdgeSet(coll(edges), ex(dist_expr), True)
    f = comp.features.chamferFeatures.add(inp)
    if name:
        f.name = name
    return f


def volume_cm3(body):
    return body.physicalProperties.volume
# ---- end features.py ----
