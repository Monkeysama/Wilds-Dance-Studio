#pragma once
#include <filesystem>
#include <string>
#include <vector>

namespace vmd {
namespace fs=std::filesystem;
using std::string;
struct Entry {
    string name, path, music, reference, error, motion, cameraFile, warning;
    string category,background,motionId;
    bool nested=false;
    std::vector<string> tracks,files,trackIds;
    bool camera=false, expression=false, cached=false;
};
struct Catalog {
    std::vector<Entry> entries;
    string notice;
};
Catalog scan(const fs::path& root,bool clean);
void bake_anim(std::ostream& out,Entry& entry,const string& bytes,bool pose,const string& camera,const string& expression);
void bake(std::ostream& out, Entry& entry, const string& vmd, const string& pmx,
          const string& camera, const string& contacts, const string& facial);
}
