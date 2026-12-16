// Decode only content-addressed files produced by our importer. The worker never
// accesses the game's Lua state. Transfer frames on the caller's thread in slices.
#include <lua.hpp>
#include "motion.hpp"
#include <chrono>
#include <cstring>
#include <fstream>
#include <future>
#include <memory>
#include <string_view>
#include <vector>

namespace {
using Json=nlohmann::json;
using Clock=std::chrono::steady_clock;
using std::string;

struct Cache {
    Json meta,body,camera;
    string error;
};

// A per-bone Lua object plus a quaternion table for every key produces hundreds
// of thousands of collectable objects. Store the same doubles in boneList order.
void compact(Json& frame,const std::vector<string>& names) {
    auto& bones=frame.at("bones");
    string packed;
    packed.reserve(names.size()*4*sizeof(double));
    for (const auto& name:names) {
        const auto& rot=bones.at(name).at("wrot");
        for (int i=0;i<4;i++) {
            double v=rot.at(i).get<double>();
            packed.append(reinterpret_cast<const char*>(&v),sizeof v);
        }
    }
    Json sparse;
    for (auto name:{"Hip","L_Foot","R_Foot"}) {
        auto& bone=bones.at(name);
        bone.erase("wrot");
        sparse[name]=std::move(bone);
    }
    bones=std::move(sparse);
    frame["rotations"]=std::move(packed);
}

std::unique_ptr<Cache> load(const string& path) {
    auto result=std::make_unique<Cache>();
    try {
        auto& data=result->meta;
        std::ifstream file("reframework/data/"+path,std::ios::binary);
        if (!file) throw std::runtime_error("Motion cache missing");
        data=Json::parse(file);
        auto names=data.at("boneList").get<std::vector<string>>();
        result->body=std::move(data.at("frames"));
        if (data.contains("camera") && data["camera"].contains("frames"))
            result->camera=std::move(data["camera"]["frames"]);
        for (auto& frame:result->body) compact(frame,names);
    } catch (const std::exception& e) {
        result->error=e.what();
    }
    return result;
}

void push(lua_State* L,const Json& j) {
    if (j.is_structured() && !lua_checkstack(L,2)) throw std::runtime_error("Motion metadata too deep");
    if (j.is_object()) {
        lua_createtable(L,0,int(j.size()));
        for (auto it=j.begin();it!=j.end();++it) {
            push(L,it.value());
            lua_setfield(L,-2,it.key().c_str());
        }
    } else if (j.is_array()) {
        lua_createtable(L,int(j.size()),0);
        int i=0;
        for (const auto& value:j) {push(L,value);lua_rawseti(L,-2,++i);}
    } else if (j.is_number_integer()) lua_pushinteger(L,j.get<lua_Integer>());
    else if (j.is_number_float()) lua_pushnumber(L,j.get<double>());
    else if (j.is_boolean()) lua_pushboolean(L,j.get<bool>());
    else if (j.is_string()) {
        const auto& s=j.get_ref<const string&>();
        lua_pushlstring(L,s.data(),s.size());
    } else lua_pushnil(L);
}

bool transfer(lua_State* L,const Json& frames,Clock::time_point deadline) {
    if (lua_getfield(L,-1,"frames")==LUA_TNIL) {
        lua_pop(L,1);
        lua_createtable(L,int(frames.size()),0);
        lua_pushvalue(L,-1);
        lua_setfield(L,-3,"frames");
    }
    for (size_t i=lua_rawlen(L,-1);i<frames.size();i++) {
        if (i%16==0 && Clock::now()>=deadline) {lua_pop(L,1);return false;}
        push(L,frames[i]);
        lua_rawseti(L,-2,lua_Integer(i+1));
    }
    lua_pop(L,1);
    return true;
}

// One reader shared by selection prefetch and all players. Superseding a request
// never joins a busy worker. Drop the previous document off the render thread.
std::future<std::unique_ptr<Cache>> worker;
std::unique_ptr<Cache> ready;
string active;

// Project one leg for the calibration pass. The per-pose IK solver stays in Lua.
// Both importers export identity bind rotations and xyzw world keys.
struct Leg {
    size_t offsets[5];
    vmd::V links[5];
};

int project(lua_State* L) {
    const auto& leg=*static_cast<const Leg*>(lua_touserdata(L,lua_upvalueindex(1)));
    size_t n=0;
    const auto* data=lua_tolstring(L,1,&n);
    if (!data) return 0;
    vmd::V result{};
    for (int i=0;i<5;i++) {
        double a[4];
        if (n<sizeof a || leg.offsets[i]>n-sizeof a) return 0;
        std::memcpy(a,data+leg.offsets[i],sizeof a);
        vmd::Q q{a[3],{a[0],-a[1],-a[2]}};
        if (!(q.w*q.w+vmd::dot(q.v,q.v)>1e-16)) return 0;
        if (i==4) {
            lua_pushnumber(L,result.x);lua_pushnumber(L,result.y);lua_pushnumber(L,result.z);
        }
        result=result+q.normal().rotate(leg.links[i]);
    }
    lua_pushnumber(L,result.y);
    return 4;
}
}

int make_leg(lua_State* L) {
    if (lua_gettop(L)!=10) return 0;
    auto leg=new(lua_newuserdata(L,sizeof(Leg))) Leg{};
    for (int i=0;i<5;i++) {
        const auto pos=lua_tointeger(L,2*i+1);
        if (pos<=0 || !lua_istable(L,2*i+2)) return 0;
        leg->offsets[i]=size_t(pos-1);
        auto number=[&](const char* key) {
            lua_getfield(L,2*i+2,key);
            double v=lua_tonumber(L,-1);
            lua_pop(L,1);
            return v;
        };
        leg->links[i]={number("x"),number("y"),number("z")};
    }
    lua_pushcclosure(L,project,1);
    return 1;
}

int read_cache(lua_State* L) {
    using namespace std::chrono_literals;
    size_t n=0;
    auto raw=lua_tolstring(L,1,&n);
    std::string_view path(raw?raw:"",n);
    constexpr std::string_view prefix="WildsDanceStudio/Cache/2-";
    if (path.size()!=prefix.size()+64+5 || path.substr(0,prefix.size())!=prefix ||
        path.substr(n-5)!=".json" || path.substr(prefix.size(),64).find_first_not_of("0123456789abcdef")!=path.npos ||
        !lua_istable(L,2)) {
        // Do not longjmp across the DLL / Lua host boundary.
        lua_pushboolean(L,0);lua_pushliteral(L,"Invalid motion cache request");return 2;
    }
    lua_settop(L,2);
    const auto deadline=Clock::now()+2500us;
    try {
        if (worker.valid()) {
            if (worker.wait_for(0ms)!=std::future_status::ready) return 0;
            ready=worker.get();
        }
        if (path!=active || !ready) {
            active=path;
            worker=std::async(std::launch::async,[name=active,old=std::move(ready)]() mutable {
                old.reset();
                return load(name);
            });
            return 0;
        }
        if (!ready->error.empty()) {
            lua_pushboolean(L,0);lua_pushstring(L,ready->error.c_str());return 2;
        }
        if (lua_getfield(L,2,"frameCount")==LUA_TNIL) {
            for (auto it=ready->meta.begin();it!=ready->meta.end();++it) {
                push(L,it.value());
                lua_setfield(L,2,it.key().c_str());
            }
        }
        lua_pop(L,1);
        if (!ready->camera.empty()) {
            lua_getfield(L,2,"camera");
            if (!transfer(L,ready->camera,deadline)) return 0;
            lua_pop(L,1);
        }
        if (!transfer(L,ready->body,deadline)) return 0;
        lua_pushboolean(L,1);return 1;
    } catch (const std::exception& e) {
        lua_pushboolean(L,0);lua_pushstring(L,e.what());return 2;
    }
}
