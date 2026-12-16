"""Isolated source-only fixed-axis and two-link constrained CCD research.

Independent mathematical subset informed by Saba's plane/free-link CCD and
Babylon MMD's full-angle fixed-axis convention. NOT a complete MMD runtime.
Raw IK handles/residuals stay distinct from resolved endpoints; no game access,
legacy mutation, target clamp relaxation, physics, morph or Toe evaluation.
"""
from __future__ import annotations

import math
from pathlib import Path

from tools.source_pose import (SourcePose, IDENTITY, ZERO, plus, minus, dot,
                               length, quat_mul, quat_rotate)
from tools.source_motion_policy import dependency_closure, track_statistics

ALGORITHM = "source-fixed-axis-key-remap-x-hinge-best-cycle-ccd-v1"
REFERENCES = {
    "saba": dict(commit="29b8efa8b31c8e746f9a88020fb0ad9dcdcf3332",
                 path="src/Saba/Model/MMD/MMDIkSolver.cpp"),
    "babylon_mmd": dict(commit="ccb750db2998ed1067017eaf67f3fc987cfba6f8",
                        paths=["src/Runtime/mmdRuntimeBone.ts",
                               "src/Runtime/Common/quaternionToAxisAngle.ts"]),
}


def unit(v):
    n = length(v)
    if not math.isfinite(n) or n < 1e-12:
        raise ValueError("zero/non-finite source vector")
    return tuple(x / n for x in v)


def conjugate(q):
    return (q[0], -q[1], -q[2], -q[3])


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def axis_quat(axis, angle):
    axis = unit(axis)
    s = math.sin(angle / 2)
    return (math.cos(angle / 2), *(s * v for v in axis))


def quaternion_distance(a, b):
    return 2 * math.acos(min(1.0, abs(dot(unit(a), unit(b)))))


def reorient_fixed_axis(q, axis):
    """Keep full shortest rotation magnitude, choose sign by axis dot.

    This is not swing/twist projection. Canonicalize the quaternion hemisphere
    (largest vector component breaks exact pi ties) for q/-q equivalence even
    at perpendicular axes. Apply to KEYS before shared Lua Bezier/slerp, not
    after interpolation. Zero PMX axes are conservatively unsupported here.
    """
    q, axis = unit(q), unit(axis)
    if q[0] < 0 or (q[0] == 0 and q[1 + max(range(3), key=lambda i: abs(q[i+1]))] < 0):
        q = tuple(-v for v in q)
    n = length(q[1:])
    if n < 1e-12:
        return IDENTITY
    angle = 2 * math.atan2(n, q[0])
    if dot(q[1:], axis) < 0:
        angle = -angle
    return axis_quat(axis, angle)


def project_fixed_axis(q, axis):
    """Closest axial rotation, undefined for a perpendicular half-turn."""
    q, axis = unit(q), unit(axis)
    parallel = dot(q[1:], axis)
    norm = math.hypot(q[0], parallel)
    if norm >= 1e-12:
        return (q[0]/norm, *(parallel*v/norm for v in axis))


def hinge_reach_optimum(upper_offset, lower_offset, lo, hi, goal_distance):
    """Independent analytic minimum residual with free thigh and local-X knee.

    Reach squared = A + B cos(theta) + C sin(theta). Evaluate endpoints,
    extrema and exact goal roots in the permitted interval. No CCD/state used;
    this proves feasibility, not the authored bend pole or source animation.
    """
    if (not all(math.isfinite(v) for v in (*upper_offset,*lower_offset,lo,hi,goal_distance))
            or not -math.pi-1e-6 <= lo < hi <= 0 or goal_distance < 0):
        raise ValueError("invalid hinge reach oracle input")
    ux,uy,uz=upper_offset
    lx,ly,lz=lower_offset
    a=dot(upper_offset,upper_offset)+dot(lower_offset,lower_offset)+2*ux*lx
    b=2*(uy*ly+uz*lz)
    c=2*(uz*ly-uy*lz)
    radius=math.hypot(b,c)
    phase=math.atan2(c,b)
    candidates=[lo,hi]
    for k in range(-3,4):
        value=phase+k*math.pi
        if lo <= value <= hi:candidates.append(value)
    if radius > 1e-15:
        cosine=(goal_distance**2-a)/radius
        if -1 <= cosine <= 1:
            delta=math.acos(cosine)
            for sign in (-1,1):
                for k in range(-2,3):
                    value=phase+sign*delta+2*k*math.pi
                    if lo <= value <= hi:candidates.append(value)
    reaches=[(math.sqrt(max(0.,a+b*math.cos(t)+c*math.sin(t))),t) for t in candidates]
    reach,theta=min(reaches,key=lambda row:abs(row[0]-goal_distance))
    return dict(minimum_residual=abs(reach-goal_distance),optimal_knee_x=theta,
                min_reach=min(v[0] for v in reaches),max_reach=max(v[0] for v in reaches))


class ConstrainedSourcePose(SourcePose):
    """Own remapped Lua tracks and local CCD results; original motion untouched."""
    def __init__(self, pmx, motion, reader, names, *, axial_twists=()):
        super().__init__(pmx, motion, reader)
        from lupa.lua54 import LuaRuntime
        self._axis_lua = LuaRuntime(encoding=None)
        raw = (Path(__file__).resolve().parents[1] / "autorun/WildsDanceStudio/vmd_reader.lua").read_bytes()
        self._axis_reader = self._axis_lua.execute(raw)
        self._axis_tracks = {}
        self._local_rotations = {}
        self.fixed_axis_keys_remapped = {}
        for index in dependency_closure(pmx, names):
            bone = self.bones[index]
            if not bone.get("flags", 0) & 0x400:
                continue
            axis = bone["fixed_axis"]
            unit(axis)  # reject even an absent track with invalid axis metadata
            track = motion[b"bones"][bone["name"].encode("cp932")]
            if track is None:
                continue
            rows = []
            for k in range(1, len(track) + 1):
                row = track[k]
                q = tuple(row[b"rotation"][key] for key in (b"w",b"x",b"y",b"z"))
                if bone["name"] in axial_twists:
                    # A perpendicular half-turn has no preferred axial rotation.
                    q = project_fixed_axis(q, axis) or IDENTITY
                else:
                    q = reorient_fixed_axis(q, axis)
                rows.append(self._axis_lua.table_from({
                    b"frame": row[b"frame"], b"name": row[b"name"], b"interpolation": row[b"interpolation"],
                    b"position": self._axis_lua.table_from({key:row[b"position"][key] for key in (b"x",b"y",b"z")}),
                    b"rotation": self._axis_lua.table_from(dict(zip((b"w",b"x",b"y",b"z"), q))),
                }))
            self._axis_tracks[bone["name"]] = self._axis_lua.table_from(rows)
            self.fixed_axis_keys_remapped[bone["name"]] = len(rows)

    def at(self, frame):
        super().at(frame)
        self._local_rotations = {}
        return self

    def sample(self, name):
        if name not in self._sample_cache and name in self._axis_tracks:
            row = self._axis_reader[b"sample_track"](self._axis_tracks[name], self._frame, True)
            self._sample_cache[name] = (tuple(row[b"position"][k] for k in (b"x",b"y",b"z")),
                                       tuple(row[b"rotation"][k] for k in (b"w",b"x",b"y",b"z")))
        position, rotation = super().sample(name)
        # VMD float32 keys are only approximately unit. Normalize in THIS
        # isolated evaluator before FK; legacy reader/SourcePose stay unchanged.
        return position, unit(self._local_rotations.get(name, rotation))

    def set_local_rotation(self, name, q):
        self._local_rotations[name] = unit(q)
        self._cache.clear()

    def validate_leg(self, side):
        if side not in ("左", "右"):
            raise ValueError("unsupported side")
        thigh, knee, ankle, handle = (self.by_name[side+n] for n in ("足", "ひざ", "足首", "足ＩＫ"))
        meta = handle.get("ik", {})
        links = meta.get("links", [])
        if (meta.get("effector") != ankle["id"] or len(links) != 2 or
                [v["bone"] for v in links] != [knee["id"], thigh["id"]] or
                ankle["parent"] != knee["id"] or knee["parent"] != thigh["id"]):
            raise ValueError("unsupported leg topology (requires knee -> thigh CCD)")
        parent = handle["parent"]
        chain_ids = {thigh["id"], knee["id"], ankle["id"]}
        while parent >= 0:
            if parent in chain_ids:
                raise ValueError("IK goal depends on the modified chain")
            parent = self.bones[parent]["parent"]
        lo, hi = links[0].get("min"), links[0].get("max")
        if (lo is None or hi is None or len(lo) != 3 or len(hi) != 3 or
                not all(math.isfinite(v) for v in (*lo,*hi)) or
                lo[1:] != hi[1:] or any(v != 0 for v in (*lo[1:],*hi[1:])) or
                not -math.pi-1e-6 <= lo[0] < hi[0] <= 0 or "min" in links[1] or "max" in links[1]):
            raise ValueError("requires negative local-X knee hinge and unrestricted thigh")
        iterations, angle = meta.get("iterations"), meta.get("angle_limit")
        if (type(iterations) is not int or not 1 <= iterations <= 256 or
                not isinstance(angle, (int,float)) or not math.isfinite(angle) or not 0 < angle <= math.pi):
            raise ValueError("unsupported CCD iteration/angle budget")
        for bone in (thigh,knee,ankle):
            st = track_statistics(self.motion, bone["name"])
            if st["max_position_norm"] != 0 or bone.get("flags",0) & (0x300 | 0x400 | 0x1000 | 0x2000):
                raise ValueError("unsupported animated leg lengths/chain grants or axis/physics")
        if not track_statistics(self.motion, knee["name"])["local_identity"]:
            raise ValueError("animated knee unsupported by restricted plane solver")
        for parent, child in ((thigh,knee),(knee,ankle)):
            if length(minus(child["position"],parent["position"])) < 1e-8:
                raise ValueError("degenerate source leg bind length")
        return thigh,knee,ankle,handle,lo[0],hi[0],iterations,angle

    def solve_leg(self, side, validated=None):
        thigh,knee,ankle,handle,lo,hi,budget,angle_limit = validated or self.validate_leg(side)
        # Deterministic per-frame initialization, including repeated same-frame calls.
        for bone in (thigh,knee):
            self._local_rotations.pop(bone["name"], None)
        self._cache.clear()
        goal = self.world(handle["id"])[0]
        hip = self.world(thigh["id"])[0]
        upper = length(minus(knee["position"],thigh["position"]))
        lower = length(minus(ankle["position"],knee["position"]))
        optimal = hinge_reach_optimum(minus(knee["position"],thigh["position"]),
                                      minus(ankle["position"],knee["position"]),lo,hi,
                                      length(minus(goal,hip)))
        initial = length(minus(self.world(ankle["id"])[0],goal))
        best = math.inf
        best_rot = None
        plane_angle = 0.0
        used, singular = 0, 0
        for iteration in range(budget):
            for bone in (knee,thigh):
                origin,qworld = self.world(bone["id"])
                effector = self.world(ankle["id"])[0]
                va, vb = minus(effector,origin), minus(goal,origin)
                if min(length(va), length(vb)) < 1e-12:
                    # A completely folded ankle can coincide with the thigh.
                    # No defined CCD direction: keep pose, report the skipped link.
                    singular += 1
                    continue
                a = unit(quat_rotate(conjugate(qworld), va))
                b = unit(quat_rotate(conjugate(qworld), vb))
                angle = min(angle_limit, math.acos(max(-1.0,min(1.0,dot(a,b)))))
                if bone is knee:
                    positive = dot(quat_rotate(axis_quat((1,0,0),angle),a),b)
                    negative = dot(quat_rotate(axis_quat((1,0,0),-angle),a),b)
                    candidate = plane_angle + (angle if positive > negative else -angle)
                    if iteration == 0 and not lo <= candidate <= hi:
                        if lo < -candidate < hi or abs((lo+hi)/2-candidate) > abs((lo+hi)/2+candidate):
                            candidate = -candidate
                    plane_angle = max(lo,min(hi,candidate))
                    self.set_local_rotation(knee["name"],axis_quat((1,0,0),plane_angle))
                elif angle >= math.radians(.001):
                    axis = cross(a,b)
                    if length(axis) < 1e-10:
                        if dot(a,b) >= 0:
                            continue
                        # Antiparallel: deterministic least-aligned cardinal axis.
                        basis = tuple(1.0 if i == min(range(3), key=lambda i:abs(a[i])) else 0.0 for i in range(3))
                        axis = cross(a,basis)
                        singular += 1
                    self.set_local_rotation(thigh["name"],quat_mul(self.sample(thigh["name"])[1],axis_quat(axis,angle)))
            used = iteration + 1
            distance = length(minus(self.world(ankle["id"])[0],goal))
            if distance < best:
                best = distance
                best_rot = dict(self._local_rotations)
                if distance < 1e-8:
                    break
            else:
                self._local_rotations = best_rot
                self._cache.clear()
                break
        foot = self.world(ankle["id"])[0]
        kpos = self.world(knee["id"])[0]
        qknee = self.sample(knee["name"])[1]
        angle_x = 2 * math.atan2(qknee[1],qknee[0])
        return dict(hip=hip,knee=kpos,resolved_foot=foot,raw_ik_handle=goal,
                    raw_handle_residual=length(minus(foot,goal)),initial_fk_residual=initial,
                    raw_reach_lower_bound=max(0.0,length(minus(goal,hip))-upper-lower),
                    hinge_reach_minimum_residual=optimal["minimum_residual"],
                    solver_excess_over_optimum=max(0.,length(minus(foot,goal))-optimal["minimum_residual"]),
                    upper=upper,lower=lower,knee_local_x=angle_x,knee_limits=[lo,hi],
                    thigh_local_rotation=self.sample(thigh["name"])[1],knee_local_rotation=qknee,
                    iterations_used=used,iterations_budget=budget,singular_axis_choices=singular)
