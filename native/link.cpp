// Optional Steam transport. The game owns initialization, callbacks and shutdown.
// No lobby operations, game channels or global network options are used here.
#include <windows.h>
#include <bcrypt.h>
#include <reframework/API.h>
#include <lua.hpp>
#include <steam/isteamnetworkingsockets.h>
#include <atomic>
#include <mutex>
#include <set>
#include <vector>
#include <chrono>
#include <string_view>
#include "partner_identity.hpp"

namespace {
static_assert(std::string_view(STEAMNETWORKINGSOCKETS_INTERFACE_VERSION)=="SteamNetworkingSockets012");
using Handle = HSteamNetConnection;
// Keep old symmetric clients off the new listener, including manual dials.
constexpr int port=617;
constexpr size_t max_message=4096;
ISteamNetworkingSockets* api=nullptr;
lua_State* owner=nullptr;
std::set<Handle> owned;
std::mutex queue_lock;
std::vector<Handle> pending;
std::atomic<HSteamListenSocket> listener{0};

// One opt-in Steam Rich Presence key. Leave the game's status, party and
// join strings untouched. Do not include names, lobby IDs or song titles.
struct Presence {
    void* friends=nullptr;
    bool (__cdecl* set)(void*,const char*,const char*)=nullptr;
    const char* (__cdecl* get)(void*,uint64,const char*)=nullptr;
    void (__cdecl* request)(void*,uint64)=nullptr;
    static constexpr auto key="mhws_vmd_pair";
    static constexpr auto version="8";
    bool published=false;

    bool bind() {
        if(friends)return true;
        auto dll=GetModuleHandleW(L"steam_api64.dll");
        if(!dll)return false;
        auto access=reinterpret_cast<void* (__cdecl*)()>(GetProcAddress(dll,"SteamAPI_SteamFriends_v017"));
        set=reinterpret_cast<decltype(set)>(GetProcAddress(dll,"SteamAPI_ISteamFriends_SetRichPresence"));
        get=reinterpret_cast<decltype(get)>(GetProcAddress(dll,"SteamAPI_ISteamFriends_GetFriendRichPresence"));
        request=reinterpret_cast<decltype(request)>(GetProcAddress(dll,"SteamAPI_ISteamFriends_RequestFriendRichPresence"));
        if(!access || !set || !get || !request)return false;
        friends=access();
        return friends!=nullptr;
    }
    bool enabled(uint64 id) const {
        const char* value=get(friends,id,key);
        return value && std::string_view(value)==version;
    }
    void clear() {
        if(published)set(friends,key,nullptr);
        published=false;
    }
} presence;

int advertise(lua_State* L) {
    if(owner!=L || !presence.bind())return 0;
    presence.published=presence.set(presence.friends,Presence::key,Presence::version);
    lua_pushboolean(L,presence.published);return 1;
}
int available(lua_State* L) {
    auto id=luaL_checkinteger(L,1);
    if(owner!=L || !presence.published || id<=0)return 0;
    if(lua_toboolean(L,2))presence.request(presence.friends,id);
    lua_pushboolean(L,presence.enabled(id));return 1;
}

// The standalone GNS headers omit Steamworks' CCallbackBase. Match its Win64
// ABI and let the game's SteamAPI_RunCallbacks dispatch our subscription.
using StatusEvent=SteamNetConnectionStatusChangedCallback_t;
struct ConnectionCallback final {
    uint8 flags=0;
    int type=StatusEvent::k_iCallback;
    virtual void Run(void* data) {
        const auto& event=*static_cast<const StatusEvent*>(data);
        if(event.m_info.m_eState!=k_ESteamNetworkingConnectionState_Connecting ||
           !event.m_info.m_hListenSocket || event.m_info.m_hListenSocket!=listener.load())return;
        std::lock_guard guard(queue_lock);
        pending.push_back(event.m_hConn);
    }
    virtual void Run(void* data,bool failed,uint64) {if(!failed)Run(data);}
    virtual int GetCallbackSizeBytes() {return sizeof(StatusEvent);}
};
static_assert(sizeof(ConnectionCallback)==16);
ConnectionCallback callback;
using Subscribe=void (__cdecl*)(ConnectionCallback*,int);
using Unsubscribe=void (__cdecl*)(ConnectionCallback*);
Unsubscribe unsubscribe=nullptr;

struct PeerOptions {
    SteamNetworkingConfigValue_t values[2]{};
    PeerOptions() {
        // Never let ConnectP2P implicitly accept a pending inbound request.
        values[0].SetInt32(k_ESteamNetworkingConfig_SymmetricConnect,0);
        values[1].SetInt32(k_ESteamNetworkingConfig_TimeoutInitial,30000);
    }
};
bool listen_for_peer(const PeerOptions& opts) {
    if(listener.load())return true;
    auto dll=GetModuleHandleW(L"steam_api64.dll");
    if(!dll)return false;
    auto subscribe=reinterpret_cast<Subscribe>(GetProcAddress(dll,"SteamAPI_RegisterCallback"));
    auto remove=reinterpret_cast<Unsubscribe>(GetProcAddress(dll,"SteamAPI_UnregisterCallback"));
    if(!subscribe || !remove)return false;
    subscribe(&callback,StatusEvent::k_iCallback);
    listener=api->CreateListenSocketP2P(port,2,opts.values);
    if(!listener.load()){remove(&callback);return false;}
    unsubscribe=remove;
    return true;
}
bool ready(lua_State* L) {
    bool main=lua_pushthread(L)!=0;
    lua_pop(L,1);
    if(!main)return false;
    if(owner && owner!=L)return false;
    if(!api){
        auto dll=GetModuleHandleW(L"steam_api64.dll");
        if(!dll)return false;
        using Accessor=ISteamNetworkingSockets* (__cdecl*)();
        auto get=reinterpret_cast<Accessor>(GetProcAddress(dll,"SteamAPI_SteamNetworkingSockets_SteamAPI_v012"));
        if(!get || !(api=get()))return false;
    }
    owner=L;
    return true;
}
int identity(lua_State* L) {
    SteamNetworkingIdentity id{};
    if(!ready(L) || !api->GetIdentity(&id) || !id.GetSteamID64())return 0;
    lua_pushinteger(L,id.GetSteamID64());return 1;
}
int clock_seconds(lua_State* L) {
    using namespace std::chrono;
    lua_pushnumber(L,duration<double>(steady_clock::now().time_since_epoch()).count());return 1;
}
int nonce(lua_State* L) {
    unsigned char bytes[8];
    if(BCryptGenRandom(nullptr,bytes,sizeof bytes,BCRYPT_USE_SYSTEM_PREFERRED_RNG)<0)return 0;
    lua_pushlstring(L,reinterpret_cast<char*>(bytes),sizeof bytes);return 1;
}
int partner_id(lua_State* L) {
    SteamNetworkingIdentity self{};
    if(owner!=L || !api || !api->GetIdentity(&self))return 0;
    auto id=partner::identify(luaL_checkinteger(L,1),luaL_checkinteger(L,2),self.GetSteamID64());
    if(!id)return 0;
    lua_pushinteger(L,id);return 1;
}
int local_pair(lua_State* L) {
    Handle a{},b{};
    // In-memory pair only. Never use UDP, matchmaking or relay signaling for tests.
    if(!ready(L) || owned.size()>10 || !api->CreateSocketPair(&a,&b,false,nullptr,nullptr))return 0;
    owned.insert(a);owned.insert(b);
    lua_pushinteger(L,a);lua_pushinteger(L,b);return 2;
}
int listen(lua_State* L) {
    if(!ready(L))return 0;
    lua_pushboolean(L,listen_for_peer(PeerOptions{}));return 1;
}
int dial(lua_State* L) {
    auto peer=luaL_checkinteger(L,1);
    if(!ready(L) || peer<=0 || owned.size()>=5)return 0;
    SteamNetworkingIdentity id{},self{};
    id.SetSteamID64(peer);
    if(!api->GetIdentity(&self) || !self.GetSteamID64() || self.GetSteamID64()>=id.GetSteamID64())return 0;
    PeerOptions opts;
    if(!listen_for_peer(opts)){lua_pushnil(L);lua_pushliteral(L,"listen");return 2;}
    Handle h=api->ConnectP2P(id,port,2,opts.values);
    if(!h)return 0;
    owned.insert(h);
    lua_pushinteger(L,h);return 1;
}
// Supply only the verified Steam identities of consenting, co-present partners.
int accept_peers(lua_State* L) {
    luaL_checktype(L,1,LUA_TTABLE);
    const auto socket=listener.load();
    if(owner!=L || !socket)return 0;
    std::vector<Handle> requests;
    { std::lock_guard guard(queue_lock);requests.swap(pending); }
    lua_newtable(L);
    const char* rejected=nullptr;
    for(auto h:requests){
        SteamNetConnectionInfo_t info{};
        if(owned.count(h))continue;
        if(!api->GetConnectionInfo(h,&info) || info.m_hListenSocket!=socket){
            rejected="stale";continue;
        }
        auto id=info.m_identityRemote.GetSteamID64();
        lua_rawgeti(L,1,id);
        bool allowed=id && lua_toboolean(L,-1);
        lua_pop(L,1);
        if(!allowed || owned.size()>=5 || info.m_eState!=k_ESteamNetworkingConnectionState_Connecting){
            rejected=!allowed?"not approved":owned.size()>=5?"full":"state changed";
            api->CloseConnection(h,0,nullptr,false);
            continue;
        }
        auto result=api->AcceptConnection(h);
        if(result!=k_EResultOK){
            api->CloseConnection(h,0,nullptr,false);
            lua_pushinteger(L,-static_cast<int>(result));lua_rawseti(L,-2,h);
            continue;
        }
        owned.insert(h);
        lua_pushinteger(L,id);lua_rawseti(L,-2,h);
    }
    if(rejected){lua_pushstring(L,rejected);return 2;}
    return 1;
}
Handle handle(lua_State* L) {
    auto n=luaL_checkinteger(L,1);
    auto h=static_cast<Handle>(n);
    return owner==L && n==h && owned.count(h)?h:0;
}
int state(lua_State* L) {
    auto h=handle(L);
    SteamNetConnectionInfo_t info{};
    if(!h || !api->GetConnectionInfo(h,&info))return 0;
    lua_pushinteger(L,info.m_eState);
    lua_pushinteger(L,info.m_identityRemote.GetSteamID64());
    lua_pushinteger(L,info.m_eEndReason);return 3;
}
int send_packet(lua_State* L) {
    auto h=handle(L);
    size_t n;
    const char* data=luaL_checklstring(L,2,&n);
    if(!h || !n || n>max_message)return 0;
    auto result=api->SendMessageToConnection(h,data,static_cast<uint32>(n),k_nSteamNetworkingSend_ReliableNoNagle,nullptr);
    lua_pushboolean(L,result==k_EResultOK);return 1;
}
int receive(lua_State* L) {
    auto h=handle(L);
    SteamNetworkingMessage_t* msg=nullptr;
    if(!h || api->ReceiveMessagesOnConnection(h,&msg,1)!=1)return 0;
    if(msg->m_cbSize>0 && size_t(msg->m_cbSize)<=max_message)
        lua_pushlstring(L,static_cast<const char*>(msg->m_pData),msg->m_cbSize);
    else lua_pushnil(L);
    msg->Release();return 1;
}
int close_one(lua_State* L) {
    auto h=handle(L);
    if(h && owned.erase(h))api->CloseConnection(h,0,nullptr,false);
    return 0;
}
void shutdown(lua_State* L) {
    if(owner!=L)return;
    presence.clear();
    for(auto h:owned)api->CloseConnection(h,0,nullptr,false);
    owned.clear();
    auto socket=listener.exchange(0);
    if(unsubscribe){unsubscribe(&callback);unsubscribe=nullptr;}
    if(socket)api->CloseListenSocket(socket);
    { std::lock_guard guard(queue_lock);pending.clear(); }
    owner=nullptr;api=nullptr;
}
int stop(lua_State* L){shutdown(L);return 0;}
void bind(lua_State* L) {
    static const luaL_Reg fns[]={{"self",identity},{"now",clock_seconds},{"nonce",nonce},{"pair",local_pair},
        {"partner_id",partner_id},{"advertise",advertise},{"available",available},
        {"listen",listen},{"dial",dial},{"accept",accept_peers},{"state",state},
        {"send",send_packet},{"receive",receive},{"close",close_one},{"stop",stop},{nullptr,nullptr}};
    luaL_newlib(L,fns);
    lua_pushinteger(L,8);lua_setfield(L,-2,"protocol");
    lua_pushboolean(L,1);lua_setfield(L,-2,"steam_callbacks");
    lua_setglobal(L,"wds_link");
}
}
extern "C" __declspec(dllexport) void reframework_plugin_required_version(REFrameworkPluginVersion* v){
    *v={REFRAMEWORK_PLUGIN_VERSION_MAJOR,REFRAMEWORK_PLUGIN_VERSION_MINOR,REFRAMEWORK_PLUGIN_VERSION_PATCH,nullptr};
}
extern "C" __declspec(dllexport) bool reframework_plugin_initialize(const REFrameworkPluginInitializeParam* p){
    return p->functions->on_lua_state_created(bind) && p->functions->on_lua_state_destroyed(shutdown);
}
