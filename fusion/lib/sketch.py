# fusion/lib/sketch.py -- sketches in WORLD millimetres on any plane, with parameter-driven dimensions.
class Sk:
    """Sketch wrapper that takes WORLD coordinates in mm (any plane) and does the model->sketch mapping.
    Pitfall: on an XZ plane the sketch y axis is -Z (sign flip). Using world coordinates hides that, but arc
    direction (addByEndPoints sweeps counter-clockwise IN SKETCH SPACE) and axis_orient() still depend on it."""

    def __init__(self, comp, plane, name):
        self.comp = comp
        self.s = comp.sketches.add(plane)
        self.s.name = name
        self.c = self.s.sketchCurves
        self.pts = self.s.sketchPoints

    def P(self, x, y, z):
        return self.s.modelToSketchSpace(pt(x, y, z))

    def point(self, p):
        return self.pts.add(self.P(*p))

    def line(self, a, b, construction=False):
        l = self.c.sketchLines.addByTwoPoints(self.P(*a), self.P(*b))
        l.isConstruction = construction
        return l

    def poly(self, pts, closed=True):
        """connected lines through world points (shared end points); returns the list of lines"""
        out = []
        n = len(pts)
        first = prev = None
        for i in range(n - 1 + (1 if closed else 0)):
            a, b = pts[i], pts[(i + 1) % n]
            if prev is None:
                l = self.c.sketchLines.addByTwoPoints(self.P(*a), self.P(*b))
                first = l
            elif closed and i == n - 1:
                l = self.c.sketchLines.addByTwoPoints(prev.endSketchPoint, first.startSketchPoint)
            else:
                l = self.c.sketchLines.addByTwoPoints(prev.endSketchPoint, self.P(*b))
            out.append(l)
            prev = l
        return out

    def circle(self, c, r):
        return self.c.sketchCircles.addByCenterRadius(self.P(*c), r / 10.0)

    def rect(self, a, b):
        return self.c.sketchLines.addTwoPointRectangle(self.P(*a), self.P(*b))

    # --- dimensions: expressions of user parameters, so the sketch follows the parameters ------------------------
    def axis_orient(self, world_axis):
        """Horizontal if the sketch x axis runs along that world axis, else Vertical"""
        i = 'xyz'.index(world_axis)
        xd = self.s.xDirection.asArray()
        return (adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation if abs(xd[i]) > 0.5
                else adsk.fusion.DimensionOrientations.VerticalDimensionOrientation)

    def dim(self, a, b, expr, world_axis=None, offset=1.0):
        """driving distance dimension between two SketchPoints; world_axis picks horizontal/vertical, None = aligned"""
        o = adsk.fusion.DimensionOrientations.AlignedDimensionOrientation if world_axis is None else self.axis_orient(world_axis)
        ga, gb = a.geometry, b.geometry
        tp = adsk.core.Point3D.create((ga.x + gb.x) / 2 + offset, (ga.y + gb.y) / 2 + offset, 0)
        d = self.s.sketchDimensions.addDistanceDimension(a, b, o, tp)
        d.parameter.expression = expr
        return d

    def diam(self, circle, expr):
        g = circle.geometry.center
        d = self.s.sketchDimensions.addDiameterDimension(circle, adsk.core.Point3D.create(g.x + 1, g.y + 1, 0))
        d.parameter.expression = expr
        return d

    def con(self):
        return self.s.geometricConstraints

    def prof(self, pred=None):
        """profiles for which pred(area_mm2, profile) is true; None = all"""
        return [p for p in self.s.profiles if pred is None or pred(p.areaProperties().area * 100.0, p)]


def profile_by_area(sk, rank=-1):
    """profile ordered by area (rank -1 = biggest, 0 = smallest). The usual way to pick one profile out of overlapping ones."""
    return sorted(sk.s.profiles, key=lambda p: p.areaProperties().area)[rank]


def fix_pt(sk, v, he, ve, h_axis, v_axis):
    """constrain one sketch point by named-parameter distances from the sketch origin (None = on that axis)"""
    o = sk.s.originPoint
    g = sk.s.geometricConstraints
    for e, ax in ((he, h_axis), (ve, v_axis)):
        horiz = sk.axis_orient(ax) == adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation
        if e is None:
            (g.addVerticalPoints if horiz else g.addHorizontalPoints)(v, o)
        else:
            sk.dim(v, o, e, ax)


def fix_poly(sk, ls, spec, h_axis, v_axis):
    """fully constrain polygon vertices (start point of each line in ls); spec[i] = (h_expr, v_expr) from the origin"""
    for l, (he, ve) in zip(ls, spec):
        fix_pt(sk, l.startSketchPoint, he, ve, h_axis, v_axis)


def fix_poly_c(sk, ls, spec, center):
    """like fix_poly but relative to a centre SketchPoint (e.g. an anchor projected from other geometry)"""
    g = sk.s.geometricConstraints
    H, V = adsk.fusion.DimensionOrientations.HorizontalDimensionOrientation, adsk.fusion.DimensionOrientations.VerticalDimensionOrientation
    for l, (he, ve) in zip(ls, spec):
        v = l.startSketchPoint
        for e, o in ((he, H), (ve, V)):
            if e is None:
                (g.addVerticalPoints if o == H else g.addHorizontalPoints)(v, center)
            else:
                a, b = v.geometry, center.geometry
                d = sk.s.sketchDimensions.addDistanceDimension(v, center, o, adsk.core.Point3D.create((a.x + b.x) / 2 + 1, (a.y + b.y) / 2 + 1, 0))
                d.parameter.expression = e


def anchor(sk, line):
    """project a line that is perpendicular to this sketch's plane into the sketch -> its point. Anchoring sketches to
    projected geometry (not raw coordinates) is what keeps them valid when the geometry moves."""
    for e in sk.s.project(line):
        if e.objectType == adsk.fusion.SketchPoint.classType():
            return e
    raise RuntimeError('projection did not give a point')
# ---- end sketch.py ----
