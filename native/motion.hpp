#pragma once
#include "import.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <map>
#include <stdexcept>
#include <json.hpp>

namespace vmd {
using Json=nlohmann::json;
using std::clamp;
inline void require(bool ok,const string& message) {
    if (!ok) throw std::runtime_error(message);
}

struct V {
    double x=0,y=0,z=0;
    V operator+(V a) const {return {x+a.x,y+a.y,z+a.z};}
    V operator-(V a) const {return {x-a.x,y-a.y,z-a.z};}
    V operator*(double s) const {return {x*s,y*s,z*s};}
};
inline double dot(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
inline V cross(V a,V b){return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
inline double len(V v){return std::sqrt(dot(v,v));}
inline V unit(V v) {
    double n=len(v);require(n>1e-12,"Degenerate bone direction");return v*(1/n);
}
inline V mirror(V v){return {v.x,v.y,-v.z};}
inline void to_json(Json& j,const V& v){j={v.x,v.y,v.z};}
inline void from_json(const Json& j,V& v){v={j.at(0),j.at(1),j.at(2)};}

struct Q {
    double w=1;
    V v{};
    Q inverse() const {return {w,v*(-1)};}
    Q operator*(Q b) const {return {w*b.w-dot(v,b.v), b.v*w+v*b.w+cross(v,b.v)};}
    V rotate(V p) const {auto c=cross(v,p);return p+(c*w+cross(v,c))*2;}
    Q normal() const {
        double m=std::sqrt(w*w+dot(v,v));
        require(m>1e-12,"Degenerate quaternion");
        return {w/m,v*(1/m)};
    }
    Json wxyz() const {return {w,v.x,v.y,v.z};}
    Json xyzw() const {return {v.x,v.y,v.z,w};}
};
inline Q axis(V a,double theta){return {cos(theta*.5),unit(a)*sin(theta*.5)};}
inline Q turn(V a,V b){
    a=unit(a);b=unit(b);
    double cosine=clamp(dot(a,b),-1.,1.);
    require(cosine>=-.999,"Antiparallel bone axes");
    return Q{1+cosine,cross(a,b)}.normal();
}
inline Q slerp(Q a,Q b,double f) {
    double d=a.w*b.w+dot(a.v,b.v);
    if(d<0){b={-b.w,b.v*(-1)};d=-d;}
    if(d>.9995)return Q{a.w+(b.w-a.w)*f,a.v+(b.v-a.v)*f}.normal();
    double t=acos(d),x=sin((1-f)*t)/sin(t),y=sin(f*t)/sin(t);
    return {a.w*x+b.w*y,a.v*x+b.v*y};
}

struct Pose {V p;Q q;};
struct Key {
    int frame;
    Pose pose;
    std::array<unsigned char,64> curve;
};
struct Track {
    std::vector<Key> keys;
    bool neutral=true;
    Pose sample(int frame) const;
};
struct Bone {
    string name;
    int parent=-1,tail=-1,flags=0,donor=-1;
    V pos{},axis{},offset{};
    double ratio=0;
    int effector=-1,iterations=0;
    double limit=0,lo=0,hi=0;
    std::vector<int> links;
};
struct CameraKey {
    std::array<double,8> values;
    std::array<unsigned char,24> curve;
};
struct Motion {
    int last=0;
    std::map<string,Track> tracks;
    std::map<int,std::map<string,bool>> switches;
    std::map<string,std::map<int,double>> morphs;
    std::map<int,CameraKey> cameras;
    Json expression() const;
    Json camera(double factor,V origin) const;
};
std::vector<Bone> skeleton(const string& bytes);
Motion parse_motion(const string& bytes);
}
