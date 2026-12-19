#include "import.hpp"
#include <windows.h>
#include <reframework/API.h>
#include <lua.hpp>
#include <future>
#include <mutex>

void bind_audio(lua_State*);
int read_cache(lua_State*);
int make_leg(lua_State*);

// The worker only touches files and plain data. No Lua or game objects cross threads.
namespace {
using vmd::Catalog;
std::mutex guard;
std::future<Catalog> task;
Catalog catalog;
bool rescan=false,cleanup=false;

void launch() {
    task=std::async(std::launch::async,[clean=cleanup]{
        try {return vmd::scan(L"reframework/data/WildsDanceStudio",clean);}
        catch (const std::exception& err) {
            vmd::Entry report;
            report.name="Songs";report.error=err.what();
            return Catalog{{report},{}};
        }
    });
    cleanup=false;
}

int refresh(lua_State* L) {
    std::lock_guard lock(guard);
    cleanup=cleanup || lua_toboolean(L,1)!=0;
    if (task.valid()) rescan=true;
    else launch();
    return 0;
}
int poll(lua_State* L) {
    std::lock_guard lock(guard);
    if (task.valid()) {
        if (task.wait_for(std::chrono::seconds(0))!=std::future_status::ready) return 0;
        catalog=task.get();
        if (rescan) {rescan=false;launch();return 0;}
    }
    auto field=[&](const char* k,const std::string& v){
        if (v.empty()) return;
        lua_pushlstring(L,v.data(),v.size());lua_setfield(L,-2,k);
    };
    auto flag=[&](const char* k,bool v){lua_pushboolean(L,v);lua_setfield(L,-2,k);};
    lua_newtable(L);
    int i=0;
    for (auto& e:catalog.entries) {
        lua_newtable(L);
        field("name",e.name);field("path",e.path);field("reference",e.reference);
        field("error",e.error);field("music",e.music);
        field("motion",e.motion);field("cameraFile",e.cameraFile);field("warning",e.warning);
        field("category",e.category);field("background",e.background);flag("nested",e.nested);
        field("motionId",e.motionId);
        if(!e.tracks.empty()){
            lua_newtable(L);
            for(size_t n=0;n<e.tracks.size();n++){
                lua_newtable(L);
                field("path",e.tracks[n]);field("file",e.files[n]);
                field("motionId",e.trackIds[n]);
                lua_rawseti(L,-2,n+1);
            }
            lua_setfield(L,-2,"tracks");
        }
        flag("camera",e.camera);flag("expression",e.expression);flag("cached",e.cached);
        lua_rawseti(L,-2,++i);
    }
    field("notice",catalog.notice);
    return 1;
}
void bind(lua_State* L) {
    bind_audio(L);
    lua_newtable(L);
    lua_pushcfunction(L,refresh);lua_setfield(L,-2,"refresh");
    lua_pushcfunction(L,poll);lua_setfield(L,-2,"poll");
    lua_pushcfunction(L,read_cache);lua_setfield(L,-2,"read_cache");
    lua_pushcfunction(L,make_leg);lua_setfield(L,-2,"make_leg");
    lua_pushboolean(L,1);lua_setfield(L,-2,"canClean");
    // Both preview stages share the same loose assets outside Lua's data directory.
    const vmd::fs::path room=L"natives/STM/Art/WildsDanceStudio/Scenes/DanceStudio";
    std::error_code ec;
    const bool installed=vmd::fs::is_regular_file(room/"stage.mesh.241111606",ec)
        && vmd::fs::is_regular_file(room/"stage.mdf2.45",ec)
        && vmd::fs::is_regular_file(room/"room.mmtr.240906211",ec);
    lua_pushboolean(L,installed);lua_setfield(L,-2,"hasDanceStudio");
    lua_setglobal(L,"wds_import");
}
}
extern "C" __declspec(dllexport) void reframework_plugin_required_version(REFrameworkPluginVersion* v) {
    *v={REFRAMEWORK_PLUGIN_VERSION_MAJOR,REFRAMEWORK_PLUGIN_VERSION_MINOR,REFRAMEWORK_PLUGIN_VERSION_PATCH,nullptr};
}
extern "C" __declspec(dllexport) bool reframework_plugin_initialize(const REFrameworkPluginInitializeParam* p) {
    return p->functions->on_lua_state_created(bind);
}
