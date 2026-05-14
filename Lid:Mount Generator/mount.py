import numpy as np
import cadquery as cq


def compute_pot_geometry(
    d_rim_out=None,
    d_rim_in=None,
    wall_thickness=None,
    wall_angle_deg=None,
    d_base_out=None,
    pot_height=None,
):
    """Compute rim radii and wall angle from any valid combination of inputs."""
    wall_angle = np.radians(wall_angle_deg) if wall_angle_deg is not None else None

    if d_rim_out is not None:
        r_rim_out = d_rim_out / 2
    elif d_rim_in is not None and wall_thickness is not None:
        r_rim_out = d_rim_in / 2 + wall_thickness
    elif d_base_out is not None and pot_height is not None and wall_angle is not None:
        r_rim_out = d_base_out / 2 + pot_height / np.tan(wall_angle)
    else:
        raise ValueError(
            "Cannot determine r_rim_out. Provide: d_rim_out | "
            "(d_rim_in + wall_thickness) | (d_base_out + pot_height + wall_angle_deg)"
        )

    if d_rim_in is not None:
        r_rim_in = d_rim_in / 2
    elif wall_thickness is not None:
        r_rim_in = r_rim_out - wall_thickness
    else:
        raise ValueError("Cannot determine r_rim_in. Provide: d_rim_in | wall_thickness")

    if wall_angle is None:
        if d_base_out is not None and pot_height is not None:
            wall_angle = np.arctan(pot_height / (r_rim_out - d_base_out / 2))
        else:
            raise ValueError(
                "Cannot determine wall_angle. Provide: wall_angle_deg | (d_base_out + pot_height)"
            )

    return r_rim_out, r_rim_in, wall_angle


def compute_mount_geometry(
    r_rim_out,
    r_rim_in,
    wall_angle,
    leaf_angle_deg=45.0,
    tolerance_offset=0.10,
    arm_length_in=20.0,
    arm_length_out=30.0,
    tip_thickness=5.0,
    hip_thickness=9.0,
):
    """
    Compute mount cross-section vertices from pot geometry and mount parameters.

    Returns array of shape (10, 2):
      rows 0–8  → vertices [A, B, C, D, E, F, G, H, I]
      row  9    → [tip_scaled, hip_scaled] for use in generate_mount
    """
    w_contact_surface = 15.0
    leaf_angle = np.radians(leaf_angle_deg)

    tip = np.minimum(tip_thickness, r_rim_out / 10)
    hip = hip_thickness * (tip / tip_thickness)

    # Primary vertices
    A    = np.array([r_rim_in - tolerance_offset, 0.0])
    B    = np.array([r_rim_out + tolerance_offset, 0.0])
    C    = B - arm_length_out * np.array([1.0 / np.tan(wall_angle), 1.0])
    D    = C + np.array([tip, 0.0])
    I_pt = A - arm_length_in * np.array([1.0 / np.tan(wall_angle), 1.0])
    H_pt = I_pt - np.array([tip, 0.0])

    # Inner hip centre J
    HA      = A - H_pt
    mag_HA  = np.hypot(*HA)
    ang_HA  = np.arctan2(*HA[::-1])
    ang_HAJ = np.arccos(np.clip(hip / mag_HA, -1.0, 1.0))
    ang_AJ  = np.pi - ang_HAJ + ang_HA
    ang_HJ  = ang_AJ - np.pi / 2
    J       = A + hip * np.array([np.cos(ang_AJ), np.sin(ang_AJ)])

    # Outer hip geometry
    DB      = B - D
    mag_DB  = np.hypot(*DB)
    ang_DB  = np.arctan2(*DB[::-1])
    ang_KBD = np.arccos(np.clip(hip / mag_DB, -1.0, 1.0))
    ang_BK  = ang_DB + ang_KBD - np.pi
    K       = B + hip * np.array([np.cos(ang_BK), np.sin(ang_BK)])
    L       = B + hip * np.array([np.cos(leaf_angle), np.sin(leaf_angle)])

    KL      = L - K
    mag_KL  = np.hypot(*KL)
    ang_BE  = (ang_BK + leaf_angle) / 2
    mag_BE  = hip ** 2 / np.sqrt(hip ** 2 - (mag_KL / 2) ** 2)
    E_pt    = B + mag_BE * np.array([np.cos(ang_BE), np.sin(ang_BE)])

    # Scheme 1
    ang_EL  = leaf_angle + np.pi / 2
    F1      = L + w_contact_surface * np.array([np.cos(ang_EL), np.sin(ang_EL)])
    JF1     = F1 - J
    mag_JF1 = np.hypot(*JF1)
    ang_JF1 = np.arctan2(*JF1[::-1])
    ang_FGJ1 = np.pi + leaf_angle - ang_HJ
    ang_JFG1 = ang_JF1 - leaf_angle
    mag_JG1  = mag_JF1 * np.sin(ang_JFG1) / np.sin(ang_FGJ1)
    G1       = J + mag_JG1 * np.array([np.cos(ang_HJ), np.sin(ang_HJ)])

    # Scheme 2
    ang_AM2 = leaf_angle + np.pi / 2
    M2      = A + hip * np.array([np.cos(ang_AM2), np.sin(ang_AM2)])
    AJ_vec  = J - A
    mag_AJ  = np.hypot(*AJ_vec)
    ang_AJ2 = np.arctan2(*AJ_vec[::-1])
    ang_AG2  = (ang_AJ2 + ang_AM2) / 2
    ang_JAG2 = ang_AJ2 - ang_AG2
    mag_JG2  = mag_AJ * np.tan(ang_JAG2)
    G2       = J + mag_JG2 * np.array([np.cos(ang_HJ), np.sin(ang_HJ)])
    ML2      = L - M2
    mag_ML2  = np.hypot(*ML2)
    ang_ML2  = np.arctan2(*ML2[::-1])
    mag_MF2  = mag_ML2 * np.cos(leaf_angle - ang_ML2)
    F2       = M2 + mag_MF2 * np.array([np.cos(leaf_angle), np.sin(leaf_angle)])

    # Scheme selection
    AG1      = G1 - A
    mag_AG1  = np.hypot(*AG1)
    ang_AG1  = np.arctan2(*AG1[::-1])
    w_crit   = np.abs(mag_AG1 * np.sin(leaf_angle - ang_AG1))
    mag_FG1  = np.hypot(*(G1 - F1))
    mag_FG2  = np.hypot(*(G2 - F2))
    target   = np.hypot(np.min([hip, tip]), hip)
    err1     = np.abs(mag_FG1 - target)
    err2     = np.abs(mag_FG2 - target)

    if w_crit < hip or mag_FG1 < target or err2 < err1:
        F_pt = np.array(F2)
        G_pt = np.array(G2)
    else:
        F_pt = np.array(F1)
        G_pt = np.array(G1)

    return np.array([A, B, C, D, E_pt, F_pt, G_pt, H_pt, I_pt, [tip, hip]])


def generate_mount(mount_vertices, tolerance_offset=0.10, joint_offset=0.25):
    """Build and return the CadQuery mount solid from pre-computed vertices."""
    A, B, C, D, E, F, G, H, I = mount_vertices[:9]
    tip, hip = mount_vertices[9]

    arc_angle_deg = 20.0
    joint_w_small = 10.0
    joint_w_large = 20.0
    joint_height  = 10.0
    joint_depth   = 7.5

    arc_angle      = np.radians(arc_angle_deg)
    dovetail_angle = np.rad2deg(np.arctan(2 * joint_height / (joint_w_large - joint_w_small)))

    FG         = G - F
    GH         = H - G
    DE         = E - D
    leaf_angle = np.arctan2(*FG[::-1])

    xMin = np.maximum(G[0] * np.cos(arc_angle / 2) - 1, 0)
    xMax = E[0] + 1
    yMin = np.min([H[1], I[1], B[1], C[1]]) - 1
    yMax = F[1] + 1
    zMax = E[0] * np.sin(arc_angle / 2) + 10

    FG_left      = G - ((G[0] - xMin) / FG[0]) * FG
    bottom_left  = np.array([FG_left[0], yMin])
    top_left     = np.array([FG_left[0], yMax])
    GH_top       = H + ((yMax - H[1]) / GH[1]) * GH
    DE_bottom    = E - ((E[1] - yMin) / DE[1]) * DE
    DE_top       = E + ((yMax - E[1]) / DE[1]) * DE
    x_right      = np.max([xMax, DE_top[0]]) + 1
    bottom_right = np.array([x_right, yMin])
    top_right    = np.array([x_right, yMax])

    # Sketches
    base_sketch = (
        cq.Sketch()
        .segment((F[0],           F[1]),           (FG_left[0],    FG_left[1]))
        .segment((FG_left[0],     FG_left[1]),     (bottom_left[0], bottom_left[1]))
        .segment((bottom_left[0], bottom_left[1]), (DE_bottom[0],  DE_bottom[1]))
        .segment((DE_bottom[0],   DE_bottom[1]),   (E[0],           E[1]), "lineDE")
        .close()
        .assemble()
        .edges().vertices(">X").fillet(hip)
        .reset()
    )

    revcut_sketch = cq.Sketch().polygon(
        [A, B, C, D, DE_top, top_right, bottom_right,
         bottom_left, top_left, GH_top, H, I]
    )
    mask_sketch = cq.Sketch().polygon(
        [bottom_left, bottom_right, top_right, top_left]
    )

    # Solids
    base_extrude = (
        cq.Workplane("XY").placeSketch(base_sketch).extrude(zMax, both=True)
    )
    revolve_cut = (
        cq.Workplane("XY").placeSketch(revcut_sketch)
        .revolve(180, (0, 0, 0), (0, 1, 0), combine=False)
        .rotate((0, 0, 0), (0, 1, 0), -90)
    )
    arc_mask = (
        cq.Workplane("XY").placeSketch(mask_sketch)
        .revolve(360 - arc_angle_deg, (0, 0, 0), (0, 1, 0), combine=False)
        .rotate((0, 0, 0), (0, 1, 0), arc_angle_deg / 2)
    )

    mount_body = base_extrude.cut(revolve_cut).cut(arc_mask)

    # Optional fillets (non-critical, wrapped in try/except)
    try:
        mount_body = (
            mount_body
            .edges(cq.NearestToPointSelector((G[0], G[1], 0)))
            .fillet(hip / 2)
        )
    except Exception as e:
        print(f"Skipped hip fillet: {e}")

    try:
        mount_body = mount_body.faces("|Y").faces("<Y").edges().fillet(tip / 3)
    except Exception as e:
        print(f"Skipped long-arm fillet: {e}")

    try:
        mount_body = mount_body.faces("|Y").faces(">>Y[-2]").edges().fillet(tip / 3)
    except Exception as e:
        print(f"Skipped short-arm fillet: {e}")

    # Dovetail pocket
    target_dir = cq.Vector(
        np.cos(leaf_angle + np.pi / 2), np.sin(leaf_angle + np.pi / 2), 0
    )
    face      = mount_body.faces(cq.ParallelDirSelector(target_dir)).val()
    edges_z   = cq.Workplane().add(face).edges("|Z").vals()
    top_edge  = max(edges_z, key=lambda e: e.BoundingBox().ymax)
    P         = top_edge.positionAt(0.5)
    n         = face.normalAt(P)
    t         = top_edge.tangentAt(0.5).normalized()
    xDir      = (t - n.multiply(t.dot(n))).normalized()
    plane     = cq.Plane(origin=P.toTuple(), xDir=xDir.toTuple(), normal=n.toTuple())

    dovetail = (
        cq.Workplane(plane)
        .center(0, joint_height / -2)
        .sketch()
        .trapezoid(
            joint_w_large + joint_offset * 2,
            joint_height  + joint_offset,
            dovetail_angle,
            angle=0,
        )
        .finalize()
        .extrude(joint_depth + joint_offset, both=True, combine=False)
    )

    return mount_body.cut(dovetail)
