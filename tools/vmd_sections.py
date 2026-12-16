"""Bounded source-only VMD trailing sections and authored foot-IK switch audit.

Never changes VMD bytes or enables/disables IK in the game. Faces/camera/Toe
remain outside body playback; section counts are evidence, not evaluation.
"""
from __future__ import annotations
import struct


def inspect_sections(raw, max_frame=100000):
    if len(raw) < 54:
        raise ValueError("truncated VMD header")
    bones = struct.unpack_from("<I", raw, 50)[0]
    offset = 54 + bones * 111
    if offset > len(raw):
        raise ValueError("truncated VMD bone section")
    counts = {}
    for name, size in (("morph",23),("camera",61),("light",28),("shadow",9)):
        if offset == len(raw):
            return dict(counts=counts, ik_states=[], tail_complete=False, remaining_bytes=0)
        if offset + 4 > len(raw):
            raise ValueError("truncated VMD " + name + " count")
        count = struct.unpack_from("<I",raw,offset)[0]
        offset += 4
        if offset + count * size > len(raw):
            raise ValueError("truncated VMD " + name + " records")
        offset += count * size
        counts[name] = count
    if offset == len(raw):
        return dict(counts=counts, ik_states=[], tail_complete=False, remaining_bytes=0)
    if offset + 4 > len(raw):
        raise ValueError("truncated VMD IK-state count")
    count = struct.unpack_from("<I",raw,offset)[0]
    offset += 4
    if count > (len(raw)-offset)//9:
        raise ValueError("oversized VMD IK-state count")
    states = []
    for _ in range(count):
        if offset + 9 > len(raw):
            raise ValueError("truncated VMD IK-state header")
        frame,visible,size = struct.unpack_from("<IBI",raw,offset)
        offset += 9
        if frame > max_frame or visible not in (0,1) or offset + size * 21 > len(raw):
            raise ValueError("invalid VMD IK state")
        switches = []
        names = set()
        for _ in range(size):
            name = raw[offset:offset+20].split(b"\0",1)[0].decode("cp932",errors="replace")
            enabled = raw[offset+20]
            offset += 21
            if enabled not in (0,1) or name in names:
                raise ValueError("invalid or duplicate VMD IK switch")
            names.add(name)
            switches.append(dict(name=name,enabled=bool(enabled)))
        states.append(dict(frame=frame,visible=bool(visible),switches=switches))
    if offset != len(raw):
        raise ValueError("unknown bytes after VMD trailing sections")
    frames = [r["frame"] for r in states]
    if len(set(frames)) != len(frames):
        raise ValueError("duplicate VMD IK-state frames")
    states.sort(key=lambda r:r["frame"])
    counts["ik_states"] = count
    return dict(counts=counts, ik_states=states, tail_complete=True, remaining_bytes=0)


def audit_leg_ik(sections, last_frame):
    names = ("左足ＩＫ", "右足ＩＫ")
    state = {name:True for name in names}
    issues,events = [],[]
    for row in sections["ik_states"]:
        if row["frame"] > last_frame:
            continue
        for change in row["switches"]:
            if change["name"] in names:
                state[change["name"]] = change["enabled"]
                events.append(dict(frame=row["frame"],**change))
        for name,enabled in state.items():
            if not enabled:
                issues.append(dict(frame=row["frame"],name=name,reason="authored leg IK disabled; analytic IK mode not valid"))
    return dict(initial_policy="unkeyed leg IK assumed enabled; explicit false always rejects",
                authored_events=events,issues=issues,analytic_leg_ik_compatible=not issues,
                toe_switches_not_evaluated=True,morph_records_not_evaluated=True)
