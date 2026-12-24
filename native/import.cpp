#include "import.hpp"
#include <windows.h>
#include <bcrypt.h>
#include <fstream>
#include <initializer_list>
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
string cache_key(std::initializer_list<std::string_view> files) {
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

// Inspect section counts without decoding all the keys on every library scan.
enum class Part { Body, Camera, Face };
Part vmd_part(const fs::path& path) {
    std::ifstream f(path,std::ios::binary);
    uint32_t bones=0,morphs=0,keys=0;
    f.seekg(50);
    if(!f.read((char*)&bones,4) || bones || !f.read((char*)&morphs,4))return Part::Body;
    f.seekg(23LL*morphs,std::ios::cur);
    if(f.read((char*)&keys,4) && keys)return Part::Camera;
    return morphs?Part::Face:Part::Body;
}

const wchar_t* formats[]={L".ogg",L".mp3",L".wav"};
fs::path music_for(const fs::path& dir,const std::wstring& stem) {
    for(auto ext:formats) {
        auto p=dir/(stem+ext);
        if(fs::is_regular_file(p))return p;
    }
    return {};
}

bool reuse(const fs::path& root,Entry& entry,const string& key) {
    std::ifstream old(root/L"Cache"/(key+".json"),std::ios::binary);
    string line;
    if (old && std::getline(old,line) && line.size()>2 && line.back()==',') {
        line.back()='}';
        auto meta=nlohmann::json::parse(line,nullptr,false);
        if (meta.contains("hasCamera") && meta.at("hasCamera").is_boolean() &&
            meta.contains("hasExpression") && meta.at("hasExpression").is_boolean()) {
            entry.camera=meta.at("hasCamera");entry.expression=meta.at("hasExpression");
            entry.cached=true;
            entry.path="WildsDanceStudio/Cache/"+key+".json";
            return true;
        }
    }
    return false;
}

string publish(const fs::path& root,Entry& entry,const std::array<string,5>& inputs,bool anim=false,bool pose=false) {
    const auto& facial=inputs[4];
    auto key=facial.empty()?cache_key({inputs[0],inputs[1],inputs[2],inputs[3]}):
        cache_key({inputs[0],inputs[1],inputs[2],inputs[3],facial});
    // Companion files are local to the viewer.
    // Compare source motions independently of those choices and of the filename.
    if(!pose){
        entry.motionId=(inputs[1].empty() && inputs[2].empty() && inputs[3].empty() && facial.empty())?
            key:cache_key({inputs[0],{},{},{}});
    }
    if (!reuse(root,entry,key)) {
        auto target=root/L"Cache"/(key+".json");
        auto work=target;work+=L".tmp";
        try {
            std::ofstream out(work,std::ios::binary|std::ios::trunc);
            out.exceptions(std::ios::badbit|std::ios::failbit);
            if(anim)bake_anim(out,entry,inputs[0],pose,inputs[2],inputs[3]);
            else bake(out,entry,inputs[0],inputs[1],inputs[2],inputs[3],facial);
            out.close();
            if (!MoveFileExW(work.c_str(),target.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))
                throw std::runtime_error("Cannot publish cache file");
        } catch (...) {
            std::error_code ec;
            fs::remove(work,ec);
            throw;
        }
        entry.path="WildsDanceStudio/Cache/"+key+".json";
    }
    return key;
}

void import_one(const fs::path& root,const fs::path& item,bool nested,Entry& entry) {
    auto file=item;
    fs::path camera,music,facial;
    std::vector<fs::path> dances,cameras,faces;
    if(nested) {
        std::set<std::wstring> songs;
        for(auto& child:fs::directory_iterator(item)) {
            if(!child.is_regular_file())continue;
            auto p=child.path();
            auto ext=p.extension();
            if(!_wcsicmp(ext.c_str(),L".vmd")) {
                auto part=vmd_part(p);
                if(!_wcsicmp(p.filename().c_str(),L"facial.vmd"))facial=p;
                else if(!_wcsicmp(p.filename().c_str(),L"camera.vmd") || part==Part::Camera)cameras.push_back(p);
                else if(part==Part::Face)faces.push_back(p);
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
        if(facial.empty()){
            if(faces.size()==1)facial=faces.front();
            else if(faces.size()>1)entry.warning+="Multiple expressions. Specify facial.vmd. ";
        }
        music=music_for(item,L"music");
        if(music.empty())music=music_for(item,file.stem().wstring());
        if(music.empty() && songs.size()==1)music=music_for(item,*songs.begin());
        if(music.empty() && songs.size()>1)entry.warning+="Multiple soundtracks. Specify music.ogg, music.mp3 or music.wav.";
    } else {
        const auto stem=file.stem().wstring();
        if(!_wcsicmp(stem.c_str(),L"camera") ||
           (stem.size()>=7 && (!_wcsicmp(stem.c_str()+stem.size()-7,L"_camera") ||
                               !_wcsicmp(stem.c_str()+stem.size()-7,L"_facial"))) || vmd_part(file)!=Part::Body)return;
        facial=file.parent_path()/(stem+L"_facial.vmd");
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
    const std::array<string,5> inputs={read(file),optional(model),optional(camera),optional(contacts),optional(facial)};
    publish(root,entry,inputs);
    if(dances.size()>1){
        for(auto& dance:dances){
            Entry track;
            if(dance==file)track.path=entry.path;
            else {
                publish(root,track,{read(dance),inputs[1],{},{},inputs[4]});
                entry.expression|=track.expression;
                entry.cached&=track.cached;
            }
            entry.tracks.push_back(track.path);
            entry.trackIds.push_back(dance==file?entry.motionId:track.motionId);
            entry.files.push_back(dance.filename().u8string());
        }
    }
}

using Json=nlohmann::json;

// ChangeTime also changes when an editor restores the previous LastWriteTime.
// If metadata is unavailable, the content-based import remains authoritative.
bool stamp(Json& stamps,const fs::path& path) {
    if(path.empty()){stamps.push_back(nullptr);return true;}
    auto file=CreateFileW(path.c_str(),FILE_READ_ATTRIBUTES,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
                          nullptr,OPEN_EXISTING,0,nullptr);
    if(file==INVALID_HANDLE_VALUE)return false;
    FILE_BASIC_INFO info{};
    BY_HANDLE_FILE_INFORMATION stat{};
    bool ok=GetFileInformationByHandleEx(file,FileBasicInfo,&info,sizeof info) &&
            GetFileInformationByHandle(file,&stat);
    CloseHandle(file);
    if(!ok || !info.ChangeTime.QuadPart)return false;
    stamps.push_back(Json::array({stat.nFileIndexHigh,stat.nFileIndexLow,stat.nFileSizeHigh,stat.nFileSizeLow,
                                  info.LastWriteTime.QuadPart,info.ChangeTime.QuadPart}));
    return true;
}

bool valid_key(const Json& value) {
    if(!value.is_string())return false;
    const auto& key=value.get_ref<const string&>();
    return key.size()==66 && key.compare(0,2,"2-")==0 && key.find_first_not_of("0123456789abcdef",2)==string::npos;
}

void import_anim(const fs::path& root,const fs::path& item,bool nested,Entry& entry,const Json& prior,Json& index){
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
        return nested && fs::is_regular_file(item/name)?item/name:fs::path{};
    };
    auto background=sidecar(L"background.json");
    if(!background.empty())entry.background=read(background);
    auto camera=sidecar(L"camera.json"),expression=sidecar(L"expression.json");
    auto kind="humanoid-2/"+entry.category;
    auto name=file.lexically_relative(root).generic_u8string();
    Json inputs=Json::array({kind});
    bool known=stamp(inputs,file) && stamp(inputs,camera) && stamp(inputs,expression);
    auto old=prior.find(name);
    if(known && old!=prior.end() && old->is_array() && old->size()==3 && old->at(0)==inputs &&
       valid_key(old->at(1)) && (pose || valid_key(old->at(2))) && reuse(root,entry,old->at(1).get<string>())) {
        if(!pose)entry.motionId=old->at(2).get<string>();
        index[name]=*old;
        return;
    }
    auto key=publish(root,entry,{read(file),kind,camera.empty()?string{}:read(camera),
        expression.empty()?string{}:read(expression)},true,pose);
    if(known)index[name]=Json::array({inputs,key,entry.motionId});
}
}
Catalog scan(const fs::path& root,bool clean) {
    fs::create_directories(root/L"Cache");
    const auto manifest=root/L"Cache"/L"anim-index.json";
    Json prior=Json::object(),index=Json::object();
    if(std::ifstream in{manifest,std::ios::binary};in){
        auto parsed=Json::parse(in,nullptr,false);
        if(parsed.is_object())prior=std::move(parsed);
    }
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
                else import_anim(root,item.path(),nested,row,prior,index);
            } catch(const std::exception& err){row.error=err.what();}
            if(!row.path.empty() || !row.error.empty())result.entries.push_back(std::move(row));
        }
    }
    // Rebuild only the index of live sources. A failed index write must not
    // prevent playback or replace a usable index with a partial one.
    if(index!=prior) {
        auto temp=manifest;temp+=L".tmp";
        std::ofstream out(temp,std::ios::binary|std::ios::trunc);
        out<<index;
        out.close();
        if(!out || !MoveFileExW(temp.c_str(),manifest.c_str(),MOVEFILE_REPLACE_EXISTING)){
            std::error_code ec;
            fs::remove(temp,ec);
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
