"""Shared transport, independent stage positions and release through real callbacks."""
from pathlib import Path
import unittest

from lupa.lua54 import LuaRuntime
from tests import test_dancers, test_implementer_player as player, test_monsters, test_virtual_dancer

ROOT=Path(__file__).resolve().parents[1]


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute("""
            package.path=base..';'..package.path
            wds_import={hasDanceStudio=true}
            F=require('WildsDanceStudio.formation')
            Q=require('WildsDanceStudio.body_foot_orientation')
            viewer={call=function(_,method)
                if method=='get_Position' then return {x=5,y=2,z=-4} end
                return {x=0,y=math.sqrt(.5),z=0,w=math.sqrt(.5)}
            end}
        """)

    def test_original_sparse_tracks_ignore_manual_layout_and_keep_camera_reference(self):
        self.lua.execute('''
            local clips={{origin={3,0,0}},{origin={1,0,0}},{origin={1,0,.2}}}
            local cast={{seat=2,track=2,x=8,angle=90},{seat=3,track=3},spacing=2,layout=1}
            assert(not F.opening(clips,cast,1) and not F.opening(clips,cast,3))
            local opening=assert(F.opening(clips,cast,2))
            local g=F.plan(cast,{{rig={}},{rig={}}},viewer,nil,opening)
            assert(g.points[1].x==0 and g.points[1].angle==0 and g.points[2].z==.1)
            assert(g.lens.x==-2 and g.lens.z==-.1)
            cast[2].seat,cast[2].track=5,2
            assert(not F.distinct(cast,3) and not F.opening(clips,cast,2))
        ''')

    def test_base_install_keeps_original_stages_without_local_room_pack(self):
        self.lua.execute("""
            assert(F.preview and #F.stages==14)
            wds_import.hasDanceStudio=false
            package.loaded['WildsDanceStudio.formation']=nil
            local base=require('WildsDanceStudio.formation')
            assert(not base.preview and #base.stages==12)
            for i,name in ipairs(base.stages) do assert(F.stages[i]==name) end
        """)

    def test_preview_framing_preserves_custom_cameras(self):
        self.lua.execute("""
            local scene={name='Dark stage'}
            local key={time=0,pos={0,1.24,4.25},rot={0,1,-.022,0},fov=36}
            local raw={source='unity',frames={key}}
            local plan={studio_height=1,frames={{}}}
            local function radius()
                F.preview.frame(scene,plan,raw)
                local f=plan.frames[1]
                assert(f.fov==32)
                return f.p.z/math.cos(math.rad(6))
            end
            assert(math.abs(radius()-6.05)<.001)
            assert(not plan.studio_height)
            scene.name='Blue preview'
            local plain=radius()
            scene.has_fx=true
            assert(radius()>plain)
            key.pos[3]=8
            assert(math.abs(radius()-8)<.001)
            plan.frames[1]={}
            plan.studio_height=1
            key.rot[3]=-.05
            F.preview.frame(scene,plan,raw)
            assert(not plan.frames[1].p and plan.studio_height==1)
            key.rot[3]=-.022
            raw.frames[2]=key
            F.preview.frame(scene,plan,raw)
            assert(not plan.frames[1].p)
        """)

    def test_all_layouts_have_separate_centred_places_and_turn_with_hunter(self):
        self.lua.execute("""
            for layout=1,#F.layouts do
                for n=2,F.limit do
                    local cast=F.new()
                    cast.layout=layout
                    local actors={{rig={}}}
                    for i=2,n do
                        cast[i]={}
                        actors[i]={rig={monster=true},dancer={},plant={radius=i*.6,height=.6,ratio=2,ground={scale=1.1}}}
                    end
                    local plan=F.plan(cast,actors,viewer)
                    assert(plan.has_hunter and #plan.points==n)
                    local x,z=0,0
                    for i,p in ipairs(plan.points) do
                        x=x+p.origin.x
                        z=z+p.origin.z
                        assert(math.abs(p.origin.x-5-p.z)<1e-6 and math.abs(p.origin.z+4+p.x)<1e-6)
                        for j=1,i-1 do
                            local other=plan.points[j]
                            assert(Q.distance(p.origin,other.origin)>p.r+other.r+.249)
                        end
                    end
                    assert(math.abs(x/n-5)<1e-6 and math.abs(z/n+4)<1e-6)
                end
            end
        """)

    def test_reff_assign_follows_the_clicked_actor_across_scans(self):
        self.lua.execute("""
            imgui={load_font=function()end}
            reff_native={is_visible=function()return true end}
            local methods
            package.loaded['reff.sdk']={register=function(_,plugin)methods=plugin.methods end}
            local D=require('WildsDanceStudio.dancers')
            local v={entries={},errors={},cast=F.new(),status='Ready'}
            v.cast.index=2
            local calls=0
            require('WildsDanceStudio.reff_player').register(function()return v end,function(cmd,r)
                assert(cmd=='dancer' and F.select(v.cast,r))
                calls=calls+1
            end)
            local state,act=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            local function npc(id,distance)
                return {id=id,context=id+10,code='NPC_A',kind='Human NPC',name='Twin',distance=distance}
            end
            D.rows={npc(11,1),npc(22,2)}
            local initial=state({tab='dancers',lang='en',virtual=false})
            local click={tab='dancers',lang='en',virtual=false,cmd='assign',value=initial.people[1].index}
            -- UpdateMotion has replaced the rows but REFF hasn't received a new snapshot.
            D.rows={npc(22,2),npc(11,3)}
            local reply=act(click)
            assert(not reply.warning and calls==1 and v.cast[2].dancer==D.rows[2])
            assert(reply.people[2].index==click.value and reply.people[2].used==2)
            -- A poll can also finish while the click is waiting in the client queue.
            click.value=initial.people[2].index
            D.rows={npc(11,1),npc(22,2)}
            state(click)
            assert(not act(click).warning and calls==2 and v.cast[2].dancer==D.rows[2])
            D.rows={npc(22,2)}
            D.rows[1].reason='Busy'
            assert(act(click).warning=='Busy' and calls==2)
            D.rows={npc(22,2)}
            D.rows[1].context=999
            assert(act(click).warning=='Dancer unavailable' and calls==2)
            D.rows=nil
            assert(act(click).warning=='Dancer unavailable' and calls==2)
        """)

    def test_live_identity_is_exclusive_but_duplicate_models_own_their_resources(self):
        self.lua.execute("""
            local c=F.new()
            c.index=2
            assert(not F.select(c,nil))
            assert(F.select(c,{id=42}))
            c.index=3
            assert(not F.select(c,{id=42}))
            local v={virtual=true,asset={}}
            assert(F.select(c,v))
            c.index=4
            assert(F.select(c,v))
            local a=F.members(c)
            a[3].dancer.model={id=1}
            assert(not a[4].dancer.model and not v.model)
            assert(a[4].dancer.asset==v.asset)
            F.remove(c)
            assert(c.index==4 and #c==3 and not F.slot(c,4))
        """)

    def test_skipped_seats_stay_numbered_when_inserting_and_removing(self):
        self.lua.execute("""
            local c=F.new()
            c.index=6
            assert(F.select(c,{id=42}))
            F.slot(c,6).angle=90
            c.index=3
            assert(F.select(c,{id=43}))
            assert(c[2].seat==3 and c[3].seat==6)
            F.remove(c)
            assert(not F.slot(c,3) and F.occupied(c,{id=42})==6)
            local members=F.members(c)
            assert(#members==2 and members[2].seat==6 and members[2].dancer.angle==90)
        """)

    def test_numbered_openings_follow_track_order_and_rotate_with_stage(self):
        self.lua.execute("""
            local clips={{origin={-1,1,2}},{origin={-1.2,2,2}},{origin={2,1,-2}}}
            local c=F.new()
            c[1].track=3
            c[2]={seat=4,track=1,x=.5,angle=90}
            local opening=assert(F.opening(clips,c))
            local plan=F.plan(c,{{rig={}},{rig={}}},viewer,nil,opening)
            local a,b=plan.points[1],plan.points[2]
            assert(plan.layout=='VMD' and a.x==-1.5 and b.x==2 and a.z==-2 and b.z==2)
            assert(math.abs(b.origin.x-7)<1e-6 and math.abs(b.origin.z+6)<1e-6)
            assert(math.abs(b.yaw.w)<1e-6)
            c[1].track=1
            assert(not F.opening(clips,c))
            c[1].track=2
            assert(not F.opening(clips,c))
        """)

    def test_manual_offsets_use_stage_axes_and_heading_is_independent(self):
        self.lua.execute("""
            local c=F.new()
            c[2]={x=2,z=-1,angle=90}
            c.spacing=1.5
            local plan=F.plan(c,{{rig={}},{rig={}}},viewer)
            local a,b=plan.points[1],plan.points[2]
            assert(math.abs(a.x+2.05*.75)<1e-6 and math.abs(b.x-2-2.05*.75)<1e-6)
            assert(b.origin.x==4 and math.abs(b.yaw.w)<1e-6)
            assert(Q.angle(a.yaw,plan.yaw)<1e-5)
        """)

    def test_slope_is_followed_to_each_slot_and_ape_has_room_above_the_head(self):
        self.lua.execute("""
            local c=F.new();c[2]={}
            local g=F.plan(c,{{rig={}},{rig={monster=true},dancer={},
                plant={family='Primate',height=2,radius=4.3,ratio=2,ground={scale=1}}}},
                viewer,function(p)
                    local y=2+.33*(p.z+4)
                    if y>p.y+.35 then return end
                    return y
                end)
            for _,p in ipairs(g.points) do
                assert(math.abs(p.origin.y-2-.33*(p.origin.z+4))<1e-6)
            end
            assert(g.points[2].h>5.2)
        """)


DUO=r"""
staging=true
local view_call=viewer.call
function viewer:call(k,v)
    if k=='get_Components' then return transform.components end
    return view_call(self,k,v)
end
local get=transform.call
function transform:call(k,v)
    if k=='get_Scale' then return {x=1,y=1,z=1} end
    return get(self,k,v)
end
npc_joints={}
for _,j in ipairs(joints) do
    local copy={}
    for k,v in pairs(j) do copy[k]=v end
    copy.id=j.id+1000
    function copy:call(k,v)
        if k=='get_Parent' then return npc_joints[self.parent] end
        return j.call(self,k,v)
    end
    npc_joints[j.name]=copy
end
local nget=npc.call
function npc:call(k,v)
    if k=='getJointByName' then return npc_joints[v] end
    return nget(self,k,v)
end
local terrain=require('WildsDanceStudio.foot_terrain_probe')
terrain.ground_reader=function()return function(p)return p.x>0 and .12 or -.06 end end
read_player=require('WildsDanceStudio.implementer_player')
function group()
    local actors=select(20,read_player())
    return actors
end
function member(index)
    click('Member '..index)
end
function pair()
    click('Dancers');click('Member 2');click('Choose NPC_A')
    click('Play');tick(.1)
    assert(group() and #group()==2,report or last_error or 'no group')
end
function returned()
    assert(not group() and viewer.draw and motion.value==0 and not fsm.value)
    assert(npc_motion.value==0 and npc.rate==-1)
    assert(joints.COG.p.x==.1 and npc_joints.COG.p.x==.1,report)
end
"""


class DuoPlaybackTests(unittest.TestCase):
    def setUp(self):
        player.PlayerTests.setUp(self)
        self.lua.execute(test_dancers.SCENE+DUO)

    def test_standins_cancel_swap_and_stop_without_holding_npc(self):
        self.lua.execute('''
            local C=require('WildsDanceStudio.playback_controls')
            local D=require('WildsDanceStudio.dancers')
            local B=require('WildsDanceStudio.npc_double')
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=3,name='a',path='a'},{source=3,name='b',path='b'}}end
            local busy={kind='Human NPC',reason='Busy'}
            assert(D.reason(busy,false)=='Busy' and not D.reason(busy,true))
            busy.standin_reason='NPC body not loaded'
            assert(D.reason(busy,true)==busy.standin_reason)
            local created,destroyed,shown=0,0,0
            B.reason=function()end
            B.advance=function(row,seat,viewer,resolve)
                assert(seat==2 and resolve(row.source)==npc)
                created=created+1
                return created>1
            end
            B.resolve=function()return npc end
            B.show=function()shown=shown+1 end
            B.destroy=function(row)assert(row.double);destroyed=destroyed+1 end
            C.global.standins=true
            click('Library');click('Refresh');click('Dancers');member(2);click('Choose NPC_A')
            click('Play');tick(.1)
            assert(created==1 and not group() and not viewer.hidden,last_error)
            click('Stop');tick(.15)
            assert(destroyed==1 and not group())
            click('Play');tick(.2);tick(.25)
            local row=assert(group(),last_error or report)[2].dancer
            assert(row.double and shown>0 and npc.rate==-1 and npc_motion.value==0)
            click('Next');tick(.3);tick(.35)
            assert(group()[1].name=='b' and group()[2].dancer==row and created==2 and destroyed==1)
            click('Stop');tick(.4)
            assert(not group() and destroyed==2 and npc.rate==-1 and npc_motion.value==0)
        ''')

    def test_pose_move_is_camera_relative_render_only_and_temporary(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='pose',path='pose',pose=true}} end
            require('WildsDanceStudio.foot_plant').pose=function()end
            data.frames[2].bones=data.frames[1].bones
            local view={w=math.sqrt(.5),x=0,y=math.sqrt(.5),z=0}
            local cam={call=function(self,k) if k=='get_Rotation' then return view end;return self end}
            sdk.get_primary_camera=function()return cam end
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local function near(x,y,z)
                assert(Q.distance(joints.COG.p,{x=x,y=y,z=z})<.00001,report)
            end
            click('Refresh');click('Play');tick(.1)
            local hip=joints.Hip.p
            click('Pose right')
            -- LockScene may run after the last pose write but before readback.
            callbacks.LockScene()
            assert(group()[1].rig.cog.stage==nil,'Changed the COG target of an already rendered frame')
            tick(.2);near(.1,.2,.29)
            callbacks.UpdateBehavior();near(.1,.2,.3)
            view={w=1,x=0,y=0,z=0}
            click('Pose closer');click('Pose up');tick(.3);tick(35)
            near(.11,.21,.29)
            assert(Q.distance(hip,joints.Hip.p)<.0001 and viewer.pos.x==0 and viewer.pos.z==0)
            click('Reset position');tick(36);near(.1,.2,.3)
            click('Pose right');tick(37);near(.11,.2,.3)
            click('Stop');tick(38);returned()
            click('Play');tick(39);near(.1,.2,.3)
            click('Pose left');tick(40);viewer.pos.x=.25;tick(41)
            returned();assert(report:find('Hunter moved',1,true) and viewer.pos.x==.25)
        """)

    def test_pose_move_preserves_formation_and_accounts_for_actor_scale(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='pose',path='pose',pose=true}} end
            require('WildsDanceStudio.foot_plant').pose=function()end
            data.frames[2].bones=data.frames[1].bones
            npc.scale={x=.8,y=.5,z=1.2}
            click('Refresh');pair()
            local a,b=joints.COG.p,npc_joints.COG.p
            local moved={['##Pose X']=.48,['##Pose Y']=-.05,['##Pose Z']=-.6}
            imgui.slider_float=function(k,v)return moved[k]~=nil,moved[k] or v end
            click('Library');tick(.25)
            local Q=require('WildsDanceStudio.body_foot_orientation')
            assert(Q.distance(joints.COG.p,Q.add(a,{x=.48,y=-.05,z=-.6}))<.00001)
            assert(Q.distance(npc_joints.COG.p,Q.add(b,{x=.6,y=-.1,z=-.5}))<.00001)
            assert(npc.pos.x==3 and npc.pos.z==4 and viewer.pos.x==0)
            moved={}
            click('Reset position');tick(.5)
            assert(Q.distance(joints.COG.p,a)<.00001 and Q.distance(npc_joints.COG.p,b)<.00001)
            click('Pose up');tick(.6);callbacks.reset();returned()
        """)

    def setup_poses(self):
        extra=player.small_clip()
        extra['frames'][0]['bones']['Hip']['wrot']=[1,0,0,0]
        self.lua.globals().extra=self.lua.table_from(extra,recursive=True)
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {
                {source=4,name='Stand',path='A',pose=true},
                {source=4,name='Sit',path='B',pose=true},
                {source=4,name='Missing',path='bad',pose=true},
                {source=3,name='Dance',path='song'}} end
            require('WildsDanceStudio.foot_plant').pose=function()end
            extra.frames[2].bones=extra.frames[1].bones
            data.frames[2].bones=data.frames[1].bones
            json.load_file=function(p)
                if p=='bad' then error('Missing pose') end
                return p=='B' and extra or data
            end
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(_,web)methods=web.methods end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            read_player=require('WildsDanceStudio.implementer_player')
            function edit(cmd,x,key)
                return methods['monkeysama.wds.action']({tab='dancers',cmd=cmd,value=x,key=key,lang='en'})
            end
            click('Dancers');member(5);click('Choose NPC_A')
        """)

    def test_individual_pose_survives_filtered_navigation_and_failed_replacement(self):
        self.setup_poses()
        self.lua.execute("""
            member(1)
            imgui.combo=function(k)return k=='##Seat pose',3 end
            click();imgui.combo=function()return false,1 end
            click('Play');tick(.1)
            local a,b=group()[1],group()[2]
            assert(a.entry.path=='A' and a.pose_entry.path=='B' and b.seat==5)
            assert(a.independent and math.abs(a.pose.Hip.x)>.99 and math.abs(b.pose.Hip.x)<.001)
            local before=a.formation
            assert(edit('seat',2).seat==1 and #edit('remove').seats==2)
            local state=edit('search','Sit')
            assert(#state.poses==3 and #state.rows==1 and state.index==0)
            assert(edit('seat_pose','bad').busy);tick(.2)
            assert(group()[1]==a and edit('seat',1).seats[1].pose=='B')
            edit('seat_pose','');tick(.3)
            assert(group()[1].clip==group()[2].clip and edit('seat',5).index==0)
            edit('seat_pose','A');tick(.4)
            edit('Next');tick(.5)
            a,b=group()[1],group()[2]
            assert(a.formation==before and a.entry.path=='B' and b.pose_entry.path=='A')
            assert(math.abs(a.pose.Hip.x)>.99 and math.abs(b.pose.Hip.x)<.001)
            edit('Stop');tick(.6);returned()
        """)

    def test_live_slot_reposition_combines_with_group_movement_and_resets_separately(self):
        self.setup_poses()
        self.lua.execute("""
            local Q=require('WildsDanceStudio.body_foot_orientation')
            npc.scale={x=.8,y=.5,z=1.2}
            edit('offset',.25,'y');edit('Play');tick(.1)
            local a,b=group()[1],group()[2]
            local plan=a.formation
            local start=a.stage.origin.x
            assert(math.abs(npc_joints.COG.p.y-b.pose_home.y-.5)<1e-5)
            edit('position',.4,'x');tick(.2)
            local hunter=joints.COG.p
            edit('offset',.8,'x');edit('offset',-.6,'z')
            edit('offset',.5,'y');edit('offset',37,'angle');tick(.3)
            assert(Q.distance(hunter,joints.COG.p)<1e-5)
            assert(math.abs(b.stage.origin.x+start-.8)<1e-5 and b.stage.origin.z==-.6)
            assert(math.abs(b.stage.yaw.y-math.sin(math.rad(37)/2))<1e-5)
            assert(math.abs(npc_joints.COG.p.y-b.pose_home.y-1)<1e-5)
            assert(math.abs(npc_joints.COG.p.x-b.pose_home.x-.5)<1e-5)
            local placed=npc_joints.COG.p
            edit('seat_pose','B');tick(.4)
            assert(Q.distance(placed,npc_joints.COG.p)<1e-5 and Q.distance(hunter,joints.COG.p)<1e-5)
            imgui.slider_float=function(k,v)return k=='##Spacing',k=='##Spacing' and 1.5 or v end
            click();tick(.5)
            assert(math.abs(plan.points[1].x-start*1.5)<1e-5)
            assert(math.abs(plan.points[2].x+start*1.5-.8)<1e-5)
            -- Two panel actions may arrive before the next UpdateMotion.
            edit('offset',.3,'z');edit('select',4);tick(.6)
            assert(not group()[1].placement and not plan.points[2].pose_lift)
            assert(group()[2].stage.origin.z==.3)
            edit('select',1);tick(.7)
            assert(group()[2].pose_entry.path=='B' and plan.points[2].pose_lift==.5)
            click('Reset slot');tick(.8)
            assert(math.abs(plan.points[2].x+start*1.5)<1e-5 and plan.points[2].z==0)
            assert(not plan.points[2].pose_lift and group()[2].stage.yaw.y==0)
            assert(npc.pos.x==3 and npc.pos.z==4 and viewer.pos.x==0)
            edit('Stop');tick(.9);returned()
        """)

    def test_empty_lineup_and_restart_from_a_nonfirst_seat(self):
        self.lua.execute("""
            click('Dancers');click('Remove dancer')
            local seen={}
            local button=imgui.button
            imgui.button=function(id) seen[id]=true;return button(id) end
            click(nil)
            for i=1,6 do assert(seen['##Member '..i]) end
            assert(not seen['##Play'] and not seen['##Remove dancer'])
            member(6);click('Back to hunter');click('Play');tick(.1)
            assert(#group()==1 and group()[1].seat==6 and not group()[1].dancer)
            click('Stop');tick(.2);returned()
        """)

    def test_nonconsecutive_seats_use_their_own_tracks(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=2,name='duet',path='1',tracks={{path='1',file='Motion 1'},{path='2',file='Motion 2'}}}} end
            click('Refresh');click('Dancers');member(5);click('Choose NPC_A')
            click('Play');tick(.1)
            assert(#group()==2 and group()[2].seat==5 and group()[2].track==1)
            click('Stop');tick(.2);returned()
        """)

    def test_authored_positions_survive_motion_and_switch_back_to_preset(self):
        self.lua.globals().extra=self.lua.table_from(player.small_clip(),recursive=True)
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {
                {source=2,name='duet',path='1',tracks={{path='1'},{path='2'}}},
                {source=2,name='single',path='1'}} end
            extra.frames[1].bones.Hip.wpos={-3,1,2}
            extra.frames[2].bones.Hip.wpos={3,1,1}
            json.load_file=function(p)return p=='2' and extra or data end
            click('Refresh');pair()
            local function check(x,z)
                local a,b=group()[1],group()[2]
                assert(math.abs(a.stage.origin.x+x)<1e-6 and math.abs(b.stage.origin.x-x)<1e-6)
                assert(a.stage.origin.z==-z and b.stage.origin.z==z)
                assert(a.stage.origin.y==-.06 and b.stage.origin.y==.12)
            end
            check(1.5,1)
            tick(.85)
            local a,b=group()[1],group()[2]
            -- Three quarters into the move, the dancers have crossed.
            assert(math.abs(b.stage.origin.x+b.camera_offset.x-a.stage.origin.x-a.camera_offset.x+.75)<1e-6)
            assert(math.abs(b.stage.origin.z+b.camera_offset.z-a.stage.origin.z-a.camera_offset.z+1)<1e-6)
            click('Next');tick(.9)
            check(1.025,0)
            click('Previous');tick(.95)
            check(1.5,1)
            click('Stop');tick(1);returned()
        """)

    def test_independent_tracks_have_one_clock_but_separate_rotations(self):
        extra=player.small_clip()
        extra['frames'][1]['time']=2
        extra['frames'][1]['bones']['Hip']['wrot']=[1,0,0,0]
        self.lua.globals().extra=self.lua.table_from(extra,recursive=True)
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=2,name='duet',path='1',tracks={{path='1',file='Motion 1'},{path='2',file='Motion 2'}}}} end
            json.load_file=function(p)return p=='1' and data or extra end
            click('Refresh');pair();tick(1.6)
            local a,b=group()[1],group()[2]
            assert(a.time==b.time and a.time>1 and a.last==2)
            assert(a.track==1 and b.track==2 and a.clip~=b.clip)
            assert(math.abs(a.pose.Hip.z)>.99 and math.abs(b.pose.Hip.x)>.8)
            click('Stop');tick(1.7);returned()
        """)

    def test_calibrate_independent_arms_from_one_source_rotation_per_key_and_frame(self):
        self.lua.execute("""
            local clip=require('WildsDanceStudio.implementer_clip')
            local world=clip.world
            local reads=0
            clip.world=function(...)reads=reads+1;return world(...)end
            pair()
            assert(reads==#data.boneList,reads)
            tick(.25);assert(reads==#data.boneList*2,reads)
            local shared={}
            local a,b=group()[1],group()[2]
            local _,p,_,rot=clip.sample(a.clip,.25,a.rig.channels,shared)
            p.x=9;rot.L_UpperArm={x=1,y=0,z=0,w=0}
            local _,second,_,other=clip.sample(b.clip,.25,b.rig.channels,shared)
            assert(second.x==-.25 and other.L_UpperArm.w==1 and rot~=other)
        """)

    def test_hunter_and_npc_share_transport_but_not_motion_or_stage(self):
        self.lua.execute("""
            local controls=require('WildsDanceStudio.playback_controls').global
            local clock=require('WildsDanceStudio.playback_clock')
            local sample=clock.sample
            local ticks=0
            clock.sample=function(...) ticks=ticks+1;return sample(...) end
            controls.loop=true
            pair()
            assert(viewer.draw and motion.value==1 and npc_motion.value==1 and npc.rate==0)
            assert(group()[1].clip==group()[2].clip and group()[1].plant~=group()[2].plant)
            assert(joints.COG.p.x<0 and npc_joints.COG.p.x+npc.pos.x>0)
            assert(math.abs(joints.COG.p.y-.14)<1e-5 and math.abs(npc_joints.COG.p.y-.32)<1e-5,'first frame used the wrong floor')
            callbacks.UpdateBehavior()
            assert(joints.COG.p.x==.1 and npc_joints.COG.p.x==.1)
            tick(.3)
            assert(ticks==2 and group()[1].time==group()[2].time)
            assert(math.abs(joints.COG.p.y-.14)<1e-5 and math.abs(npc_joints.COG.p.y-.32)<1e-5)
            assert(viewer.pos.x==0 and npc.pos.x==3 and npc.pos.z==4)
            click('Pause');tick(.6);tick(.9)
            assert(group()[1].held and math.abs(group()[2].time-.2)<1e-6)
            click('Library');click('+1 frame');tick(1.2)
            assert(group()[1].frame==2 and group()[2].frame==2)
            click('Restart');tick(1.3)
            assert(group()[1].time==0 and group()[2].time==0)
            click('Resume');tick(1.4);tick(2.5);tick(2.6)
            assert(group()[1].loops==1 and group()[1].time==0 and group()[2].time==0)
            controls.loop=false
            tick(3.7);tick(3.8);returned()
            assert(report:find('Completed | Restored') and not controls.npc_at_hunter,report)
        """)

    def test_partial_hold_and_write_failure_return_both_actors(self):
        self.lua.execute("""
            npc_motion.fail_after=true
            click('Dancers');click('Member 2');click('Choose NPC_A');click('Play');tick(.1)
            assert(motion.value==0 and npc.rate==-1 and report:find('Restore pending'),report)
            npc_motion.fail_after=nil
            click('Retry restore');tick(.15);returned()
            npc_joints.Head.fail=true
            click('Play');tick(.2);returned()
            assert(report:find('interrupted write'),report)
            click('Play');tick(.3);assert(group());callbacks.reset();returned()
        """)

    def test_lost_target_between_ground_capture_and_first_pose(self):
        self.lua.execute("""
            click('Dancers');click('Member 2');click('Choose NPC_A')
            click('Play');callbacks.LockScene()
            npc.context.id=84;callbacks.UpdateMotion()
            assert(not group() and #native_writes==0 and writes==0 and npc.rate==-1)
        """)

    def test_team_stops_on_other_actor_speaking_or_session_change(self):
        self.lua.execute("""
            pair()
            talking=true;tick(.25);returned()
            assert(report:find('NPC busy') and report:match('^#2 Dancer | '),report)
            talking=false;click('Play');tick(.3);assert(group())
            online=true;tick(.4);returned()
            assert(report:find('Solo only'),report)
        """)

    def test_switch_song_keeps_the_group_and_rechecks_all_targets_before_writing(self):
        self.lua.execute("""
            fs.glob=function(p)
                if p:find('Songs') then return {'WildsDanceStudio/Songs/Unity/See Tinh/motion.json','WildsDanceStudio/Songs/Unity/Song B/motion.json'} end
                return {}
            end
            require('WildsDanceStudio.return_input').poll=function()return false end
            click('Refresh');pair()
            local before=group()[1].formation
            click('Next');tick(.25)
            assert(group() and #group()==2 and report:find('Song B'),report)
            assert(group()[1].formation==before and npc.rate==0 and motion.value==1 and npc_motion.value==1)
            click('Previous');tick(.4)
            assert(group()[1].formation==before and report:find('See Tinh'),report)
            click('Stop');tick(.5);returned()
            click('Play');tick(.6);assert(group())
            click('Next')
            npc.context.id=98
            npc_joints.COG.p.x=17
            tick(.7)
            assert(not group() and npc_joints.COG.p.x==17 and motion.value==0)
            assert(report:find('Dancer unavailable'),report)
        """)

    def test_reused_member_stops_without_writing_replacement(self):
        self.lua.execute("""
            pair()
            npc.context.id=84
            npc_joints.COG.p.x=17
            tick(.25)
            assert(not group() and motion.value==0 and joints.COG.p.x==.1)
            assert(npc_joints.COG.p.x==17 and report:find('Dancer unavailable'))
        """)

    def test_one_failed_restore_does_not_hold_the_other_dancer(self):
        self.lua.execute("""
            pair()
            npc_joints.COG.block_position=true
            click('Stop');tick(.2)
            assert(motion.value==0 and joints.COG.p.x==.1 and report:find('Restore pending'),report)
            joints.COG.p.x=.8
            npc_joints.COG.block_position=nil
            click('Retry restore');tick(.3)
            assert(joints.COG.p.x==.8 and npc_motion.value==0 and npc.rate==-1 and npc_joints.COG.p.x==.1,report)
        """)

    def test_cancel_add_restores_the_seat_being_edited(self):
        self.lua.execute("""
            click('Dancers');click('Member 2');click('Choose NPC_A')
            member(1);member(6);click('Cancel add')
            click('Solo');click('Play');tick(.1)
            assert(#group()==1 and not group()[1].dancer)
            click('Stop');tick(.2);returned()
        """)

    def test_edit_duplicate_cancel_and_keep_just_the_selected_member(self):
        self.lua.execute("""
            click('Dancers');click('Member 2');click('Choose NPC_A')
            member(3);click('Choose NPC_A');click('Cancel add')
            member(1);click('Solo');click('Play');tick(.1)
            assert(#group()==1 and not group()[1].dancer and npc_motion.value==0)
            click('Stop');tick(.2);returned()
            click('Member 2');click('Choose NPC_A');member(1);click('Remove dancer')
            click('Play');tick(.3)
            assert(#group()==1 and group()[1].dancer.code=='NPC_A' and motion.value==0)
            click('Stop');tick(.4);returned()
        """)


MULTI_MODELS=r"""
objects={}
local scene=sdk.get_native_singleton()
function scene:call(k,name)
    assert(k=='findGameObject(System.String)')
    return objects[name]
end
function sdk.find_type_definition()
    return {get_method=function(_,m)
        return {call=function(_,_,v)
            if m=='create(System.String)' then
                assert(not objects[v])
                objects[v]=create(v)
                local obj=objects[v]
                local root=obj.bones.root
                local call=root.call
                function root:call(key,arg)
                    if key=='get_Position' then return obj.p end
                    return call(self,key,arg)
                end
                return objects[v]
            end
            assert(m=='destroy(via.GameObject)' and objects[v.code]==v and not v.draw)
            destroyed=destroyed+1;objects[v.code]=nil
        end}
    end}
end
first='WDS Virtual Dancer'
second=first..' 2'
function load(count)
    for i=1,count do
        tick(time+.2)
        assert(created==i and requests==i*2,last_error or requests)
        assert(viewer.draw and not group())
        for _,obj in pairs(objects) do assert(not obj.draw) end
        tick(time+.03);tick(time+.03);tick(time+.1)
        assert(requests==i*2 and not group() and viewer.draw,last_error or report)
    end
end
"""


class ModelGroupTests(unittest.TestCase):
    def setUp(self):
        test_virtual_dancer.VirtualDancerTest.setUp(self)
        self.lua.execute(DUO+MULTI_MODELS)

    def test_song_change_keeps_virtual_cast_until_stop(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=3,name='a',path='a'},{source=3,name='b',path='b'}}end
            click('Library');click('Refresh');click('Dancers')
            click('Member 2');pick_model('Em0021')
            click('Play');load(2);tick(time+.05)
            local a,b=objects[first],objects[second]
            click('Next');tick(time+.05);tick(time+.05)
            assert(group() and group()[1].name=='b' and #group()==2,last_error or report)
            assert(not viewer.draw and a==objects[first] and b==objects[second] and a.draw and b.draw)
            assert(created==2 and destroyed==0 and releases==0)
            click('Stop');tick(time+.05);returned()
            assert(not next(objects) and destroyed==2 and releases==4)
        """)

    def test_sequential_models_use_distinct_poses_and_stop_together(self):
        self.lua.execute("""
            click('Member 2');pick_model('Em0021')
            click('Play');load(2);tick(time+.05)
            assert(group() and #group()==2 and not viewer.draw,last_error or report)
            local a,b=objects[first],objects[second]
            assert(a.draw and b.draw and a~=b)
            assert(group()[1].plant~=group()[2].plant)
            assert(a.p.x<b.p.x and a.p.x==group()[1].stage.origin.x and b.p.x==group()[2].stage.origin.x)
            assert(math.abs(a.bones.Hip.pos.x-b.bones.Hip.pos.x)<1e-5)
            tick(time+.2)
            assert(group()[1].time==group()[2].time and group()[1].frame==group()[2].frame)
            click('Pause');tick(time+.1);callbacks.reset()
            assert(viewer.draw and not next(objects) and destroyed==2 and releases==4)
        """)

    def test_stop_while_loading_the_second_mesh_releases_both(self):
        self.lua.execute("""
            click('Member 2');pick_model('Em0021')
            click('Play');load(1);tick(time+.2)
            assert(objects[second] and not objects[second].mesh.set_Material and requests==4)
            click('Stop');tick(time+.2)
            assert(viewer.draw and not next(objects) and destroyed==2 and releases==4 and writes==0)
        """)

    def test_hunter_npc_and_virtual_with_only_the_original_actors_held(self):
        self.lua.execute("""
            click('Member 2');click('Back to hunter')
            member(3);click('Choose NPC_A')
            click('Play');load(1)
            assert(writes==0 and motion.value==0 and npc.rate==-1)
            tick(time+.1)
            assert(group() and #group()==3 and viewer.draw and objects[first].draw,last_error or report)
            assert(npc_motion.value==1 and motion.value==1)
            assert(group()[1].time==group()[2].time and group()[2].time==group()[3].time)
            questState='get_IsQuestResult';tick(time+.2)
            returned()
            assert(not next(objects) and requests==releases and report:find('Quest ended'))
        """)

    def test_second_mesh_failure_leaves_original_viewer_and_frees_first(self):
        self.lua.execute("""
            click('Member 2');pick_model('Em0021')
            click('Play');load(1)
            tick(time+.2);swapped={}
            tick(time+.1)
            assert(not group() and viewer.draw and destroyed==2 and not next(objects) and requests==releases,last_error)
        """)

    def test_full_cast_loads_one_at_a_time_and_recovers_on_scene_load(self):
        self.lua.execute("""
            for i=2,6 do member(i);pick_model('Em0021') end
            click('Play');load(6);tick(time+.05);tick(time+.2)
            assert(group() and #group()==6 and not viewer.draw,last_error or report)
            for _,a in ipairs(group()) do
                assert(a.frame==group()[1].frame and a.time==group()[1].time)
                assert(a.dancer.model and a.render==2)
            end
            loading=true;tick(time+.1)
            assert(viewer.draw and not next(objects) and destroyed==6 and releases==12)
        """)



class GroupCameraTests(unittest.TestCase):
    def test_ring_separates_short_companion_from_nearer_npc_on_bank(self):
        lua=LuaRuntime()
        lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        lua.execute("""
            package.path=base..';'..package.path
            local C=require('WildsDanceStudio.implementer_camera')
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local zero={x=0,y=0,z=0}
            local identity={w=1,x=0,y=0,z=0}
            local g={origin=zero,yaw=identity,layout='Circle',points={},hip_bias=-.8}
            -- Local centres from the hunter, Palico, Erik, gecko and two flying insects.
            for i,p in ipairs({{0,-1.88,-.10,.9,2.05},{1.63,-.94,.274,.523,1.26},
                {1.63,.94,.405,.9,2.05},{0,1.88,.071,.33,.264},
                {-1.63,.94,-.118,.8675,.97},{-1.63,-.94,-.118,.732,1.765}}) do
                g.points[i]={x=p[1],z=p[2],origin={y=p[3]},r=p[4],h=p[5],turn=identity,scale=1,face=i>=4 and 0 or .3}
            end
            for degrees=-90,90,5 do
                local a=math.rad(degrees*.5)
                local key={q={w=math.cos(a),x=0,y=math.sin(a),z=0},fov=43}
                local frame=C.frame_group(g,key,{x=0,y=.77,z=0},16/9)
                local function eye(i)
                    local p=g.points[i]
                    local head={x=p.x,y=p.origin.y+.8*p.h,z=p.z}
                    local v=Q.rotate(Q.inverse(frame.q),Q.sub(head,frame.p))
                    return v.x/-v.z
                end
                assert(math.abs(eye(2)-eye(3))>.13)
                assert(math.abs(g.points[1].center.y-.925)<1e-5)
            end
        """)

    def test_column_keeps_following_dancer_visible_through_front_pan(self):
        lua=LuaRuntime()
        lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        lua.execute("""
            package.path=base..';'..package.path
            local F=require('WildsDanceStudio.formation')
            local C=require('WildsDanceStudio.implementer_camera')
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local viewer={call=function(_,k)return {x=0,y=0,z=0,w=1} end}
            local c=F.new()
            c.layout=2;c[2]={}
            local actors={{rig={}},{rig={}}}
            local group=F.plan(c,actors,viewer)
            local last
            for degrees=-60,60,2 do
                local a=math.rad(degrees*.5)
                local key={q={w=math.cos(a),x=0,y=math.sin(a),z=0},fov=30}
                local frame=C.frame_group(group,key,{x=0,y=0,z=0},16/9)
                local function projected(i)
                    local pt=Q.rotate(Q.inverse(frame.q),Q.sub(group.points[i].center,frame.p))
                    return pt.x/(-pt.z*math.tan(math.rad(frame.fov/2)))
                end
                assert(math.abs(projected(1)-projected(2))>.9, degrees)
                if last then assert(Q.angle(last,frame.q)<2) end
                last=frame.q
            end
        """)

    def test_mixed_sizes_fit_every_frustum_across_azimuths_and_aspects(self):
        lua=LuaRuntime()
        lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        lua.execute("""
            package.path=base..';'..package.path
            local F=require('WildsDanceStudio.formation')
            local C=require('WildsDanceStudio.implementer_camera')
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local viewer={call=function(_,k)return {x=0,y=0,z=0,w=1} end}
            local cast=F.new()
            cast[2]={angle=90,x=.2};cast[3]={angle=-30,z=-1};cast[4]={}
            local actors={{rig={}},{rig={cat=true},dancer={},plant={ratio=.6,ground={height=.45,scale=1}}},
                {rig={monster=true},dancer={},plant={radius=4.8,ratio=2,height=1.7,ground={scale=1}}},
                {rig={monster=true},dancer={},plant={radius=.64,ratio=.24,height=.3,ground={scale=.82}}}}
            for layout=1,4 do
                cast.layout=layout
                local group=F.plan(cast,actors,viewer)
                for _,aspect in ipairs({1,16/9,21/9}) do
                    for angle=0,330,30 do
                        local r=math.rad(angle*.5)
                        local q=Q.mul({w=math.cos(r),x=0,y=math.sin(r),z=0},Q.quat({w=1,x=.14,y=0,z=.18}))
                        local frame=C.frame_group(group,{q=q,fov=20+angle*.2},{x=1.3,y=.2,z=-2.1},aspect)
                        local tan=math.tan(math.rad(frame.fov*.5))
                        for _,p in ipairs(group.points) do
                            for a=0,6.28,.32 do
                                for _,y in ipairs({-.5,.5}) do
                                    local pt=Q.add(p.center,{x=math.cos(a)*p.r,y=y*p.h,z=math.sin(a)*p.r})
                                    local localpt=Q.rotate(Q.inverse(frame.q),Q.sub(pt,frame.p))
                                    assert(localpt.z<0 and math.abs(localpt.y)<-localpt.z*tan*.921)
                                    assert(math.abs(localpt.x)<-localpt.z*tan*aspect*.921)
                                    local bg=Q.rotate(Q.inverse(frame.q),Q.sub(group.backdrop,pt))
                                    assert(bg.z<=1e-6)
                                end
                            end
                        end
                    end
                end
            end
        """)

    def test_single_audio_stream_and_auto_camera_without_camera_file(self):
        player.PlayerTests.setUp(self)
        self.lua.execute(test_dancers.SCENE+DUO+"""
            local config=require('WildsDanceStudio.playback_controls').global
            config.camera=true
            local terrain=require('WildsDanceStudio.foot_terrain_probe')
            terrain.camera_reader=function()end
            local rate={opened=0,updated=0,closed=0}
            wds_audio={
                open=function()rate.opened=rate.opened+1;return 55,1 end,
                update=function(id)assert(id==55);rate.updated=rate.updated+1;return .05*rate.updated,'Playing' end,
                close=function(id)assert(id==55);rate.closed=rate.closed+1 end
            }
            fs.glob=function(path)
                if path:find('Songs',1,true) then return {'WildsDanceStudio/Songs/Unity/See Tinh/motion.json','WildsDanceStudio/Songs/Unity/See Tinh/music.ogg'} end
                return {}
            end
            local cam={p={x=1,y=0,z=2},q={x=0,y=0,z=0,w=1},fov=32,get_address=function()return 80 end}
            function cam:call(k,v)
                if k=='get_GameObject' or k=='get_Transform' then return self end
                if k=='get_FOV' then return self.fov end
                if k=='get_Position' then return self.p end
                if k=='get_Rotation' then return self.q end
                if k=='set_Position' then self.p=v end
                if k=='set_Rotation' then self.q=v end
                if k=='set_FOV' then self.fov=v end
            end
            sdk.get_primary_camera=function()return cam end
            click('Refresh');pair()
            assert(group()[1].camera and not group()[2].camera,report)
            tick(.2)
            assert(rate.opened==1 and rate.updated==2 and rate.closed==0)
            assert(group()[1].time==.1 and group()[2].time==.1)
            assert(cam.fov==50 and cam.p.y>0 and cam.p.z>0,report)
            click('Stop');tick(.3);returned()
            assert(cam.p.x==1 and cam.p.z==2 and cam.fov==32 and rate.closed==1,report)
        """)
