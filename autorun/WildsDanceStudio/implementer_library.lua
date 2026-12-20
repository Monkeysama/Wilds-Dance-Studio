local M={}
M.sources={'All','VMD','Unity dance','Unity pose','Favorites','Recent','Playlist'}
M.modes={'Once','In order','Repeat list','Shuffle'}
local root='WildsDanceStudio'
local songs=root..'/Songs/'
local file=root..'/library.json'
function M.saved_id(id)
    return (id:gsub('\\','/'))
end

local saved={}
local raw=fs and fs.read and fs.read(file)
if raw and raw~='' then
    local ok,data=pcall(json.load_string,raw)
    if ok and type(data)=='table' then saved=data end
end
local lists={Favorites=saved.Favorites or {},Recent=saved.Recent or {},Playlist=saved.Playlist or {}}
for _,items in pairs(lists) do
    for i,id in ipairs(items) do items[i]=M.saved_id(id) end
end
local function save()
    if not json or not json.dump_file then return end
    local ok,wrote=pcall(json.dump_file,file,lists)
    if not ok or wrote==false then M.error='Could not save library lists' else M.error=nil end
end

local function key(entry)
    return entry.id or entry.import and entry.name or entry.path
end
M.key=key

function M.index(list,entry)
    local id=key(entry)
    for i,k in ipairs(lists[list]) do if k==id then return i end end
end

function M.toggle(list,entry)
    local items=lists[list]
    local i=M.index(list,entry)
    if i then table.remove(items,i) else items[#items+1]=key(entry) end
    save()
end

function M.move(entry,step)
    local items=lists.Playlist
    local i=M.index('Playlist',entry)
    if not i or not items[i+step] then return end
    items[i],items[i+step]=items[i+step],items[i]
    save()
end

function M.played(entry)
    local i=M.index('Recent',entry)
    if i==1 then return end
    if i then table.remove(lists.Recent,i) end
    table.insert(lists.Recent,1,key(entry))
    if #lists.Recent>20 then table.remove(lists.Recent) end
    save()
end

function M.next_index(index,count,mode,manual,next_row)
    if count==0 then return end
    -- Next and auto-advance share the same draw. A filtered-out song has
    -- no row to exclude. Previous still steps back from the vacated slot.
    if mode==4 and (not manual or manual==1) then
        if next_row then return math.random(count) end
        return count==1 and 1 or (index-1+math.random(count-1))%count+1
    end
    if next_row then
        index=next_row-1
        if manual==-1 then manual=0 end
    end
    if manual then return (index-1+manual)%count+1 end
    if mode==2 and index<count then return index+1 end
    if mode==3 then return index%count+1 end
end

local groups={VMD=2,Unity=3,Poses=4}

local function read_credits(path)
    if not path then return end
    local ok,raw=pcall(json.load_file,path)
    if not ok or type(raw)~='table' then return end
    local credits={}
    for _,field in ipairs({'motion_author','camera_author','original_credit'}) do
        local value=raw[field]
        if type(value)=='string' and value:find('%S') then
            credits[field]=value:gsub('[\r\n\t]+',' '):match('^%s*(.-)%s*$')
        end
    end
    if next(credits) then return credits end
end

function M.scan(imports)
    local entries,folders={},{}
    for _,path in ipairs(fs.glob(root..[[\\Songs\\.*]]) or {}) do
        path=path:gsub('\\','/')
        local group,name,file=path:match('^'..songs..'([^/]+)/([^/]+)/([^/]+)$')
        if groups[group] then
            local dir=group..'/'..name
            folders[dir]=folders[dir] or {group=group,name=name}
            folders[dir][file:lower()]=path
        end
    end
    local function add(folder,row)
        local group=folder.group
        local pose=group=='Poses'
        local vmd=group=='VMD'
        local name=folder.name
        local label=row and vmd and '[VMD] '..name or name:gsub('%.[aA][nN][iI][mM]$','')
        local path=row and row.path or folder['motion.json']
        local id=path
        if row then
            if vmd then id=label
            else id=songs..group..'/'..name..(row.nested and '/'..row.motion or '') end
        end
        entries[#entries+1]={source=groups[group],name=label,path=path,id=id,pose=pose,import=row,
            credits=read_credits(folder['credits.json']),
            tracks=row and row.tracks,
            music=not pose and (row and row.music or folder['music.ogg'] or folder['music.mp3'] or folder['music.wav']),
            camera=row and row.camera or folder['camera.json'],
            expression=row and row.expression or folder['expression.json'],
            effects=not pose and folder['effects.json'],
            background=row and row.background and true or folder['background.json']}
    end
    for _,row in ipairs(imports or {}) do
        local group=row.category or 'VMD'
        local dir=group..'/'..row.name
        if row.path and not row.error then
            add(folders[dir] or {group=group,name=row.name},row)
            folders[dir]=nil
        end
    end
    for _,folder in pairs(folders) do
        if folder['motion.json'] then add(folder) end
    end
    table.sort(entries,function(a,b)
        if a.source~=b.source then return a.source<b.source end
        return a.name:lower()<b.name:lower()
    end)
    return entries
end

function M.filter(entries,group,query,selected)
    local filtered,names,index={},{},1
    query=query:lower()
    local list=lists[M.sources[group]]
    if list then
        local by_id={}
        for _,entry in ipairs(entries) do by_id[key(entry)]=entry end
        entries={}
        for _,id in ipairs(list) do
            if by_id[id] then entries[#entries+1]=by_id[id] end
        end
    end
    for _,entry in ipairs(entries) do
        if (list or group==1 or entry.source==group) and entry.name:lower():find(query,1,true) then
            filtered[#filtered+1]=entry
            names[#names+1]=entry.name
            if key(entry)==selected or not selected and key(entry)==lists.Recent[1] then index=#filtered end
        end
    end
    return filtered,names,index
end

return M
