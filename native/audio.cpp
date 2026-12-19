#include <windows.h>
#include <lua.hpp>
#include <algorithm>
#include <array>
#include <filesystem>
#include <new>
#include "tempo.hpp"

// REFAudio owns the device. Only the file stream created for this Lua userdata is ours.
namespace {
using Bytes=unsigned long long;
constexpr DWORD unicode_file=0x80000000, byte_position=0, frequency=1, volume=2;
constexpr DWORD stopped=0, paused=3;
constexpr DWORD loop_position=17, sample_loop=4;
constexpr DWORD decode=0x200000,prescan=0x20000,stream_end=0x80000000;
struct ChannelInfo {DWORD hz,channels,flags,type,resolution,plugin,sample;const char* file;};
constexpr auto stream_type="WildsDanceStudio.Audio";

struct Bass {
    DWORD (WINAPI *open)(BOOL,const void*,Bytes,Bytes,DWORD);
    BOOL (WINAPI *info)(DWORD,ChannelInfo*);
    DWORD (WINAPI *create)(DWORD,DWORD,DWORD,void*,void*);
    DWORD (WINAPI *data)(DWORD,void*,DWORD);
    DWORD (WINAPI *put)(DWORD,const void*,DWORD);
    BOOL (WINAPI *release)(DWORD);
    BOOL (WINAPI *play)(DWORD,BOOL);
    BOOL (WINAPI *pause)(DWORD);
    BOOL (WINAPI *stop)(DWORD);
    DWORD (WINAPI *active)(DWORD);
    Bytes (WINAPI *position)(DWORD,DWORD);
    Bytes (WINAPI *length)(DWORD,DWORD);
    BOOL (WINAPI *seek)(DWORD,Bytes,DWORD);
    DWORD (WINAPI *flags)(DWORD,DWORD,DWORD);
    double (WINAPI *seconds)(DWORD,Bytes);
    Bytes (WINAPI *bytes)(DWORD,double);
    BOOL (WINAPI *get)(DWORD,DWORD,float*);
    BOOL (WINAPI *set)(DWORD,DWORD,float);

    bool bind(HMODULE module) {
#define RESOLVE(member, symbol) \
        member=reinterpret_cast<decltype(member)>(GetProcAddress(module,"BASS_" #symbol)); \
        if(!member)return false
        RESOLVE(open,StreamCreateFile);
        RESOLVE(info,ChannelGetInfo);
        RESOLVE(create,StreamCreate);
        RESOLVE(data,ChannelGetData);
        RESOLVE(put,StreamPutData);
        RESOLVE(release,StreamFree);
        RESOLVE(play,ChannelPlay);
        RESOLVE(pause,ChannelPause);
        RESOLVE(stop,ChannelStop);
        RESOLVE(active,ChannelIsActive);
        RESOLVE(position,ChannelGetPosition);
        RESOLVE(length,ChannelGetLength);
        RESOLVE(seek,ChannelSetPosition);
        RESOLVE(flags,ChannelFlags);
        RESOLVE(seconds,ChannelBytes2Seconds);
        RESOLVE(bytes,ChannelSeconds2Bytes);
        RESOLVE(get,ChannelGetAttribute);
        RESOLVE(set,ChannelSetAttribute);
#undef RESOLVE
        return true;
    }
};

// Decode the source independently of the output buffer. This also gives
// silent playback, tempo changes and a paused seek the same light levels.
using Bands=std::array<float,8>;
struct Spectrum {
    DWORD handle=0;
    int next=0,channels=1;
    Bands frames[5]{};

    Bands read(const Bass& api,float hz) const {
        constexpr DWORD fft2048=0x80000003, individual=0x10;
        constexpr float edges[]={30,95,180,340,680,1400,3200,6400,15000};
        constexpr float reference[]={.30f,.23f,.21f,.20f,.20f,.20f,.125f,.075f};
        float bins[2048]{};
        DWORD bytes=api.data(handle,bins,fft2048|(channels==2?individual:0));
        Bands out{};
        if(bytes==DWORD(-1) || !bytes)return out;
        int k=1;
        for(int band=0;band<8;band++){
            float power=0;
            for(;k<1024 && k*hz<edges[band+1]*2048;k++){
                if(k*hz<edges[band]*2048)continue;
                for(int ch=0;ch<channels;ch++){
                    float v=bins[k*channels+ch];
                    power+=v*v;
                }
            }
            power/=1.5f*channels;
            out[band]=std::sqrt(power/(power+reference[band]*reference[band]));
        }
        return out;
    }

    Bands sample(const Bass& api,float hz,double t,double duration) {
        if(t<0 || t>=duration)return {};
        double frame=std::max(0.,t*hz/2048-.5);
        int i=int(frame);
        // Reconstruct the short decay from preceding source windows on a seek.
        if(i<next-2 || i>next+3){
            int start=std::max(0,i-3);
            if(!api.seek(handle,api.bytes(handle,start*2048./hz),byte_position))return {};
            next=start;
        }
        while(next<=i+1){
            frames[next%5]=read(api,hz);
            ++next;
        }
        Bands result{};
        constexpr float decay[]={1,.68f,.41f,.22f};
        for(int band=0;band<8;band++){
            auto level=[&](int at){
                float peak=0;
                for(int j=0;j<=3 && j<=at;j++)
                    peak=std::max(peak,frames[(at-j)%5][band]*decay[j]);
                return peak;
            };
            const float a=level(i);
            result[band]=a+float(frame-i)*(level(i+1)-a);
        }
        return result;
    }
};

struct Stream {
    Bass api{};
    DWORD handle=0,decoder=0;
    Spectrum spectrum{};
    Tempo* tempo=nullptr;
    float hz=0,rate=0,gain=-1;
    double duration=0,origin=0,loop=-1;
    bool ended=false, parked=false;

    bool adjust(float speed,float level){
        if(!tempo && rate!=speed && !api.set(handle,frequency,hz*speed))return false;
        if(gain!=level && !api.set(handle,volume,level))return false;
        rate=speed;gain=level;
        return true;
    }

    double output_time() const {
        auto pos=api.position(handle,byte_position);
        return pos==Bytes(-1)?-1:api.seconds(handle,pos);
    }

    double clock() const {
        double time=output_time();
        if(!tempo || time<0)return time;
        double source=origin+time*rate;
        return loop>=0 && source>=duration ? loop+std::fmod(source-duration,duration-loop) : source;
    }

    bool locate(double seconds) {
        if(tempo) {
            if(!api.seek(handle,0,byte_position))return false;
            origin=seconds;
            tempo->reset((duration-origin)*hz,rate);
            // A looping decoder also supplies the overlap across the splice.
            if(loop>=0)tempo->total=LLONG_MAX;
        }
        DWORD source=tempo?decoder:handle;
        return api.seek(source,api.bytes(source,seconds),byte_position)!=0;
    }

    bool feed() {
        auto& t=*tempo;
        if(t.written==t.total)return true;
        double until=output_time()+.18;
        while(t.written<t.total && t.written<until*hz) {
            int samples=t.next(rate,[&](short* dst,int count) {
                DWORD size=DWORD(count)*2;
                DWORD bytes=api.data(decoder,dst,size);
                // The overlap search reads slightly beyond the final audio frame.
                return bytes!=DWORD(-1) || api.active(decoder)==stopped;
            });
            if(samples<=0)return false;
            DWORD length=DWORD(samples)*2;
            if(t.written==t.total)length|=stream_end;
            if(api.put(handle,t.output.data(),length)==DWORD(-1))return false;
        }
        return true;
    }
};

Stream& stream(lua_State* L) {
    return *static_cast<Stream*>(luaL_checkudata(L,1,stream_type));
}
HMODULE backend(){return GetModuleHandleW(L"REFAudio_BASS.dll");}
int close_song(lua_State* L) {
    auto& s=stream(L);
    if(backend()){
        if(s.handle)s.api.release(s.handle);
        if(s.decoder)s.api.release(s.decoder);
        if(s.spectrum.handle)s.api.release(s.spectrum.handle);
    }
    delete s.tempo;s.tempo=nullptr;
    s.handle=s.decoder=s.spectrum.handle=0;
    return 0;
}
int failure(lua_State* L,const char* message) {
    lua_pushnil(L);lua_pushstring(L,message);return 2;
}
int open_song(lua_State* L) {
    auto file=luaL_checkstring(L,1);
    float level=float(luaL_checknumber(L,2)),speed=float(luaL_checknumber(L,3));
    bool pitch=lua_toboolean(L,4)!=0,hold=lua_toboolean(L,5)!=0;
    auto& s=*new(lua_newuserdata(L,sizeof(Stream))) Stream{};
    luaL_setmetatable(L,stream_type);
    HMODULE dll=backend();
    if(!dll || !s.api.bind(dll))return failure(L,"REFAudio BASS unavailable");
    try {
        auto path=std::filesystem::u8path(file);
        if(path.has_root_path() || std::find(path.begin(),path.end(),L"..")!=path.end())
            return failure(L,"Invalid music path");
        auto absolute=std::filesystem::absolute(L"reframework/data"/path);
        s.handle=s.api.open(FALSE,absolute.c_str(),0,0,unicode_file|prescan|(pitch?decode:0));
        if(s.handle && lua_toboolean(L,6)){
            ChannelInfo info{};
            if(s.api.info(s.handle,&info)){
                s.spectrum.channels=info.channels==2?2:1;
                s.spectrum.handle=s.api.open(FALSE,absolute.c_str(),0,0,unicode_file|prescan|decode);
            }
        }
    } catch (const std::exception&) {return failure(L,"Invalid music path");}
    if(!s.handle)return failure(L,"Cannot open music");
    auto size=s.api.length(s.handle,byte_position);
    s.duration=s.api.seconds(s.handle,size);
    if(size==Bytes(-1) || !(s.duration>0) || !s.api.get(s.handle,frequency,&s.hz))
        return failure(L,"Cannot read music duration");
    if(pitch) {
        ChannelInfo info{};
        if(!s.api.info(s.handle,&info) || info.channels>2 || !info.channels)
            return failure(L,"Keep pitch requires mono or stereo music");
        s.decoder=s.handle;
        s.handle=s.api.create(info.hz,info.channels,0,reinterpret_cast<void*>(INT_PTR(-1)),nullptr);
        if(!s.handle)return failure(L,"Cannot create tempo stream");
        s.tempo=new Tempo(int(info.hz),int(info.channels));
        s.tempo->reset(s.duration*s.hz,speed);
    }
    s.parked=hold;
    if(!s.adjust(speed,level) || (!hold && ((pitch && !s.feed()) || !s.api.play(s.handle,FALSE))))
        return failure(L,"Cannot start music");
    lua_pushnumber(L,s.duration);
    return 2;
}

// Set the decoder loop point before playback so the next buffer already
// contains the first samples of the refrain when the render thread is late.
int set_loop(lua_State* L) {
    auto& s=stream(L);
    double start=luaL_optnumber(L,2,-1);
    if(!s.handle || !backend() || start>=s.duration)return 0;
    DWORD channel=s.tempo?s.decoder:s.handle;
    if(start>=0 && !s.api.seek(channel,s.api.bytes(channel,start),loop_position))return 0;
    if(s.api.flags(channel,start>=0?sample_loop:0,sample_loop)==DWORD(-1))return 0;
    s.loop=start;
    lua_pushboolean(L,1);
    return 1;
}

int update(lua_State* L) {
    auto& s=stream(L);
    if(!s.handle || !backend())return failure(L,"Audio channel unavailable");
    bool hold=lua_toboolean(L,3)!=0;
    float speed=float(luaL_checknumber(L,4)),level=float(luaL_checknumber(L,5));
    bool jump=!lua_isnoneornil(L,2);
    double dest=jump?luaL_checknumber(L,2):0;
    if(s.tempo && speed!=s.rate && !jump && !s.ended){dest=s.clock();jump=true;}
    if(!s.adjust(speed,level))return failure(L,"Audio adjustment failed");
    DWORD active=s.api.active(s.handle);
    if(jump && s.tempo && active!=stopped) {
        // A paused push stream can stall if the entire remainder (including
        // the end marker) is queued before resume after a seek.
        if(!s.api.stop(s.handle))return failure(L,"Music stop failed");
        active=stopped;
    } else if((hold || (jump && dest>=s.duration)) && active!=paused && active!=stopped) {
        if(!s.api.pause(s.handle))return failure(L,"Music pause failed");
        active=paused;
    }
    if(jump) {
        s.ended=dest>=s.duration;
        // A stopped stream stays stopped when seeking backwards in a paused clip.
        s.parked=hold && active==stopped && !s.ended;
        if(!s.ended && !s.locate(std::max(0.,dest)))return failure(L,"Music seek failed");
    } else if(active==stopped && !s.parked) s.ended=true;
    if(s.tempo && !s.ended && !hold && !s.feed())return failure(L,"Music tempo failed");
    if(!s.ended && !hold && (active==paused || active==stopped) && !s.api.play(s.handle,FALSE))
        return failure(L,"Music resume failed");
    if(!hold)s.parked=false;
    double seconds=s.ended?s.duration:s.clock();
    if(!(seconds>=0))return failure(L,"Music clock failed");
    lua_pushnumber(L,seconds);
    lua_pushstring(L,s.ended?"Ended":hold?"Paused":"Playing");
    return 2;
}

int spectrum(lua_State* L) {
    auto& s=stream(L);
    if(!s.spectrum.handle || !backend())return 0;
    auto levels=s.spectrum.sample(s.api,s.hz,luaL_checknumber(L,2),s.duration);
    lua_createtable(L,8,0);
    for(int i=0;i<8;i++){
        lua_pushnumber(L,levels[i]);
        lua_rawseti(L,-2,i+1);
    }
    return 1;
}

// Read back actual BASS values for timing diagnostics.
int readback(lua_State* L) {
    auto& s=stream(L);
    float rate,level;
    if(!s.handle || !backend() || !s.api.get(s.handle,frequency,&rate) || !s.api.get(s.handle,volume,&level))return 0;
    lua_pushnumber(L,rate/s.hz);lua_pushnumber(L,level);lua_pushinteger(L,s.api.active(s.handle));
    return 3;
}
}

void bind_audio(lua_State* L) {
    luaL_newmetatable(L,stream_type);
    lua_pushcfunction(L,close_song);lua_setfield(L,-2,"__gc");
    lua_pop(L,1);
    lua_newtable(L);
    lua_pushcfunction(L,open_song);lua_setfield(L,-2,"open");
    lua_pushcfunction(L,update);lua_setfield(L,-2,"update");
    lua_pushcfunction(L,set_loop);lua_setfield(L,-2,"set_loop");
    lua_pushcfunction(L,spectrum);lua_setfield(L,-2,"spectrum");
    lua_pushcfunction(L,readback);lua_setfield(L,-2,"readback");
    lua_pushcfunction(L,close_song);lua_setfield(L,-2,"close");
    lua_setglobal(L,"wds_audio");
}
