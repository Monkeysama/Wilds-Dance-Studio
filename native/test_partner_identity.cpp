#include "partner_identity.hpp"
#include <cstdio>
#include <initializer_list>

using namespace partner;

int main() {
    constexpr Id self=0x0110000100000065,peer=0x0110000100000066;
    Payload a{0,self},b{0,peer};
    struct Object {
        unsigned char prefix[24];
        Buffer ref;
        unsigned char tail[8];
    };
    Object local{{},{reinterpret_cast<Address>(&a),16,48},{}};
    Object other{{},{reinterpret_cast<Address>(&b),16,48},{}};
    auto read=[&]{return identify(reinterpret_cast<Address>(&local),reinterpret_cast<Address>(&other),self);};
    if(read()!=peer)return 1;
    a.account=peer;
    if(read())return 2;
    a.account=self;
    for(Id invalid: {Id(0),self,Id(0x0110000100000000),Id(0x0120000100000066)}){
        b.account=invalid;
        if(read())return 3;
    }
    b.account=peer;
    other.ref.length=8;
    if(read())return 4;
    other.ref.length=16;
    local.ref.layout=64;
    if(read())return 5;
    local.ref.layout=48;
    other.ref.data=1;
    if(read())return 6;
    other.ref.data=0;
    if(read() || identify(0,0,self))return 7;
    std::puts("Local identity, exact peer, layout mismatch and unavailable data passed.");
}
