# printcheck config for the stand (MASTER copy; ~/code/claude-fusion-mcp/examples/tablet-stand/printcheck_config.py is a snapshot of it).
# Run: build/printcheck.sh [tag]  (library engine in claude-fusion-mcp/printcheck, read-only; this file is prepended to it and runs inside Fusion).
# Names that the engine reads: PARTS (required), CFG, ALLOW, SKIP_SMALL, HEAVY_GROUPS, ACCEPT_ITEMS (per-finding waivers: part, kind, at, tol, reason, evidence; two here, see below), BRIDGE_NOTE, probes(), SWEEP (joint poses), MOVES (assembly sweep).

# component name -> STL stem and the rotation that puts the part in PRINT orientation (applied in order, about world axes)
PARTS = {
    'Shell': dict(stl='shell', rot=[]),                          # open end (z = 3) down
    'Ballast Cup': dict(stl='ballast_cup', rot=[]),              # floor down
    'Ballast Lid': dict(stl='ballast_lid', rot=[]),              # chamfered face down
    'Disc': dict(stl='disc', rot=[('x', -90)]),                  # front face (+Y) down
    'Cradle Right': dict(stl='cradle_right', rot=[('x', 90)]),   # back face (-Y) down
    'Cradle Left': dict(stl='cradle_left', rot=[('x', 90)]),
    'Cable Clip': dict(stl='cable_clip', rot=[('x', -90)]),      # glue plate down, ring up
    'Arm': dict(stl='arm', rot=[('y', -90)]),                    # lies on its side
}

CFG = dict(min_angle=46.0,   # Bambu Studio's auto supports flag faces at exactly 45.0 deg: design for 46+ (docs/printing.md)
           max_bridge=10.0, min_wall=1.2, pattern_prefixes=('Rows', 'Around', 'Apex ring', 'Pattern'))

# Per-item waivers (library edges.py ACCEPT_ITEMS): one entry per edge; `at` = a flagged point of the edge in print orientation as printcheck reports it (it matches if any flagged sample point of the edge is within tol). Each was checked with
# a close-up/section render and the load path first (renders/finding_*.png). Nothing is accepted by region.
ACCEPT_ITEMS = [
    dict(part='Cradle Right', kind='knife', at=(52.5, -201.0, 69.3), tol=1.0,
         reason='Tip of the top hook\'s catch lip (feature "Hook return wall + catch lip"): in print the tip points sideways with a ramp above it, so it is not an overhang; '
                'the tablet bears on the lip near its root, not on the tip; at worst the last 0.2 mm of the tip curls.',
         evidence='renders/finding_2_cradle_right_section.png, renders/finding_2_cradle_right_context.png'),
    dict(part='Cradle Left', kind='knife', at=(-52.5, -201.0, 69.3), tol=1.0,
         reason='Mirror of the Cradle Right waiver: tip of the top hook\'s catch lip (feature "Hook return wall + catch lip"); points sideways in print with a ramp above it, '
                'not an overhang; the tablet bears near the lip root, not the tip; at worst the last 0.2 mm curls.',
         evidence='renders/finding_2_cradle_left_section.png, renders/finding_2_cradle_right_context.png'),
    dict(part='Shell', kind='knife', at=(0.7, 28.3, 79.0), tol=1.0,
         reason='Lip on the downhill side of the 2.5 mm glue vent (feature "Glue vent hole") where it leaves the 46.7 deg roof: any vertical hole through a slope leaves one. '
                'Nothing bears on it (air/excess-glue vent only), the hole prints vertically with no overhang; at worst the lip prints slightly rounded. Accepted by Charlie 2026-12-01.',
         evidence='renders/glue_after_sec_x0_zoom.png'),
    dict(part='Shell', kind='knife', at=(0.0, 30.6, 85.8), tol=1.0,
         reason='Same glue vent, its lip where it enters the tunnel end face (sloped). Unloaded vent rim; the glued tenon end sits over it with clearance. Accepted by Charlie 2026-12-01.',
         evidence='renders/glue_after_sec_x0_zoom.png'),
    dict(part='Arm', kind='knife', at=(-87.1, 41.5, -1.6), tol=1.0,
         reason='Rim of the conformal shoulder cut (feature "Conformal shoulder cut"): one 76.9 mm edge whose wedge varies from about 39 to 64 deg, under 60 deg on about half of it '
                '(printcheck samples the whole edge and reports its sharpest point; any flagged point within tol matches). The rim only seats against the dome; the moment goes '
                'through the neck, tenon and tunnel. The flush seat was chosen on purpose (a 1 mm rim round was removed because it left a visible groove, see FUSION-NOTES). '
                'The THIN 0.15 mm report at the "Conformal shoulder cut" is the same rim tip.',
         evidence='renders/finding_4_arm_section.png, renders/finding_4_arm_context.png'),
]

HEAVY_GROUPS = ['Perforations']                       # timeline groups to suppress before running (3,000 hole faces make it 56 s instead of 0.7 s)
SKIP_SMALL = {'Shell': (30.0, 3.0)}                   # perforation holes: faces < 30 mm2 and < 3 mm across are skipped

ALLOW = [
    'perforation hole faces on the Shell are skipped (blind holes bridge by design)',
    'flat ceilings up to max_bridge (10 mm) across are reported as "bridge" (not flagged): M3 bores, window tops',
]


def BRIDGE_NOTE(part, b):
    if part == 'Shell' and b['across'] is not None and b['across'] <= 4.5 and float(b['z'].split('..')[0]) < 8:
        return 'accepted: insert-bore ceiling'
    if part == 'Shell' and b['across'] is not None and b['across'] <= 10:
        return 'accepted: small flat ceiling <= 10 mm'
    return 'WARN closed-cavity flat ceiling' if part == 'Shell' else ''


# joint sweep: the tilting parts rotate about X through the pivot; the model sits at tilt 12 deg
SWEEP = dict(base_deg=12, poses=[0, 12, 25], axis=(1, 0, 0), center=lambda: (0.0, pv('pivot_y'), pv('pivot_z')),
             movers=['Disc', 'Cradle Right', 'Cradle Left', 'Tablet', 'Cable Clip'], fixed=['Shell', 'Arm', 'Ballast Cup', 'Ballast Lid'])


# ASSEMBLY SWEEP ("can it be assembled?", docs/review.md step 1b): each part is slid along its insertion path and its overlap with every
# other visible solid is measured (library printcheck/sweep.py). direction = the way the part travels while it is assembled; distance 0 =
# the modelled (final) position. Fails on any overlap above tol_mm3 (0.01 mm3 = numeric noise).
def tablet_normal(sign=1.0):          # tablet normal (back-to-front of the cradle) at the model's tilt
    return (0.0, sign * math.cos(pv('tilt')), sign * math.sin(pv('tilt')))


MOVES = [
    # base: assembly order is lid on the cup (shot inside) -> cup into the shell -> arm into the shell -> disc/cradle onto the arm -> tablet in
    dict(name='Lid down into the Cup (before the cup goes into the Shell)', part='Ballast Lid', direction='-z', distance_mm=10, step_mm=0.5, relative_to=['Ballast Cup']),
    dict(name='Cup up into the Shell (each boss slides in its channel)', part='Ballast Cup', direction='+z', distance_mm=65, step_mm=1),
    # the tenon enters the hex tunnel along the arm axis (into the shell: down and toward the base centre)
    dict(name='Arm tenon into the Shell tunnel', part='Arm', direction=lambda: (0.0, -math.cos(pv('arm_angle')), -math.sin(pv('arm_angle'))),
         distance_mm=lambda: pv('tenon_len') + 2.0, step_mm=0.5, relative_to=['Shell', 'Ballast']),
    # disc + cradle halves + clips are one rigid group when the fork goes over the arm lug: the group comes from the front (-n)
    dict(name='Disc + cradle + clips onto the Arm lug (fork over the lug)', part=['Disc', 'Cradle', 'Cable Clip'], direction=lambda: tablet_normal(-1.0), distance_mm=30, step_mm=1,
         relative_to=['Arm', 'Shell', 'Ballast']),
    # the seam dovetail keys / half-lap run along the tablet normal (both senses are clear)
    dict(name='Cradle right half onto the left half (dovetail keys along the tablet normal)', part='Cradle Right', direction=lambda: tablet_normal(-1.0), distance_mm=30, step_mm=1,
         relative_to=['Cradle Left']),
    # the tablet is pressed in along -n; its top edge must pass the two hook lips (lip_over 2.5 mm): a SNAP, so overlap is expected there.
    # expect_mm3 is the budget for that lip overlap (measured 718 mm3 peak on 2026-11-30); the sweep fails if anything else gets in the way.
    dict(name='Tablet pressed into the Cradle (snap over the hook lips)', part='Tablet', direction=lambda: tablet_normal(-1.0), distance_mm=30, step_mm=1, relative_to=['Cradle'],
         expect_mm3=800.0, note='snap-fit: the hook tongues flex over the top edge (strength review)'),
]


# must-be-in / must-be-out-of-solid probes: (part, label, point in COMPONENT coordinates mm, 'in'|'out').
# A probe is a claim about the design: check it against the intended voids too.
def probes():
    """(part, label, point in COMPONENT coordinates mm, must_be 'in'|'out')"""
    ys, zs, ca, sa = pv('arm_ys'), pv('arm_s_z'), math.cos(pv('arm_angle')), math.sin(pv('arm_angle'))
    ax = (0.0, ca, sa); w = (0.0, sa, -ca)
    def sec(s, x, ww):
        return (x, ys + s * ca + ww * sa, zs + s * sa - ww * ca)
    s_end = -(pv('tenon_len') + 0.6)
    out = []
    tw, tx, tf, cl = pv('tenon_w') + pv('tenon_clr'), pv('tenon_x') + pv('tenon_clr'), pv('tenon_f') + 0.6 * pv('tenon_clr'), 2.5
    for lab, (x, ww) in (('centre', (0, 0)), ('upper-rear corner', (0, -0.85 * tw)), ('lower corner (beside the vent)', (2.5, 0.8 * tw)), ('flat +x', (0.85 * tx, 0.3 * tf)), ('flat -x', (-0.85 * tx, -0.3 * tf))):
        p = sec(s_end, x, ww)
        out.append(('Shell', 'solid 2.5 mm behind the tenon tunnel end: ' + lab, (p[0] - cl * ax[0], p[1] - cl * ax[1], p[2] - cl * ax[2]), 'in'))
    out.append(('Shell', 'tunnel interior (axis, s=-5)', sec(-5.0, 0, 0), 'out'))
    # glue vent (step 36): vertical 2.5 mm bore at x = 0, y = y_vent from the roof (z_vent_lo + 1 mm + ...) up into the tunnel's end face; open along its axis,
    # solid 2.5 mm beside it, and the roof under it is plain cone (no seat pocket: solid at 1.9 mm off the axis at the roof height)
    rv = pv('glue_vent_d') / 2.0
    roof_z = lambda y: pv('z_top') - pv('inner_apex_drop') - y * pv('roof_tan')
    for dz in (1.0, 4.0, 7.0):
        out.append(('Shell', 'glue vent open along its axis (+%.0f mm above the roof)' % dz, (0.0, pv('y_vent'), roof_z(pv('y_vent')) + dz), 'out'))
    for sx in (-1, 1):
        out.append(('Shell', 'solid beside the glue vent (+-%.1f mm in x, above the roof)' % (rv + 1.0), (sx * (rv + 1.0), pv('y_vent'), roof_z(pv('y_vent')) + 4.0), 'in'))
    out.append(('Shell', 'solid beside the glue vent (front, y + r + 1)', (0.0, pv('y_vent') + rv + 1.0, roof_z(pv('y_vent') + rv + 1.0) + 2.0), 'in'))
    out.append(('Shell', 'solid beside the glue vent (back, y - r - 1)', (0.0, pv('y_vent') - rv - 1.0, roof_z(pv('y_vent') - rv - 1.0) + 2.0), 'in'))
    out.append(('Shell', 'no seat pocket: roof solid 4 mm off the vent axis (old seat was 9 mm across)', (0.0, pv('y_vent') + 4.0, roof_z(pv('y_vent') + 4.0) + 0.5), 'in'))
    out.append(('Shell', 'wall above the dome at the arm exit', sec(-3.0, 6.0 + 4.0, 0.0), 'in'))
    PY, PZ = pv('pivot_y'), pv('pivot_z')
    for n, sx in (('Cradle Right', 1), ('Cradle Left', -1)):
        v_root = pv('hh0') + pv('v_clr_top') + pv('ret_t') - pv('tongue_len')
        xin = pv('hook_x') - pv('hook_w') / 2
        out.append((n, 'tongue mid-thickness 10 mm above the root', (sx * pv('hook_x'), PY + pv('n_pb') + pv('tongue_t') / 2, PZ + v_root + 10.0), 'in'))
        out.append((n, 'tongue root block (just above the relief)', (sx * pv('hook_x'), PY + pv('n_pb') + 1.5, PZ + v_root + 2.0), 'in'))
        out.append((n, 'hook slot (void)', (sx * (xin - pv('slot_w') / 2), PY + pv('n_pb') + 2.0, PZ + v_root + 12.0), 'out'))
        out.append((n, 'slot relief circle (void)', (sx * (xin - pv('slot_w') / 2), PY + pv('n_pb') + 2.0, PZ + v_root + pv('slot_relief_d') / 2 - pv('slot_w') / 2), 'out') if 'slot_relief_d' in [p.name for p in design().userParameters] else (n, 'hook slot root (void)', (sx * (xin - pv('slot_w') / 2), PY + pv('n_pb') + 2.0, PZ + v_root + 0.6), 'out'))
        for v in (-40.0, -20.0, 0.0, 20.0, 40.0):
            for nn in (pv('n_pf') + 1.0, pv('n_pf') + pv('tt') / 2, pv('n_tf') - 0.5):
                out.append((n, 'USB-C keep-out: short edge (v=%+.0f, n=%.1f) must be empty' % (v, nn), (sx * (pv('tab_w') / 2 + pv('case_extra')), PY + nn, PZ + v), 'out'))
    out.append(('Arm', 'M5 pivot hole centre (void)', (0.0, PY, PZ), 'out'))
    out.append(('Arm', 'lug wall beside the hole', (0.0, PY + 5.2, PZ), 'in'))
    out.append(('Arm', 'tenon core', sec(-10.0, 0, 0), 'in'))
    # step 36: the tenon is solid (glued in): where the M4 bolt hole and the captive nut pocket used to be
    out.append(('Arm', 'tenon solid at the old bolt axis (s = vent_s)', sec(pv('vent_s'), 0, 0), 'in'))
    out.append(('Arm', 'tenon solid, 3 mm off the axis in x (old teardrop apex)', sec(pv('vent_s'), 3.0, 0), 'in'))
    out.append(('Arm', 'tenon solid at the old nut pocket (+x side)', sec(pv('vent_s'), 4.5, 0), 'in'))
    out.append(('Arm', 'tenon solid where the vertical bore left the tenon end', sec(-(pv('tenon_len') - 1.0), 0, 5.0), 'in'))
    out.append(('Disc', 'M5 hole centre (void)', (pv('ear_gap') / 2 + pv('ear_t') / 2, PY, PZ), 'out'))
    out.append(('Disc', 'disc plate centre', (20.0, PY + pv('disc_back_n') + pv('disc_t') * 0.75, PZ + 10.0), 'in'))
    out.append(('Ballast Cup', 'cable notch (void)', (0.0, -pv('r_out') + 2.0, 0.6), 'out'))
    out.append(('Ballast Cup', 'floor', (10.0, 10.0, 1.0), 'in'))
    br, cw = pv('boss_r'), pv('chan_wall')
    for k in range(3):                       # the 3 channels (boss angles 90 / 210 / 330 deg, same pattern as the shell bosses)
        a = math.radians(90 + 120 * k); ca_, sa_ = math.cos(a), math.sin(a)
        def at(r, x, z): return (r * ca_ - x * sa_, r * sa_ + x * ca_, z)       # radial r, sideways x
        out.append(('Ballast Cup', 'channel %d: boss clearance (void) 0.2 mm inside the boss tip' % k, at(br - pv('boss_d') / 2 - pv('chan_clr') / 2, 0, 30.0), 'out'))
        out.append(('Ballast Cup', 'channel %d: wall under the channel bottom (solid)' % k, at(pv('chan_bottom_r') - cw / 2, 0, 30.0), 'in'))
        out.append(('Ballast Cup', 'channel %d: side wall beside the channel (solid)' % k, at(br + 2.0, pv('chan_w') / 2 + cw / 2, 30.0), 'in'))   # radial br + 2 (was + 3): the mouth is rounded now (chan_mouth_r), the br + 3 corner is void
        out.append(('Ballast Cup', 'channel %d: open at the rim (void)' % k, at(br, 0, pv('cup_top_z') - 0.5), 'out'))
        out.append(('Ballast Cup', 'channel %d: floor under the channel (solid)' % k, at(br + 2.5, 0, pv('cup_floor_t') - 0.5), 'in'))
        out.append(('Ballast Lid', 'lid notch %d: clear of the sleeve (void)' % k, at(pv('chan_inner_r') + 0.05, 0, pv('cup_fill_z') + pv('lid_t') / 2), 'out'))
        out.append(('Ballast Lid', 'lid %d: solid just beyond the notch' % k, at(pv('chan_inner_r') - 0.3, 0, pv('cup_fill_z') + pv('lid_t') / 2), 'in'))
    out.append(('Ballast Lid', 'lid centre', (0.0, 0.0, pv('cup_fill_z') + pv('lid_t') / 2), 'in'))
    return out
