package.path=project..'/autorun/?.lua;'..package.path
local importer=assert(mhws_vmd_import)
local library=require('MHWS_VMD_Player.implementer_library')
fs={glob=function()return {} end}
importer.refresh(os.getenv('CLEAN_UNUSED')=='1')
local deadline=os.clock()+45
local entries
repeat
    entries=importer.poll()
    assert(os.clock()<deadline,'import timeout')
until entries
local list=library.scan(entries)
local imported=0
for _,entry in ipairs(entries) do
    if entry.error then
        print('ERROR',entry.name,entry.error)
    else
        for _,track in ipairs(entry.tracks or {}) do print('TRACK',track.file,track.path) end
        imported=imported+1
        local f=assert(io.open('reframework/data/'..entry.path,'rb'))
        local first=f:read('*l');f:close()
        assert(first:match('^{'))
        if pass==1 then assert(entry.cached,'reset did not reuse cache') end
        if os.getenv('TEST_MOTION_IDS')=='1' then
            print('IDS',entry.name,entry.motionId or '',entry.tracks and entry.tracks[2].motionId or '')
        end
        print(entry.cached and 'HIT' or 'BUILT',entry.name,entry.path,entry.reference,entry.camera,entry.expression,
            entry.music or '',entry.motion or '',entry.cameraFile or '',entry.warning or '')
    end
end
assert(imported==#list,'Failed rows entered the player')
for _,v in ipairs(list) do assert(v.import and v.source>=2 and v.source<=4 and v.path) end
