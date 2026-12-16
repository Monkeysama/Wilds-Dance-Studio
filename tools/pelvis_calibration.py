"""Read-only PMX pelvis → hunter root/Hip candidate fitted to both thigh pivots.

This clip's source `腰` track is absent; PMX inherit/cancel and MMD IK are not
fully evaluated. Positions/orientations are actor-local candidate geometry;
no game pose is written here.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from tools.pmx_skeleton import read_pmx_skeleton
from tools.retarget_calibration import parse_probe, rest_world
from tools.source_pose import SourcePose, load_vmd, plus, minus, length, quat_mul, quat_rotate


def scale(v, factor):
    return tuple(factor*x for x in v)


def midpoint(a, b):
    return scale(plus(a,b),.5)


def reflect(v):
    return v[0],v[1],-v[2]


def reflect_quat(q):
    return q[0],-q[1],-q[2],q[3]


def inverse(q):
    norm = sum(x*x for x in q)
    if norm < 1e-12 or not math.isfinite(norm):
        raise ValueError("invalid quaternion")
    return q[0]/norm,-q[1]/norm,-q[2]/norm,-q[3]/norm


def quat_angle_degrees(a,b):
    a,b=normal(a),normal(b)
    return 2*math.degrees(math.acos(min(1.0,abs(sum(x*y for x,y in zip(a,b))))))


def normal(q):
    n = math.sqrt(sum(x*x for x in q))
    if n < 1e-6 or not math.isfinite(n):
        raise ValueError("invalid quaternion")
    return tuple(x/n for x in q)


class PelvisPreview:
    def __init__(self,pmx,probe,motion,reader,max_goal_clamp_m=0.0):
        self.pose=SourcePose(pmx,motion,reader)
        self.probe=probe
        self.actor_q=normal(probe["actor_rotation"])
        self.actor_inv=inverse(self.actor_q)
        from tools.retarget_preview import RetargetPreview
        self.legs=RetargetPreview(pmx,probe,motion,reader,max_goal_clamp_m)
        self.scale=sum(self.legs.sides[s]["scale"] for s in ("L","R"))/.2e1
        self.source_rest=SourcePose(pmx).at(0)
        for name in ("センター","下半身","上半身","左足","右足"):
            if name not in self.pose.by_name:
                raise ValueError(f"source PMX missing {name}")
        for name in ("腰","腰キャンセル左","腰キャンセル右"):
            if name in self.pose.by_name:
                track=motion[b"bones"][name.encode("cp932")]
                if track is not None:
                    raise ValueError(f"unsupported animated PMX inherit/cancel: {name}")
        self.src_rest={name:self.source_rest.bone_world(name)
                       for name in ("センター","下半身","上半身","左足","右足")}
        self.dst_rest={}
        for name in ("Hip","Spine_0","L_Thigh","R_Thigh"):
            p,q=rest_world(name,probe)
            self.dst_rest[name]=(quat_rotate(self.actor_inv,minus(p,probe["actor_position"])),
                                 normal(quat_mul(self.actor_inv,q)))
        hip_p, hip_q=self.dst_rest["Hip"]
        self.dst_local={side:quat_rotate(inverse(hip_q),minus(self.dst_rest[side+"_Thigh"][0],hip_p))
                        for side in ("L","R")}
        self.local_mid=midpoint(self.dst_local["L"],self.dst_local["R"])
        self.spine_local_rest=normal(quat_mul(inverse(hip_q),self.dst_rest["Spine_0"][1]))

    def at(self,frame):
        self.pose.at(frame)
        src={side:self.pose.bone_world(name) for side,name in (("L","左足"),("R","右足"))}
        src_mid=midpoint(src["L"][0],src["R"][0])
        rest_mid=midpoint(self.src_rest["左足"][0],self.src_rest["右足"][0])
        dst_rest_mid=midpoint(self.dst_rest["L_Thigh"][0],self.dst_rest["R_Thigh"][0])
        desired_mid=plus(dst_rest_mid,scale(reflect(minus(src_mid,rest_mid)),self.scale))
        lower_q=self.pose.bone_world("下半身")[1]
        relative_q=quat_mul(lower_q,inverse(self.src_rest["下半身"][1]))
        q_actor=normal(quat_mul(reflect_quat(relative_q),self.dst_rest["Hip"][1]))
        hip_actor=minus(desired_mid,quat_rotate(q_actor,self.local_mid))
        root_delta=minus(hip_actor,self.dst_rest["Hip"][0])
        # PMX upper body is a sibling of lower body under 腰, whereas hunter
        # Spine_0 is a child of Hip. The direct old bone map therefore adds
        # lower-body rotation to the entire upper body unless cancelled.
        upper_q=self.pose.bone_world("上半身")[1]
        upper_relative=quat_mul(upper_q,inverse(self.src_rest["上半身"][1]))
        intended_spine=normal(quat_mul(reflect_quat(upper_relative),self.dst_rest["Spine_0"][1]))
        direct_local=normal(quat_mul(self.spine_local_rest,
                                     reflect_quat(self.pose.sample("上半身")[1])))
        direct_spine=normal(quat_mul(q_actor,direct_local))
        corrected_spine_local=normal(quat_mul(inverse(q_actor),intended_spine))
        corrected_world=normal(quat_mul(q_actor,corrected_spine_local))
        center_delta=minus(self.pose.bone_world("センター")[0],self.src_rest["センター"][0])
        naive_center_delta=scale(reflect(center_delta),self.scale)
        legs={}
        foot_goals=self.legs.frame(frame)
        for side, source_name in (("L","左足"),("R","右足")):
            wanted=plus(self.dst_rest[side+"_Thigh"][0],
                        scale(reflect(minus(src[side][0],self.src_rest[source_name][0])),self.scale))
            predicted=plus(hip_actor,quat_rotate(q_actor,self.dst_local[side]))
            foot=quat_rotate(self.actor_inv,
                minus(foot_goals[side]["foot_goal_world"],self.probe["actor_position"]))
            reach=self.legs.sides[side]["reach_m"]
            legs[side]={"target_hip_actor":wanted,"predicted_hip_actor":predicted,
                        "hip_fit_error_m":length(minus(wanted,predicted)),
                        "hip_to_foot_goal_m":length(minus(predicted,foot)),
                        "reach_excess_m":max(0.0,length(minus(predicted,foot))-reach)}
        return {"frame":frame,"root_delta_actor":root_delta,
                "source_center_delta_actor":naive_center_delta,
                "pelvis_correction_from_center_m":length(minus(root_delta,naive_center_delta)),
                "hip_rotation_actor_wxyz":q_actor,
                "spine_direct_world_error_deg":quat_angle_degrees(direct_spine,intended_spine),
                "spine_corrected_world_error_deg":quat_angle_degrees(corrected_world,intended_spine),
                "spine_local_corrected_wxyz":corrected_spine_local,
                "legs":legs}

    def scan(self,max_frame):
        result={"scale_m_per_pmx":self.scale,"frames":max_frame+1,"max_root_correction_m":0.0,
                "max_hip_fit_error_m":0.0,"unreachable_frames":{"L":0,"R":0},
                "max_hip_step_m":0.0,"max_direct_spine_error_deg":0.0,
                "max_corrected_spine_error_deg":0.0}
        prior=None
        for frame in range(max_frame+1):
            pose=self.at(frame)
            result["max_root_correction_m"]=max(result["max_root_correction_m"],
                                                 pose["pelvis_correction_from_center_m"])
            result["max_hip_fit_error_m"]=max(result["max_hip_fit_error_m"],
                                               *(leg["hip_fit_error_m"] for leg in pose["legs"].values()))
            for side,leg in pose["legs"].items():
                result["unreachable_frames"][side]+=int(leg["reach_excess_m"]>.001)
            if prior is not None:
                result["max_hip_step_m"]=max(result["max_hip_step_m"],
                    length(minus(pose["root_delta_actor"],prior)))
            result["max_direct_spine_error_deg"]=max(result["max_direct_spine_error_deg"],
                pose["spine_direct_world_error_deg"])
            result["max_corrected_spine_error_deg"]=max(result["max_corrected_spine_error_deg"],
                pose["spine_corrected_world_error_deg"])
            prior=pose["root_delta_actor"]
        return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("pmx",type=Path)
    cli.add_argument("vmd",type=Path)
    cli.add_argument("probe",type=Path)
    args=cli.parse_args()
    motion,reader=load_vmd(args.vmd)
    preview=PelvisPreview(read_pmx_skeleton(args.pmx),parse_probe(args.probe),motion,reader)
    report={"summary":preview.scan(motion[b"max_frame"]),
            "samples":{str(frame):preview.at(frame) for frame in (0,60,150,270,696,1078)}}
    print(json.dumps(report,ensure_ascii=True,indent=2))


if __name__=="__main__":main()
