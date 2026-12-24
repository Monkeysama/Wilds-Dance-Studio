"""P3 asset pairing, authoring coordinates, and game callback boundaries."""
import json
from math import dist
from pathlib import Path
import struct
import tempfile
import unittest

from lupa.lua54 import LuaRuntime
from tools.convert_vmd import export_expression
from tools.source_pose import plus, quat_rotate
from tools.vmd_media import camera_frames


ROOT=Path(__file__).resolve().parents[1]


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute("package.path=base..';'..package.path; Camera=require('WildsDanceStudio.implementer_camera')")

    def test_npc_expression_is_scoped_and_requires_a_mapped_track(self):
        self.lua.execute('''
            local E=require('WildsDanceStudio.implementer_expression')
            local npc={kind='Human NPC'}
            local weight
            local face={channels=function()return {{name='jawOpen'}} end,
                get=function()end,set=function(_,k,w)weight=w;return true end,
                release_all=function()weight=nil end}
            ShapeKeySystemAPI={actor_of=function(x)return x end,
                actor_expression=function(id)assert(id=='alma');return face end,
                set=function()error('hunter must not receive NPC weights')end}
            local t=E.open({tracks={['あ']={{0,.7}}}})
            assert(not E.npc(t,npc,'hunter') and not E.npc(t,npc,''))
            assert(not E.npc(E.open({tracks={missing={{0,1}}}}),npc,'alma'))
            assert(E.npc(t,npc,'alma'))
            E.apply(t,0,0);assert(weight==.7)
            E.restore(t);assert(weight==nil)
        ''')

    def test_camera_layers_pinning_and_restore(self):
        self.lua.execute("""
            local A=require('WildsDanceStudio.camera_adjust')
            local disk
            json={dump_file=function(path,data)disk=data;return true end,load_string=function()return disk end}
            local plan={tail=5,frames={{time=0,shot=1},{time=2.5,shot=2}}}
            local p,q={x=0,y=0,z=0},{x=0,y=0,z=0,w=1}
            A.bind(plan,'m','s')
            local a=plan.adjust
            local function sample(i,x,fov)
                local pos,rot,f=A.correct(plan,i,p,q,40)
                assert(math.abs(pos.x-x)<.00001 and math.abs(f-fov)<.0001)
                return rot
            end
            A.edit(a,'x',10);A.edit(a,'fov',1.5)
            sample(1,.1,60);A.edit(a,'pin')
            A.edit(a,'x',4);A.edit(a,'fov',.5);A.edit(a,'yaw',10)
            assert(sample(1,.14,30).y<0)
            sample(2,.1,60);A.edit(a,'x',6)
            assert(A.view(a).pin==0 and A.view(a).at==2.5)
            sample(1,.16,30);A.edit(a,'enabled',false);sample(1,0,40)
            assert(A.flush(true) and disk.version==1)
            fs={read=function()return 'data' end}
            package.loaded['WildsDanceStudio.camera_adjust']=nil
            A=require('WildsDanceStudio.camera_adjust')
            A.bind(plan,'another','s');sample(1,0,40)
            A.bind(plan,'m','another');sample(1,0,40)
            A.bind(plan,'m','s');a=plan.adjust
            assert(not a.pin and a.enabled);sample(1,.16,30)
            A.edit(a,'pin');A.edit(a,'reset');sample(1,.1,60)
            assert(A.active({camera=plan}) and not A.active({camera=plan,free_view={}}))
        """)

    def test_slope_smoothing_resets_on_cuts_and_seeks(self):
        self.lua.execute("""
            local A=require('WildsDanceStudio.camera_adjust')
            local plan={}
            assert(A.slope(plan,0,1,.2,1,.1)==.2)
            local y=A.slope(plan,.1,1,0,1,.1)
            assert(math.abs(y-.2/math.exp(1))<1e-6)
            assert(A.slope(plan,.1,1,-.03,1,.1)==-.03)
            assert(A.slope(plan,.11,2,.1,.5,.1)==.05)
            assert(A.slope(plan,.01,2,-.1,1,.1)==-.1)
            assert(A.slope(plan,.02,2,nil,1,.1)==0 and not plan.liftClock)
        """)

    def test_smart_gaze_respects_authored_tracks_and_ef_channels(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local F=require('WildsDanceStudio.eye_follow')
            local g=require('WildsDanceStudio.playback_controls').global
            local channels={}
            for _,side in ipairs({'Left','Right'}) do
                for _,kind in ipairs({'eyeLookIn','eyeLookOut','eyeLookUp','eyeLookDown','eyeBlink','efEyeSmile'}) do
                    table.insert(channels,{name=kind..side})
                end
            end
            for _,k in ipairs({'jawOpen','ef_i','ef_u','ef_e','ef_o'}) do table.insert(channels,{name=k}) end
            ShapeKeySystemAPI={is_ready=function()return true end,channels=function()return channels end,
                get=function()end,set=function()return true end,release=function()end}
            local t=E.open({tracks={look_right_pose={{0,0},{1,.6}}}})
            assert(E.supported(t) and g.gaze_mode==2 and t.has_gaze and not F.follows(t))
            t.gaze={x=.8,y=.1}
            E.apply(t,0,0);assert(t.applied.eyeLookInLeft==0 and not t.applied.eyeLookOutLeft)
            g.gaze_mode=3;E.apply(t,1,0)
            assert(t.applied.eyeLookInLeft==.3 and t.applied.eyeLookOutLeft==.4)
            g.gaze_mode=4;E.apply(t,1,0)
            assert(t.applied.eyeLookOutLeft==.8 and t.applied.eyeLookInRight==.8)
            g.gaze_mode=1;E.apply(t,1,0);assert(t.applied.eyeLookInLeft==.6 and not t.applied.eyeLookOutLeft)
            g.gaze_mode=2
            t=E.open({tracks={look_up_pose={{0,0}},['笑い']={{0,1}},['まばたき']={{0,.75}},['お']={{0,1}}}})
            assert(E.supported(t) and F.follows(t))
            t.gaze=F.target(nil,{x=1,y=.043,z=3},1,0)
            E.apply(t,0,0)
            assert(t.applied.eyeLookOutLeft>0 and t.applied.eyeLookInLeft==0)
            assert(t.applied.efEyeSmileLeft==.24 and t.applied.eyeBlinkLeft==.75)
            assert(t.applied.jawOpen==.62 and t.applied.ef_u==.38 and t.applied.ef_o==0)
            g.ef_mouth=false;g.eye_poses=false;E.apply(t,0,.1)
            assert(not t.applied.efEyeSmileLeft and not t.applied.ef_u)
            assert(F.target(t.gaze,{x=0,y=0,z=-1},2,.01).x==0)
        """)

    def test_fortnite_face_preserves_asymmetric_curves(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local keys={{name='mouthSmileLeft'},{name='mouthSmileRight'},{name='eyeBlinkLeft'},
                {name='eyeBlinkRight'},{name='jawOpen'},{name='eyeLookInLeft'},{name='eyeLookOutRight'}}
            ShapeKeySystemAPI={is_ready=function()return true end,channels=function()return keys end,
                get=function()end,set=function()return true end}
            local t=E.open({tracks={l_blink_pose={{0,1},{1,0}},r_blink_pose={{0,0}},
                l_smile_pose={{0,.1}},r_smile_pose={{0,.8}},jaw_open_pose={{0,.3}},
                look_right_pose={{0,.7}}}})
            E.apply(t,.25,0)
            local a=t.applied
            assert(a.eyeBlinkLeft==.75 and a.eyeBlinkRight==0)
            assert(a.mouthSmileLeft==.1 and a.mouthSmileRight==.8 and a.jawOpen==.3)
            assert(a.eyeLookInLeft==.7 and a.eyeLookOutRight==.7)
        """)

    def test_shared_iris_controls_follow_profile_axes(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local names={{name='irisL',canonical='irisL',present=true},{name='irisR',canonical='irisR',present=true}}
            ShapeKeySystemAPI={is_ready=function()return true end,channels=function()return names end,
                get=function()end,set=function()return true end}
            local function iris(sign)return {sum={{eye='L',axis='yaw',sign=sign,k=.5},
                {eye='R',axis='yaw',sign=sign,k=.5}}}end
            package.loaded['ShapeKeySystem_Core.API']={public=ShapeKeySystemAPI,state={
                expression={channels=names},mapping={nodes={irisL=iris(1),irisR=iris(-1)}}}}
            local t=E.open({tracks={look_right_pose={{0,.3}},look_left_pose={{0,.2}},
                eye_convergence_pose={{0,.8}}}})
            E.apply(t,0,0)
            assert(t.applied.irisR==.3 and t.applied.irisL==.2)
        """)

    def test_motion_cursor_is_independent_of_musical_phrase(self):
        self.lua.execute("""
            local Clip=require('WildsDanceStudio.implementer_clip')
            local clip=Clip.open({fps=1,frameCount=2,scoreDuration=11.25,loopStart=.5,motionLoop=1,
                bindMap={Hip={0,0,0,1}},boneList={'Hip'},frames={
                    {time=0,bones={Hip={wpos={0,0,0}}}},
                    {time=4,bones={Hip={wpos={0,4,0}}}}}})
            local function check(t,y)
                local _,offset=Clip.sample(clip,t,{})
                assert(math.abs(offset.y-y)<.00001)
            end
            assert(clip.duration==11.25 and clip.motion_end==4)
            check(.5,.5);check(4,1);check(7.25,1.25)
            check(11.25,2.25);check(11.5,2.5)
        """)

    def test_stage_track_seeks_and_hides_bursts_without_hiding_props(self):
        self.lua.execute("""
            local row={}
            local writes,lookups=0,0
            local function part(index)
                return {id=index,renderer=index,params='parameters',color='rgba',gain='power',
                    call=function(self,op,a,b,c)
                        if op=='get_Valid' then return true end
                        if op:match('^get') then return self end
                        writes=writes+1
                        if c then self[b]=c else self[op]=a end
                    end,
                    get_address=function(self)return self.id end}
            end
            local objects={part(1),part(2)}
            package.loaded['WildsDanceStudio.virtual_dancer']={
                prepare_effects=function(_,path,parts)
                    for i,p in ipairs(parts)do
                        for k,v in pairs(objects[i])do p[k]=v end
                        p.name=i
                    end
                    row.model={effects=parts}
                end,
                effect_transforms=function(row)lookups=lookups+1;return row.model.effects end}
            Vector3f={new=function(x,y,z)return {x=x,y=y,z=z}end}
            Vector4f={new=function(...)return {...}end}
            Quaternion={new=Vector4f.new}
            sdk={typeof=function(t)return t end}
            function sdk.find_type_definition()
                return {get_method=function(_,name)
                    return {call=function(_,obj,...)return obj:call(name,...)end}
                end}
            end
            local pose=string.pack('<ffffffffff',1,2,3,0,0,0,1,1,1,1)
            local fx=string.pack('<I4fffffffffffffff',1,0,0,0,0,0,0,1,1,1,8,.2,1,0,1,1)
            function io.open(path,mode)
                assert(path=='A/stage.bin' and mode=='rb')
                return {read=function()return pose..pose..fx..string.pack('<I4',0)end,close=function()end}
            end
            local stage=require('WildsDanceStudio.stage_track')
            stage.prepare(row,{props={{kind='prop',material='Stage',color={1,1,1,.38}}},
                frames=2,samples=2,peak=1,period=1},'A/effects.json')
            local anchor={origin={x=5,y=2,z=1},yaw={w=1,x=0,y=0,z=0}}
            local parts=row.model.effects
            local function at(t,level) stage.draw(row,anchor,t,0,{effect_brightness=level},{}) end
            at(0,100)
            assert(parts[1].set_Position.x==6 and parts[2].parameters[2]==8)
            assert(parts[1].rgba[4]==.38 and parts[1].parameters[4]==0)
            assert(parts[2].set_LocalScale.x==1 and math.abs(parts[2].parameters[3]-.2)<1e-6)
            at(.04,100);assert(parts[1].visible and not parts[2].visible)
            at(0,100);assert(parts[2].visible)
            at(0,0);assert(parts[1].visible and not parts[2].visible)

            -- The non-looping exit is stored after the regular light frames.
            local ending=pose..pose..string.pack('<I4',0)..fx..fx..fx
            function io.open()return {read=function()return ending end,close=function()end}end
            row={}
            stage.prepare(row,{props={{kind='prop',material='Solid',color={1,1,1},hideOnExit=true}},
                frames=2,samples=4,exitFrames=3,peak=1,period=1},'A/effects.json')
            parts=row.model.effects
            at(.04,100);assert(parts[1].visible and not parts[2].visible)
            assert(parts[1].parameters[4]==0 and parts[1].rgba[4]==1)
            row.exitFrame=1;at(.04,100);assert(parts[1].visible and parts[2].visible)
            row.exitFrame=3;at(.04,100);assert(not parts[1].visible and parts[2].visible)
            row.exitFrame=nil;at(0,100);assert(parts[1].visible and not parts[2].visible)

            -- Two 30 Hz frames. The prop moves 3 m, its socket moves 1 m,
            -- and its tip moves 4 m relative to the socket.
            local moved=string.pack('<ffffffffff',4,2,3,0,0,0,1,1,1,1)
            local refs=string.pack('<ffffffffffff',1,0,0,4,0,0,2,0,0,0,0,0)
            local packed=pose..moved..fx..string.pack('<i2',2)..fx..string.pack('<i2',-1)..refs
            function io.open()return {read=function()return packed end,close=function()end}end
            row={}
            stage.prepare(row,{props={{kind='prop',material='Stage',color={1,1,1},socket=1}},
                frames=2,samples=2,peak=1,period=1,sockets={'Hip'},emitters={1},bursts={{1,1}}},'A/effects.json')
            local wrist={x=10,y=2,z=1}
            local joint={call=function(_,op)
                if op=='get_Name' then return 'Hip' end
                if op=='get_Position' then return wrist end
            end}
            local actor={call=function(_,op,key) assert(key=='Hip');return joint end}
            -- Clip.sample reflects X, so -4 source metres moves the actor +4.
            local clip={fps=30,origin={0,0,0},duration=1,
                frames={{time=0,bones={Hip={wpos={0,0,0}}}},{time=1/30,bones={Hip={wpos={-4,0,0}}}}}}
            local zero={x=0,y=0,z=0}
            stage.bind(row,actor,{clip=clip,rig={channels={},hip=zero,cog={position=zero}}})
            parts=row.model.effects
            local function draw(t)stage.draw(row,anchor,t,0,{effect_brightness=100},clip,actor)end
            draw(1/60)
            assert(parts[1].set_Position.x==11 and parts[2].set_Position.x==11)
            wrist.x=13
            draw(1/60)
            assert(parts[1].set_Position.x==14 and parts[2].set_Position.x==14)
            -- The impact stays at its precomputed position even on a seek.
            draw(1/30)
            assert(parts[1].set_Position.x==15 and parts[2].set_Position.x==7)
            wrist.x=17
            draw(0);draw(1/30)
            assert(parts[1].set_Position.x==19 and parts[2].set_Position.x==7)

            -- Contact ripples use live XZ, even when the hand moves above the water.
            row.score.sockets={'Hip_Surface'}
            stage.bind(row,actor,{clip=clip,rig={channels={},hip=zero,cog={position=zero}}})
            wrist.y=7
            draw(0)
            assert(parts[2].set_Position.y==anchor.origin.y)
            wrist.y=2

            -- A spinning stick can disappear at the end of the loop. Its last
            -- visible sample must rotate about the live grip and keep the glow
            -- at the tip, even though there is no following visible pose.
            local hidden=string.rep(string.char(0),40)
            local glow=string.pack('<I4fffffffffffffff',1,1,2,0,0,0,0,1,1,1,8,.2,1,0,1,1)
            refs=string.pack('<ffffffffffff',1,0,0,0,2,0,9,0,0,0,0,0)
            packed=pose..hidden..glow..string.pack('<i2',2)..string.pack('<I4',0)..refs
            row={}
            stage.prepare(row,{props={{kind='stick',material='Stage',color={1,1,1},socket=1,grip=1,tip=3}},
                frames=2,samples=2,peak=1,period=1,sockets={'L_Grip'},emitters={1},bursts={}},'A/effects.json')
            actor.call=function(_,op,key)
                assert(key=='L_MiddleF1' or key=='L_MiddleF3')
                return joint
            end
            stage.bind(row,actor)
            parts=row.model.effects
            draw(1/60)
            assert(parts[1].set_Position.x==17 and parts[1].set_Position.y==1)
            assert(parts[2].set_Position.x==17 and parts[2].set_Position.y==4)
            draw(1/30)
            assert(not parts[1].visible and not parts[2].visible)

            -- A short line and a long line of the same width must use the
            -- same cap radius, retaining their authored endpoints at half fade.
            local function line(w)
                return string.pack('<I4fffffffffffffff',1,0,0,0,0,0,0,1,w,.125,2,0,1,1,1,1)
            end
            packed=line(.01)..line(.5)
            row={}
            stage.prepare(row,{props={},frames=2,samples=2,peak=1,period=1},'A/effects.json')
            local beam=row.model.effects[1]
            local function check(t,half)
                at(t,100)
                local size,k=beam.set_LocalScale,beam.parameters[3]
                assert(beam.parameters[2]==2 and k>0 and k<1)
                assert(math.abs(size.x*(1-k)-half)<1e-6 and size.y==.125)
                return size.x*k
            end
            local pad=check(0,.01)
            local first=writes
            local calls=lookups
            check(1/60,.01)
            assert(lookups==calls and writes==first)
            at(1/60,50)
            assert(writes==first+1 and math.abs(beam.power-.19)<1e-6)
            at(1/60,0)
            assert(not beam.visible)
            at(0,100)
            assert(beam.visible and math.abs(beam.power-.38)<1e-6)
            assert(math.abs(check(1/30,.5)-pad)<1e-6)

            -- Reuse the same light sample while rotating and translating
            -- the stage. Independent prop motion must still interpolate.
            packed=pose..moved..fx..string.pack('<I4',0)
            row={}
            stage.prepare(row,{props={{kind='prop',material='Solid',color={1,1,1}}},
                frames=2,samples=2,peak=1,period=1},'A/effects.json')
            parts=row.model.effects
            at(0,100)
            first=writes
            at(1/60,100)
            assert(writes==first+1 and parts[1].set_Position.x==7.5 and parts[2].visible)
            anchor={origin={x=7,y=2,z=1},yaw={w=math.sqrt(.5),x=0,y=math.sqrt(.5),z=0}}
            at(1/60,100)
            assert(math.abs(parts[1].set_Position.x-10)<1e-6)
            assert(math.abs(parts[1].set_Position.z+1.5)<1e-6 and parts[2].set_Position.x==7)
            assert(math.abs(parts[2].set_Rotation[3]-math.sqrt(.5))<1e-6)
        """)

    def test_sks_profile_combines_visemes_and_independent_eyes(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local keys,channels,nodes={},{},{}
            local function key(name,node)
                keys[#keys+1]={name=name}
                channels[#channels+1]={name='Face.'..name..'_LOD0',canonical=name,present=true}
                nodes[name]=node
            end
            key('mouth_a_1',{s='jawOpen'})
            key('mouth_u_1',{sum={{s='funnel.L',k=.5},{s='funnel.R',k=.5}}})
            for _,side in ipairs({'L','R'}) do
                key('lid'..side,{s='blink.'..side})
                key('wide'..side,{s='stretch.'..side})
                key('grin'..side,{min={{const=1},{sum={{s='smile.'..side},{s='smileMinor.'..side,k=.5}}}}})
            end
            local api={is_ready=function()return true end,channels=function()return keys end,
                get=function()end,set=function()return true end}
            ShapeKeySystemAPI=api
            package.loaded['ShapeKeySystem_Core.API']={public=api,state={
                mapping={nodes=nodes},expression={channels=channels}}}
            local t=E.open({tracks={['お']={{0,1},{1,0}},['い']={{0,0},{1,1}},['にやり']={{0,.4}},
                ['まばたき']={{0,.1}},['ウィンク右']={{0,.9}},['瞳小']={{0,1}}}})
            assert(E.supported(t) and #t.bindings==5 and t.status:find('瞳小'))
            E.apply(t,0,0)
            local a=t.applied
            assert(a.mouth_a_1==.62 and a.mouth_u_1==.72 and a.grinL==.4 and a.grinR==.4)
            assert(a.lidL==.1 and a.lidR==.9)
            E.apply(t,1,.1)
            assert(t.applied.wideL==.95 and t.applied.wideR==.95 and t.applied.mouth_a_1==.22)
            nodes.lidL={sum={{s='blink.L'},{s='blink.R'}}}
            for _,c in ipairs(channels) do if c.canonical=='lidR' then c.present=false end end
            assert(not E.supported(E.open({tracks={['ウィンク右']={{0,1}}}})))
        """)

    def test_sks_short_name_lease_must_reach_the_profile_slot(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local channel={name='v_aa',canonical='vrc.v_aa',present=true}
            local held,mesh={},{}
            local other
            local api={is_ready=function()return true end,channels=function()return {{name=channel.name}} end,
                get=function(k)if k==other then return .4,'external:other' end end,
                set=function(_,k,w)
                    assert(k~=other)
                    held[k]=w
                    -- SKS accepts a lease even if no expression slot resolves.
                    if k==channel.canonical then mesh[k]=w end
                    return true
                end,
                release=function(_,k)held[k]=nil end}
            ShapeKeySystemAPI=api
            package.loaded['ShapeKeySystem_Core.API']={public=api,state={
                mapping={nodes={['vrc.v_aa']={s='jawOpen'},['vrc.v_e']={s='jawOpen'}}},
                expression={channels={channel}}}}
            local t=E.open({tracks={['あ']={{0,.88},{1,0}},['お']={{0,0},{1,1}}}})
            E.apply(t,0,0)
            assert(mesh['vrc.v_aa']==.88 and not held.v_aa)
            E.apply(t,1,.1)
            assert(mesh['vrc.v_aa']==.62)
            other='v_aa'
            E.apply(t,0,.2)
            assert(not held['vrc.v_aa'] and mesh['vrc.v_aa']==.62)
            other='vrc.v_aa'
            E.apply(t,0,.3)
            assert(not next(held))
            channel.name,channel.canonical='v_e','vrc.v_e'
            E.apply(t,0,2)
            assert(mesh['vrc.v_e']==.88)
        """)

    def test_sks_prefers_active_slots_and_primary_signals_over_lookalikes(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local keys,channels,nodes={},{},{}
            local function key(name,canonical,node)
                keys[#keys+1]={name=name}
                if not canonical then return end
                channels[#channels+1]={name='Face.'..name..'_LOD1',canonical=canonical,present=true}
                nodes[canonical]=node
            end
            key('まばたき') -- shared key disabled by the two individual lids
            key('困る') -- unrelated mesh key with the same spelling as the track
            key('mouth_a_1')
            key('v_aa','vrc.v_aa',{s='jawOpen'})
            key('ウィンク','ウィンク',{mul={{s='lowerLidRaise.L'},{s='mouthCornerUp.L'}}})
            key('wink2','ウィンク２',{s='blink.L'})
            key('wink_r','ｳｨﾝｸ２右',{s='blink.R'})
            key('半目','じと目',{mul={{s='eyeSquint.L'},{sub={{const=1},{s='blink.L'}}}}})
            key('mouthPucker','mouthPucker',{s='funnelTogether'})
            key('LipFunnel','mouthFunnel',{s='funnel'})
            for _,side in ipairs({'L','R'}) do
                key('up'..side,'up'..side,{max={{s='browOuterUp.'..side},{s='browInnerUp.'..side,k=.5}}})
                key('sad'..side,'sad'..side,{s='browInnerUp.'..side})
                key('grin'..side,'grin'..side,{s='smile.'..side})
            end
            local api={is_ready=function()return true end,channels=function()return keys end,
                get=function()end,set=function()return true end}
            ShapeKeySystemAPI=api
            package.loaded['ShapeKeySystem_Core.API']={public=api,state={
                mapping={nodes=nodes},expression={channels=channels}}}
            local t=E.open({tracks={['まばたき']={{0,.2}},['ウィンク']={{0,.9},{1,0}},
                ['ウィンク２']={{0,0},{1,.7}},['ｳｨﾝｸ２右']={{0,0},{1,.8}},['じと目']={{0,.1}},
                ['う']={{0,.45}},['困る']={{0,.5}},['にやり２']={{0,.4}},['にっこり']={{0,.3}},
                ['あ']={{0,.72}}}})
            E.apply(t,0,0)
            local a=t.applied
            assert(#t.bindings==10 and a['ウィンク２']==.9 and a['ｳｨﾝｸ２右']==.2)
            assert(not a['まばたき'] and not a['ウィンク'] and a['じと目']==.1)
            assert(a.mouthFunnel==.45 and not a.mouthPucker)
            assert(a.sadL==.5 and a.sadR==.5 and not a.upL and not a.upR and not a['困る'])
            assert(a['vrc.v_aa']==.72 and not a.mouth_a_1)
            assert(a.grinL==.4 and a.grinR==.4)
            E.apply(t,1,.1)
            assert(t.applied['ウィンク２']==.7 and t.applied['ｳｨﾝｸ２右']==.8)
        """)

    def test_arkit_vowels_open_the_jaw_and_blend_through_transitions(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local keys={{name='jawOpen'},{name='mouthFunnel'},{name='mouthPucker'},
                {name='mouthClose'},{name='mouthPressLeft'},{name='mouthPressRight'},
                {name='mouthStretchLeft'},{name='mouthStretchRight'},{name='eyeBlinkLeft'},{name='eyeBlinkRight'}}
            ShapeKeySystemAPI={is_ready=function()return true end,channels=function()return keys end,
                get=function()end,set=function()return true end,release=function()end}
            local t=E.open({tracks={['う']={{0,.89},{1,1},{2,0},{3,1},{4,0}},
                ['あ']={{0,0},{1,0},{2,1},{3,1},{4,0}},['まばたき']={{0,.7}},
                mouthClose={{0,0},{3,0},{4,.8}}}})
            E.apply(t,0,0)
            local a=t.applied
            assert(a.jawOpen>.4 and a.mouthFunnel>0 and a.mouthPucker>0)
            assert(a.mouthClose==0 and a.mouthPressLeft==0 and a.mouthPressRight==0)
            E.apply(t,1,.1)
            local u=t.applied.jawOpen
            E.apply(t,1.5,.2)
            assert(t.applied.jawOpen==(u+1)/2 and t.applied.eyeBlinkLeft==.7)
            E.apply(t,3,.3)
            assert(t.applied.jawOpen==(u+1)/2 and t.applied.eyeBlinkRight==.7)
            E.apply(t,4,.4)
            assert(t.applied.jawOpen==0 and t.applied.mouthFunnel==0 and t.applied.mouthPucker==0)
            assert(t.applied.mouthClose==.8)
            keys[#keys+1]={name='v_ou'}
            E.apply(t,1,2)
            assert(t.applied.v_ou==1 and t.applied.jawOpen==0 and not t.applied.mouthFunnel)
        """)

    def test_sks_public_api_respects_dedicated_shapes_and_other_owners(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local keys={{name='jawOpen'},{name='vrc.v_oh'},{name='mouthFunnel'},
                {name='eyeBlinkLeft'},{name='eyeBlinkRight'},{name='vrc.Blink'}}
            local released
            ShapeKeySystemAPI={is_ready=function()return true end,channels=function()return keys end,
                get=function(k)if k=='eyeBlinkLeft' then return .6,'external:other' end end,
                set=function(_,k)assert(k~='eyeBlinkLeft');return true end,
                release_all=function(owner)released=owner end}
            local t=E.open({tracks={['お']={{0,.8}},['まばたき']={{0,.7}}}})
            E.apply(t,0,0)
            assert(t.applied['vrc.v_oh']==.8 and not t.applied.jawOpen and not t.applied.mouthFunnel)
            assert(t.applied.eyeBlinkRight==.7 and not t.applied['vrc.Blink'])
            E.restore(t)
            assert(released=='Wilds Dance Studio')
        """)

    def test_concert_uses_the_score_and_keeps_spinning_across_the_loop(self):
        self.lua.execute("""
            local row={}
            Vector3f={new=function(x,y,z)return {x=x,y=y,z=z}end}
            Vector4f={new=function(...)return {...}end}
            Quaternion={new=Vector4f.new}
            sdk={typeof=function(t)return t end}
            package.loaded['WildsDanceStudio.virtual_dancer']={
                prepare_effects=function(_,path,parts)
                    row.model={effects=parts}
                    for i,p in ipairs(parts) do
                        p.renderer,p.params,p.color,p.gain=i,'clock','color','gain'
                        function p:get_address()return self.renderer end
                        function p:call(method,value,key,data)
                            if method:match('^get') then return self end
                            if data then self[key]=data else self[method]=value end
                        end
                    end
                end,
                effect_transforms=function(row)return row.model.effects end,
            }
            local concert=require('WildsDanceStudio.concert')
            local options={music_delay=0,effect_brightness=100}
            local anchor={origin={x=5,y=2,z=1},yaw={w=1,x=0,y=0,z=0}}
            local eye={x=5,y=3,z=6}
            concert.prepare(row,{effect='JadeTowel',start=1,period=8,levels={{1,0,0},{0,0,1}}})
            local parts=row.model.effects
            assert(#parts==60 and parts[1].kind=='ring')
            concert.draw(row,anchor,0,0,options,eye)
            assert(not parts[1].visible and not parts[3].visible and parts[55].visible)
            concert.draw(row,anchor,1,0,options,eye)
            assert(parts[1].clock[3]==1 and parts[30].visible and parts[41].visible)
            local x=parts[3].set_Position.x
            concert.draw(row,anchor,1,1,options,eye)
            assert(parts[1].clock[1]==9 and parts[1].clock[3]==1 and parts[3].set_Position.x~=x)
            concert.draw(row,anchor,3,1,options,eye)
            assert(parts[1].clock[3]==.5 and parts[2].visible)
            eye.z=-4
            concert.draw(row,anchor,3,1,options,eye)
            assert(not parts[2].visible and parts[1].visible)
            options.effect_brightness=0
            concert.draw(row,anchor,3,1,options,eye)
            for _,p in ipairs(parts)do assert(p.set_DrawSelf==false) end

            row.score.lowLamps=true
            options.effect_brightness=100
            concert.prepare(row,row.score)
            parts=row.model.effects
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local function check(t,loops)
                concert.draw(row,anchor,t,loops,options,eye)
                assert(#parts==68 and parts[55].visible and parts[60].visible)
                for i=61,65,4 do
                    local base,lens,beam,core=parts[i],parts[i+1],parts[i+2],parts[i+3]
                    assert(base.visible and core.visible and lens.clock[2]==6 and beam.clock[2]==7)
                    local p=lens.set_Position
                    assert(math.abs(p.x-(i==61 and 5.836 or 4.164))<1e-6)
                    assert(math.abs(p.y-2.064)<1e-6 and math.abs(p.z-1.47)<1e-6)
                    local q=beam.set_Rotation
                    local axis=Q.rotate({w=q[1],x=q[2],y=q[3],z=q[4]}, {x=0,y=beam.set_LocalScale.y,z=0})
                    assert(Q.distance(Q.sub(beam.set_Position,axis),p)<1e-6)
                end
                return parts[63].set_Position
            end
            local a=check(7.03,0)
            local b=check(1,1)
            assert(Q.distance(a,b)>.01 and parts[62].clock[1]==9)
            assert(Q.distance(a,check(7.03,0))<1e-6)
        """)

    def test_music_priority_stays_inside_each_folder(self):
        self.lua.execute('''
            local Library=require('WildsDanceStudio.implementer_library')
            local dir='WildsDanceStudio/Songs/Unity/'
            fs={glob=function()return {dir..'A/motion.json',dir..'B/motion.json',
                dir..'A/music.ogg',dir..'A/music.wav',dir..'B/music.mp3',dir..'B/music.wav',
                dir..'A/effects.json'} end}
            local entries=Library.scan()
            assert(entries[1].music==dir..'A/music.ogg')
            assert(entries[2].music==dir..'B/music.mp3')
            assert(entries[1].effects==dir..'A/effects.json' and not entries[2].effects)
        ''')

    def test_library_filters_are_literal_and_preserve_a_visible_selection(self):
        self.lua.execute('''
            local Library=require('WildsDanceStudio.implementer_library')
            local entries={{source=2,path='a',name='VMD - Dance'},{source=2,path='b',name='VMD - Kawaikute Gomen'},
                {source=3,path='c',name='See Tinh'},{source=3,path='d',name='Up & Down'}}
            local filtered,names,index=Library.filter(entries,2,'vmd','b')
            assert(#filtered==2 and names[index]=='VMD - Kawaikute Gomen')
            filtered,names,index=Library.filter(entries,3,'&','b')
            assert(#filtered==1 and names[index]=='Up & Down')
            assert(#Library.filter(entries,1,'[','b')==0)
        ''')

    def test_imported_camera_looks_at_target_in_body_coordinates(self):
        load=self.lua.eval('function(raw)return Camera.open(raw)[1] end')
        for rotation in ((0,0,0),(.15,.30,.1)):
            raw=struct.pack('<I7f24sIB',0,-3,1,2,0,*rotation,bytes([20,107,20,107])*6,30,0)
            for origin,expected in (((0,0,0),(1,2,0)),((-.25,1,.4),(.75,2,-.4))):
                with self.subTest(rotation=rotation,origin=origin):
                    data={'frames':camera_frames([raw],1,origin)}
                    case=load(self.lua.table_from(data,recursive=True))
                    pos=tuple(case.p[k] for k in 'xyz')
                    q=tuple(case.q[k] for k in 'wxyz')
                    self.assertLess(dist(plus(pos,quat_rotate(q,(0,0,-3))),expected),1e-6)
                    self.assertAlmostEqual(dist(pos,expected),3)

    def test_native_fov_setter_receives_float_even_on_exact_keys_and_restore(self):
        self.lua.execute('''
            local q={w=1,x=0,y=0,z=0}
            local p={x=0,y=0,z=0}
            local fov=45
            local transform={get_address=function()return 1 end}
            function transform:call(name,value)
                if name=='get_Position' then return p end
                if name=='get_Rotation' then return q end
                if name=='set_Position' then p=value end
                if name=='set_Rotation' then q=value end
            end
            local cam={get_address=function()return 2 end}
            function cam:call(name,value)
                if name=='get_GameObject' then return {call=function()return transform end} end
                if name=='get_FOV' then return fov end
                if name=='set_FOV' then assert(math.type(value)=='float');fov=value end
            end
            sdk={get_primary_camera=function()return cam end}
            Vector3f={new=function(x,y,z)return {x=x,y=y,z=z} end}
            Quaternion={new=function(w,x,y,z)return {w=w,x=x,y=y,z=z} end}
            local plan=Camera.bind({frames={{time=0,pos={0,1,3},rot={0,1,0,0},fov=30},
                {time=1,pos={2,1,3},rot={0,1,0,0},fov=1}}},transform)
            Camera.apply(plan,0);assert(fov==30)
            Camera.apply(plan,.25);assert(fov==22.75)
            Camera.apply(plan,1.5);assert(fov==1)
            local F=require('WildsDanceStudio.formation')
            local A=require('WildsDanceStudio.camera_adjust')
            local g=F.layout({{},{},spacing=1},{{rig={}},{rig={}}},plan.anchor,plan.yaw,nil,
                {{x=-1,z=0},{x=1,z=0},first={1,0,0}})
            plan.formation=g
            A.bind(plan,'hunter','sample')
            local function frame(original)
                Camera.apply(plan,0,nil,nil,nil,nil,nil,nil,{original_camera=original})
            end
            frame(false);assert(fov>30)
            frame(true);assert(fov==30 and p.x==-1 and p.z==3)
            A.edit(plan.adjust,'orbit',90)
            for i=1,2 do
                frame(true);assert(math.abs(p.x-3)<1e-5 and math.abs(p.z-1)<1e-5)
            end
            Camera.restore(plan);assert(fov==45)
        ''')

    def test_reconversion_clears_only_our_generated_expression(self):
        header=b'Vocaloid Motion Data 0002'.ljust(30,b'\0')+bytes(20)+struct.pack('<I',0)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            raw=root/'motion.vmd'
            record=struct.pack('<15sIf','あ'.encode('cp932'),1,.5)
            raw.write_bytes(header+struct.pack('<I',1)+record)
            companion=export_expression(raw,root,'test')
            self.assertIn('あ',json.loads(companion.read_bytes())['tracks'])
            raw.write_bytes(header)
            self.assertIsNone(export_expression(raw,root,'test'))
            self.assertFalse(companion.exists())
            user=b'{"tracks":{"sample":[[0,1]]}}'
            companion.write_bytes(user)
            export_expression(raw,root,'test')
            self.assertEqual(companion.read_bytes(),user)
