#include "motion.hpp"
#include <windows.h>
#include <cstring>

namespace vmd {
namespace {
string decode(const char* src,int length,int page) {
    if(!length)return {};
    if(page==CP_UTF8)return string(src,length);
    std::wstring wide;
    if(page==1200){
        require(length%2==0,"Invalid UTF-16 string");
        wide.resize(length/2);
        memcpy(wide.data(),src,length);
    } else {
        wide.resize(length);
        int n=MultiByteToWideChar(page,0,src,length,wide.data(),length);
        require(n>0,"Invalid Japanese text");
        wide.resize(n);
    }
    string text(wide.size()*4,0);
    text.resize(WideCharToMultiByte(CP_UTF8,0,wide.data(),int(wide.size()),text.data(),int(text.size()),nullptr,nullptr));
    return text;
}
struct Reader {
    const string& bytes;
    size_t at=0;
    int page=932;
    const char* take(size_t n){
        require(n<=bytes.size()-at,"Truncated VMD/PMX data");
        at+=n;return bytes.data()+at-n;
    }
    template<class T> T read(){T v;memcpy(&v,take(sizeof v),sizeof v);return v;}
    int count(int max=2000000) {
        int n=read<int>();require(n>=0 && n<=max,"Invalid record count");return n;
    }
    int frame(){return count(100000);}
    unsigned char byte(){return read<unsigned char>();}
    double number(){auto v=read<float>();require(std::isfinite(v),"Invalid floating-point key");return v;}
    V vec(){return {number(),number(),number()};}
    int index(int size){
        if(size==1)return read<int8_t>();
        if(size==2)return read<int16_t>();
        require(size==4,"Invalid PMX index size");return read<int>();
    }
    string text(int size){
        auto p=take(size);
        if(page==932)size=int(strnlen(p,size));
        return decode(p,size,page);
    }
    int section(int stride) {
        if(at==bytes.size())return 0;
        int n=count();
        require(size_t(n)*stride<=bytes.size()-at,"Truncated VMD section");return n;
    }
};
std::vector<Bone> neutral_rig(){
    const char* data=
#include "reference.inc"
    ;
    std::vector<Bone> bones;
    for(auto& r:Json::parse(data)) {
        Bone b;
        b.name=r.at("name");b.parent=r.at("parent");b.pos=r.at("position").get<V>();
        b.flags=r.at("flags");
        if(r.contains("tail_offset"))b.offset=r.at("tail_offset").get<V>();
        if(r.contains("fixed_axis"))b.axis=r.at("fixed_axis").get<V>();
        if(r.contains("inherit")){b.donor=r.at("inherit").at(0);b.ratio=r.at("inherit").at(1);}
        if(r.contains("ik")){
            auto& ik=r.at("ik");
            b.iterations=ik.at("iterations");b.effector=ik.at("effector");b.limit=ik.at("angle_limit");
            for(auto& link:ik.at("links")){
                b.links.push_back(link.at("bone"));
                if(link.contains("min")){b.lo=link.at("min").at(0);b.hi=link.at("max").at(0);}
            }
        }
        bones.push_back(std::move(b));
    }
    return bones;
}
double bezier(double f,int x1,int y1,int x2,int y2,int steps) {
    if(f<=0 || f>=1 || std::max({x1,x2,y1,y2})>127 || (steps==16 && x1==y1 && x2==y2))return f;
    auto eval=[](double t,int a,int b){
        double r=1-t;
        return 3*r*r*t*(a/127.)+3*r*t*t*(b/127.)+t*t*t;
    };
    double lo=0,hi=1;
    for(int i=0;i<steps;i++){
        double t=(lo+hi)*.5;
        if(eval(t,x1,x2)<f)lo=t;else hi=t;
    }
    return eval((lo+hi)*.5,y1,y2);
}
}

std::vector<Bone> skeleton(const string& bytes) {
    if(bytes.empty())return neutral_rig();
    Reader r{bytes};
    require(r.text(4)=="PMX ","Expected PMX");
    auto version=r.number();
    int size=r.byte();
    require(version>=1.99 && version<=2.11 && size>=8,"Unsupported PMX header");
    auto h=reinterpret_cast<const unsigned char*>(r.take(size));
    r.page=h[0]?CP_UTF8:1200;
    int uv=h[1],tex=h[3],idx=h[5];
    for(int i=2;i<8;i++)require(h[i]==1 || h[i]==2 || h[i]==4,"Invalid PMX index size");
    require(h[0]<=1 && uv<=4,"Invalid PMX encoding");
    for(int i=0;i<4;i++)r.take(r.count(16000000));
    const int vertex_sizes[]={idx,2*idx+4,4*idx+16,2*idx+40,4*idx+16};
    for(int n=r.count();n--;){
        r.take(32+16*uv);
        auto kind=r.byte();require(kind<=4,"Unknown PMX weight type");
        r.take(vertex_sizes[kind]+4);
    }
    r.take(size_t(r.count(30000000))*h[2]);
    for(int n=r.count();n--;)r.take(r.count());
    for(int n=r.count(100000);n--;){
        r.take(r.count());r.take(r.count());r.take(65+2*tex+1);
        int shared=r.byte();require(shared<2,"Invalid PMX toon texture");
        r.take(shared?1:tex);r.take(r.count());r.take(4);
    }
    std::vector<Bone> bones(r.count(100000));
    for(auto& b:bones){
        b.name=r.text(r.count());r.take(r.count());
        b.pos=r.vec();b.parent=r.index(idx);r.take(4);b.flags=r.read<uint16_t>();
        if(b.flags&1)b.tail=r.index(idx);else b.offset=r.vec();
        if(b.flags&0x300){b.donor=r.index(idx);b.ratio=r.number();}
        if(b.flags&0x400)b.axis=r.vec();
        if(b.flags&0x800)r.take(24);
        if(b.flags&0x2000)r.take(4);
        if(b.flags&0x20){
            b.effector=r.index(idx);b.iterations=r.count();b.limit=r.number();
            for(int n=r.count(100000);n--;){
                b.links.push_back(r.index(idx));
                int bounded=r.byte();require(bounded<=1,"Invalid PMX IK link");
                if(bounded){
                    auto lo=r.vec(),hi=r.vec();
                    if(b.links.size()==1 && lo.y==0 && lo.z==0 && hi.y==0 && hi.z==0){
                        b.lo=lo.x;b.hi=hi.x;
                    } else b.lo=b.hi=0;
                }
            }
        }
    }
    return bones;
}

Motion parse_motion(const string& bytes){
    Reader r{bytes};
    require(r.text(30)=="Vocaloid Motion Data 0002","Expected VMD 0002");
    r.take(20);
    Motion m;
    for(int n=r.count();n--;){
        string name=r.text(15);
        Key key;
        key.frame=r.frame();key.pose.p=r.vec();
        V xyz=r.vec();double w=r.number();
        require(std::abs(std::sqrt(w*w+dot(xyz,xyz))-1)<.00201,"Invalid rotation: "+name);
        key.pose.q={w,xyz};key.curve=r.read<decltype(key.curve)>();
        auto& t=m.tracks[name];
        if(len(key.pose.p)>0 || len(xyz)>0 || std::abs(w)!=1)t.neutral=false;
        t.keys.push_back(key);
        m.last=std::max(m.last,key.frame);
    }
    for(auto& pair:m.tracks)std::stable_sort(pair.second.keys.begin(),pair.second.keys.end(),
        [](auto& a,auto& b){return a.frame<b.frame;});
    for(int n=r.section(23);n--;){
        string name=r.text(15);
        int frame=r.frame();double weight=r.number();
        if(name.empty() && frame==0 && weight==0)continue;
        require(!name.empty(),"Empty morph name");
        m.morphs[name][frame]=weight;
    }
    for(int n=r.section(61);n--;){
        int frame=r.frame();
        auto& k=m.cameras[frame];
        k.values[6]=r.number();
        for(int i=0;i<6;i++)k.values[i]=r.number();
        k.curve=r.read<decltype(k.curve)>();k.values[7]=r.read<int>();
        require(k.values[7]>0 && k.values[7]<180,"Invalid camera FOV");
        require(r.byte()==0,"Orthographic VMD cameras are unsupported");
    }
    r.take(size_t(r.section(28))*28);
    r.take(size_t(r.section(9))*9);
    for(int n=r.section(9);n--;){
        int frame=r.frame();
        require(r.byte()<=1 && !m.switches.count(frame),"Invalid VMD IK event");
        auto& changes=m.switches[frame];
        for(int j=r.count();j--;){
            auto name=r.text(20);int enabled=r.byte();
            require(enabled<=1 && changes.emplace(name,enabled!=0).second,"Invalid VMD IK switch");
        }
    }
    require(r.at==bytes.size(),"Trailing data after VMD IK events");
    return m;
}

Pose Track::sample(int frame) const {
    if(keys.empty())return {};
    auto it=std::lower_bound(keys.begin(),keys.end(),frame,[](const Key& k,int t){return k.frame<t;});
    if(it==keys.end())return keys.back().pose;
    if(it==keys.begin() || it->frame==frame)return it->pose;
    const auto& a=*(it-1);
    auto weight=[&](int i){
        auto p=it->curve.data()+i*16;
        return bezier(double(frame-a.frame)/(it->frame-a.frame),p[0],p[4],p[8],p[12],16);
    };
    V d=it->pose.p-a.pose.p;
    return {a.pose.p+V{d.x*weight(0),d.y*weight(1),d.z*weight(2)},slerp(a.pose.q,it->pose.q,weight(3))};
}
Json Motion::expression() const {
    Json result=Json::object();
    for(auto& [name,values]:morphs){
        if(std::none_of(values.begin(),values.end(),[](auto& row){return row.second!=0;}))continue;
        for(auto& [f,v]:values)result[name].push_back({f/30.,v});
    }
    return {{"tracks",std::move(result)}};
}

Json Motion::camera(double factor,V origin) const {
    Json frames=Json::array();
    auto emit=[&](double frame,const std::array<double,8>& a,bool cut){
        auto orbit=axis({0,1,0},-a[4])*axis({1,0,0},-a[3])*axis({0,0,1},-a[5]);
        auto eye=mirror(V{a[0],a[1],a[2]}+orbit.rotate({0,0,a[6]}))*factor;
        auto q=Q{orbit.w,{-orbit.v.x,-orbit.v.y,orbit.v.z}}*(a[6]<=0?Q{0,{0,1,0}}:Q{});
        frames.push_back({{"time",frame/30},{"pos",V{-eye.x-origin.x,eye.y,eye.z-origin.z}},
            {"rot",{q.v.x,-q.v.y,-q.v.z,q.w}},{"fov",a[7]},{"cut",cut}});
    };
    for(auto it=cameras.begin();it!=cameras.end();++it){
        auto& [f,k]=*it;
        bool cut=false;
        if(it!=cameras.begin()){
            auto& [start,prev]=*std::prev(it);
            cut=f==start+1;
            for(int i=start*2+1;i<f*2;i++){
                if(cut)break;
                std::array<double,8> values{};
                const int channels[]={0,1,2,3,3,3,4,5};
                for(int j=0;j<8;j++){
                    auto c=k.curve.data()+4*channels[j];
                    values[j]=prev.values[j]+(k.values[j]-prev.values[j])*bezier(
                        (.5*i-start)/(f-start),c[0],c[2],c[1],c[3],18);
                }
                emit(.5*i,values,false);
            }
        }
        emit(f,k.values,cut);
    }
    return {{"source","vmd"},{"fps",60},{"frames",std::move(frames)}};
}
}
