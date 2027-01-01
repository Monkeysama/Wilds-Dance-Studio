"""Run the real autorun callbacks against a hunter with the captured Wilds parent chain."""
import json
import os
from pathlib import Path
import unittest

from lupa.lua54 import LuaRuntime
from tests.test_motion_pause_lease import HARNESS

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'fixtures/MHWS_VMD_Player/rig_profile_candidate_2026-10-02.json'
SONGS = Path(os.getenv('WDS_SONGS', ROOT/'fixtures/Songs'))

def motion_file(name):
    if 'MMD_ANIMATIONS' in os.environ:
        return Path(os.environ['MMD_ANIMATIONS'])/(name+'_bones.json')
    if name=='Halloween Devil':return ROOT/'fixtures/MHWS_VMD_Player/halloween_devil_2026-12-11/library/animation/Halloween Devil_bones.json'
    return SONGS/'VMD'/name/'motion.json'

ENGINE = r"""
callbacks={}; joints={}; time=0; writes=0
os.clock=function() return time end
Quaternion={new=function(w,x,y,z)return {w=w,x=x,y=y,z=z}end}
Vector3f={new=function(x,y,z)return {x=x,y=y,z=z}end}
local function address(self) return self.id end
motion.id=1;fsm.id=2;transform.id=3
motion.get_address=address;fsm.get_address=address;transform.get_address=address
for name,row in pairs(rig.joints) do
    local j={id=10+#joints,get_address=address,name=name,parent=row.parent,
        q=Quaternion.new(.8,.6,0,0),p=Vector3f.new(.1,.2,.3)}
    function j:call(m,arg)
        if m=='get_Name' then return self.name end
        if m=='get_Parent' then return joints[self.parent] end
        if m=='get_LocalRotation' then return self.q end
        if m=='get_LocalPosition' then return self.p end
        if m=='set_LocalRotation' then
            self.q=arg;writes=writes+1
            if self.fail then self.fail=false;error('interrupted write') end
            return
        end
        if m=='set_LocalPosition' then
            assert(name=='Hip' or name=='COG')
            if self.block_position then return false end
            self.p=arg
            return
        end
        error(m)
    end
    joints[#joints+1]=j;joints[name]=j
end
local original=transform.call
function transform:call(m,arg)
    if m=='getJointByName' then return joints[arg] end
    return original(self,m,arg)
end
local player={call=function(self,m)if m=='get_Transform' then return transform end;return self end}
sdk={get_managed_singleton=function()return player end,typeof=function(name)return name end}
re={on_application_entry=function(n,f)callbacks[n]=f end,
    on_pre_application_entry=function(n,f)callbacks[n]=f end,
    on_pre_gui_draw_element=function(f)callbacks.gui=f end,
    on_draw_ui=function(f)callbacks.ui=f end,on_script_reset=function(f)callbacks.reset=f end}
fs={glob=function()return {'WildsDanceStudio/Songs/Unity/See Tinh/motion.json'} end,
    write=function(_,text) report=text end}
json={load_file=function()return data end}
log={info=function()end,error=function(s)last_error=s end}
imgui={collapsing_header=function()return true end,combo=function()return false,1 end,
    text=function(s)status=s end,same_line=function()end,button=function(s)return button==s end,
    push_id=function()end,pop_id=function()end}
local noop=function()end
local draw=setmetatable({add_text=function(_,p,c,text) imgui.text(text) end},{__index=function()return noop end})
Vector2f={new=function(x,y)return {x=x,y=y}end}
imgui.ImGuiStyleVar={}
for _,key in ipairs({'load_font','tree_pop','push_style_var','pop_style_var','push_style_color','pop_style_color',
    'push_font_size','pop_font_size','push_font','pop_font','push_item_width','pop_item_width',
    'set_next_item_width','set_cursor_screen_pos','invisible_button','is_item_active','is_item_hovered'}) do
    imgui[key]=noop
end
imgui.tree_node=function()return true end
imgui.get_cursor_screen_pos=function()return {x=0,y=0}end
imgui.get_mouse=function()return {x=-1,y=-1}end
imgui.is_mouse_down=function()return false end
imgui.calc_text_size=function(s)return {x=7*#s,y=16}end
imgui.calc_item_width=function()return 910 end
imgui.get_window_draw_list=function()return draw end
imgui.input_text=function(_,v)return false,v end
imgui.slider_float=function(_,v)return false,v end
function click(b)button=b and '##'..b;callbacks.ui();button=nil end
function tick(t)
    callbacks.LockScene()
    time=t;callbacks.UpdateMotion()
    if native_constraints then native_constraints() end
    callbacks.UpdateHavok();callbacks.PrepareRendering()
    callbacks.BeginRendering()
end
"""

def small_clip():
    keys = ['Hip','spine_0','spine_1','Head']
    keys += [side+'_'+name for side in ('L','R') for name in
             ('UpperArm','Forearm','Hand','Thigh','Shin','Foot','Toe')]
    def frame(t):
        bones = {key: {'wrot': [0,0,0,1]} for key in keys}
        bones['Hip']['wpos'] = [t,2*t,3*t]
        if t:
            bones['Hip']['wrot'] = [0,0,1,0]
            bones['L_Thigh']['wrot'] = [0,0,-1,0]
            bones['L_Shin']['wrot'] = [0,0,-1,0]
        return dict(time=t,bones=bones)
    return dict(boneList=keys,frames=[frame(0),frame(1)],fps=1,frameCount=2,
                bindMap={key:[0,0,0,1] for key in keys})


class PlayerTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.g=self.lua.globals()
        rig=FIXTURE if FIXTURE.is_file() else ROOT/'tests/rig.json'
        self.g.rig=self.lua.table_from(json.loads(rig.read_bytes()),recursive=True)
        for name,parent in [('Neck_0','Spine_2'),('Head','Neck_0')]:
            self.g.rig.joints[name]=self.lua.table(parent=parent)
        self.g.data=self.lua.table_from(small_clip(),recursive=True)
        self.g.base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute("package.path=base..';'..package.path")
        self.lua.execute(HARNESS+ENGINE)
        self.lua.execute("wds_import={hasDanceStudio=true}; require('WildsDanceStudio.formation'); wds_import=nil")
        self.lua.execute((ROOT/'autorun/WildsDanceStudio.lua').read_bytes())
        self.lua.execute("require('WildsDanceStudio.playback_controls').global.language='en'")

    def restored(self):
        self.assertEqual(self.g.motion.value,0)
        self.assertIs(self.g.fsm.value,False)
        self.assertAlmostEqual(self.g.joints.Hip.p.x,.1)
        self.assertAlmostEqual(self.g.joints.COG.p.y,.2)
        self.lua.execute("for _,j in ipairs(joints) do assert(j.q.w==.8 and j.q.x==.6,j.name) end")

    def test_vmd_refresh_publishes_only_ready_entries_and_reads_one_cache(self):
        self.lua.execute(r'''
            local result,scans,opened=nil,0,0
            wds_import={
                refresh=function() scans=scans+1 end,
                poll=function() return result end
            }
            local choices={}
            local active,notice,seen='All',{},nil
            function imgui.text(s) notice[#notice+1]=s end
            function imgui.combo(label,i,values)
                label=label:gsub('^##','')
                if label=='Source' then return i~=2,2 end
                if label=='Dance' then
                    choices=values;active=values[i]
                    return false,i
                end
                return false,i
            end
            function json.load_file(path)
                assert(path=='WildsDanceStudio/Cache/raw.json',path)
                opened=opened+1
                data.expression={tracks={blink={{0,1}}}}
                return data
            end
            local expr=require('WildsDanceStudio.implementer_expression')
            expr.open=function(raw) seen=raw; return {tracks={}} end
            expr.available=function()return false end
            click(nil)
            click('Refresh')
            assert(scans==1)
            tick(.1)
            result={{name='Test',path='WildsDanceStudio/Cache/raw.json',expression=true,reference='Built-in'},
                    {name='Broken',error='truncated'}}
            tick(.5);click(nil)
            assert(#choices==1 and active:find('Test') and table.concat(notice):find('Broken'))
            click('Play');tick(1)
            assert(opened==1 and seen.tracks.blink and motion.value~=0)
            click('Stop');tick(1.1)
            result={};click('Refresh');tick(2);notice={};click(nil)
            assert(not table.concat(notice):find('Broken'))
        ''')
        self.restored()

    def test_rebuild_on_same_hunter_releases_motion_without_writing_old_pose(self):
        self.lua.execute("""
            local old=transform.call
            local path='BoneSystem/Airi_MK_MODS.fbxskel'
            local count=1
            local holder={get_ResourcePath=function()return path end}
            local go={call=function(_,key,kind)
                if key=='get_Components' then return transform.components end
                if kind=='via.motion.Motion' then return {call=function()return count end} end
                if kind=='via.motion.CustomSkeleton' then return {call=function()return holder end} end
            end}
            function transform:call(m,k)
                if m=='get_GameObject' then return go end
                return old(self,m,k)
            end
            for i=1,2 do
                click('Play');tick(time+.01)
                assert(motion.value~=0)
                local previous=writes
                if i==1 then path='BoneSystem/EkuV2_MK_MODS.fbxskel' else count=count+1 end
                tick(time+.05)
                assert(writes==previous, 'old channels touched after skeleton replacement')
                assert(motion.value==0 and not fsm.value)
                assert(report:find('Skeleton changed'))
            end
        """)

    def test_panel_isolates_ids_in_the_shared_reframework_window(self):
        self.lua.execute(r'''
            local stack,used,player_open={},{},true
            local function item(label)
                local id=table.concat(stack,'/')..'/'..label
                assert(not used[id],'Duplicate ImGui ID for '..label)
                used[id]=true
            end
            imgui.push_id=function(id) stack[#stack+1]=id end
            imgui.pop_id=function() assert(#stack>0);stack[#stack]=nil end
            imgui.tree_node=function(label)
                item(label)
                if label=='Wilds Dance Studio' and player_open then imgui.push_id(label);return true end
                return false
            end
            imgui.tree_pop=imgui.pop_id
            imgui.collapsing_header=function(label) item(label);return false end
            imgui.combo=function(label,selected) item(label);return false,selected end
            imgui.input_text=function(label,value) item(label);return false,value end
            imgui.button=function(label) item(label);return button==label end
            local function draw()
                used={}
                -- REFramework's native Camera header and Script Generated UI share a window.
                -- A CollapsingHeader does not push a new ID scope for the controls below it.
                imgui.collapsing_header('Camera')
                imgui.collapsing_header('Script Generated UI')
                callbacks.ui()
                assert(#stack==0,'Unbalanced player ID scope')
                assert(imgui.collapsing_header('Later panel')==false)
            end
            player_open=false;draw()
            player_open=true;draw()
            button='##Play';draw();button=nil
            draw() -- Pending load does not draw any of the selection widgets.
            tick(0);draw() -- Active playback only draws Stop.
        ''')

    def test_cog_constraints_cannot_move_the_rendered_pose(self):
        g = self.g
        g.click('Play')
        g.tick(0)
        g.time = .5
        g.callbacks.UpdateMotion()
        g.joints.COG.p = g.Vector3f.new(-.058, .2-.4769303, -.101)
        if g.callbacks.UpdateConstraintsEnd:
            g.callbacks.UpdateConstraintsEnd()
        g.callbacks.PrepareRendering()
        g.callbacks.BeginRendering()
        self.assertEqual(tuple(g.joints.COG.p[k] for k in 'xyz'), (.1,.2,.3))
        self.assertAlmostEqual(g.joints.Hip.p.y,1.2)
        g.joints.COG.p = g.Vector3f.new(0,0,0)
        g.joints.COG.block_position = True
        g.click('Stop');g.tick(.6)
        self.assertEqual(g.motion.value,1)
        self.assertIn('Restore pending',g.report)
        g.joints.COG.block_position = False
        g.click('Retry restore');g.tick(.7)
        self.restored()

    def test_background_load_is_shared_with_spectator_and_can_be_cancelled_before_binding(self):
        self.lua.execute("""
            local path='WildsDanceStudio/Cache/2-'..string.rep('a',64)..'.json'
            local reads=0
            wds_import={refresh=function()end,poll=function()return {{name='Sample',path=path}}end,
                read_cache=function(file,dest)
                    assert(file==path)
                    reads=reads+1
                    if reads<4 then return end
                    for k,v in pairs(data) do dest[k]=v end
                    return true
                end}
            json.load_file=function(file)assert(file~=path,'synchronous fallback') end
            fs.glob=function()return {} end
            click('Refresh');tick(.1)
            click('Play');tick(.2);tick(.3)
            assert(motion.value==0 and writes==0 and reads==1)
            click('Stop');tick(.4)
            assert(motion.value==0 and writes==0)
            local view=require('WildsDanceStudio.link_view')
            local roster=require('WildsDanceStudio.link_roster')
            roster.resolve=function()return transform end
            local f={entry={path=path},track=1}
            assert(not view.open({},f))
            tick(.5);tick(.6)
            local v=assert(view.open({},f))
            assert(v.clip.frames==data.frames and reads==4)
            view.close(v)
            click('Play');tick(.7);tick(.8)
            assert(motion.value~=0 and reads==4)
            click('Stop');tick(.9)
        """)
        self.restored()

    def test_hunter_loss_stops_only_the_players_audio_channel(self):
        self.lua.execute(r'''
            fs.glob=function(path)
                if path:find('Songs',1,true) then return {'WildsDanceStudio/Songs/Unity/See Tinh/motion.json','WildsDanceStudio/Songs/Unity/See Tinh/music.ogg'} end
                return {}
            end
            local command,ack,stream
            fs.read=function(path)
                if path:find('audio_backend.txt',1,true) then
                    return 'REFAudio\t1\tclient_mailboxes=1\tclient_protocol=1\tboot_id=test'
                end
                if path:find('command.txt',1,true) then return command end
                if path:find('response.txt',1,true) then return ack end
                if path:find('state.txt',1,true) then return stream end
            end
            local write=fs.write
            fs.write=function(path,value)
                if not path:find('command.txt',1,true) then return write(path,value) end
                assert(path=='REFAudio/clients/wilds_dance_studio/command.txt')
                command=value
                local boot,session,request,action=value:match('^([^\t]+)\t([^\t]+)\t([^\t]+)\t([^\t]+)')
                ack=table.concat({boot,session,request,'0','ok','-'},'\t')
                stream=table.concat({boot,session,'0',action=='load' and 'playing' or 'stopped','0','-'},'\t')
                last_audio_command=action
            end
            click('Refresh');click('Play');tick(0)
            assert(last_audio_command=='load')
            transform.id=999
            tick(.1)
            assert(last_audio_command=='stop')
            assert(report:find('Hunter unavailable or replaced',1,true))
        ''')

    def test_plant_moves_pelvis_without_changing_authored_knee_bends(self):
        self.lua.execute("""
            local Feet=require('WildsDanceStudio.foot_plant')
            local p=Vector3f.new
            local q={w=1,x=0,y=0,z=0}
            local zero=p(0,0,0)
            local function leg(key,depth,forward,weight)
                return {key=key,stand={foot=.1,toe=0},toe=p(0,-.1,.12),
                    track={{weight=weight,dx=0,dz=0}},
                    geometry={Thigh=zero,Knee=p(0,-depth,forward),Shin=zero,Foot=p(0,-depth,-forward)}}
            end
            -- The support leg can be almost straight or deliberately crouched.
            -- The other leg is folded and clear of the floor.
            for _,depth in ipairs({.409,.26}) do
                for _,error in ipairs({-.035,.025}) do
                    local plan={bias=0,originY=2*depth+.1+error,
                        L=leg('L_',depth,math.sqrt(.41^2-depth^2),1),R=leg('R_',.17,.37,0)}
                    local pose={L_Shin=q,R_Shin=q,L_Knee=q,R_Knee=q}
                    local w={Hip=q,L_Thigh=q,L_Knee=q,L_Shin=q,L_Foot=q,
                        R_Thigh=q,R_Knee=q,R_Shin=q,R_Foot=q}
                    local offset=p(0,0,0)
                    Feet.apply(plan,pose,offset,w,1,0)
                    assert(math.abs(offset.y+error)<.00001)
                    assert(pose.L_Knee==q and pose.R_Knee==q)
                end
            end
        """)

    def test_rider_follows_support_normal_and_releases_on_jump(self):
        self.lua.execute("""
            local Feet=require('WildsDanceStudio.foot_plant')
            local p=Vector3f.new
            local zero=p(0,0,0)
            local q={w=1,x=0,y=0,z=0}
            local w={Hip=q}
            local plan={originY=1.2,ride={hip=1,planes={
                {0,1,0,.3,1},{0,1,0,.5,1},{1,0,0,.4,1},{0,1,0,0,0}}}}
            for _,s in ipairs({'L','R'}) do
                local key=s..'_'
                plan[s]={key=key,stand={foot=.1,toe=.05},toe=p(0,-.05,.1),
                    geometry={Thigh=zero,Knee=zero,Shin=zero,Foot=p(0,-.9,0)}}
                for _,k in ipairs({'Thigh','Knee','Shin','Foot'}) do w[key..k]=q end
            end
            local function sample(i,f)
                local delta=p(0,0,0)
                Feet.apply(plan,{},delta,w,i,f)
                return delta
            end
            assert(math.abs(sample(1,.5).y-.2)<1e-6)
            assert(math.abs(sample(3,0).x-.5)<1e-6)
            assert(math.abs(sample(4,0).y+.2)<1e-6)
            assert(math.abs(sample(1,.5).y-.2)<1e-6)
            plan.ride.planes=nil
            assert(math.abs(sample(1,0).y+.2)<1e-6)
        """)

    def test_adjacent_foot_holds_and_fast_release(self):
        self.lua.execute("""
            local feet=require('WildsDanceStudio.foot_plant')
            local track={}
            for i,x in ipairs({0,.005,.010,.015,.020,.025,.030,.038,.043,.048,.053,.058,.063,.068,.12,.18}) do
                local p=Vector3f.new(x,0,0)
                track[i]={ankle=p,goal=p,weight=1,dx=0,dz=0}
            end
            feet.anchors(track,30)
            local function x(i)return track[i].ankle.x+track[i].dx end
            assert(math.abs(x(4)-x(5))<.001)
            assert(math.abs(x(8)-x(7))<.020,'jump between adjacent holds')
            assert(x(15)-x(14)>.040,'departing foot pulled back to the old anchor')
        """)

    def test_horizontal_leg_does_not_snap_the_pelvis_when_crossing_hip_height(self):
        self.lua.execute("""
            local feet=require('WildsDanceStudio.foot_plant')
            local p=Vector3f.new
            local q={w=1,x=0,y=0,z=0}
            local function sample(y)
                local plan={bias=0,originY=.1}
                local w,pose={Hip=q},{}
                for _,side in ipairs({'L','R'}) do
                    local key=side..'_'
                    plan[side]={key=key,stand={foot=.1,toe=0},toe=p(0,-.1,.12),
                        track={{weight=1,dx=0,dz=-.005}},
                        geometry={Thigh=p(0,0,0),Knee=p(0,.1,.4),Shin=p(0,0,0),Foot=p(0,y-.1,.4)}}
                    for _,bone in ipairs({'Thigh','Knee','Shin','Foot'}) do
                        pose[key..bone],w[key..bone]=q,q
                    end
                end
                local offset=p(0,0,0)
                feet.apply(plan,pose,offset,w,1,0)
                return offset.y
            end
            assert(math.abs(sample(.001)-sample(-.001))<.002)
        """)

    def test_stance_corrects_clearance_and_drift_but_releases_a_lift(self):
        self.lua.execute("""
            local feet=require('WildsDanceStudio.foot_plant')
            local p=Vector3f.new
            local geo={L={Thigh=p(.1,-.05,0),Knee=p(0,-.4,.1),Shin=p(0,0,0),
                Foot=p(0,-.4,-.1),Instep=p(0,-.05,.1),Toe=p(0,-.05,.05)}}
            geo.R=geo.L
            local stand={L={foot=.1,toe=0},R={foot=.1,toe=0}}
            local keys={'Hip','L_Thigh','L_Knee','L_Shin','L_Foot','R_Thigh','R_Knee','R_Shin','R_Foot'}
            local frames,channels,bind={},{},{}
            for _,key in ipairs(keys)do
                bind[key]={0,0,0,1};channels[#channels+1]={key=key,name=key}
            end
            for i=0,30 do
                local bones={}
                for _,key in ipairs(keys)do bones[key]={wrot=bind[key]} end
                bones.Hip.wpos={-.001*math.min(i,20), math.max(i-20,0)*.02,0}
                for _,s in ipairs({'L','R'})do bones[s..'_Foot'].ik={0,bones.Hip.wpos[2],0} end
                frames[i+1]={time=i/30,bones=bones}
            end
            local Clip=require('WildsDanceStudio.implementer_clip')
            local clip=Clip.open({frames=frames,frameCount=#frames,fps=30,bindMap=bind,boneList=keys})
            local plan=feet.prepare(clip,geo,stand,1.08)
            local function ankle(i)
                local Q=require('WildsDanceStudio.body_foot_orientation')
                local pose,offset,frame,world,f=Clip.sample(clip,i/30,channels)
                feet.apply(plan,pose,offset,world,frame,f)
                local thigh=pose.L_Thigh
                local knee=Q.mul(thigh,pose.L_Knee)
                local a=Q.add(Q.add(geo.L.Thigh,offset),Q.rotate(thigh,geo.L.Knee))
                local ankle=Q.add(a,Q.rotate(knee,geo.L.Foot))
                assert(Q.angle(Q.mul(knee,pose.L_Foot),world.L_Foot)<.01)
                return ankle
            end
            local a,b=ankle(5),ankle(12.5)
            assert(math.abs(a.y+1.08-.1)<.001)
            assert(math.abs(a.x-b.x)<.001)
            assert(ankle(30).y-a.y>.15)
            -- Two planted intervals separated by one travelling sample.
            for i,frame in ipairs(frames) do
                local x=i<=10 and 0 or i==11 and .015 or .03
                frame.bones.Hip.wpos={-x,0,0}
                frame.bones.L_Foot.ik={x,0,0}
            end
            plan=feet.prepare(clip,geo,stand,1.08)
            assert(math.abs(ankle(9).x-ankle(8).x)<.001,'next step moved the planted ankle early')
            assert(math.abs(ankle(10).x-.115)<.001,'uneven transfer between anchors')
            assert(math.abs(ankle(11).x-ankle(12).x)<.001)
            -- Without IK handles, soften a one-frame reversal in a steady slide.
            for i,frame in ipairs(frames) do
                frame.bones.Hip.wpos={-((i-1)*.012+(i==11 and .024 or 0)),0,0}
                frame.bones.L_Foot.ik=nil
                frame.bones.R_Foot.ik=nil
            end
            plan=feet.prepare(clip,geo,stand,1.08)
            local peak=ankle(10).x
            assert(math.abs(ankle(6).x-.172)<.001,'changed a uniform slide')
            assert(peak>.220 and peak<.238,'missed the reversal or erased the step')
            assert(math.abs(ankle(10).x-peak)<.00001,'seeking changed the correction')
        """)

    def test_thigh_helpers_receive_short_local_rotation_and_restore_original_sign(self):
        g=self.g
        self.lua.execute("""
            -- Both thighs have the same world rotation with opposite signs.
            -- The Hip sign determines which one needs flipping in local space.
            for _,frame in ipairs(data.frames) do
                frame.bones.Hip.wrot={0,0,0,-1}
                frame.bones.L_Thigh.wrot={.1,.2,.3,-math.sqrt(.86)}
                frame.bones.R_Thigh.wrot={-.1,-.2,-.3,math.sqrt(.86)}
            end
            joints.R_Thigh.q=Quaternion.new(-.8,-.6,0,0)
            function native_constraints()
                for _,j in ipairs({joints.L_Thigh,joints.R_Thigh}) do
                    assert(j.q.w>0,j.name..' would drive the long twist')
                end
            end
        """)
        g.click('Play');g.tick(10);g.tick(10.5)
        for joint in (g.joints.L_Thigh,g.joints.R_Thigh):
            for key,value in dict(w=.86**.5,x=-.1,y=.2,z=.3).items():
                self.assertAlmostEqual(joint.q[key],value)
        g.callbacks.reset()
        self.assertEqual((g.joints.R_Thigh.q.w,g.joints.R_Thigh.q.x),(-.8,-.6))

    def test_sampling_and_natural_end(self):
        g=self.g
        g.click('Play');g.tick(10);g.tick(10.5)
        self.assertEqual(g.motion.value,1,g.last_error)
        self.assertAlmostEqual(g.joints.Hip.p.x,-.4)
        self.assertAlmostEqual(g.joints.Hip.q.z,-2**-.5)
        self.assertAlmostEqual(g.joints.L_Knee.q.w,1)
        self.assertAlmostEqual(g.joints.L_Shin.q.z,0)
        g.tick(11.2);self.assertAlmostEqual(g.joints.Hip.p.y,2.2)
        g.tick(11.3);self.restored()
        self.assertIn('Completed | Restored',g.report)

    def test_return_waits_for_live_terrain_phase_and_can_be_interrupted(self):
        g=self.g
        self.lua.execute("""
            local rig=require('WildsDanceStudio.implementer_rig')
            local feet=require('WildsDanceStudio.foot_plant')
            local walk=require('WildsDanceStudio.return_walk')
            local input=require('WildsDanceStudio.return_input')
            local position=Vector3f.new(0,0,0)
            local old=transform.call
            function transform:call(method,arg)
                if method=='get_Position' then return position end
                return old(self,method,arg)
            end
            rig.measure_ground=function()return {id=transform.id,geometry={}} end
            feet.prepare=function(clip,geometry,ground)return {ground=ground,bias=0} end
            feet.apply=function()end
            local prepared=0
            rig.return_model=function()return {actor=position} end
            walk.prepare=function(model)
                prepared=prepared+1
                return {model=model,duration=.5,steps={true}}
            end
            walk.sample=function(plan,elapsed)
                if fail_walk then return nil,'test terrain changed' end
                local pose={}
                for _,j in ipairs(joints) do pose[j.name]=j.q end
                return pose,joints.Hip.p,1,'L'
            end
            input.poll=function()return intent or false end
            function game_tick(t)
                time=t
                callbacks.UpdateMotion()
                callbacks.PrepareRendering()
                callbacks.LockScene()
                callbacks.BeginRendering()
            end
            function end_dance()
                local before=prepared
                click('Play');game_tick(0);game_tick(1);game_tick(2)
                assert(prepared==before,'walk planned before the endpoint was rendered')
                assert(joints.Hip.p.y==2.2,'source endpoint missing')
            end
            function prep_count()return prepared end
        """)
        g.end_dance()
        g.intent='Move'
        g.game_tick(2.016)
        self.restored()
        self.assertEqual(g.prep_count(),0)
        self.assertIn('Return interrupted (Move) | Restored',g.report)
        g.intent=None
        g.end_dance()
        g.game_tick(2.016)
        self.assertEqual(g.motion.value,1)
        self.assertEqual(g.prep_count(),1)
        g.game_tick(2.032)
        self.assertIn('Returning',g.report)
        g.click('Stop');g.game_tick(2.048)
        self.restored()
        self.assertIn('Return stopped | Restored',g.report)
        g.click('Play');g.game_tick(3);g.game_tick(3.016)
        g.click('Stop');g.game_tick(3.032)
        self.restored()
        self.assertIn('Stopped | Restored',g.report)
        g.end_dance();g.game_tick(2.016);g.game_tick(2.032)
        g.callbacks.reset()
        self.restored()
        self.assertIn('Reset | Restored',g.report)
        g.end_dance();g.game_tick(2.016);g.game_tick(2.032)
        g.fail_walk=True
        g.game_tick(2.048)
        self.restored()
        self.assertIn('Return interrupted (test terrain changed) | Restored',g.report)
        g.fail_walk=False
        g.end_dance();g.game_tick(2.016);g.game_tick(2.032)
        applied=g.writes
        g.transform.id=4
        g.game_tick(2.048)
        self.assertEqual(g.writes,applied)
        self.assertIn('Hunter unavailable or replaced',g.report)

    def test_handoff_restarts_the_cog_ik_after_native_motion_resumes(self):
        g=self.g
        self.lua.execute("""
            restarts=0
            local leg={}
            function leg:call(method)
                if method=='get_Enabled' or method=='get_EnableGroundAdjust' then return true end
                if method=='get_CenterJointNameHash' then return 42 end
                assert(method=='restart',method)
                assert(motion.value==0 and joints.COG.p.y==.2,'pose and Motion still owned')
                stale_ik=false
                restarts=restarts+1
            end
            local joint_call=joints.COG.call
            function joints.COG:call(method,value)
                if method=='get_NameHash' then return 42 end
                return joint_call(self,method,value)
            end
            local transform_call=transform.call
            function transform:call(method,value)
                local result=transform_call(self,method,value)
                if method=='get_GameObject' then
                    local object_call=result.call
                    function result:call(name,kind)
                        if name=='getComponent(System.Type)' and kind=='via.motion.IkLeg2' then return leg end
                        return object_call(self,name)
                    end
                end
                return result
            end
            function native_constraints()
                if motion.value==0 and stale_ik then joints.COG.p=Vector3f.new(.1,-.3,.3) end
            end
        """)
        for natural in (False,True):
            with self.subTest(natural=natural):
                g.click('Play');g.tick(10);g.tick(10.5)
                if natural:
                    g.tick(11)
                    self.assertAlmostEqual(g.joints.Hip.p.y,2.2)
                else:
                    g.click('Stop')
                g.stale_ik=True
                g.tick(11.1)
                self.restored()
                self.assertIn('Completed | Restored' if natural else 'Stopped | Restored',g.report)
        self.assertEqual(g.restarts,2)

    def test_live_skeleton_and_ground_probes_reach_player(self):
        self.lua.execute("""
            local old=transform.call
            function transform:call(m,arg)
                if m=='get_Position' then return Vector3f.new(0,0,0) end
                return old(self,m,arg)
            end
            for _,j in ipairs(joints) do
                local old=j.call
                local p=rig.joints[j.name].base_position
                if p and j.name~='COG' and j.name~='Hip' then
                    j.p=Vector3f.new(p[1],p[2],p[3])
                end
                function j:call(m,arg)
                    if m=='get_Position' then
                        return Vector3f.new(0,self.name:match('Foot$') and .16 or .02,0)
                    end
                    return old(self,m,arg)
                end
            end
            local terrain=require('WildsDanceStudio.foot_terrain_probe')
            terrain.ground_reader=function()return function()return 0 end end
            click('Play');tick(0)
            assert(report:find('Grounding on'),report)
            click('Stop');tick(.5)
        """)
        self.restored()

    def test_loading_stops_active_pose_and_blocks_new_ownership(self):
        self.lua.execute("""
            local old=sdk.get_managed_singleton
            local loading=false
            sdk.get_managed_singleton=function(name)
                if name=='app.GameFlowManager' then
                    return {call=function(_,n)assert(n=='get_Loading');return loading end}
                end
                return old(name)
            end
            click('Play');tick(0)
            assert(motion.value==1)
            loading=true;tick(.1)
            assert(report:find('Scene loading') and motion.value==0)
            local previous=writes
            click('Play');tick(.2)
            assert(writes==previous and motion.value==0)
        """)
        self.restored()

    def test_cancel_reset_and_partial_write(self):
        g=self.g
        for action in ('Stop','Reset','Failure'):
            if action=='Failure':g.joints.L_Shin.fail=True
            g.click('Play');g.tick(0)
            if action=='Stop':g.click('Stop');g.tick(.1)
            if action=='Reset':g.callbacks.reset()
            self.restored()
            if action=='Failure':self.assertIn('interrupted write',g.report)

    def test_invalid_clip_and_missing_hip_do_not_pause(self):
        g=self.g
        g.data.frameCount=7;g.click('Play');g.tick(0)
        self.assertIn('frame count',g.last_error)
        g.data.frameCount=2;g.joints.Hip=None;g.click('Play');g.tick(1)
        self.assertIn('Hip',g.last_error)
        self.assertEqual(len(g.native_writes),0)
        self.assertEqual(g.writes,0)

    @unittest.skipUnless(motion_file('Halloween Devil').is_file(),'Local Unity reference required')
    def test_real_unity_at_different_rates(self):
        g=self.g
        data=json.loads(motion_file('Halloween Devil').read_bytes())
        g.data=self.lua.table_from(data,recursive=True)
        for hz in (30,60,120):
            g.click('Play')
            self.lua.execute(f'for i=0,{hz*10} do tick(i/{hz}) end')
            sample=data['frames'][300]['bones']['Hip']['wpos']
            self.assertAlmostEqual(g.joints.Hip.p.x,.1-sample[0]+data['frames'][0]['bones']['Hip']['wpos'][0],places=5)
            self.lua.execute(f'for i={hz*10+1},{hz*20} do tick(i/{hz}) end')
            self.assertIn('Time 19.133 / 19.133 s',g.report)
            self.assertIn('Source 575 / 575',g.report)
            self.assertIn('Completed | Restored',g.report)
            self.restored()
