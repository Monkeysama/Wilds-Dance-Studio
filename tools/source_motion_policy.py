"""Explicit sparse-track/neutral-append audit for source-only FK research.

Accept only provably zero append transforms. Active PMX grants, unsupported
physics and off-axis fixed-axis keys remain visible rejections, not emulated.
This policy never changes the legacy SourcePose or target player.
"""
from __future__ import annotations
import math
import struct
from tools.source_motion_export import TARGET_SOURCE, ARM_SEGMENTS

POLICY = "sparse-local-rest-neutral-append-audit-v1"
SPARSE_LOCAL_REST = ("上半身3",)
FIXED_AXIS_EPS = 1e-6
MAX_SOURCE_FRAME = 100000


def required_names():
    names = {"センター", "左足", "右足", "左足首", "右足首", "左足ＩＫ", "右足ＩＫ", "左ひざ", "右ひざ"}
    names.update(source for _, source in TARGET_SOURCE)
    names.update(name for _, _, parent, child in ARM_SEGMENTS for name in (parent, child))
    return names


def dependency_closure(pmx, names):
    bones = pmx.get("bones")
    if not isinstance(bones, list) or not bones:
        raise ValueError("source PMX bone array unavailable")
    by_name = {}
    for index, bone in enumerate(bones):
        if bone.get("id") != index or bone.get("name") in by_name:
            raise ValueError("invalid PMX bone ids or duplicate names")
        by_name[bone["name"]] = index
    missing = set(names) - by_name.keys()
    if missing:
        raise ValueError("missing required PMX bones: " + ", ".join(sorted(missing)))
    state, result = {}, set()
    def visit(index):
        if index == -1:
            return
        if not isinstance(index, int) or index < 0 or index >= len(bones):
            raise ValueError("invalid PMX parent/append dependency")
        if state.get(index) == 1:
            raise ValueError("cycle in PMX parent/append dependency")
        if state.get(index) == 2:
            return
        bone = bones[index]
        state[index] = 1
        values = bone.get("position", ())
        if len(values) != 3 or not all(math.isfinite(v) for v in values):
            raise ValueError("invalid PMX bind position: " + bone["name"])
        visit(bone["parent"])
        if bone.get("flags", 0) & 0x300:
            grant = bone.get("inherit")
            if not isinstance(grant, (list, tuple)) or len(grant) != 2 or not math.isfinite(grant[1]):
                raise ValueError("invalid PMX append metadata: " + bone["name"])
            if grant[0] == -1:
                raise ValueError("invalid PMX append donor: " + bone["name"])
            visit(grant[0])
        state[index] = 2
        result.add(index)
    for name in names:
        visit(by_name[name])
    return sorted(result)


def validate_binary(raw):
    # Check before Lua's historical reader can turn NaN/Inf into zero.
    if len(raw) < 54 or not raw[:30].startswith(b"Vocaloid Motion Data 0002"):
        raise ValueError("unsupported or truncated VMD 0002 header")
    count = struct.unpack_from("<I", raw, 50)[0]
    if 54 + count * 111 > len(raw):
        raise ValueError("truncated VMD bone records")
    for i in range(count):
        offset = 54 + i * 111
        frame = struct.unpack_from("<I", raw, offset + 15)[0]
        values = struct.unpack_from("<7f", raw, offset + 19)
        if frame > MAX_SOURCE_FRAME or not all(math.isfinite(v) for v in values):
            raise ValueError(f"invalid VMD frame or numeric values at bone record {i}")
        norm = math.sqrt(sum(v * v for v in values[3:]))
        if abs(norm - 1) > .002:
            raise ValueError(f"non-unit VMD quaternion at bone record {i}")
    return count


def track_statistics(motion, name, axis=None):
    track = motion[b"bones"][name.encode("cp932")]
    result = dict(name=name, key_count=0, absent=True, local_identity=True,
                  max_position_norm=0.0, max_rotation_deg=0.0, duplicate_frames=0,
                  max_axis_perpendicular=0.0, axis_worst_frame=None)
    if track is None:
        return result
    result.update(absent=False, key_count=len(track))
    frames = set()
    if axis is not None:
        norm = math.sqrt(sum(v * v for v in axis))
        if not math.isfinite(norm) or norm < 1e-8:
            raise ValueError("invalid fixed axis: " + name)
        axis = tuple(v / norm for v in axis)
    for index in range(1, len(track) + 1):
        row = track[index]
        frame = int(row[b"frame"])
        position = tuple(row[b"position"][k] for k in (b"x", b"y", b"z"))
        q = tuple(row[b"rotation"][k] for k in (b"w", b"x", b"y", b"z"))
        if not all(math.isfinite(v) for v in (*position, *q)):
            raise ValueError("invalid sampled source numeric value: " + name)
        norm = math.sqrt(sum(v * v for v in q))
        if abs(norm - 1) > .002:
            raise ValueError("invalid source quaternion: " + name)
        pnorm = math.sqrt(sum(v * v for v in position))
        angle = math.degrees(2 * math.atan2(math.sqrt(sum(v * v for v in q[1:])), abs(q[0])))
        identity = pnorm == 0 and all(v == 0 for v in q[1:]) and abs(q[0]) == 1
        result["local_identity"] = result["local_identity"] and identity
        result["max_position_norm"] = max(result["max_position_norm"], pnorm)
        result["max_rotation_deg"] = max(result["max_rotation_deg"], angle)
        result["duplicate_frames"] += frame in frames
        frames.add(frame)
        if axis is not None:
            vector = tuple(v / norm for v in q[1:])
            dot = sum(a * v for a, v in zip(axis, vector))
            residual = math.sqrt(sum((v - a * dot) ** 2 for a, v in zip(axis, vector)))
            if residual > result["max_axis_perpendicular"]:
                result["max_axis_perpendicular"] = residual
                result["axis_worst_frame"] = frame
    return result


def audit(pmx, motion, names=None, sparse_local_rest=SPARSE_LOCAL_REST):
    names = required_names() if names is None else set(names)
    closure = dependency_closure(pmx, names)
    stats = {}
    bones = pmx["bones"]
    def statistics(index):
        if index not in stats:
            b = bones[index]
            stats[index] = track_statistics(motion, b["name"], b.get("fixed_axis"))
        return stats[index]
    for i in closure:
        statistics(i)
    missing = sorted(bones[i]["name"] for i in closure if bones[i]["name"] in names and statistics(i)["absent"])
    blocked_missing = sorted(set(missing) - set(sparse_local_rest))
    ik_modified = set()
    for b in bones:
        if "ik" in b:
            ik_modified.add(b["ik"]["effector"])
            ik_modified.update(link["bone"] for link in b["ik"]["links"])
    grants, issues, axes = [], [], []
    for i in closure:
        bone = bones[i]
        flags = bone.get("flags", 0)
        if flags & (0x1000 | 0x2000):
            issues.append(dict(kind="physics_or_external_parent", bone=bone["name"]))
        if statistics(i)["duplicate_frames"]:
            issues.append(dict(kind="duplicate_relevant_frame_keys", bone=bone["name"]))
        if flags & 0x300:
            donor, ratio = bone["inherit"]
            # No claim about general/local grant math: all contributing channels
            # must be neutral, including chained grants on the donor.
            donor_neutral = statistics(donor)["local_identity"]
            donor_grants = bool(bones[donor].get("flags", 0) & 0x300)
            neutral = ratio == 0 or (donor_neutral and not donor_grants and donor not in ik_modified)
            grants.append(dict(bone=bone["name"], donor=bones[donor]["name"], ratio=ratio,
                               zero_append_verified=neutral, donor_track=statistics(donor)))
            if not neutral:
                issues.append(dict(kind="active_or_chained_append_unsupported", bone=bone["name"]))
        if flags & 0x400:
            axis = bone.get("fixed_axis")
            if not isinstance(axis, (list, tuple)) or len(axis) != 3:
                raise ValueError("fixed axis metadata unavailable: " + bone["name"])
            st = statistics(i)
            axes.append(dict(bone=bone["name"], max_perpendicular=st["max_axis_perpendicular"],
                             worst_frame=st["axis_worst_frame"], aligned=st["max_axis_perpendicular"] <= FIXED_AXIS_EPS))
            if st["max_axis_perpendicular"] > FIXED_AXIS_EPS:
                issues.append(dict(kind="fixed_axis_key_mismatch", bone=bone["name"]))
    for name in blocked_missing:
        issues.append(dict(kind="missing_required_track_without_policy", bone=name))
    return dict(policy=POLICY, required_names=sorted(names), closure_bone_count=len(closure),
                closure_names=[bones[i]["name"] for i in closure], missing_tracks=missing,
                sparse_local_rest=list(sparse_local_rest), sparse_policy="identity local transform, preserve animated parent",
                absent_parent_or_intermediate_tracks=[statistics(i)["name"] for i in closure if statistics(i)["absent"]],
                append_relations=grants, fixed_axes=axes, issues=issues, fk_compatible=not issues,
                target_rig_bound=False, approved_for_runtime=False, runtime_eligible=False)
