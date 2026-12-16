-- Prefer the player's own seekable BASS stream. Older Lua-only installs use the REFAudio mailbox.
local M={}
local dir='REFAudio/clients/wilds_dance_studio/'
local session,sequence,boot
local stopping

local function fields(text)
    local out={}
    for value in (text or ''):gmatch('[^\t\r\n]+') do out[#out+1]=value end
    return out
end

function M.available()
    local text=fs.read and fs.read('REFAudio/audio_backend.txt') or ''
    if not text or not text:match('^REFAudio\t1\t') or not text:find('\tclient_mailboxes=1',1,true)
        or not text:find('\tclient_protocol=1',1,true) then return nil end
    return text:match('\tboot_id=([%w_-]+)')
end

local function command(action,values)
    sequence=sequence+1
    local args={boot,session,tostring(sequence),action,'0'}
    for _,value in ipairs(values or {}) do args[#args+1]=value end
    local ok,wrote=pcall(fs.write,dir..'command.txt',table.concat(args,'\t'))
    return ok and wrote~=false and sequence or nil
end

function M.start(path,duration,now,options,analyze)
    local api=rawget(_G,'wds_audio')
    if api then
        local stream,length=api.open(path,options.volume/100,options.speed,options.pitch,true,analyze)
        if not stream then return nil,length end
        return {api=api,stream=stream,seconds=0,last_advance=now,length=length}
    end
    if options.music_delay~=0 or options.first>0 or options.pitch then return nil,'Timing requires P3.5 DLL' end
    local id=M.available()
    if not id then return nil,'REFAudio client unavailable' end
    if id~=boot then
        boot=id
        local prev=fields(fs.read(dir..'command.txt'))
        session=prev[1]==id and prev[2] or 'wilds-dance-studio'
        sequence=prev[1]==id and tonumber(prev[3]) or 0
    end
    stopping=nil
    local request=command('load',{path,tostring(options.volume/100),tostring(options.speed),string.format('%.6f',duration)})
    if not request then return nil,'REFAudio command unavailable' end
    return {request=request,request_time=now,deadline=now+1,next_read=now,waiting=true,status='Starting'}
end

function M.sample(audio,now)
    if now<audio.next_read then return false end
    audio.next_read=now+.020
    if audio.waiting then
        local ack=fields(fs.read(dir..'response.txt'))
        if ack[1]==boot and ack[2]==session and tonumber(ack[3])==audio.request and ack[5]=='error' then
            return nil,'REFAudio '..(ack[6] or 'load failed')
        end
    end
    local frame=fields(fs.read(dir..'state.txt'))
    if frame[1]==boot and frame[2]==session and frame[3]=='0' then
        if frame[4]=='playing' then
            local seconds=tonumber(frame[5])
            if seconds and (not audio.seconds or seconds>=audio.seconds) then
                -- Ignore a matching but still old state until this load is acknowledged.
                if audio.waiting then
                    local ack=fields(fs.read(dir..'response.txt'))
                    if ack[1]~=boot or ack[2]~=session or tonumber(ack[3])~=audio.request or ack[5]~='ok'
                        or seconds>now-audio.request_time+.08 then
                        if now>=audio.deadline then return nil,'REFAudio start timed out' end
                        return false
                    end
                end
                local fresh=audio.seconds~=seconds
                audio.waiting=false;audio.seconds=seconds;audio.status='Playing'
                if fresh then audio.last_advance=now end
                if fresh then return seconds end
            end
        elseif not audio.waiting and (frame[4]=='ended' or frame[4]=='stopped' or frame[4]=='error') then
            return nil,frame[4]=='ended' and 'Ended' or 'REFAudio '..frame[4]
        end
    end
    if audio.waiting and now>=audio.deadline then return nil,'REFAudio start timed out' end
    if audio.last_advance and now-audio.last_advance>.6 then return nil,'REFAudio clock unavailable' end
    return false
end

function M.stop(audio)
    if not audio or audio.stopped then return end
    audio.stopped=true
    if audio.stream then audio.api.close(audio.stream);return end
    if M.available()~=boot then return end
    stopping={request=command('stop'),retry=os.clock()+.15,deadline=os.clock()+1}
end

function M.poll_stop(now)
    local stop=stopping
    if not stop or now<stop.retry then return end
    local ack=fields(fs.read(dir..'response.txt'))
    if ack[1]==boot and ack[2]==session and tonumber(ack[3])==stop.request and ack[5]=='ok' then stopping=nil;return end
    if now>=stop.deadline or M.available()~=boot then stopping=nil;return end
    stop.request=command('stop')
    stop.retry=now+.15
end

return M
