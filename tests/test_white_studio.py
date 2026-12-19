"""Load the studio through the player, with the same staged mesh as virtual dancers."""
import unittest
from tests import test_formation


class WhiteStudioTests(unittest.TestCase):
    def setUp(self):
        test_formation.ModelGroupTests.setUp(self)
        self.lua.execute("""
            name='WDS White Studio'
            function warmup()
                for i=1,36 do
                    tick(time+.15)
                    if group() then tick(time+.05);return end
                end
                error(last_error or report or 'studio did not start')
            end
            eye={x=2,y=4,z=1}
            local q,fov={x=0,y=0,z=0,w=1},45
            local camera={get_address=function()return 701 end}
            function camera:call(k,v)
                if k=='get_FOV' then return fov end
                if k=='set_FOV' then fov=v end
                if k=='get_GameObject' or k=='get_Transform' then return self end
                if k=='get_Position' then return eye end
                if k=='set_Position' then eye=v end
                if k=='get_Rotation' then return q end
                if k=='set_Rotation' then q=v end
            end
            sdk.get_primary_camera=function()return camera end
            require('WildsDanceStudio.playback_controls').global.camera=false
            imgui.combo=function(k,i)
                if k=='##Stage' then assert(i==1);return true,2 end
                return false,1
            end
            click('Stage setup');click('Dancers')
            imgui.combo=function()return false,1 end
            function night()
                imgui.combo=function(k,i)
                    if k=='##Stage' then assert(i==2);return true,3 end
                    return false,1
                end
                click('Stage setup');click('Dancers')
                imgui.combo=function()return false,1 end
            end
        """)

    def test_online_room_uses_the_host_stage_for_both_seats(self):
        self.lua.execute("""
            wds_link={now=function()return time end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            read_player=require('WildsDanceStudio.implementer_player')
            local link=require('WildsDanceStudio.link_client')
            local room=require('WildsDanceStudio.link_room')
            local roster=require('WildsDanceStudio.link_roster')
            local id1,id2='2-'..string.rep('1',64),'2-'..string.rep('2',64)
            local entry={name='dance',source=2,path='song',tracks={{path='song',motionId=id1},{path='song2',motionId=id2}}}
            online=true
            local own={short='SELF'}
            local leader={short='LEADER'}
            local remote={call=function(_,k)
                if k=='get_Position' then return {x=2,y=3,z=0} end
                return {w=1,x=0,y=0,z=0}
            end}
            roster.resolve=function(k)assert(k==leader);return remote end
            link.poll=function()end
            link.publish=function()end
            link.session={me=own,id=7,peers={}}
            local r=room.new(7,'SELF',3)
            assert(room.configure(r,entry,1,1,{1}))
            assert(room.join(r,8,'LEADER'))
            assert(room.configure(r,entry,1,1,{2,1}))
            r.phase,r.at='countdown',0
            r.seats[1].ready,r.seats[2].ready=true,true
            link.room=r
            warmup()
            local a=group()[1]
            assert(a.link_room==r and a.link_seat==1 and a.track==2)
            assert(a.studio.night and #a.studio.model.slots==2 and #a.formation.points==2)
            assert(a.formation.origin.y==63 and viewer.pos.y==3 and eye.y>63)
            assert(joints.COG.p.y>60 and a.rig.cog.stage.x<0)
            click('Stop');tick(time+.05);returned()
            assert(not next(objects) and requests==releases and not link.room)
            -- In the original scene there is no studio formation. The room's
            -- two seats still determine the camera, without re-placing the hunter.
            local prefs=require('WildsDanceStudio.playback_controls').global
            prefs.camera=true
            entry.camera=true
            data.camera={frames={{time=0,pos={0,1,3},rot={0,1,0,0},fov=58}}}
            r=room.new(7,'SELF',1)
            assert(room.configure(r,entry,1,1,{1}) and room.join(r,8,'LEADER'))
            r.phase,r.at='countdown',time
            r.seats[1].ready,r.seats[2].ready=true,true
            link.room=r
            warmup()
            a=group()[1]
            assert(not a.studio and not a.formation and a.camera.last.fov==58)
            callbacks.LockScene()
            assert(a.camera.formation.points==r.points and r.points[1].offset==a.camera_offset)
            click('Stop');tick(time+.05);returned()
            assert(eye.y==4 and not next(objects))
            local guest=room.new(8,'LEADER',6)
            assert(room.configure(guest,entry,1,1,{1}) and room.join(guest,7,'SELF'))
            local inv=assert(room.read_offer(room.offer(guest,2),{entry}))
            inv.ready,inv.at,inv.before=true,time,0
            local peer={key=leader,id=8,auth=true,session=1,invite=inv,offset=0,received=time,
                play={id=id1,stamp=time,time=0,first=0,last=10,track=1,speed=1,loop=false}}
            link.joined=peer
            warmup()
            a=group()[1]
            assert(a.follow.invite==inv and a.link_seat==2 and a.track==2)
            assert(a.camera.last.fov==58 and a.camera.formation.points==inv.points)
            assert(a.studio.theme=='Dock' and #a.studio.model.slots==2 and a.formation.origin.x==2)
            assert(a.formation.origin.y==99 and viewer.pos.y==3 and eye.y>99)
            assert(math.abs(joints.COG.p.y-96.2)<1e-6 and viewer.pos.x==9)
            assert(math.abs(viewer.pos.x+a.rig.cog.stage.x+a.rig.hip.x-3.025)<1e-6)
            peer.auth=false
            peer.play=nil
            tick(time+.05);returned()
            assert(not next(objects) and requests==releases and eye.y==4)
        """)

    def test_nocturne_lights_follow_pose_time_and_freeze_on_pause(self):
        self.lua.execute("""
            click('Back to hunter');night();click('Play');warmup()
            local obj=objects['WDS Nocturne']
            assert(obj.draw and obj.heading and not objects[name] and requests==20)
            local mesh=obj.mesh
            local a=group()[1]
            local first=a.studio.light_time
            local value=mesh[8]
            assert(mesh[8]>mesh[4])
            tick(time+.29)
            assert(mesh[8]~=value)
            click('Pause');tick(time+.1);tick(time+.1)
            local count=mesh.updates
            tick(time+.25);assert(mesh.updates==count)
            local V=require('WildsDanceStudio.virtual_dancer')
            V.show_studio(a.studio,a.formation,eye,a.camera_offset,first)
            assert(mesh[8]==value and mesh.updates==count+8)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_themed_sets_rewind_and_release(self):
        self.lua.execute("""
            click('Back to hunter')
            for index,theme in ipairs({'Veranda','Festival','Dock','Rooftop','Garden','Dollhouse','Castle','Sundown','Moonlit'}) do
                imgui.combo=function(k,i)
                    if k=='##Stage' then return true,index+3 end
                    return false,i
                end
                click('Stage setup');click('Dancers')
                imgui.combo=function()return false,1 end
                click('Play');warmup()
                local a=group()[1]
                assert(a.studio.theme==theme)
                local V=require('WildsDanceStudio.virtual_dancer')
                local function sample(t)
                    V.show_studio(a.studio,a.formation,eye,a.camera_offset,t)
                    local detail=objects['WDS '..({'gust 2','wish 1','packet 1','flight 1','motes 1','glitter 1','pumpkin 1','dust 1','dust 1'})[index]]
                    local landmark=objects['WDS '..({'lamp 1','pendant 1','debris 1','flight 2','vines 1','ribbon 1','chandelier 1','aura 1','flurry 2'})[index]]
                    assert(not objects['WDS orbit 1'] and not objects['WDS Nocturne'])
                    local spin
                    if theme=='Veranda' then
                        local sprays=objects['WDS sprays 1']
                        for _,kind in ipairs({'bloom','blossoms','crown','boughs'}) do
                            local flowers=objects['WDS '..kind..' 1']
                            assert(flowers.draw and flowers.p.x==sprays.p.x and flowers.p.y==sprays.p.y)
                        end
                        assert(objects['WDS screens 1'].draw and objects['WDS village 1'].draw)
                        local lake=objects['WDS lake 1']
                        assert(lake.draw and objects['WDS shore 1'].draw and landmark.p.z>a.formation.origin.z+7)
                        spin=lake.p.z
                    elseif theme=='Festival' then
                        local body,tail=objects['WDS carp 1'],objects['WDS fins 1']
                        assert(body.p.x==tail.p.x and body.p.y==tail.p.y and body.p.z==tail.p.z)
                        assert(body.heading.y~=tail.heading.y)
                    elseif theme=='Dock' then
                        local rotor=objects['WDS rotor 10']
                        local beacon=objects['WDS service 1']
                        assert(beacon.mesh.level==1 and beacon.draw)
                        spin=rotor.heading.z
                    elseif theme=='Rooftop' then
                        assert(objects['WDS skyline 1'].draw and objects['WDS festoon 1'].draw)
                        assert(objects['WDS glimmers 3'].draw and objects['WDS aura 1'].draw)
                        assert(objects['WDS offices 1'].draw)
                        spin=landmark.p.z
                    elseif theme=='Garden' then
                        assert(objects['WDS arcade 1'].draw and objects['WDS canopy5 1'].draw)
                        assert(objects['WDS drift 5'].draw and objects['WDS motes 4'].draw)
                        spin=landmark.p.x
                    elseif theme=='Dollhouse' then
                        assert(objects['WDS wall 1'].draw and objects['WDS house 1'].draw)
                        assert(objects['WDS aura 1'].draw and objects['WDS bulbs 1'].draw)
                        assert(objects['WDS bulbs 1'].mesh.level==1.5)
                        assert(math.abs(objects['WDS aura 1'].mesh.level-2.62)<1e-6)
                        spin=objects['WDS ribbon 2'].heading.z
                    elseif theme=='Castle' then
                        assert(objects['WDS wall 1'].draw and objects['WDS hall 1'].draw)
                        assert(objects['WDS pumpkin 6'].draw and objects['WDS flames 1'].draw)
                        spin=objects['WDS pumpkin 3'].p.y
                    elseif theme=='Sundown' or theme=='Moonlit' then
                        local halo=objects['WDS aura 1']
                        assert(detail.draw and halo.draw and detail.p.x==halo.p.x and detail.p.y==halo.p.y)
                        if theme=='Sundown' then
                            assert(objects['WDS panes 1'].draw and objects['WDS strips 1'].mesh.level==2.42)
                        else
                            assert(objects['WDS wreath 2'].draw and objects['WDS roses 4'].draw)
                            assert(objects['WDS field 4'].heading.y==objects['WDS hedge 4'].heading.y)
                        end
                        spin=landmark.p.y
                    end
                    return detail.p.x,landmark.heading.y+landmark.heading.z,spin
                end
                local y,r,spin=sample(1)
                local next_y,next_r,next_spin=sample(2)
                assert(y~=next_y and r~=next_r)
                if theme~='Festival' then assert(spin~=next_spin) end
                local back_y,back_r,back_spin=sample(1)
                assert(back_y==y and back_r==r and back_spin==spin)
                click('Stop');tick(time+.1);returned()
                assert(not next(objects) and requests==releases)
            end
        """)

    def test_sundown_overhead_camera_clears_the_ceiling_even_while_paused(self):
        self.lua.execute("""
            click('Back to hunter')
            imgui.combo=function(k,i)if k=='##Stage' then return true,11 end;return false,i end
            click('Stage setup');click('Dancers')
            imgui.combo=function()return false,1 end
            click('Play');warmup()
            local a=group()[1]
            local V=require('WildsDanceStudio.virtual_dancer')
            local o=a.formation.origin
            local ceiling=objects['WDS strips 1']
            local panes=objects['WDS panes 1']
            local function view(h)
                V.show_studio(a.studio,a.formation,{x=o.x,y=o.y+h,z=o.z},a.camera_offset,2)
            end
            view(1)
            local size=a.studio.size
            view(4*size)
            assert(ceiling.p.y+2.813*size>o.y+4*size)
            assert(panes.p.y==o.y and a.studio.size==size)
            view(1)
            assert(ceiling.p.y==o.y and panes.p.y==o.y)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_veranda_lanterns_wakes_and_footfall_glow(self):
        self.lua.execute("""
            click('Back to hunter')
            imgui.combo=function(k,i)if k=='##Stage' then return true,4 end;return false,i end
            click('Stage setup');click('Dancers')
            imgui.combo=function()return false,1 end
            click('Play');warmup()
            local a=group()[1]
            local V=require('WildsDanceStudio.virtual_dancer')
            local prefs=require('WildsDanceStudio.playback_controls').global
            local function show(t,h)
                a.plant.contacts[1]={contact={x=.1,y=h,z=.3}}
                V.show_studio(a.studio,a.formation,eye,a.camera_offset,t)
            end
            local lamp=objects['WDS toroa 1']
            local wake=objects['WDS wake 1']
            local fly=objects['WDS firefly 1']
            show(1,0)
            local y,r,gain=lamp.p.y,wake.scale.x,fly.mesh.gain
            assert(wake.draw and fly.draw and y~=objects['WDS torob 1'].p.y)
            assert(math.abs(wake.p.x-lamp.p.x+3.65*a.studio.size)<1e-5)
            show(1.1,0);assert(lamp.p.y~=y and wake.scale.x>r)
            show(.9,.13);show(1,0)
            assert(lamp.p.y==y and wake.scale.x==r and fly.mesh.gain>gain)
            local paused=fly.mesh.gain
            show(1,0);assert(fly.mesh.gain==paused)
            prefs.effect_brightness=0;show(1,0)
            assert(lamp.draw and not wake.draw and not fly.draw)
            prefs.effect_brightness=100;show(4,0);show(1,0)
            assert(fly.draw and fly.mesh.gain==gain and wake.scale.x==r)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_veranda_waves_spray_and_lingering_ring(self):
        self.lua.execute("""
            click('Back to hunter')
            imgui.combo=function(k,i)if k=='##Stage' then return true,4 end;return false,i end
            click('Stage setup');click('Dancers')
            imgui.combo=function()return false,1 end
            click('Play');warmup()
            local a=group()[1]
            local V=require('WildsDanceStudio.virtual_dancer')
            local prefs=require('WildsDanceStudio.playback_controls').global
            local function show(t) V.show_studio(a.studio,a.formation,eye,a.camera_offset,t) end
            local wave=objects['WDS wave 1']
            local glint=objects['WDS glint 1']
            local spray=objects['WDS splash 1']
            local ring=objects['WDS ring 1']
            show(0)
            assert(wave.draw and glint.draw and spray.draw and ring.draw)
            assert(spray.p.x==ring.p.x and spray.p.z==ring.p.z)
            local z,y,r,h=wave.p.z,wave.p.y,ring.scale.x,spray.scale.y
            show(.08)
            assert(spray.scale.y<h and spray.draw and ring.scale.x>r)
            show(.6)
            assert(not spray.draw and ring.draw and wave.p.z>z and wave.p.y>y)
            assert(glint.p.z==wave.p.z and glint.p.y==wave.p.y)
            show(2);assert(not ring.draw and not spray.draw)
            show(0);show(0)
            assert(spray.draw and spray.scale.y==h and wave.p.z==z and ring.scale.x==r)
            prefs.effect_brightness=0;show(0)
            assert(wave.draw and not glint.draw and not ring.draw and not spray.draw)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_nocturne_invalid_material_releases_before_holding_cast(self):
        self.lua.execute("""
            night();missing_bank=true;click('Play')
            for i=1,8 do tick(time+.2) end
            assert(not group() and viewer.draw and not next(objects) and writes==0)
            assert(requests==20 and requests==releases)
        """)

    def test_sky_parallax_crossing_waves_and_floor_trails_rewind(self):
        self.lua.execute("""
            click('Back to hunter');night();click('Play');warmup()
            local a=group()[1]
            local V=require('WildsDanceStudio.virtual_dancer')
            local function show(t)
                V.show_studio(a.studio,a.formation,eye,a.camera_offset,t)
            end
            local function part(s)return objects['WDS '..s] end
            show(.2)
            local angle=part('stars 2').heading.y
            local disk=part('galaxy 1').heading.z
            local pink=part('rose 1').p.y
            local wave=part('wave 1').heading.y
            local power=part('stars 1').mesh.level
            local halo=part('halo 2').heading.y
            local flow=part('flow 1').scale.x
            assert(part('meteor 1').draw)
            show(.85)
            assert(not part('meteor 1').draw)
            assert(part('stars 2').heading.y~=angle and part('stars 1').mesh.level~=power)
            assert(part('galaxy 1').heading.z~=disk and part('rose 1').p.y~=pink)
            assert(part('wave 1').heading.y>wave and part('halo 2').heading.y<halo)
            assert(part('flow 1').scale.x>flow)
            show(.2)
            assert(part('meteor 1').draw and part('stars 2').heading.y==angle)
            assert(part('galaxy 1').heading.z==disk and part('halo 2').heading.y==halo)
            assert(part('flow 1').scale.x==flow and part('stars 1').mesh.level==power)
            show(2);callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_fans_open_from_fixed_lights_and_return_after_seek(self):
        self.lua.execute("""
            click('Back to hunter');night();click('Play');warmup()
            local a=group()[1]
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local V=require('WildsDanceStudio.virtual_dancer')
            local function show(t,bass)
                V.show_studio(a.studio,a.formation,eye,a.camera_offset,t,{bass,0,0,0,0,0,0,0})
            end
            local fan=objects['WDS sweep 1']
            local function aim(obj)return Q.rotate(obj.heading,{x=0,y=1,z=0}) end
            show(.3,0)
            local base,axis,width=fan.p,aim(fan),fan.scale.x
            assert(Q.distance(base,a.formation.origin)>16)
            show(1.2,1)
            assert(fan.scale.x>width and Q.distance(aim(fan),axis)>.05)
            assert(Q.distance(base,fan.p)<1e-5)
            local other=objects['WDS sweep 8']
            assert(math.abs(aim(fan).x+aim(other).x)<1e-5)
            show(.3,0)
            assert(Q.distance(aim(fan),axis)<1e-5 and fan.scale.x==width)
            show(.301,1)
            assert(fan.scale.x>width+.18)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_music_drives_geometry_and_honors_delay_pause_and_outro(self):
        self.lua.execute("""
            click('Back to hunter');night();click('Play');warmup()
            local a=group()[1]
            local orbit=objects['WDS orbit 1']
            local meter=objects['WDS meter 8']
            local sweep=objects['WDS sweep 2']
            local old=sweep.heading
            assert(orbit.draw and meter.draw and sweep.draw)
            local t
            a.audio={stream=3,api={spectrum=function(stream,seconds)
                assert(stream==3);t=seconds
                return {seconds>=.3 and 1 or 0,0,0,0,0,0,0,seconds>.8 and 1 or 0}
            end,close=function()end}}
            a.options.music_delay=.15
            a.time=.25;callbacks.LockScene()
            assert(math.abs(t-.10)<1e-6 and a.lighting=='Music spectrum')
            local quiet,low=orbit.scale.x,meter.scale.y
            a.time=.6;callbacks.LockScene()
            assert(orbit.scale.x>quiet+.2 and meter.scale.y==low and sweep.heading.y~=old.y)
            local pose=sweep.heading
            callbacks.LockScene();assert(pose==sweep.heading)
            a.outro=true;a.audio.seconds=1.25;callbacks.LockScene()
            assert(t==1.25 and meter.scale.y>low+.9)
            a.outro=false;a.time=.25;callbacks.LockScene()
            assert(orbit.scale.x==quiet and meter.scale.y==low)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_white_studio_pendants_are_independent_of_the_gallery_and_fill(self):
        self.enable_lights()
        self.lua.execute("""
            local edits={['##Scene brightness']=60,['##Effect brightness']=250,['##Dancer light']=0}
            function imgui.slider_float(k,v,lo,hi)
                if edits[k] then assert(lo==0 and hi==250);return true,edits[k] end
                return false,v
            end
            click('Stage setup');click('Library');click('Play');warmup()
            click('Pause');tick(time+.1)
            local mesh=objects[name].mesh
            local lamp=objects['WDS Studio Fill 1']
            assert(mesh[0]==.6 and mesh[1]==.6 and mesh[2]==.6)
            assert(mesh[3]==2.5 and mesh[4]==2.5 and lamp.power==0)
            edits={}
            click('Reset lights');callbacks.LockScene()
            for i=0,4 do assert(mesh[i]==1) end
            assert(lamp.power>0)
            callbacks.reset();returned()
        """)

    def test_advanced_lights_aim_independently_and_reset_when_collapsed(self):
        self.enable_lights()
        self.lua.execute("""
            click('Play');warmup();click('Pause');tick(time+.1)
            local a=group()[1]
            local rig=a.studio.model.slots[1]
            local key,fill,rim=objects['WDS Studio Key 1'],objects['WDS Studio Fill 1'],objects['WDS Studio Rim 1']
            local edits={['##Key direction']=45,['##Key elevation']=0,['##Key light']=150,
                ['##Fill light']=0,['##Rim light']=80,['##Dancer light']=50}
            function imgui.slider_float(k,v)return edits[k]~=nil,edits[k] or v end
            click('Stage setup');callbacks.LockScene()
            assert(fill.power>0 and key.power==rig.key.base*.5)
            click('Advanced lighting');callbacks.LockScene()
            assert(fill.power==0 and key.power==rig.key.base*.75 and rim.power==rig.rim.base*.4)
            assert(math.abs(key.p.y-rig.focus.y)<1e-5)
            edits={}
            click('Advanced lighting');click('Reset lights');callbacks.LockScene()
            assert(key.power==rig.key.base and fill.power==rig.fill.base and rim.power==rig.rim.base)
            assert(math.abs(key.p.y-rig.focus.y-rig.distance*math.sin(math.rad(25)))<1e-5)
            callbacks.reset();returned();assert(not next(objects))
        """)

    def test_light_pan_smooths_within_a_shot_and_snaps_on_cut(self):
        self.enable_lights()
        self.lua.execute("""
            click('Play');warmup()
            local a=group()[1]
            local V=require('WildsDanceStudio.virtual_dancer')
            local function show(t,angle,shot)
                local q={x=0,y=math.sin(angle/2),z=0,w=math.cos(angle/2)}
                V.show_studio(a.studio,a.formation,eye,{x=0,y=0,z=0},t,nil,{q=q,shot=shot})
                return a.studio.light_yaw
            end
            assert(math.abs(show(1,0,1))<1e-6)
            local pan=show(1.02,.2,1)
            assert(pan>0 and pan<.2)
            assert(math.abs(show(1.04,.3,2)-.3)<1e-6)
            assert(math.abs(show(.3,.4,2)-.4)<1e-6)
            callbacks.reset();returned()
        """)

    def test_live_brightness_on_pause_and_reset(self):
        self.lua.execute("""
            local g=require('WildsDanceStudio.playback_controls').global
            local edits,seen,saves={},{},0
            function imgui.slider_float(k,v)
                seen[k]=true
                return edits[k]~=nil,edits[k] or v
            end
            function json.dump_file(k,v)
                if k=='WildsDanceStudio/settings.json' then saves=saves+1;assert(v==g) end
                return true
            end
            click('Back to hunter')
            assert(not seen['##Scene brightness'])
            night()
            assert(seen['##Scene brightness'] and seen['##Effect brightness'] and seen['##Dancer light'])
            click('Play');warmup();click('Pause');tick(time+.1);tick(time+.1)
            local fan=objects['WDS sweep 1']
            local sky=objects['WDS vault 1']
            local base=objects['WDS Nocturne']
            local t=group()[1].studio.light_time
            local power=fan.mesh.level
            edits={['##Scene brightness']=40,['##Effect brightness']=150,['##Dancer light']=75}
            click('Library');callbacks.LockScene()
            assert(saves==1 and g.dancer_light==75)
            assert(sky.mesh.gain==.4 and base.mesh.gain==.4)
            assert(fan.mesh.gain==19.5 and base.mesh.bank_gain==1.5)
            assert(fan.mesh.level==power and group()[1].studio.light_time==t)
            edits={['##Effect brightness']=0}
            click('Stage setup');callbacks.LockScene()
            assert(not fan.draw and sky.draw and base.mesh.bank_gain==0)
            for i=1,8 do assert(base.mesh.visible[i]==false) end
            edits={}
            click('Reset lights');callbacks.LockScene()
            assert(fan.draw and fan.mesh.gain==13 and sky.mesh.gain==1 and g.dancer_light==100)
            for i=1,8 do assert(base.mesh.visible[i]) end
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_footfall_stays_at_landing_and_clears_on_seek(self):
        self.lua.execute("""
            click('Back to hunter');night();click('Play');warmup()
            local a=group()[1]
            local V=require('WildsDanceStudio.virtual_dancer')
            local ring=assert(objects['WDS ripple 1'])
            local other=assert(objects['WDS ripple 2'])
            local slot=a.formation.points[1]
            slot.yaw={x=0,y=math.sin(math.pi/4),z=0,w=math.cos(math.pi/4)}
            local function show(t,x,lift)
                a.plant.contacts[1]={contact={x=x,y=lift,z=.3}}
                V.show_studio(a.studio,a.formation,eye,a.camera_offset,t)
            end
            show(1,0,0);show(1.05,.001,.005);assert(not ring.draw)
            show(1.1,.1,.13);assert(not ring.draw)
            show(1.2,.2,0);assert(ring.draw and not other.draw)
            assert(math.abs(ring.p.x-9.3)<.001 and math.abs(ring.p.z+6.2)<.001)
            local x,z,r=ring.p.x,ring.p.z,ring.scale.x
            assert(math.abs(r-.0575)<1e-6)
            show(1.3,.21,.05);assert(ring.scale.x>r and ring.p.x==x and ring.p.z==z)
            local frozen=ring.scale
            show(1.3,.21,.05);assert(ring.scale==frozen)
            local prefs=require('WildsDanceStudio.playback_controls').global
            prefs.effect_brightness=0;show(1.3,.21,.05);assert(not ring.draw)
            prefs.effect_brightness=100;show(1.3,.21,.05)
            assert(ring.draw and ring.scale.x==frozen.x)
            show(6.3,.21,0);assert(not ring.draw)
            show(1.3,.21,0);assert(not ring.draw)
            show(1.4,.4,0);show(1.5,.4,0);assert(ring.draw)
            for i=1,10 do show(1.5+i*.1,.4,0);assert(ring.scale.x<=.31) end
            assert(not ring.draw)
            callbacks.reset();returned();assert(not next(objects) and requests==releases)
        """)

    def test_multi_leg_ripples_use_individual_pads_and_model_scale(self):
        self.lua.execute("""
            local steps=require('WildsDanceStudio.step_lights')
            local plan={multi=true,height=2,ratio=2,contacts={},ground={scale=.4}}
            local slot={plant=plan,origin={x=3,y=60,z=9},yaw={x=0,y=0,z=0,w=1}}
            local a,b={foot=1},{foot=2}
            assert(not steps.sample(a,slot,0))
            plan.contacts[1]={contact={x=.5,y=.07,z=1}}
            plan.contacts[2]={contact={x=-.5,y=.22,z=1}}
            assert(not steps.sample(a,slot,.1) and not steps.sample(b,slot,.1))
            plan.contacts[2].contact.y=.07
            assert(not steps.sample(a,slot,.2) and steps.sample(b,slot,.2))
            assert(math.abs(b.at.x-2.8)<1e-6 and math.abs(b.at.z-9.4)<1e-6)
        """)

    def test_free_stage_steps_use_remote_position_and_reset_when_seat_changes(self):
        self.lua.execute("""
            wds_link={now=function()return time end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            read_player=require('WildsDanceStudio.implementer_player')
            local link=require('WildsDanceStudio.link_client')
            local V=require('WildsDanceStudio.virtual_dancer')
            link.session={peers={}}
            link.publish=function()end
            link.poll=function()end
            online=true
            for i,kind in ipairs({'ripple','petal','peony','shard','spark','leaf','confetti','cinders','gold','frost'}) do
                imgui.combo=function(k,v)if k=='##Stage' then return true,i+2 end;return false,v end
                click('Stage setup');click('Library')
                imgui.combo=function()return false,1 end
                click('Play');warmup()
                local a=group()[1]
                local g=a.formation
                local function part(k)return objects['WDS '..kind..' '..k] end
                local fx=assert(part(4),'no remote right-foot effect for '..kind)
                assert(#a.studio.model.slots==1 and part(12) and not part(13) and not fx.draw)
                local function step(t,h)
                    local p=g.points[2]
                    if p then p.plant.contacts[2]={contact={x=.23,y=h,z=.32}} end
                    V.show_studio(a.studio,g,eye,a.camera_offset,t)
                end
                local p={origin={x=6,y=g.origin.y,z=7},yaw={x=0,y=0,z=0,w=1},
                    r=.9,h=2.05,scale=1,plant={contacts={},ground={}}}
                g.points[2]=p
                step(.3,.14);step(.4,0)
                assert(fx.draw and not part(1).draw and not part(2).draw and not part(3).draw)
                assert(math.abs(fx.p.x-6.23)<.001 and math.abs(fx.p.z-7.32)<.001)
                local size=fx.scale.x
                local width=({ripple=1,petal=.65,peony=.78,shard=1.3,spark=.81,leaf=.81,confetti=.81,cinders=.81,gold=.81,frost=.81})[kind]
                assert(math.abs(size-.0575*width)<1e-6 and fx.scale.z==size,kind)
                step(.5,.1);assert(fx.scale.x>size)
                step(.61,.1);step(.72,.1)
                if kind=='spark' or kind=='cinders' or kind=='gold' or kind=='frost' then
                    assert(math.abs(fx.scale.y-.12)<1e-6,kind)
                elseif kind=='confetti' or kind=='leaf' or kind=='shard' then
                    assert(math.abs(fx.scale.y-.57)<1e-6,kind)
                end
                g.points[2]=nil;step(.72);assert(not fx.draw)
                p.plant={contacts={},ground={}};g.points[2]=p
                step(.73,0);assert(not fx.draw)
                step(.82,.12);step(.92,0);assert(fx.draw)
                p.plant={contacts={},ground={}};step(.92,0);assert(not fx.draw)
                click('Stop');tick(time+.05);returned()
                assert(not next(objects) and requests==releases)
            end
        """)

    def test_switch_while_loading_keeps_the_set_camera_and_lights(self):
        self.enable_lights()
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=3,name='a',path='a'},{source=3,name='b',path='b'}}end
            local cache=require('WildsDanceStudio.motion_cache')
            local prefs=require('WildsDanceStudio.playback_controls').global
            prefs.fixed_camera=true;prefs.free_camera=true
            click('Library');click('Refresh');click('Dancers');click('Back to hunter');night();click('Play');warmup()
            local a=group()[1]
            local room=objects['WDS Nocturne']
            local key=objects['WDS Studio Key 1']
            local n,m=requests,created
            assert(room and room.draw and key and a.camera.last and a.camera.fixed)
            a.free_view.dx=-2
            cache.ready=function()return false end
            click('Next')
            for i=1,4 do
                tick(time+.05)
                assert(group()[1]==a and eye.x==7 and room.draw and motion.value==1)
            end
            assert(a.time>.15)
            cache.ready=function()return true end
            tick(time+.05);tick(time+.05)
            local b=assert(group(),last_error or report)[1]
            assert(b.name=='b' and b~=a and b.studio==a.studio and b.formation==a.formation)
            assert(b.formation.points[1].plant==b.plant and b.plant~=a.plant)
            assert(eye.x==7 and b.camera.fixed==a.camera.fixed and b.free_view==a.free_view)
            assert(requests==n and created==m and releases==0)
            assert(objects['WDS Nocturne']==room and objects['WDS Studio Key 1']==key)
            click('Previous');tick(time+.05);tick(time+.05)
            assert(group()[1].name=='a' and room.draw and eye.x==7)
            cache.ready=function()return false end
            click('Next');tick(time+.05);click('Stop');tick(time+.05);returned()
            assert(eye.y==4 and eye.x==2 and not next(objects) and requests==releases)
        """)

    def test_failed_switch_and_playlist_advance_keep_the_same_stage(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=3,name='a',path='a'},{source=3,name='b',path='b'}}end
            local prefs=require('WildsDanceStudio.playback_controls').global
            prefs.order=2;prefs.loop=false
            click('Library');click('Refresh');click('Dancers');click('Back to hunter');click('Play');warmup()
            local a=group()[1]
            local obj=objects[name]
            local load=json.load_file
            json.load_file=function(p)if p=='b' then error('bad track')end;return load(p)end
            click('Next');tick(time+.1);tick(time+.1)
            assert(group()[1]==a and objects[name]==obj and obj.draw and eye.y>60)
            json.load_file=load
            local controls=require('WildsDanceStudio.playback_controls')
            local range=controls.range
            controls.range=function(o,duration)if o.key~='b' then return range(o,duration)end end
            click('Next');tick(time+.05);tick(time+.05)
            assert(group()[1]==a and obj.draw and eye.y>60 and joints.COG.p.y>60)
            controls.range=range
            tick(time+1.2);tick(time+.1);tick(time+.1)
            assert(assert(group(),last_error or report)[1].name=='b' and group()[1].studio==a.studio and objects[name]==obj)
            assert(eye.y>60 and motion.value==1 and releases==0)
            tick(time+1.2);tick(time+.1);returned()
            assert(eye.y==4 and not next(objects) and requests==releases)
        """)

    def test_stage_change_releases_old_set_before_loading_another(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=3,name='a',path='a'},{source=3,name='b',path='b'}}end
            require('WildsDanceStudio.return_input').poll=function()return false end
            local panel=require('WildsDanceStudio.player_panel')
            local draw,cast=panel.draw
            panel.draw=function(v)cast=v.cast;return draw(v)end
            click('Library');click('Refresh');click('Dancers');click('Back to hunter');click('Play');warmup()
            assert(objects[name].draw)
            cast.studio='Nocturne'
            click('Next');tick(time+.05);returned()
            assert(not next(objects) and releases==requests and eye.y==4)
            warmup()
            assert(group()[1].name=='b' and objects['WDS Nocturne'].draw and not objects[name])
            click('Stop');tick(time+.05);returned()
            assert(not next(objects) and requests==releases)
        """)

    def test_preview_rooms_switch_and_return(self):
        self.lua.execute("""
            Vector4f={new=function(x,y,z,w)return {x=x,y=y,z=z,w=w}end}
            click('Back to hunter')
            for i=13,14 do
                imgui.combo=function(k)
                    if k=='##Stage' then return true,i end
                    return false,1
                end
                click('Stage setup');click('Dancers')
                imgui.combo=function()return false,1 end
                click('Play');warmup()
                local obj=objects['WDS DanceStudio']
                assert(obj.draw and not objects['WDS Studio Shade 1'])
                assert(obj.mesh[3].z==(i==13 and 0 or 1))
                assert(obj.mesh[4] and obj.mesh[5] and obj.mesh[8])
                click('Stop');tick(time+.05);returned()
                assert(not next(objects) and requests==releases)
            end
        """)

    def test_cancel_during_light_loading_keeps_hunter_visible(self):
        self.lua.execute("""
            click('Back to hunter');night();click('Play')
            for i=1,20 do tick(time+.2);if objects['WDS sweep 2'] then break end end
            assert(objects['WDS sweep 2'] and not objects['WDS orbit 1'].draw)
            assert(viewer.draw and not group() and writes==0)
            click('Stop');tick(time+.15)
            assert(not next(objects) and requests==releases and viewer.draw)
        """)

    def test_nocturne_virtual_companion_and_replay_in_white(self):
        self.lua.execute("""
            night();click('Member 2');click('Back to hunter')
            click('Play');warmup()
            assert(group()[1].studio.night and objects[first].draw and objects['WDS Nocturne'].draw)
            assert(not objects['WDS Studio Shade 1'] and not objects['WDS Studio Shade 2'],
                'Opaque contact disks cover the mirror in Nocturne')
            click('Stop');tick(time+.1);returned()
            assert(requests==releases and not next(objects))
            click('Solo')
            imgui.combo=function(k,i)
                if k=='##Stage' then assert(i==3);return true,2 end
                return false,1
            end
            click('Stage setup');click('Dancers');imgui.combo=function()return false,1 end
            click('Play');warmup()
            assert(objects[name].draw and not objects['WDS Nocturne'])
            assert(objects['WDS Studio Shade 1'].draw)
            callbacks.reset();returned()
        """)

    def test_stage_calibrates_on_the_plane_before_planting(self):
        self.lua.execute("""
            local rig=require('WildsDanceStudio.implementer_rig')
            local feet=require('WildsDanceStudio.foot_plant')
            local checked=false
            rig.measure_ground=function(x)
                return {id=x.id,L={foot=.15,floorFoot=.033,floorToe=.034},
                    R={foot=.15,floorFoot=-.034,floorToe=-.045,sole={},rear=-.03,front=-.04}}
            end
            feet.prepare=function(_,_,ground)
                checked=ground.L.floorFoot==0 and ground.L.floorToe==0
                    and ground.R.floorFoot==0 and ground.R.floorToe==0
                    and ground.R.rear==0 and ground.R.front==0
                return {bias=0,ground=ground}
            end
            click('Back to hunter');click('Play');warmup()
            assert(checked,'map heights leaked into the studio foot plan')
            click('Stop');tick(time+.1);returned()
        """)

    def test_solo_automatic_camera_and_recovery(self):
        self.lua.execute("""
            click('Back to hunter');click('Play');tick(.2)
            assert(objects[name] and not objects[name].draw and not group())
            warmup()
            assert(group() and #group()==1 and objects[name].draw,last_error or report)
            local a=group()[1]
            assert(viewer.pos.y==3 and objects[name].p.y==63 and a.stage.origin.y==63)
            assert(objects[name].heading.y==a.formation.yaw.y)
            local shade=objects['WDS Studio Shade 1']
            assert(shade.mesh.set_Material:call('get_ResourcePath'):find('/Shared/shade.mdf2'))
            assert(shade.draw and shade.p.y>63 and shade.p.y<63.01)
            assert(a.camera.base_floor==63 and not a.camera.trace and eye.y>63)
            assert(math.abs(joints.COG.p.y-60.2)<1e-6)
            callbacks.UpdateBehavior();assert(joints.COG.p.y==.2)
            tick(time+1.1);tick(time+.1);returned()
            assert(eye.y==4 and not next(objects) and requests==releases)
            assert(report:find('Completed | Restored'),report)
        """)

    def test_free_camera_overrides_stage_framing_until_disabled(self):
        self.lua.execute("""
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local g=require('WildsDanceStudio.playback_controls').global
            assert(g.free_camera)
            click('Play');warmup()
            local a=group()[1]
            local start=eye
            assert(a.free_view and not g.camera)
            a.free_view.dx=.5;tick(time+.05)
            local moved=eye
            assert(math.abs(Q.distance(start,moved)-.5)<.0001)
            a.seek=.4;tick(time+.05);tick(time+.05)
            assert(Q.distance(eye,moved)<.00001)
            g.free_camera=false;tick(time+.05);tick(time+.05)
            assert(not a.free_view and Q.distance(eye,moved)>.01)
            click('Stop');tick(time+.03);returned();assert(eye.y==4)
        """)

    def test_fixed_camera_ignores_cuts_and_movement_but_keeps_manual_controls(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{name='Dance',source=2,path='song',camera=true}} end
            data.camera={frames={{time=0,pos={0,1,3},rot={0,1,0,0},fov=55},
                {time=.5,pos={1,2,4},rot={0,1,0,0},fov=32}}}
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local g=require('WildsDanceStudio.playback_controls').global
            g.camera=true
            g.free_camera=false
            local hip=joints.Hip.call
            function joints.Hip:call(m,k)
                if m=='get_Position' then return {x=9,y=4,z=-6} end
                return hip(self,m,k)
            end
            reframework={is_drawing_ui=function()return true end}
            json.dump_file=function()return true end
            click('Back to hunter');click('Library');click('Refresh');click('Play');warmup()
            local a=group()[1]
            assert(a.camera.last.fov~=50)
            click('Stage setup');click('Fixed camera');tick(time+.03);callbacks.LockScene()
            local start,view=eye,a.camera.fixed
            assert(g.fixed_camera and view and a.camera.last.fov==50)
            a.seek=.55;tick(time+.03)
            assert(Q.distance(start,eye)<.00001 and a.camera.last.fov==50)
            a.paused=true;view.look_x,view.look_y=.8,.1;tick(time+.03)
            assert(Q.distance(start,eye)>1)
            local turned=eye
            view.zoom=.8;tick(time+.03)
            assert(Q.distance(eye,a.formation.focus)<Q.distance(turned,a.formation.focus))
            click('Fixed camera');tick(time+.03);callbacks.LockScene()
            assert(not a.camera.fixed and a.camera.last.fov==32)
            click('Stop');tick(time+.03);returned();assert(eye.y==4)
        """)

    def test_pose_orbit_keeps_framing_when_turned_and_camera_still_when_translated(self):
        self.lua.execute("""
            require('WildsDanceStudio.playback_controls').global.free_camera=false
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='pose',path='pose',pose=true}} end
            require('WildsDanceStudio.foot_plant').pose=function()end
            data.frames[2].bones=data.frames[1].bones
            click('Member 2');click('Back to hunter')
            click('Library');click('Refresh');click('Play');warmup()
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local a=group()[1]
            local m=a.placement
            local function center()
                local target=a.formation.focus
                if m.delta then target=Q.add(target,m.delta) end
                return Q.rotate(Q.inverse(a.camera.last.q),Q.sub(target,eye))
            end
            local start,frame=eye,center()
            m.look_x,m.look_y=1.2,-.2
            tick(time+.05)
            assert(Q.distance(start,eye)>1 and Q.distance(center(),frame)<.0001)
            local turned=eye
            click('Pose right');click('Pose up');tick(time+.05)
            assert(Q.distance(turned,eye)<.0001 and Q.distance(frame,center())>.01)
            frame=center()
            m.look_x,m.look_y=-.4,.2
            tick(time+.05)
            assert(Q.distance(turned,eye)>.1 and Q.distance(frame,center())<.0001)
            m.look_x,m.look_y=0,10
            tick(time+.05);assert(eye.y>=a.camera.base_floor+.119)
            click('Stop');tick(time+.05);returned()
            assert(eye.y==4)
        """)

    def test_static_pose_moves_actor_model_and_shadows_without_reframing(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='pose',path='pose',pose=true}} end
            require('WildsDanceStudio.foot_plant').pose=function()end
            data.frames[2].bones=data.frames[1].bones
            click('Member 2');click('Back to hunter')
            click('Library');click('Refresh');click('Play');warmup()
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local a=group()[1]
            local shade=objects['WDS Studio Shade 1']
            local cam,floor,model,hunter,shadow=eye,objects[name].p,a.position,joints.COG.p,shade.p
            -- LockScene can see the normal game camera before the stage camera is written.
            local lens=sdk.get_primary_camera()
            local call=lens.call
            function lens:call(k,v)
                if k=='get_Rotation' then return {w=0,x=0,y=1,z=0} end
                return call(self,k,v)
            end
            local back=Q.rotate(a.camera.last.q,{x=0,y=0,z=1})
            click('Pose farther');click('Pose up');tick(time+.1)
            local d=a.placement.delta
            assert(d.x*back.x+d.z*back.z<0,'Farther must move away from the displayed lens')
            assert(math.abs(d.y-.01)<.0001 and math.abs(Q.distance(d,{x=0,y=.01,z=0})-.01)<.0001)
            assert(Q.distance(eye,cam)<.0001 and Q.distance(objects[name].p,floor)<.0001)
            assert(Q.distance(joints.COG.p,Q.add(hunter,d))<.0001)
            assert(Q.distance(a.position,Q.add(model,d))<.0001)
            assert(Q.distance(shade.p,Q.add(shadow,{x=d.x,y=0,z=d.z}))<.0001)
            click('Reset position');tick(time+.1)
            assert(Q.distance(a.position,model)<.0001 and Q.distance(joints.COG.p,hunter)<.0001)
            click('Stop');tick(time+.1);returned()
            assert(not next(objects) and requests==releases)
        """)

    def test_cancellation_while_loading_and_camera_failure(self):
        self.lua.execute("""
            click('Play');tick(time+.2);assert(objects[name] and not objects[first])
            click('Stop');tick(time+.1)
            assert(not next(objects) and requests==releases and viewer.draw and writes==0)
            click('Back to hunter')
            sdk.get_primary_camera=nil
            click('Play');for i=1,14 do tick(time+.2) end
            assert(report:find('Restored'),report)
            returned();assert(not next(objects) and requests==releases)
        """)

    def test_actor_and_model_share_floor_no_leaked_objects_after_reset(self):
        self.lua.execute("""
            click('Member 2');click('Back to hunter')
            click('Play');warmup()
            assert(group() and objects[name].draw and objects[first].draw,last_error or report)
            assert(group()[2].stage.origin.y==63 and objects[first].p.y==63 and viewer.pos.y==3)
            local a=group()[1]
            local Q=require('WildsDanceStudio.body_foot_orientation')
            for _,slot in ipairs(a.formation.points) do
                assert(Q.distance(slot.origin,a.formation.origin)+slot.r+slot.h<=5.9*objects[name].scale.x+.0001)
            end
            local V=require('WildsDanceStudio.virtual_dancer')
            local far=Q.add(a.formation.origin,{x=0,y=1,z=16})
            V.show_studio(a.studio,a.formation,far,a.camera_offset,.3)
            assert(5.9*objects[name].scale.x>=16)
            click('Pause');tick(time+.1);callbacks.reset()
            returned();assert(eye.y==4 and not next(objects) and requests==releases)
        """)

    def test_lost_camera_aborts_instead_of_playing_out_of_view(self):
        self.lua.execute("""
            click('Play');warmup()
            assert(group() and not viewer.draw and objects[name].draw,last_error or report)
            sdk.get_primary_camera=function()end
            tick(time+.1)
            assert(not group() and viewer.draw and not next(objects) and requests==releases)
        """)

    def test_empty_establishing_shot_is_reframed_but_not_portrait(self):
        self.lua.execute("""
            local camera=require('WildsDanceStudio.implementer_camera')
            local q={w=1,x=0,y=0,z=0}
            local focus={x=0,y=61,z=0}
            local p=camera.studio_eye({x=8,y=66,z=12},q,.268,focus,1)
            assert(math.abs(p.x)<.5 and math.abs(p.y-61)<.5 and p.z>5 and p.z<7)
            local close={x=.5,y=61.55,z=1.3}
            assert(camera.studio_eye(close,q,.268,focus,1)==close)
        """)

    def enable_lights(self):
        self.lua.execute("""
            local create_object=create
            function create(n)
                local obj=create_object(n)
                if not n:match('Studio Key') and not n:match('Studio Fill') and not n:match('Studio Rim') then return obj end
                local light={call=function(_,k,v)if k=='set_Intensity' then obj.power=v end end}
                local call=obj.call
                function obj:call(k,v)
                    if (k=='createComponent(System.Type)' or k=='getComponent(System.Type)') and
                        v=='via.render.SpotLight' then return light end
                    return call(self,k,v)
                end
                return obj
            end
            local type_def=sdk.find_type_definition
            function sdk.find_type_definition(n)
                if n~='via.render.LightPowerUnitType' then return type_def(n) end
                return {get_field=function()return {get_data=function()return 0 end} end}
            end
            local B=require('WildsDanceStudio.implementer_background')
            B.capture_exposure=function(m,_,ev)m.exposure={fixed_ev=ev}end
            B.apply_exposure=function()end
        """)

    def test_free_follow_enters_leaders_stage_and_lights_each_hunter_until_leave(self):
        self.enable_lights()
        self.lua.execute("""
            local id='2-'..string.rep('a',64)
            local packet
            wds_link={now=function()return time end,send=function(_,data)packet=data;return true end}
            wds_import={refresh=function()end,poll=function()
                return {{name='Dance',path='song',motionId=id,camera=true}}
            end}
            local hip=joints.Hip.call
            function joints.Hip:call(m,k)
                if m=='get_Position' then return {x=9,y=4,z=-6} end
                return hip(self,m,k)
            end
            data.camera={frames={{time=0,pos={0,1,3},rot={0,1,0,0},fov=55}}}
            require('WildsDanceStudio.playback_controls').global.camera=true
            package.loaded['WildsDanceStudio.implementer_player']=nil
            read_player=require('WildsDanceStudio.implementer_player')
            local link=require('WildsDanceStudio.link_client')
            local sync=require('WildsDanceStudio.link_sync')
            local view=require('WildsDanceStudio.link_view')
            local remote={short='PEER'}
            npc.pos={x=5,y=3.25,z=-6}
            require('WildsDanceStudio.link_roster').resolve=function(k)assert(k==remote);return npc end
            local p={key=remote,auth=true,handle=8,id=8,offset=0}
            link.session={me={short='SELF'},peers={[8]=p},id=7,session=0,seq=0,api=wds_link}
            link.rows={me={},peers={},choices={},visible={},count=2}
            link.poll=function()end
            online=true
            local step=tick
            function tick(t)callbacks.UpdateBehavior();step(t)end
            tick(.01)
            local play={id=id,time=.25,speed=1,track=1,first=0,last=1,stage=3,paused=true}
            assert(sync.receive(p,sync.packet(1,1,time,play),time))
            local v=view.open(remote,{peer=p,session=1,entry={path='song'},track=1})
            link.views[8]=v
            click('Link');click('Follow');warmup()
            local a=group()[1]
            assert(a.follow and not a.follow.invite and a.formation.studio=='Nocturne')
            assert(objects['WDS ripple 4'] and not objects['WDS ripple 5'])
            assert(a.time==.25 and eye.y>63 and a.camera.last.fov==55 and #a.camera.followers.points==2)
            assert(v.free_point.origin.y==63 and v.free_point.lift==59.75)
            assert(npc_joints.COG.p.y>59 and joints.COG.p.y>60 and packet:sub(1,3)=='P8F')
            local function verify_lights()
                for i,x in ipairs({9,5}) do
                    for _,kind in ipairs({'Key','Fill','Rim'}) do
                        local lamp=objects['WDS Studio '..kind..' '..i]
                        assert(lamp and lamp.power>0 and lamp.p.y>63)
                        local Q=require('WildsDanceStudio.body_foot_orientation')
                        local axis=Q.rotate(lamp.heading,{x=0,y=0,z=-1})
                        local d=(63+2.05*.48-lamp.p.y)/axis.y
                        local offset=i==1 and a.camera_offset or v.offset
                        assert(math.abs(lamp.p.x+axis.x*d-x-offset.x)<1e-4)
                    end
                end
            end
            verify_lights()
            click('Leave dance');tick(time+.01)
            assert(not group() and not v.free_point and eye.y==4 and not next(objects))
            assert(npc_joints.COG.p.y<1 and viewer.pos.y==3 and npc.pos.y==3.25)
            view.close(v);link.views[8]=nil;p.play=nil
            imgui.combo=function(k)if k=='##Stage' then return true,3 end;return false,1 end
            click('Stage setup');click('Library')
            imgui.combo=function()return false,1 end
            click('Play');warmup()
            a=group()[1]
            assert(a.formation.studio=='Nocturne' and #a.studio.model.slots==1)
            local guest={}
            assert(sync.receive(guest,packet,time) and guest.play.stage==3)
            play.stage=nil;play.leader=link.session.session;play.time=a.time;play.paused=false
            assert(sync.receive(p,sync.packet(2,1,time,play),time,link.session))
            v=view.open(remote,{peer=p,session=2,entry={path='song'},track=1})
            link.views[8]=v
            tick(time+.01);tick(time+.01);callbacks.LockScene()
            assert(#a.studio.model.slots==2 and #a.camera.followers.points==2)
            verify_lights()
            view.close(v);link.views[8]=nil;p.play=nil
            tick(time+.01)
            assert(not objects['WDS Studio Rim 2'] and not objects['WDS Studio Fill 2'] and not objects['WDS Studio Key 2'])
            assert(objects['WDS Studio Fill 1'] and not a.camera.followers)
            click('Stop');tick(time+.01);returned()
            assert(not next(objects) and requests==releases and eye.y==4)
        """)

    def test_lamp_stays_on_the_camera_side_and_releases_on_reset(self):
        self.enable_lights()
        self.lua.execute("""
            local V=require('WildsDanceStudio.virtual_dancer')
            local g=require('WildsDanceStudio.playback_controls').global
            g.dancer_light=0
            click('Back to hunter');click('Play');warmup()
            local a=group()[1]
            local lamp=objects['WDS Studio Fill 1']
            assert(lamp and lamp.power==0 and a.studio.model.exposure.fixed_ev==14.75)
            g.dancer_light=250
            for _,sign in ipairs({-1,1}) do
                V.show_studio(a.studio,a.formation,{x=9,y=64,z=-6+sign*3},{x=0,y=0,z=0})
                assert(lamp.power==a.studio.model.slots[1].fill.base*2.5)
                assert((lamp.p.z+6)*sign>0 and lamp.p.y>63)
                local Q=require('WildsDanceStudio.body_foot_orientation')
                local axis=Q.rotate(lamp.heading,{x=0,y=0,z=-1})
                local d=(63+2.05*.48-lamp.p.y)/axis.y
                assert(d>0 and math.abs(lamp.p.x+axis.x*d-9)<1e-5 and math.abs(lamp.p.z+axis.z*d+6)<1e-5)
            end
            callbacks.reset();returned();assert(not next(objects) and releases==requests)
            g.dancer_light=0
            night();click('Play');warmup()
            assert(objects['WDS Studio Rim 1'] and objects['WDS Studio Fill 1'])
            local a=group()[1]
            V.show_studio(a.studio,a.formation,{x=9,y=64,z=-3},{x=0,y=0,z=0},1.4)
            local rim=objects['WDS Studio Rim 1']
            local key=objects['WDS Studio Key 1']
            assert(rim.power==0 and key.power==0)
            g.dancer_light=100
            V.show_studio(a.studio,a.formation,{x=9,y=64,z=-3},{x=0,y=0,z=0},1.4)
            local power=rim.power
            assert(power>0 and key.power>0)
            g.dancer_light=50
            V.show_studio(a.studio,a.formation,{x=9,y=64,z=-3},{x=0,y=0,z=0},1.4)
            assert(rim.power==power*.5)
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local axis=Q.rotate(rim.heading,{x=0,y=0,z=-1})
            local d=(63+2.05*.48-rim.p.y)/axis.y
            assert(d>0 and math.abs(rim.p.x+axis.x*d-9)<1e-5 and math.abs(rim.p.z+axis.z*d+6)<1e-5)
            assert(group()[1].studio.model.exposure.fixed_ev==14.35)
            click('Stop');tick(time+.1);returned()
            assert(not next(objects) and releases==requests)
        """)

    def test_back_to_current_scene_uses_original_solo_path(self):
        self.lua.execute("""
            click('Back to hunter')
            imgui.combo=function(k,i)
                if k=='##Stage' then assert(i==2);return true,1 end
                return false,1
            end
            click('Stage setup');click('Dancers')
            imgui.combo=function()return false,1 end
            click('Play');tick(.2)
            assert(group() and not group()[1].stage and requests==0 and not next(objects))
            assert(eye.y==4 and joints.COG.p.y==.2)
            click('Stop');tick(.3);returned()
        """)
