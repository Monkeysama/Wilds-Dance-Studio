#include <windows.h>
#include <reframework/API.h>
#include <lua.hpp>
#include <cstdio>
#include "tempo.hpp"

static REFLuaStateCreatedCb create_state;
static REFLuaStateDestroyedCb destroy_state;

static bool test_tempo(float speed) {
    const int hz=48000;
    Tempo tempo(hz,2);
    tempo.reset(2*hz,speed);
    int read=0,crossings=0,last=0;
    while(int n=tempo.next(speed,[&](short* dst,int count){
        for(int i=0;i<count;i+=2,++read) {
            dst[i]=short(12000*std::sin(6.283185307179586*440*read/hz));
            dst[i+1]=-dst[i];
        }
        return true;
    })) {
        for(int i=0;i<n;i+=2) {
            auto value=tempo.output[i];
            if(value!=-tempo.output[i+1])return false;
            if(last<=0 && value>0)++crossings;
            last=value;
        }
    }
    double tone=crossings*double(hz)/tempo.written;
    std::printf("Tempo %.2fx %.2f Hz %lld frames\n",speed,tone,tempo.written);
    return std::abs(tone-440)<2 && std::abs(tempo.written*double(speed)-2*hz)<=1;
}

int main(int argc, char** argv) {
    if (argc != 3 && argc != 4) return 2;
    if (argc == 4) {
        for(float speed:{.25f,.5f,.75f,1.f,1.25f,1.5f,2.f})if(!test_tempo(speed))return 6;
        // Only the standalone test host initializes BASS, on its no-sound device.
        auto bass=LoadLibraryA(argv[3]);
        auto init_bass=bass?reinterpret_cast<BOOL(WINAPI*)(int,DWORD,DWORD,HWND,void*)>(
            GetProcAddress(bass,"BASS_Init")):nullptr;
        if(!init_bass || !init_bass(0,44100,0,nullptr,nullptr))return 5;
    }
    auto dll = LoadLibraryW(L"MHWSVmdImport.dll");
    if (!dll) return 3;
    auto init = reinterpret_cast<REFPluginInitializeFn>(GetProcAddress(dll,"reframework_plugin_initialize"));
    REFrameworkPluginFunctions f{};
    f.on_lua_state_created=[](REFLuaStateCreatedCb cb){create_state=cb;return true;};
    f.on_lua_state_destroyed=[](REFLuaStateDestroyedCb cb){destroy_state=cb;return true;};
    REFrameworkPluginInitializeParam args{};
    args.functions=&f;
    if (!init || !init(&args) || !create_state) return 4;
    for (int i=0; i<2; ++i) {
        auto L=luaL_newstate();
        luaL_openlibs(L);
        create_state(L);
        lua_pushstring(L,argv[2]);lua_setglobal(L,"project");
        lua_pushinteger(L,i);lua_setglobal(L,"pass");
        if (luaL_dofile(L,argv[1])) {fprintf(stderr,"%s\n",lua_tostring(L,-1));return 1;}
        if (destroy_state) destroy_state(L);
        lua_close(L);
    }
    return 0;
}
