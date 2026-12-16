#include "import.hpp"
#include <windows.h>
#include <bcrypt.h>
#include <fstream>
#include <stdexcept>
#include <array>
#include <algorithm>
#include <set>
#include <string_view>
#include <json.hpp>

namespace vmd {
namespace {
string read(const fs::path& path) {
    std::ifstream file(path,std::ios::binary|std::ios::ate);
    if (!file || file.tellg()<=0) throw std::runtime_error("Empty or unreadable "+path.filename().u8string());
    string bytes(static_cast<size_t>(file.tellg()),'\0');
    file.seekg(0);
    if (!file.read(bytes.data(),bytes.size())) throw std::runtime_error("Incomplete input");
    return bytes;
}

// One digest skips PMX parsing, all motion solving and cache serialization on subsequent scans.
string cache_key(const std::array<std::string_view,4>& files) {
    BCRYPT_HASH_HANDLE hash{};
    if (BCryptCreateHash(BCRYPT_SHA256_ALG_HANDLE,&hash,nullptr,0,nullptr,0,0)<0)
        throw std::runtime_error("Cache key unavailable");
    unsigned char digest[32];
    bool ok=true;
    for (auto& file:files) {
        uint64_t n=file.size();
        ok=ok && n<=ULONG_MAX &&
            BCryptHashData(hash,reinterpret_cast<PUCHAR>(&n),sizeof n,0)>=0 &&
            BCryptHashData(hash,(PUCHAR)file.data(),static_cast<ULONG>(n),0)>=0;
    }
    ok=ok && BCryptFinishHash(hash,digest,sizeof digest,0)>=0;
    BCryptDestroyHash(hash);
    if (!ok) throw std::runtime_error("Failed to fingerprint motion sources");
    string key="2-";
    for (auto b:digest) {
        constexpr char hex[]="0123456789abcdef";
        key+=hex[b>>4]; key+=hex[b&15];
    }
    return key;
}

// A camera-only VMD has no bone keys. Inspect just the counts, without decoding every key twice.
bool camera_only(const fs::path& path) {
    std::ifstream f(path,std::ios::binary);
    uint32_t bones=0,morphs=0,keys=0;
    f.seekg(50);
    if(!f.read((char*)&bones,4) || bones || !f.read((char*)&morphs,4))return false;
    f.seekg(23LL*morphs,std::ios::cur);
    return f.read((char*)&keys,4) && keys;
}

const wchar_t* formats[]={L".ogg",L".mp3",L".wav"};
fs::path music_for(const fs::path& dir,const std::wstring& stem) {
    for(auto ext:formats) {
        auto p=dir/(stem+ext);
        if(fs::is_regular_file(p))return p;
    }
    return {};
}

void publish(const fs::path& root,Entry& entry,const std::array<string,4>& inputs,bool anim=false,bool pose=false) {
    auto key=cache_key({inputs[0],inputs[1],inputs[2],inputs[3]});
    // A separate camera, reference rig or contact profile is local to the viewer.
    // Compare source motions independently of those choices and of the filename.
    if(!pose){
        entry.motionId=(inputs[1].empty() && inputs[2].empty() && inputs[3].empty())?
            key:cache_key({inputs[0],{},{},{}});
    }
    auto name=key+".json";
    auto target=root/L"Cache"/name;
    std::ifstream old(target,std::ios::binary);
    string line;
    if (old && std::getline(old,line) && line.size()>2 && line.back()==',') {
        line.back()='}';
        auto meta=nlohmann::json::parse(line,nullptr,false);
        if (meta.contains("hasCamera") && meta.contains("hasExpression")) {
            entry.camera=meta.at("hasCamera");entry.expression=meta.at("hasExpression");
            entry.cached=true;
        }
    }
    old.close();
    if (!entry.cached) {
        auto work=target;work+=L".tmp";
        try {
            std::ofstream out(work,std::ios::binary|std::ios::trunc);
            out.exceptions(std::ios::badbit|std::ios::failbit);
            if(anim)bake_anim(out,entry,inputs[0],pose,inputs[2],inputs[3]);
            else bake(out,entry,inputs[0],inputs[1],inputs[2],inputs[3]);
            out.close();
            if (!MoveFileExW(work.c_str(),target.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))
                throw std::runtime_error("Cannot publish cache file");
        } catch (...) {
            std::error_code ec;
            fs::remove(work,ec);
            throw;
        }
    }
    entry.path="WildsDanceStudio/Cache/"+name;
}

void import_one(const fs::path& root,const fs::path& item,bool nested,Entry& entry) {
    auto file=item;
    fs::path camera,music;
    std::vector<fs::path> dances,cameras;
    if(nested) {
        std::set<std::wstring> songs;
        for(auto& child:fs::directory_iterator(item)) {
            if(!child.is_regular_file())continue;
            auto p=child.path();
            auto ext=p.extension();
            if(!_wcsicmp(ext.c_str(),L".vmd")) {
                if(!_wcsicmp(p.filename().c_str(),L"camera.vmd") || camera_only(p))
                    cameras.push_back(p);
                else dances.push_back(p);
            }
            for(auto type:formats)if(!_wcsicmp(ext.c_str(),type))songs.insert(p.stem().wstring());
        }
        if(dances.empty() && cameras.empty())return;
        file=item/L"motion.vmd";
        if(!fs::is_regular_file(file)) {
            if(dances.size()!=1){
                std::sort(dances.begin(),dances.end(),[](const auto& a,const auto& b){
                    return a.stem().wstring().back()<b.stem().wstring().back();
                });
                if(dances.empty() || dances.size()>6)throw std::runtime_error("Specify motion.vmd or 2-6 numbered tracks");
                for(size_t n=0;n<dances.size();n++){
                    auto stem=dances[n].stem().wstring();
                    if(stem.empty() || stem.back()!=L'1'+n)throw std::runtime_error("Specify motion.vmd or number tracks 1, 2, ...");
                }
            }
            file=dances.front();
        } else dances.clear();
        if(fs::is_regular_file(item/L"camera.vmd"))camera=item/L"camera.vmd";
        else if(cameras.size()==1)camera=cameras.front();
        else if(cameras.size()>1)entry.warning="Multiple cameras. Specify camera.vmd. ";
        music=music_for(item,L"music");
        if(music.empty())music=music_for(item,file.stem().wstring());
        if(music.empty() && songs.size()==1)music=music_for(item,*songs.begin());
        if(music.empty() && songs.size()>1)entry.warning+="Multiple soundtracks. Specify music.ogg, music.mp3 or music.wav.";
    } else {
        const auto stem=file.stem().wstring();
        if(!_wcsicmp(stem.c_str(),L"camera") ||
           (stem.size()>=7 && !_wcsicmp(stem.c_str()+stem.size()-7,L"_camera")) || camera_only(file))return;
        for(auto suffix:{L"_camera.vmd",L"_镜头.vmd",L"_カメラ.vmd"}) {
            auto p=file.parent_path()/(stem+suffix);
            if(fs::is_regular_file(p)){camera=p;break;}
        }
        music=music_for(file.parent_path(),stem);
    }
    entry.motion=file.filename().u8string();
    entry.cameraFile=camera.filename().u8string();
    auto companion=[&](const wchar_t* local,const wchar_t* suffix){
        return file.parent_path()/(nested?fs::path(local):fs::path(file.stem().wstring()+suffix));
    };
    auto model=companion(L"model.pmx",L".pmx");
    if (!fs::is_regular_file(model)) model=root/L"reference.pmx";
    const auto contacts=companion(L"contacts.json",L"_contacts.json");
    if (!music.empty()) entry.music=music.lexically_relative(root.parent_path()).generic_u8string();
    entry.reference=fs::exists(model)?model.filename().u8string():"Built-in";
    auto optional=[](const fs::path& p){return fs::exists(p)?read(p):string{};};
    const std::array<string,4> inputs={read(file),optional(model),optional(camera),optional(contacts)};
    publish(root,entry,inputs);
    if(dances.size()>1){
        for(auto& dance:dances){
            Entry track;
            if(dance==file)track.path=entry.path;
            else {
                publish(root,track,{read(dance),inputs[1],{},{}});
                entry.expression|=track.expression;
                entry.cached&=track.cached;
            }
            entry.tracks.push_back(track.path);
            entry.trackIds.push_back(dance==file?entry.motionId:track.motionId);
            entry.files.push_back(dance.filename().u8string());
        }
    }
}
void import_anim(const fs::path& root,const fs::path& item,bool nested,Entry& entry){
    auto file=item;
    if(nested){
        file=item/L"motion.anim";
        if(!fs::is_regular_file(file)){
            file.clear();
            for(auto& child:fs::directory_iterator(item)){
                if(!child.is_regular_file() || _wcsicmp(child.path().extension().c_str(),L".anim"))continue;
                if(!file.empty())throw std::runtime_error("Specify motion.anim");
                file=child.path();
            }
            if(file.empty())return;
        }
    }
    bool pose=entry.category=="Poses";
    if(!pose){
        auto music=music_for(file.parent_path(),nested?L"music":file.stem().wstring());
        if(music.empty() && nested)music=music_for(item,file.stem().wstring());
        if(!music.empty())entry.music=music.lexically_relative(root.parent_path()).generic_u8string();
    }
    entry.motion=file.filename().u8string();
    entry.reference="Humanoid";
    // REF's glob returns system code-page paths. Read sidecars with the
    // original wide path so Japanese and Chinese folders keep their tracks.
    auto sidecar=[&](const wchar_t* name) {
        return nested && fs::is_regular_file(item/name)?read(item/name):string{};
    };
    entry.background=sidecar(L"background.json");
    publish(root,entry,{read(file),"humanoid-2/"+entry.category,sidecar(L"camera.json"),
        sidecar(L"expression.json")},true,pose);
}
}
Catalog scan(const fs::path& root,bool clean) {
    fs::create_directories(root/L"Cache");
    Catalog result;
    for(auto group:{"VMD","Unity","Poses"}){
        auto songs=root/L"Songs"/group;
        fs::create_directories(songs);
        bool vmd=string(group)=="VMD";
        for(const auto& item:fs::directory_iterator(songs)){
            bool nested=item.is_directory();
            if(!nested && (!item.is_regular_file() || _wcsicmp(item.path().extension().c_str(),vmd?L".vmd":L".anim")))continue;
            Entry row;
            row.category=group;
            row.nested=nested;
            row.name=item.path().filename().u8string();
            try {
                if(vmd)import_one(root,item.path(),nested,row);
                else import_anim(root,item.path(),nested,row);
            } catch(const std::exception& err){row.error=err.what();}
            if(!row.path.empty() || !row.error.empty())result.entries.push_back(std::move(row));
        }
    }
    if(clean) {
        std::set<string> used;
        for(auto& row:result.entries) {
            if(!row.error.empty()){
                result.notice="Cleanup skipped. Fix import errors first.";
                return result;
            }
            used.insert(row.path);
            used.insert(row.tracks.begin(),row.tracks.end());
        }
        int count=0,failed=0;
        for(auto& item:fs::directory_iterator(root/L"Cache")) {
            auto name=item.path().filename().u8string();
            if(!item.is_regular_file() || name.size()!=71 || (name.compare(0,2,"1-") && name.compare(0,2,"2-")) ||
               name.substr(66)!=".json" || name.find_first_not_of("0123456789abcdef",2)!=66 ||
               used.count("WildsDanceStudio/Cache/"+name))continue;
            std::error_code ec;
            if(fs::remove(item.path(),ec))++count;
            else ++failed;
        }
        result.notice="Unused caches removed: "+std::to_string(count);
        if(failed)result.notice+="   Failed: "+std::to_string(failed);
    }
    return result;
}
}
