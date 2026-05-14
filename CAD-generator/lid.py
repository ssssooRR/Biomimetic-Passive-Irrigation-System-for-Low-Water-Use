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
    if wall_angle_deg is not None:
        wall_angle = np.radians(wall_angle_deg)
    else:
        wall_angle = None

    if d_rim_out is not None:
        r_rim_out = d_rim_out / 2
    elif d_rim_in is not None and wall_thickness is not None:
        r_rim_out = d_rim_in / 2 + wall_thickness
    elif d_base_out is not None and pot_height is not None and wall_angle is not None:
        r_rim_out = d_base_out / 2 + pot_height / np.tan(wall_angle)
    else:
        raise ValueError(
            "Cannot determine R_rim_out. Provide one of: "
            "D_rim_out | (D_rim_in + wall_thickness) | (D_base_out + H + wall_angle_deg)"
        )

    if d_rim_in is not None:
        r_rim_in = d_rim_in / 2
    elif wall_thickness is not None:
        r_rim_in = r_rim_out - wall_thickness
    else:
        raise ValueError(
            "Cannot determine R_rim_in. Provide one of: D_rim_in | wall_thickness"
        )

    if wall_angle is None:
        if d_base_out is not None and pot_height is not None:
            wall_angle = np.arctan(pot_height / (r_rim_out - d_base_out / 2))
        else:
            raise ValueError(
                "Cannot determine wall_angle. Provide one of: "
                "wall_angle_deg | (D_base_out + H)"
            )

    return r_rim_out, r_rim_in, wall_angle


def compute_lid_geometry(
    r_rim_out,
    r_rim_in,
    wall_angle,
    leaf_angle_deg: float = 45,
    tolerance_offset: float = 0.01,
    arm_length_in: float = 15.00,
    arm_length_out: float = 15.00,
    tip_thickness: float = 5.00,
    hip_thickness: float = 7.50,
    lid_thickness: float = 7.50
    ):

    mount_surface_width = 15.00

    leaf_angle =  np.radians(leaf_angle_deg)
    hip_thickness = hip_thickness * (np.minimum(tip_thickness, r_rim_out / 10) / tip_thickness)
    tip_thickness = np.minimum(tip_thickness, r_rim_out / 10)

    A = np.array([r_rim_in - tolerance_offset, 0])
    B = np.array([r_rim_out + tolerance_offset, 0])
    C = B - arm_length_out * np.array([0, 1])
    D = C + np.array([tip_thickness, 0])
    I = A - arm_length_in * np.array([1 / np.tan(wall_angle), 1])
    H = I - np.array([tip_thickness, 0])

    HA = A - H
    magnitude_HA = np.hypot(*HA)
    angle_HA = np.atan2(*HA[::-1])
    angle_HAJ = np.acos(hip_thickness / magnitude_HA)
    angle_AJ = np.pi - angle_HAJ + angle_HA
    angle_HJ = angle_AJ - np.pi / 2
    AJ = hip_thickness * np.array([np.cos(angle_AJ), np.sin(angle_AJ)])
    J = A + AJ

    DB = B - D
    magnitude_DB = np.hypot(*DB)
    angle_DB = np.atan2(*DB[::-1])
    angle_KBD = np.acos(hip_thickness / magnitude_DB)
    angle_BK = angle_DB + angle_KBD - np.pi
    BK = hip_thickness * np.array([np.cos(angle_BK), np.sin(angle_BK)])
    K = B + BK

    BL = hip_thickness * np.array([np.cos(leaf_angle), np.sin(leaf_angle)])
    L = B + BL

    KL = L - K
    magnitude_KL = np.hypot(*KL)
    angle_BE = (angle_BK + leaf_angle) / 2
    magnitude_BE = np.square(hip_thickness) / np.sqrt(np.square(hip_thickness) - np.square(magnitude_KL / 2))
    BE = magnitude_BE * np.array([np.cos(angle_BE), np.sin(angle_BE)])
    E = B + BE

    EL = L - E
    angle_EL = np.atan2(*EL[::-1])
    LF1 = mount_surface_width * np.array([np.cos(angle_EL), np.sin(angle_EL)])
    F1 = L + LF1

    JF1 = F1 - J
    magnitude_JF1 = np.hypot(*JF1)
    angle_JF1 = np.atan2(*JF1[::-1])
    angle_FGJ1 = np.pi + leaf_angle - angle_HJ
    angle_JFG1 = angle_JF1 - leaf_angle
    magnitude_JG1 = magnitude_JF1 * (np.sin(angle_JFG1) / np.sin(angle_FGJ1))
    JG1 = magnitude_JG1 * np.array([np.cos(angle_HJ), np.sin(angle_HJ)])
    G1 = J + JG1

    angle_AM2 = leaf_angle + np.pi / 2
    AM2 = hip_thickness * np.array([np.cos(angle_AM2), np.sin(angle_AM2)])
    M2 = A + AM2

    AJ = J - A
    magnitude_AJ = np.hypot(*AJ)
    angle_AJ = np.atan2(*AJ[::-1])
    angle_AG2 = (angle_AJ + angle_AM2) / 2
    angle_JAG2 = angle_AJ - angle_AG2
    magnitude_JG2 = magnitude_AJ * np.tan(angle_JAG2)
    JG2 = magnitude_JG2 * np.array([np.cos(angle_HJ), np.sin(angle_HJ)])
    G2 = J + JG2

    ML2 = L - M2
    magnitude_ML2 = np.hypot(*ML2)
    angle_ML2 = np.atan2(*ML2[::-1])
    angle_FML2 = leaf_angle - angle_ML2
    magnitude_MF2 = magnitude_ML2 * np.cos(angle_FML2)
    MF2 = magnitude_MF2 * np.array([np.cos(leaf_angle), np.sin(leaf_angle)])
    F2 = M2 + MF2

    AG1 = G1 - A
    magnitude_AG1 = np.hypot(*AG1)
    angle_AG1 = np.atan2(*AG1[::-1])
    angle_FGA1 = leaf_angle - angle_AG1
    w_critical = np.abs(magnitude_AG1 * np.sin(angle_FGA1))

    FG1 = G1 - F1
    FG2 = G2 - F2
    magnitude_FG1 = np.hypot(*FG1)
    magnitude_FG2 = np.hypot(*FG2)
    min_allowable_width = np.min([hip_thickness, tip_thickness])
    target_length = np.hypot(min_allowable_width, hip_thickness)
    l_error1 = np.abs(magnitude_FG1 - target_length)
    l_error2 = np.abs(magnitude_FG2 - target_length)

    if w_critical < hip_thickness or magnitude_FG1 < target_length or l_error2 < l_error1:
        F = np.array(F2)
        G = np.array(G2)
    else:
        F = np.array(F1)
        G = np.array(G1)

    IA = A - I
    lid_radial_top    = G - ((G[1] - (H[1] + lid_thickness)) / IA[1]) * IA
    lid_center_top    = np.array([0, lid_radial_top[1]])
    lid_center_bottom = np.array([0, H[1]])

    lid_vertices = np.array([A, B, C, D, E, F, G, lid_radial_top,
                              lid_center_top, lid_center_bottom, I])
    return lid_vertices


def circular_pattern(workplane, solid, count, r_center=(0, 0, 0), r_axis=(0, 1, 0)):
    angle = 360.0 / count
    result = workplane
    for i in range(count):
        rotated = solid.rotate(r_center, r_axis, i * angle)
        result = result.add(rotated)
    return result


def generate_lid(
    lid_vertices,
    tolerance_offset: float = 0.01,
    number_of_leaves: float = 4,
    build_plate_x: float = 150,
    build_plate_y: float = 150,
) -> cq.Workplane:

    joint_width_small = 10.00
    joint_width_large = 20.00
    joint_height      = 10.00
    joint_pocket_depth = 7.50

    [A, B, C, D, E, F, G, H, I, J, K] = [*lid_vertices]

    CD  = D - C
    GF  = F - G
    r_rim      = (A[0] + B[0]) / 2
    leaf_angle = np.atan2(*GF[::-1])
    dovetail_draft_angle = np.rad2deg(
        np.arctan((2 * joint_height) / (joint_width_large - joint_width_small))
    )
    tip_thickness = np.hypot(*CD)
    mount_width   = joint_width_large + 2 * 10
    arc_angle     = np.asin(mount_width / r_rim)

    footprint_diameter = 2 * E[0]
    print(f"Lid diameter: {footprint_diameter:.0f} mm / "
          f"{np.minimum(build_plate_x, build_plate_y):.0f} mm available")

    mount_shift = (1 - np.cos(arc_angle / 2)) * G[0] * -1

    lid_base_sketch = (
        cq.Sketch()
        .segment((A[0], A[1]), (B[0], B[1]), tag="AB")
        .segment((B[0], B[1]), (C[0], C[1]), tag="BC")
        .segment((C[0], C[1]), (D[0], D[1]), tag="CD")
        .segment((D[0], D[1]), (E[0], E[1]), tag="DE")
        .segment((E[0], E[1]), (F[0], F[1]), tag="EF")
        .segment((F[0], F[1]), (G[0], G[1]), tag="FG")
        .segment((G[0], G[1]), (H[0], H[1]), tag="G-lip")
        .segment((H[0], H[1]), (I[0], I[1]), tag="lid_top")
        .segment((I[0], I[1]), (J[0], J[1]), tag="lid_center")
        .segment((J[0], J[1]), (K[0], K[1]), tag="lid_bottom")
        .close()
        .assemble(tag="base_sketch")
        .select("G-lip").vertices().fillet(mount_shift * -2)
        .select("lid_bottom").vertices().chamfer(tip_thickness)
        .select("BC").vertices().chamfer(tip_thickness / 2)
    )

    mount_chord_sketch = (
        cq.Sketch()
        .segment((E[0], E[1]), (F[0], F[1]), tag="EF")
        .segment((F[0], F[1]), (G[0], G[1]), tag="FG")
        .segment((G[0], G[1]), (H[0], H[1]))
        .segment((H[0], H[1]), (H[0] - mount_shift, H[1]))
        .segment((H[0] - mount_shift, H[1]), (G[0] - mount_shift, G[1]))
        .close()
        .assemble(tag="mount_surface")
    )

    EF          = F - E
    EF_extended = F + EF
    FE_extended = E - EF

    mount_trim_sketch = (
        cq.Sketch()
        .segment((FE_extended[0], FE_extended[1]), (EF_extended[0], EF_extended[1]))
        .segment((EF_extended[0], EF_extended[1]), (FE_extended[0], EF_extended[1]))
        .close()
        .assemble()
    )

    lid_base = (
        cq.Workplane("XY").placeSketch(lid_base_sketch)
        .revolve(360, (0, 0, 0), (0, 1, 0), combine=False)
    )
    mount_chord = (
        cq.Workplane("XY").center(mount_shift, 0)
        .placeSketch(mount_chord_sketch)
        .extrude(mount_width / 2, both=True, combine=False)
    )
    mount_trim = (
        cq.Workplane("XY").center(mount_shift, 0)
        .placeSketch(mount_trim_sketch)
        .extrude(r_rim, both=True, combine=False)
    )

    mount_chords = circular_pattern(cq.Workplane("XY"), mount_chord, number_of_leaves)
    mount_trims  = circular_pattern(cq.Workplane("XY"), mount_trim,  number_of_leaves)

    lid = lid_base.add(mount_chords).combine().cut(mount_trims)

    # Joint position
    target_direction = cq.Vector(
        np.cos(leaf_angle + np.pi / 2), np.sin(leaf_angle + np.pi / 2), 0
    )
    face = (
        lid.faces(cq.ParallelDirSelector(target_direction))
        .faces(cq.NearestToPointSelector((G[0] + mount_shift, G[1], 0)))
        .val()
    )
    edges_on_face = cq.Workplane().add(face).edges("%LINE").edges("|Z").vals()
    top_edge = max(edges_on_face, key=lambda e: e.BoundingBox().ymax)
    P    = top_edge.positionAt(0.5)
    n    = face.normalAt(P)
    t    = top_edge.tangentAt(0.5).normalized()
    xDir = (t - n.multiply(t.dot(n))).normalized()
    plane = cq.Plane(origin=P.toTuple(), xDir=xDir.toTuple(), normal=n.toTuple())
    wp   = cq.Workplane(plane)

    dovetail = (
        wp.center(0, (joint_height + tolerance_offset) / -2)
        .sketch()
        .trapezoid(
            joint_width_large + tolerance_offset * 2,
            joint_height      + tolerance_offset,
            dovetail_draft_angle,
            angle=0,
        )
        .finalize()
        .extrude(joint_pocket_depth + tolerance_offset, both=True, combine=False)
    )
    dovetails = circular_pattern(cq.Workplane("XY"), dovetail, number_of_leaves)
    lid = lid.cut(dovetails)

    print(f"Mesh diameter: {(2 * (H[0] + mount_shift * 2)):.2f} mm")
    return lid
