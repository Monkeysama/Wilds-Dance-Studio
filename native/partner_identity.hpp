#pragma once
#include <windows.h>
#include <cstdint>

namespace partner {
using Address = std::uintptr_t;
using Id = std::uint64_t;

// Observed in Wilds' 48-byte via.network.utility.UniqueId on Steam.
// Check the live self row against Steam before interpreting the selected row.
struct Buffer {
    Address data;
    std::uint32_t length;
    std::uint32_t layout;
};
struct Payload {
    std::uint64_t metadata;
    Id account;
};
static_assert(sizeof(Buffer)==16 && sizeof(Payload)==16);

template<class T>
inline bool copy_local(Address address,T& value) {
    SIZE_T bytes=0;
    return ReadProcessMemory(GetCurrentProcess(),reinterpret_cast<const void*>(address),
                             &value,sizeof value,&bytes) && bytes==sizeof value;
}

inline Id account(Address object) {
    Buffer b{};
    Payload payload{};
    if(!object || !copy_local(object+0x18,b) || !b.data || b.length!=sizeof payload ||
       b.layout!=48 || !copy_local(b.data,payload))return 0;
    Id id=payload.account;
    if((id>>32)!=0x01100001 || !(id&0xffffffff))return 0;
    return id;
}

inline Id identify(Address local,Address other,Id steam_self) {
    if(!steam_self || account(local)!=steam_self)return 0;
    Id id=account(other);
    return id==steam_self?0:id;
}
}
