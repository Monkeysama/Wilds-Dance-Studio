-- One sample per UpdateMotion for the body, face, background and camera.
local Audio=require('WildsDanceStudio.implementer_audio')
local Controls=require('WildsDanceStudio.playback_controls')
local M={}

local function detach(s,reason)
    Audio.stop(s.audio)
    s.audio=nil
    s.audio_status=reason
end

function M.start(s,music,now)
    s.last_clock=now
    s.speed,s.volume=s.options.speed,Controls.volume_source(s.options).volume
    s.time=s.first
    if s.first>0 or s.options.music_delay<0 then s.seek=s.first end
    if music then
        local audio,err=Audio.start(music,s.duration or s.clip.duration,now,s.options,s.studio and s.studio.night,s.volume)
        s.audio=audio
        if not audio then s.audio_status=err end
    end
end

function M.sample(s,now)
    local dragged=s.drag_until and now<s.drag_until
    local hold=s.paused or dragged
    local seek=s.seek
    s.seek=nil
    -- An explicit selection takes precedence over the authored refrain.
    local refrain=s.first==0 and s.last==s.clip.duration and not s.follow and s.clip.loop_start
    local repeat_from=s.options.loop and refrain
    if s.restart then
        if not hold and not seek and s.options.loop then
            seek=repeat_from or s.first
            s.loops=s.loops+1
        end
        s.restart=nil
    end
    local dt=(hold or s.held) and 0 or math.max(0,now-s.last_clock)
    local time=seek or s.time+dt*s.speed
    local rate,volume=s.options.speed,Controls.volume_source(s.options).volume
    local audio=s.audio
    if audio and audio.stream then
        local delay=s.options.music_delay or 0
        local seamless=repeat_from and delay==0 and audio.api.set_loop and not audio.no_loop
            and math.abs(audio.length-s.last)<.0001 and repeat_from or nil
        if seamless~=audio.loop_point then
            if audio.api.set_loop(audio.stream,seamless) then
                audio.loop_point=seamless
                s.resync=true
            else
                audio.loop_point=nil
                audio.no_loop=true
            end
        end
        local waiting=time<delay
        -- Drag the pose immediately. Seek the decoder once on release.
        local jump
        if dragged then
            s.resync=true
        elseif seek or s.resync or (audio.waiting and not waiting)
            or (audio.delay and audio.delay~=delay) or (hold and not s.held) then
            -- Anchor pause to the displayed pose before the output buffer drains.
            jump=math.max(0,time-delay)
            if s.outro and not seek and hold and audio.delay==delay then jump=audio.seconds end
            s.resync=nil
        end
        audio.delay,audio.waiting=delay,waiting
        local seconds,state=audio.api.update(audio.stream,jump,hold or waiting,rate,volume/100)
        if not seconds then
            detach(s,state)
        else
            if hold or waiting or jump or state=='Ended' or seconds~=audio.seconds then audio.last_advance=now end
            if audio.loop_point and not jump and not hold and seconds<audio.seconds-.5*(s.last-audio.loop_point) then
                s.loops=s.loops+1
            end
            audio.seconds=seconds
            s.audio_status=waiting and 'Waiting' or state
            if now-audio.last_advance>.6 then
                detach(s,'Music clock unavailable')
            elseif not hold and not waiting and state~='Ended' then
                time=seconds+delay
            end
        end
    elseif audio then
        -- The legacy private mailbox cannot seek or pause. Never use the global command file.
        if hold or seek or s.speed~=rate or s.volume~=volume or s.options.music_delay~=0 then
            detach(s,'Audio controls require P3.4 DLL')
        else
            local seconds,reason=Audio.sample(audio,now)
            if reason then
                detach(s,reason)
            elseif seconds then
                s.audio_status='Playing'
                if not s.synced then time=seconds;s.synced=true end
                local error=seconds-time
                if math.abs(error)>.035 then time=math.max(s.time,time+math.max(-.006,math.min(.006,error*.12))) end
            elseif not s.synced then time=0 end
        end
    end
    if (seek and not dragged) or s.held~=hold or s.speed~=rate or s.volume~=volume then
        s.next_check=0
    end
    s.last_clock,s.held,s.speed,s.volume=now,hold,rate,volume
    local last=s.last or s.clip.duration
    if repeat_from and time>=last and not hold and not seek then
        local span=last-repeat_from
        s.loops=s.loops+math.floor((time-repeat_from)/span)
        time=repeat_from+(time-last)%span
        if audio and not audio.loop_point then s.resync=true end
    end
    s.outro=s.options.outro and not s.options.loop and last==(s.duration or s.clip.duration) and time>=last
        and s.audio and s.audio.stream and (s.audio_status=='Playing' or (hold and s.outro))
    return math.max(s.first or 0,math.min(last,time))
end

return M
