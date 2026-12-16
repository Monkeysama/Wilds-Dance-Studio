local audio=assert(mhws_vmd_audio)
local a=assert(audio.open('music.ogg',.25,1))
local b=assert(audio.open('music.ogg',.5,1))
assert(not audio.spectrum(b,0))
local function at(t,paused,speed,volume)
    local seconds,state=audio.update(a,t,paused,speed,volume)
    local freq,gain,raw=audio.readback(a)
    assert(math.abs(freq-speed)<1e-4 and math.abs(gain-volume)<1e-4)
    print(pass,t,seconds,state,freq,gain,raw)
    return seconds,state
end
local pos,mode=at(4,true,1.5,.12)
assert(mode=='Paused' and math.abs(pos-4)<.02)
pos,mode=at(nil,true,1.5,.12)
assert(mode=='Paused' and math.abs(pos-4)<.02)
pos,mode=at(1,false,.5,0)
assert(mode=='Playing' and math.abs(pos-1)<.1)
pos,mode=at(600,false,1,.5)
assert(mode=='Ended')
pos,mode=at(2,true,1,.37)
assert(mode=='Paused' and math.abs(pos-2)<.02)
pos,mode=at(nil,false,1,.37)
assert(mode=='Playing' and math.abs(pos-2)<.1)
-- Wait for a real end of stream, then scrub while paused and resume.
local duration=at(600,false,2,0)
at(duration-.12,false,2,0)
local deadline=os.clock()+2
repeat
    pos,mode=audio.update(a,nil,false,2,0)
    assert(os.clock()<deadline,'Music did not end')
until mode=='Ended'
at(1,true,1,0)
pos,mode=at(nil,true,1,0)
assert(mode=='Paused' and math.abs(pos-1)<.02)
pos,mode=at(nil,false,1,0)
assert(mode=='Playing' and math.abs(pos-1)<.1)
audio.close(a)
local ok,state=audio.update(b,1,true,1,.5)
assert(state=='Paused' and math.abs(ok-1)<.02)
audio.close(b)

-- The first update must be able to start in silence and skip an intro.
for _,path in ipairs({'music.wav','music.mp3','music.ogg'}) do
    for _,keep in ipairs({false,true}) do
        local stream,len=audio.open(path,.2,.5,keep,true,true)
        assert(stream,len)
        assert(len>3)
        local pos,mode=audio.update(stream,nil,true,.5,.2)
        assert(mode=='Paused' and pos==0)
        local bands=assert(audio.spectrum(stream,.58))
        local peak=0
        for i=1,8 do peak=math.max(peak,bands[i]) end
        assert(peak>0)
        audio.spectrum(stream,len-.01)
        local back=audio.spectrum(stream,.58)
        for i=1,8 do assert(math.abs(back[i]-bands[i])<.005,path..' spectrum seek') end
        assert(audio.update(stream,nil,true,.5,0)==0,'analysis moved the output clock')
        local jump=1
        deadline=os.clock()+1
        repeat
            pos,mode=audio.update(stream,jump,false,.5,.2)
            assert(mode=='Playing',mode)
            jump=nil
        until pos>1.06 or os.clock()>deadline
        assert(pos>1.06 and pos<1.12,pos)
        local next_time,state=audio.update(stream,nil,false,1.5,.2)
        assert(state=='Playing' and math.abs(next_time-pos)<.02,next_time)
        pos,mode=audio.update(stream,2,true,1.5,.2)
        assert(mode=='Paused' and math.abs(pos-2)<.005,pos)
        pos,mode=audio.update(stream,len-.1,false,2,.2)
        deadline=os.clock()+1
        repeat
            pos,mode=audio.update(stream,nil,false,2,.2)
            assert(os.clock()<deadline,mode)
        until mode=='Ended'
        assert(pos==len)
        pos,mode=audio.update(stream,.5,false,1,.2)
        assert(mode=='Playing' and math.abs(pos-.5)<.01,pos)
        print(path,keep,len,next_time,pos)
        audio.close(stream)
        assert(not audio.spectrum(stream,1))
    end
end

-- A low tone, a silent gap and a high tone. Anti-phase stereo is an
-- intentional check that the two channels do not cancel before analysis.
local rate=48000
local file=assert(io.open('reframework/data/bands.wav','wb'))
file:write(string.pack('<c4I4c4c4I4I2I2I4I4I2I2c4I4','RIFF',36+rate*12,'WAVE','fmt ',16,1,2,rate,rate*4,4,16,'data',rate*12))
for i=0,rate*3-1 do
    local hz=i<rate and 70 or (i<rate*2 and 0 or 8000)
    local sample=math.floor(14000*math.sin(2*math.pi*i*hz/rate))
    file:write(string.pack('<i2i2',sample,-sample))
end
file:close()
local s=assert(audio.open('bands.wav',0,1,false,true,true))
for _,t in ipairs({.6,1.5,2.45,-1,3.2,.6}) do
    local band=audio.spectrum(s,t)
    local active=t==.6 and 1 or t==2.45 and 8
    for i=1,8 do
        assert(i==active and band[i]>.6 or i~=active and band[i]<.05,t..' '..i..' '..band[i])
    end
end
audio.close(s)
os.remove('reframework/data/bands.wav')
