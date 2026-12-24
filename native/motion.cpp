#include "motion.hpp"
#include <ostream>
#include <set>

namespace vmd {
namespace {
const string sides[]={"左","右"};
const string labels[]={"L_","R_"};
const string digits[]={"０","１","２","３"};
const string fingerNames[]={"親指","人指","中指","薬指","小指"};
const string targets[]={"Thumb","IndexF","MiddleF","RingF","PinkyF"};

Q axial(Q q,V direction,bool wrist){
    auto a=unit(direction);
    q=q.normal();
    if(wrist){
        auto n=dot(q.v,a);
        if(std::hypot(q.w,n)<1e-12)return {};
        return Q{q.w,a*n}.normal();
    }
    double largest=q.v.x;
    for(double v:{q.v.y,q.v.z})if(std::abs(v)>std::abs(largest))largest=v;
    if(q.w<0 || (!q.w && largest<0))q={-q.w,q.v*(-1)};
    return {q.w,a*(dot(q.v,a)<0?-len(q.v):len(q.v))};
}

// Keep the resolved skeleton in PMX coordinates until export.
struct Solver {
    std::vector<Bone> bones;
    Motion& motion;
    std::map<string,int> ids;
    std::vector<int> order;
    std::vector<Track*> input;
    std::vector<Pose> local,world;
    std::vector<unsigned char> state;
    std::vector<std::pair<string,int>> binding;
    std::map<string,Q> correction;
    std::map<string,bool> enabled;
    int chest=0;
    double factor=0;
    Json arms, fingers;

    int id(const string& name) const{
        auto it=ids.find(name);
        if(it==ids.end())throw std::runtime_error("Missing PMX bone: "+name);
        return it->second;
    }
    V pos(int i)const{return bones.at(i).pos;}
    V rest(const string& key)const{return pos(id(key));}
    Pose at(const string& key)const{return world[id(key)];}

    void visit(int i,int depth=0){
        if(i==-1)return;
        require(i>=0 && size_t(i)<bones.size() && depth<256,"Invalid PMX bone chain");
        if(state[i]==2)return;
        auto& b=bones[i];
        require(!state[i],"Cyclic PMX bone chain: "+b.name);
        state[i]=1;
        visit(b.parent,depth+1);
        require(!(b.flags&0x3000),"Unsupported external/physics bone: "+b.name);
        if(b.flags&0x300){
            require(b.donor>=0,"Missing append transform: "+b.name);
            visit(b.donor,depth+1);
            if(b.ratio!=0 && !input[b.donor]->neutral){
                // Standard shoulder/waist cancellation removes the donor's local rotation.
                require((b.flags&0x300)==0x100 && b.ratio==-1 && !(bones[b.donor].flags&0x300),
                        "Unsupported PMX grant: "+b.name);
            }
        }
        auto& keys=input[i]->keys;
        // Some packs append a neutral frame-zero center after the authored key.
        // Keep the moving key only when frame one resolves the ambiguity.
        if(b.name=="センター" && keys.size()>=3 && keys[0].frame==0 && keys[1].frame==0 &&
           keys[2].frame==1 && len(keys[0].pose.q.v)==0 && len(keys[1].pose.q.v)==0) {
            int extra=len(keys[0].pose.p)==0?0:1;
            V next=keys[2].pose.p;
            if(len(keys[extra].pose.p)==0 && len(keys[1-extra].pose.p-next)<len(next))
                keys.erase(keys.begin()+extra);
        }
        for(size_t j=1;j<keys.size();j++)
            require(keys[j-1].frame!=keys[j].frame,"Duplicate VMD key: "+b.name);
        if(b.flags&0x400){
            bool wrist=false;
            for(auto& s:sides)if(b.name==s+"手捩" && b.parent==id(s+"ひじ") &&
                bones[id(s+"手首")].parent==i)wrist=true;
            for(auto& k:keys)k.pose.q=axial(k.pose.q,b.axis,wrist);
        }
        order.push_back(i);
        state[i]=2;
    }
    void bind(const string& key,const string& name){
        int i=id(name);visit(i);binding.emplace_back(key,i);
    }
    Solver(std::vector<Bone> rig,Motion& m):bones(std::move(rig)),motion(m),
        local(bones.size()),world(bones.size()),state(bones.size(),0) {
        for(int i=0;i<int(bones.size());i++){
            require(ids.emplace(bones[i].name,i).second,"Duplicate PMX bone: "+bones[i].name);
            input.push_back(&motion.tracks[bones[i].name]);
        }
        bind("Hip","下半身");bind("Spine_0","上半身");
        string upper="上半身2";
        if(ids.count("上半身3")){
            string middle="上半身3";
            if(bones[id(middle)].parent==id(upper))std::swap(middle,upper);
            require(bones[id(upper)].parent==id(middle),"Unsupported upper torso hierarchy");
            bind("Spine_1",middle);bind("Spine_2",upper);
        } else bind("Spine_1",upper);
        chest=id(upper);
        bind("Neck_0","首");bind("Neck_1","首");bind("Head","頭");
        for(int i=0;i<2;i++){
            auto& s=sides[i];auto& p=labels[i];
            bind(p+"Shoulder",s+"肩");bind(p+"UpperArm",s+"腕");
            bind(p+"Forearm",s+"ひじ");bind(p+"Hand",s+"手首");
        }
        double total=0;
        bool palms=true;
        for(int i=0;i<2;i++){
            auto& s=sides[i];auto& p=labels[i];
            bind(p+"Thigh",s+"足");bind(p+"Knee",s+"ひざ");bind(p+"Shin",s+"ひざ");
            bind(p+"Foot",s+"足首");bind(p+"Toe",s+"つま先");
            for(int j=0;j<5;j++)for(int k=0;k<3;k++){
                string n=s+fingerNames[j]+digits[k+(j?1:0)];
                if(ids.count(n))bind(p+targets[j]+std::to_string(k+1),n);
                else if(k==0 && (j==1 || j==2 || j==4))palms=false;
            }
            auto& ik=bones[id(s+"足ＩＫ")];visit(id(ik.name));
            if(ids.count(s+"つま先ＩＫ"))visit(id(s+"つま先ＩＫ"));
            int h=id(s+"足"),k=id(s+"ひざ"),a=id(s+"足首");
            require(ik.effector==a && ik.links==std::vector<int>{k,h} && bones[a].parent==k &&
                    bones[k].parent==h && ik.lo>=-3.141594 && ik.lo<ik.hi && ik.hi<=0 &&
                    ik.iterations>0 && ik.iterations<=256 && ik.limit>0 && ik.limit<=3.141593,
                    "Unsupported leg IK: "+s);
            enabled[ik.name]=enabled[s+"つま先ＩＫ"]=!motion.tracks[ik.name].keys.empty();
            total+=len(pos(h)-pos(k))+len(pos(k)-pos(a));
            V x={i?-1.:1.,0,0}, down={0,-1,0};
            correction[p+"UpperArm"]=turn(x,mirror(rest(s+"ひじ")-rest(s+"腕")));
            auto forearm=turn(x,mirror(rest(s+"手首")-rest(s+"ひじ")));
            correction[p+"Forearm"]=correction[p+"Hand"]=forearm;
            for(auto& t:targets)for(int d=1;d<=3;d++)correction[p+t+std::to_string(d)]=forearm;
            correction[p+"Thigh"]=turn(down,mirror(pos(k)-pos(h)));
            correction[p+"Knee"]=correction[p+"Shin"]=turn(down,mirror(pos(a)-pos(k)));
        }
        require(m.last>0 && std::any_of(order.begin(),order.end(),[&](int i){return !input[i]->keys.empty();}),
                "No playable body animation");
        factor=1.64/total;
        if(palms)geometry();
    }

    void geometry(){
        arms={{"version",1},{"chest",ids.count("上半身3")?"Spine_2":"Spine_1"},
            {"span",len(rest("左腕")-rest("右腕"))*factor}};
        fingers={{"version",1},{"joints",Json::object()}};
        for(int i=0;i<2;i++){
            auto& s=sides[i];auto& p=labels[i];
            V x={i?-1.:1.,0,0}, elbow=rest(s+"ひじ"),wrist=rest(s+"手首"),shoulder=rest(s+"腕");
            auto a=rest(s+"人指１"),b=rest(s+"中指１"),c=rest(s+"小指１");
            auto forward=unit(mirror(b-wrist)),across=mirror(a-c);
            across=unit(across-forward*dot(across,forward));
            Q orient=turn(x,forward);
            Q palm=turn(orient.rotate({0,0,1}),across)*orient;
            auto inv=correction.at(p+"Hand").inverse();
            arms[p.substr(0,1)]={{"upper",len(elbow-shoulder)*factor},{"lower",len(wrist-elbow)*factor},
                {"collar",unit(mirror(shoulder-rest(s+"肩")))},{"palm",(inv*palm).wxyz()},
                {"palmOffset",palm.inverse().rotate(mirror(((a+b+c)*(1./3)-wrist)*factor))}};
            V normal=(inv*palm).rotate({0,1,0});
            for(int j=0;j<5;j++){
                string name=s+fingerNames[j];
                int first=j?1:0;
                if(!ids.count(name+digits[first]) || !ids.count(name+digits[first+1]) ||
                   !ids.count(name+digits[first+2]))continue;
                auto& tip=bones[id(name+digits[first+2])];
                V mid=rest(name+digits[first+1]);
                V segments[]={mid-rest(name+digits[first]),tip.pos-mid,
                    tip.tail>=0?pos(tip.tail)-tip.pos:((tip.flags&1)?tip.pos-mid:tip.offset)};
                if(std::min({len(segments[0]),len(segments[1]),len(segments[2])})<1e-7)continue;
                for(int d=0;d<3;d++){
                    auto dir=inv.rotate(unit(mirror(segments[d])));
                    if(len(cross(dir,normal))<1e-6)break;
                    Json desc={{"axis",dir},{"normal",normal}};
                    if(d==2)desc["tipRatio"]=len(segments[2])/len(segments[1]);
                    fingers["joints"][p+targets[j]+std::to_string(d+1)]=std::move(desc);
                }
            }
        }
    }

    void compute(int i) {
        auto& b=bones[i];auto l=local[i];
        if(b.parent<0){world[i]={b.pos+l.p,l.q};return;}
        auto& a=world[b.parent];
        world[i]={a.p+a.q.rotate(b.pos-pos(b.parent)+l.p),a.q*l.q};
    }
    void update(int frame){
        if(auto it=motion.switches.find(frame);it!=motion.switches.end())
            for(auto& [k,v]:it->second)if(enabled.count(k))enabled[k]=v;
        for(int i:order){
            auto& b=bones[i];
            auto a=input[i]->sample(frame);
            a.q=a.q.normal();
            if(b.donor>=0 && b.ratio==-1)a.q=a.q*local[b.donor].q.inverse();
            local[i]=a;compute(i);
        }
    }

    void solve(int hip,int knee,int ankle,const Bone& ik,V goal){
        auto chain=[&]{compute(hip);compute(knee);compute(ankle);};
        if(!input[knee]->neutral){
            V start=world[hip].p,ray=unit(goal-start),old=world[knee].p-start;
            double a=len(pos(knee)-pos(hip)),b=len(pos(ankle)-pos(knee));
            double margin=std::max(1e-5,std::min(a,b)*1e-5);
            require(std::min(a,b)>margin,"Degenerate leg chain");
            double reach=clamp(len(goal-start),std::abs(a-b)+margin,a+b-margin);
            double along=(a*a-b*b+reach*reach)/(2*reach);
            V bend=unit(old-ray*dot(old,ray));
            V target=start+ray*along+bend*std::sqrt(std::max(0.,a*a-along*along));
            auto aim=[&](int parent,int child,V end){
                V origin=world[parent].p;
                Q delta=turn(world[child].p-origin,end-origin);
                int ancestor=bones[parent].parent;
                Q base=ancestor<0?Q{}:world[ancestor].q;
                local[parent].q=(base.inverse()*(delta*world[parent].q)).normal();
                chain();
            };
            aim(hip,knee,target);aim(knee,ankle,start+ray*reach);
            return;
        }
        // Hinge-constrained local X knee, free thigh, retaining the best complete cycle.
        double best=INFINITY,plane=0;
        Q qk,qh;
        for(int n=0;n<ik.iterations;n++){
            for(int joint:{knee,hip}){
                auto& node=world[joint];
                V x=world[ankle].p-node.p,y=goal-node.p;
                if(len(x)<1e-12 || len(y)<1e-12)continue;
                V a=unit(node.q.inverse().rotate(x)),b=unit(node.q.inverse().rotate(y));
                double t=std::min(ik.limit,acos(clamp(dot(a,b),-1.,1.)));
                if(joint==knee){
                    V hinge={1,0,0};
                    double next=plane+(dot(axis(hinge,t).rotate(a),b)>dot(axis(hinge,-t).rotate(a),b)?t:-t);
                    if(n==0 && (next<ik.lo || next>ik.hi)){
                        double mid=(ik.lo+ik.hi)*.5;
                        if((ik.lo < -next && -next < ik.hi) || std::abs(mid-next)>std::abs(mid+next))next=-next;
                    }
                    plane=clamp(next,ik.lo,ik.hi);
                    local[knee].q=axis(hinge,plane).normal();
                } else if(t>=.0000174532925199433){
                    auto v=cross(a,b);
                    if(len(v)<1e-10){
                        if(dot(a,b)>=0)continue;
                        double m=std::min({std::abs(a.x),std::abs(a.y),std::abs(a.z)});
                        v=cross(a,m==std::abs(a.x)?V{1,0,0}:m==std::abs(a.y)?V{0,1,0}:V{0,0,1});
                    }
                    local[hip].q=(local[hip].q*axis(v,t)).normal();
                }
                chain();
            }
            auto residual=len(world[ankle].p-goal);
            if(residual>=best){local[hip].q=qh;local[knee].q=qk;chain();break;}
            best=residual;qh=local[hip].q;qk=local[knee].q;
            if(best<1e-8)break;
        }
    }

    V center()const{return (at("左足").p+at("右足").p)*.5;}
    V origin()const{auto p=mirror(center())*factor;return {-p.x,p.y,p.z};}
    Json frame(int f){
        update(f);
        Json out={{"time",f/30.}};
        auto& rows=out["bones"];
        for(int i=0;i<2;i++){
            auto& s=sides[i];auto name=s+"足ＩＫ";
            int foot=id(s+"足首"),toe=id(s+"つま先");
            if(enabled[name]){
                auto goal=at(name).p;
                solve(id(s+"足"),id(s+"ひざ"),foot,bones[id(name)],goal);
                compute(toe);
                rows[labels[i]+"Foot"]["ik"]=mirror(goal)*factor;
            }
            Q q=world[foot].q;
            if(enabled[s+"つま先ＩＫ"] && ids.count(s+"つま先ＩＫ")){
                auto p=world[foot].p;
                q=turn(world[toe].p-p,at(s+"つま先ＩＫ").p-p)*q;
            }
            q=q*motion.tracks[s+"足首D"].sample(f).q.normal();
            world[foot].q=q;
            world[toe].q=q*local[toe].q;
        }
        rows["Hip"]["wpos"]=origin();
        for(auto& [target,i]:binding){
            auto q=world[i].q;
            Q result=(Q{q.w,{-q.v.x,-q.v.y,q.v.z}}*correction[target]).normal();
            rows[target]["wrot"]={result.v.x,-result.v.y,-result.v.z,result.w};
        }
        if(!arms.is_null()){
            Q inv=world[chest].q.normal().inverse();
            V mid=(at("左腕").p+at("右腕").p)*.5;
            for(int i=0;i<2;i++){
                auto local_point=[&](const string& bone){return mirror(inv.rotate(at(sides[i]+bone).p-mid))*factor;};
                out["arms"][labels[i].substr(0,1)]={{"shoulder",local_point("腕")},
                    {"elbow",local_point("ひじ")},{"wrist",local_point("手首")}};
            }
        }
        return out;
    }
};
}

void bake(std::ostream& out,Entry& entry,const string& bytes,const string& pmx,
          const string& camera,const string& contacts,const string& facial){
    auto m=parse_motion(bytes);
    if(!camera.empty()){
        m.cameras=parse_motion(camera).cameras;
        require(!m.cameras.empty(),"Companion VMD has no camera keys");
    }
    Solver solver(skeleton(pmx),m);
    auto expression=m.expression();
    if(!facial.empty()){
        // Replace whole animated channels. Neutral placeholder keys in the
        // companion must not erase the body's lip sync or extend its duration.
        auto face=parse_motion(facial).expression();
        expression.at("tracks").update(face.at("tracks"));
    }
    entry.expression=!expression.at("tracks").empty();
    entry.camera=!m.cameras.empty();
    Json header={{"hasCamera",entry.camera},{"hasExpression",entry.expression},{"source","vmd"}};
    auto line=header.dump();
    line.pop_back();out<<line<<",\n";
    Json data={{"fps",30},{"frameCount",m.last+1},{"duration",m.last/30.}};
    const double hip=(solver.rest("左足").y+solver.rest("右足").y)*.5;
    const double shoulder=(solver.rest("左肩").y+solver.rest("右肩").y)*.5;
    data["cameraRig"]={{"head",(solver.rest("頭").y-hip)*solver.factor},
                       {"shoulder",(shoulder-hip)*solver.factor}};
    for(auto& [key,_]:solver.binding){
        data["boneList"].push_back(key);
        data["bindMap"][key]={0,0,0,1};
    }
    if(!solver.arms.is_null()){
        data["armGeometry"]=solver.arms;
        data["handGeometry"]=solver.fingers;
    }
    if(!contacts.empty()){
        auto profile=Json::parse(contacts);
        require(profile.value("version",0)==1 && profile.at("ranges").is_array(),"Invalid hand contacts");
        data["handContacts"]=std::move(profile);
    }
    if(entry.expression)data["expression"]=std::move(expression);
    if(entry.camera){
        solver.update(0);
        data["camera"]=m.camera(solver.factor,solver.origin());
    }
    auto text=data.dump();
    out.write(text.data()+1,text.size()-2);
    out<<",\"frames\":[";
    for(int i=0;i<=m.last;i++){
        if(i)out<<',';
        out<<solver.frame(i).dump();
    }
    out<<"]}\n";
}
}
