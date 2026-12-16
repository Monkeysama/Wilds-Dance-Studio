#include "motion.hpp"
#include <charconv>
#include <sstream>
#include <string_view>

namespace vmd {
namespace {
enum Order {Swing,Before,After};
struct Muscle {const char* name; V axis; double negative,positive; Order order;};
struct Joint {const char* name; int parent; V offset; Q rest; double weight; std::vector<Muscle> muscles;};
#include "humanoid.inc"

struct Knot {double t=0,value=0,in=0,out=0;};
struct Curve {
    std::vector<Knot> keys;
    double sample(double t) const {
        auto it=std::upper_bound(keys.begin(),keys.end(),t,[](double x,const Knot& k){return x<k.t;});
        if(it==keys.begin())return it->value;
        auto& a=*(it-1);
        if(it==keys.end() || !std::isfinite(a.out) || !std::isfinite(it->in))return a.value;
        double dt=it->t-a.t,u=(t-a.t)/dt,v=1-u;
        return (1+2*u)*v*v*a.value+(1+2*v)*u*u*it->value+dt*u*v*(v*a.out-u*it->in);
    }
};
using Curves=std::map<string,Curve,std::less<>>;
double number(std::string_view s,bool slope=false) {
    if(slope && (s==".inf" || s=="-.inf" || s=="Infinity" || s=="-Infinity"))return HUGE_VAL;
    double x;
    auto r=std::from_chars(s.data(),s.data()+s.size(),x);
    require(r.ec==std::errc{} && r.ptr==s.data()+s.size() && std::isfinite(x),"Invalid .anim curve value");
    return x;
}

// Read Unity's serialized scalar curves once. Editor curves are duplicate keys.
Curves parse_anim(std::string_view text,double& duration) {
    require(text.find("AnimationClip:")!=text.npos,"Expected a text Unity AnimationClip (.anim)");
    Curves curves;
    Curve curve;
    string name;
    bool reading=false,weighted=false;
    while(!text.empty()) {
        auto end=text.find('\n');
        auto line=text.substr(0,end);
        text.remove_prefix(end==text.npos?text.size():end+1);
        auto start=line.find_first_not_of(' ');
        if(start==line.npos)continue;
        auto colon=line.find(':',start);
        if(colon==line.npos)continue;
        auto key=line.substr(start,colon-start);
        auto value=line.substr(colon+1);
        while(!value.empty() && value.front()==' ')value.remove_prefix(1);
        while(!value.empty() && (value.back()=='\r'||value.back()==' '))value.remove_suffix(1);
        if(start==2 && key.front()!='-') {
            reading=key=="m_FloatCurves";
            if(key=="m_EditorCurves" && duration>0)break;
        }
        if(key=="m_StopTime")duration=number(value);
        if(!reading)continue;
        if(key=="time"){
            double t=number(value);
            curve.keys.push_back({t});
        } else if(!curve.keys.empty()){
            auto& k=curve.keys.back();
            if(key=="value")k.value=number(value);
            else if(key=="inSlope")k.in=number(value,true);
            else if(key=="outSlope")k.out=number(value,true);
            else if(key=="weightedMode" && value!="0")weighted=true;
            else if(key=="attribute")name=value;
            else if(key=="classID"){
                if(value=="95" && !name.empty()){
                    for(size_t i=1;i<curve.keys.size();i++)require(curve.keys[i-1].t<curve.keys[i].t,"Unordered .anim keys");
                    require(!weighted,"Weighted humanoid tangents are unsupported");
                    curves.emplace(name,std::move(curve));
                }
                curve={};name.clear();weighted=false;
            }
        }
    }
    bool body=false;
    for(auto& bone:avatar)for(auto& m:bone.muscles)if(auto it=curves.find(m.name);it!=curves.end()){
        if(string(m.name).find("Hand.")==string::npos)body=true;
        duration=std::max(duration,it->second.keys.back().t);
    }
    require(body,"No humanoid body curves. Use a full-body text .anim");
    return curves;
}

Json frame(const Curves& curves,double t) {
    auto value=[&](const char* key,double fallback=0.){
        auto it=curves.find(key);
        return it==curves.end()?fallback:it->second.sample(t);
    };
    Pose world[std::size(avatar)]{};
    V center;
    for(size_t i=1;i<std::size(avatar);i++){
        auto& joint=avatar[i];
        auto parent=world[joint.parent];
        Q pre,post;
        V swing;
        for(auto& m:joint.muscles){
            double x=value(m.name);
            double rad=x*(x<0?m.negative:m.positive)*.017453292519943295;
            if(m.order==Swing)swing=swing+m.axis*std::tan(rad*.5);
            else if(m.order==Before)pre=axis(m.axis,rad);
            else post=post*axis(m.axis,rad);
        }
        world[i]={parent.p+parent.q.rotate(joint.offset),
            (parent.q*joint.rest*pre*Q{1,swing}.normal()*post).normal()};
        center=center+world[i].p*joint.weight;
    }
    // RootT/Q describe the body center and orientation, not the hips.
    auto point=[&](const char* key){
        for(size_t i=0;i<std::size(avatar);i++)if(std::strcmp(avatar[i].name,key)==0)return world[i].p;
        throw std::logic_error("Missing humanoid reference joint");
    };
    auto l=point("L_Thigh"),r=point("R_Thigh"),a=point("L_UpperArm"),b=point("R_UpperArm");
    V up=unit(a+b-l-r),right=unit(cross(up,cross(b-a+r-l,up)));
    Q pitch=turn(up,{0,.995649767,-.09317479});
    Q body=turn(pitch.rotate(right),{1,0,0})*pitch;
    Q root{value("RootQ.w",1),{value("RootQ.x"),value("RootQ.y"),value("RootQ.z")}};
    Q hip=root.normal()*body;
    V p{value("RootT.x"),value("RootT.y",1),value("RootT.z")};
    Json result={{"time",t}};
    auto& bones=result["bones"];
    bones["Hip"]["wpos"]=p*human_scale-hip.rotate(center);
    for(size_t i=0;i<std::size(avatar);i++)bones[avatar[i].name]["wrot"]=(hip*world[i].q).xyzw();
    return result;
}
}

void bake_anim(std::ostream& out,Entry& entry,const string& bytes,bool pose,const string& camera,const string& expression){
    double duration=0;
    auto curves=parse_anim(bytes,duration);
    require(pose || duration>0,"Single frame. Place in Songs/Poses");
    int last=pose?1:std::max(1,int(std::ceil(duration*30-.0005)));
    Json data={{"fps",30},{"frameCount",last+1},{"duration",pose?1./30:duration}};
    for(auto& bone:avatar){
        data["boneList"].push_back(bone.name);
        data["bindMap"][bone.name]={0,0,0,1};
    }
    entry.camera=!camera.empty();
    entry.expression=!expression.empty();
    if(entry.camera)data["camera"]=Json::parse(camera);
    if(entry.expression)data["expression"]=Json::parse(expression);
    auto meta=Json{{"source","unity"},{"hasCamera",entry.camera},{"hasExpression",entry.expression}}.dump();
    meta.pop_back();out<<meta<<",\n";
    auto header=data.dump();
    out.write(header.data()+1,header.size()-2);
    out<<",\"frames\":[";
    for(int i=0;i<=last;i++){
        if(i)out<<',';
        Json row=frame(curves,pose?0:i==last?duration:i/30.);
        if(pose)row["time"]=i/30.;
        out<<row.dump();
    }
    out<<"]}\n";
}
}
