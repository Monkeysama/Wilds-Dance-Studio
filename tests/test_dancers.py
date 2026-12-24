"""NPC discovery, target ownership and recovery via the production playback callbacks."""
import unittest
from tests import test_implementer_player as player

SCENE = r"""
local Rig=require('WildsDanceStudio.implementer_rig')
local D=require('WildsDanceStudio.dancers')
local Feet=require('WildsDanceStudio.foot_plant')
local hunter_call=transform.call
viewer={draw=true,pos={x=0,y=0,z=0}}
function viewer:call(k,v)
    if k=='get_DrawSelf' then return self.draw end
    if k=='set_DrawSelf' then self.draw=v end
end
function transform:call(k,arg)
    if k=='get_Position' then return viewer.pos end
    if k=='get_Rotation' then return {w=1,x=0,y=0,z=0} end
    if k=='get_GameObject' and staging then return viewer end
    return hunter_call(self,k,arg)
end
local lookup=sdk.get_managed_singleton
local function addr(self)return self.id end
npc_motion=component('via.motion.Motion',0)
npc_motion.get_address=addr;npc_motion.id=71
npc=node({npc_motion})
npc.id=77;npc.get_address=addr
npc.pos={x=3,y=0,z=4};npc.rate=-1
npc.context={id=83,get_address=addr}
function npc.context:call(k)
    if k=='get_IsTalkingPl' then return talking end
    if k=='get_DialogueInfo' then return self end
end
local actor=npc.call
function npc:call(k,v)
    if k=='get_Name' then return 'NPC_A' end
    if k=='get_GameObject' or k=='get_Transform' then return self end
    if k=='get_Valid' or k=='get_DrawSelf' or k=='get_UpdateSelf' then return true end
    if k=='get_Components' then return self.components end
    if k=='get_TimeScale' then return self.rate end
    if k=='set_TimeScale' then self.rate=v;return end
    if k=='get_Position' then return self.pos end
    if k=='get_Scale' then return self.scale or {x=1,y=1,z=1} end
    if k=='get_Rotation' then return {w=1,x=0,y=0,z=0} end
    if k=='getJointByName' then return joints[v] end
    return actor(self,k,v)
end
local info={}
function info:call(k)
    if k=='get_CharacterValid' then return not lost end
    if k=='get_Object' then return npc end
    if k=='get_ContextHolder' then return self end
    if k=='get_Npc' then return npc.context end
end
local list={get_size=function()return 90 end,get_element=function(_,i) if i==31 then return info end end}
local nm={get_field=function(_,k)if k=='_NpcList' then return list end end}
local net={}
local lobby={}
function lobby:call(k)
    if k=='get_GetSession' and offline then return nil end
    return net:call(k)
end
function net:call(k)
    if k=='get_LobbySession' then return lobby end
    if k=='get_IsCreateSession' then return creating==true end
    if k=='isVisualLobbyScene_Online' then return online_lobby==true end
    if k=='get_Join' then return online==true end
    if k=='get_P2pConnectNum' then return peers or 0 end
    if k=='isSoloOnline' then return not offline end
    if k=='get_IsEnableConnectSession' then return true end
    if k=='isJoinSession' then return joined==true end
    return self
end
sdk.get_managed_singleton=function(k)
    if k=='app.NpcManager' then return nm end
    if k=='app.NetworkManager' then return net end
    return lookup(k)
end
-- Geometry and feet are tested separately. Only the selected actor should be sampled.
Rig.measure_ground=function(x) measured=x.id;return {id=x.id,L={},R={}} end
Feet.prepare=function(_,_,ground,origin)return {bias=0,ground=ground,originY=origin}end
Feet.apply=function()end
selected={id=77,context=83,name='Dancer',slot=31,kind='Human NPC',code='NPC_A',distance=5}
D.rows={selected}
D.scan=function()return D.rows end
function pick_model(match)
    local combo=imgui.combo
    local found=false
    imgui.combo=function(id,index,labels)
        if id=='##Catalog' then
            for i,label in ipairs(labels) do
                if label:find(match,1,true) then found=true;return true,i end
            end
        end
        return combo(id,index,labels)
    end
    click(nil)
    imgui.combo=combo
    assert(found,match)
end
function select_npc()
    click('Dancers');click('Choose NPC_A')
end
function start_npc()
    select_npc();click('Play');tick(.1)
end
"""

class DancerTests(unittest.TestCase):
    def setUp(self):
        player.PlayerTests.setUp(self)
        self.lua.execute(SCENE)

    def test_outfit_refresh_only_visits_enabled_actor_clothing(self):
        self.lua.execute('''
            local outfit=require('WildsDanceStudio.outfit')
            local counts={}
            sdk.typeof=function(t)return t end
            local function node(name,enabled,valid,child,next_part)
                local x={}
                function x:call(k,t)
                    if k=='get_GameObject' then return self end
                    if k=='get_Child' then return child end
                    if k=='get_Next' then return next_part end
                    if k=='get_Name' then return name end
                    if k=='get_UpdateSelf' then return true end
                    if k=='getComponent(System.Type)' then
                        assert(t=='via.motion.JointConstraints' or t=='app.SkirtBatchProcessing')
                        return {call=function(_,method)
                            if method=='get_Enabled' then return enabled end
                            if method=='isValidJoint()' then return valid end
                            assert(method=='update()')
                            counts[name]=(counts[name] or 0)+1
                        end}
                    end
                end
                return x
            end
            local gear=node('ch03_arm',true,true,node('ch04_skirt',true,false),
                node('ch03_off',false,true,nil,node('weapon',true,true)))
            local actor=node('root',true,true,gear)
            outfit({rig={}},actor)
            assert(counts.ch03_arm==1 and not counts.root and not counts.ch04_skirt)
            outfit({rig={},dancer={}},actor)
            assert(counts.root==2 and counts.ch03_arm==3 and counts.ch04_skirt==1)
            assert(not counts.weapon and not counts.ch03_off)
        ''')

    def test_only_nearby_is_paged_and_catalog_has_independent_search(self):
        self.lua.execute("""
            local D=require('WildsDanceStudio.dancers')
            for i=2,6 do
                D.rows[i]={id=80+i,kind='Human NPC',name='NPC_A'..i,code='NPC_A'..i,distance=i}
            end
            local seen,inputs={},{}
            imgui.input_text=function(id,q)
                assert(not inputs[id])
                inputs[id]=q
                if id=='##Nearby search' and q=='' then return true,'NPC_A' end
                return false,q
            end
            imgui.button=function(id) seen[id]=true;return id==button end
            imgui.combo=function(id,i,labels) seen[id]=labels;return false,i end
            click('Dancers')
            for _,width in ipairs({910,380}) do
                imgui.calc_item_width=function()return width end
                inputs={};seen={};click('Next page')
                assert(seen['##Choose NPC_A'] and not seen['##Choose NPC_A6'])
                inputs={};seen={};click(nil)
                assert(inputs['##Nearby search']=='NPC_A' and inputs['##Model search']=='')
                assert(seen['##Catalog'][8]:find('Em0021') and seen['##Catalog'][152]:find('Em0022'))
                assert(seen['##Radius'] and not seen['##Summon Congalala'])
                assert(seen['##Page'] and seen['##Previous page'] and seen['##Choose NPC_A6'])
                assert(not seen['##Model Page'] and not seen['##Model Next page'])
                inputs={};click('Previous page')
            end
        """)

    def test_nearby_selection_follows_actor_on_refresh_and_blocks_busy_rows(self):
        self.lua.execute("""
            select_npc()
            local D=require('WildsDanceStudio.dancers')
            table.insert(D.rows,1,{id=78,kind='Human NPC',name='Busy',code='NPC_B',distance=3,reason='Busy'})
            local seen={}
            imgui.button=function(id) seen[id]=true;return false end
            click(nil)
            assert(seen['##Back to hunter'] and not seen['##Choose NPC_A'] and not seen['##Choose NPC_B'])
        """)

    def test_hand_props_only_restore_visible_original_objects(self):
        self.lua.execute("""
            local function part(id,name,parent,draw)
                local p=node({})
                p.parent=parent
                p.get_address= function()return id end
                local orig=p.call
                function p:call(method,v)
                    if method=='get_GameObject' then return self end
                    if method=='get_Components' then return self.components end
                    if method=='get_Name' then return name end
                    if method=='get_ParentJoint' then return self.parent end
                    if method=='get_DrawSelf' then return draw end
                    if method=='set_DrawSelf' then draw=v;return end
                    return orig(self,method)
                end
                return p
            end
            local hand=part(88,'Acc120_201','R_Wep',true)
            local goggles=part(89,'Acc120_200','Head',true)
            local off=part(90,'Acc120_002','L_Wep',false)
            local body=part(91,'ch04_004_0000','',true)
            local late=part(93,'Acc120_002','',true)
            npc.child=hand;hand.next=goggles;goggles.next=off;off.next=body;body.next=late
            start_npc()
            assert(npc.rate==0 and not hand:call('get_DrawSelf'),report)
            assert(goggles:call('get_DrawSelf') and body:call('get_DrawSelf'))
            late.parent='L_Wep';tick(.12)
            assert(not late:call('get_DrawSelf'))
            callbacks.reset()
            assert(hand:call('get_DrawSelf') and late:call('get_DrawSelf') and not off:call('get_DrawSelf'))
            click('Play');tick(.2)
            npc.child=part(92,'Acc120_201','R_Wep',false)
            click('Stop');tick(.3)
            assert(not npc.child:call('get_DrawSelf'))
        """)

    def test_turn_dancer_and_camera_together_in_place_and_at_hunter(self):
        self.lua.execute("""
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local D=require('WildsDanceStudio.dancers')
            for _,relocate in ipairs({false,true}) do
                staging=true
                selected.angle=90
                local s={dancer=selected,options={npc_at_hunter=relocate},plant={ground={}},
                    rig={cog={position={x=0,y=.9,z=0}},hip={x=0,y=0,z=0}}}
                D.hold(s,npc,npc.context)
                local front=Q.rotate(s.stage.yaw,{x=0,y=0,z=-1})
                assert(math.abs(front.x+(relocate and 1 or .8))<.0001)
                assert(Q.angle(s.stage.yaw,s.stage.turn)<.001)
                assert(s.stage.origin.x==(relocate and 0 or 3))
                D.release(s,npc);D.restore_viewer(s)
            end
        """)

    def test_hunter_stage_releases_even_if_the_dancer_disappears(self):
        self.lua.execute("""
            staging=true
            json.dump_file=function(_,cfg) saved=cfg.npc_at_hunter end
            select_npc();click('NPC at hunter');assert(saved)
            click('Play');tick(.1)
            assert(not viewer.draw and npc.pos.x==3 and npc.pos.z==4,report)
            assert(math.abs(joints.COG.p.x+3+joints.Hip.p.x)<1e-6)
            npc.context.id=85;tick(.2)
            assert(viewer.draw and report:find('Dancer unavailable'))
        """)

    def test_stage_reset_restores_cog_and_preserves_already_hidden_hunter(self):
        self.lua.execute("""
            staging=true;viewer.draw=false
            require('WildsDanceStudio.playback_controls').global.npc_at_hunter=true
            start_npc();assert(joints.COG.p.x<0,report)
            callbacks.reset()
            assert(not viewer.draw and joints.COG.p.x==.1 and npc.rate==-1)
        """)

    def test_stage_offsets_are_in_npc_local_units(self):
        self.lua.execute("""
            staging=true
            viewer.pos={x=-3,y=1,z=7}
            npc.scale={x=.9142857,y=.9142857,z=.9142857}
            require('WildsDanceStudio.playback_controls').global.npc_at_hunter=true
            start_npc()
            for _,key in ipairs({'x','y','z'}) do
                local p=joints.COG.p[key]+(key=='y' and -.2 or joints.Hip.p[key])
                assert(math.abs(npc.pos[key]+npc.scale[key]*p-viewer.pos[key])<1e-5,key)
            end
            callbacks.UpdateBehavior()
            assert(joints.COG.p.x==.1 and joints.COG.p.z==.3)
            callbacks.UpdateMotion();callbacks.UpdateConstraintsEnd()
            assert(joints.COG.p.x==.1 and joints.COG.p.z==.3)
            callbacks.PrepareRendering()
            assert(joints.COG.p.x<0 and joints.COG.p.z>2)
            viewer.pos.z=8;tick(.2)
            assert(viewer.draw and npc.rate==-1 and report:find('Hunter moved'))
        """)

    def test_stage_draws_only_temporarily_suppressed_parts_and_restores_before_behavior(self):
        self.lua.execute("""
            staging=true
            local function part(id,off,visible)
                local t=node({})
                t.id=id;t.get_address=function()return t.id end
                t.mesh={enabled=false,get_address=t.get_address}
                function t.mesh:call(k,v)
                    if k=='get_Enabled' then return self.enabled end
                    if k=='set_Enabled' then self.enabled=v end
                end
                local base=t.call
                function t:call(k,v)
                    if k=='get_GameObject' then return self end
                    if k=='get_Name' then return 'ch00_507_0001' end
                    if k=='get_Draw' or k=='get_VisibleManager' or k=='get_VisibleOverall' then return true end
                    if k=='get_Components' then return {} end
                    if k=='get_Visible' then return visible end
                    if k=='get_VisibleOffTrigger' then return off end
                    if k=='get_IsVisibleState' then return self.visible_state end
                    if k=='get_AlphaOverall' then return self.alpha or 1 end
                    if k=='set_AlphaOverall' then self.alpha=v end
                    if k=='updateAlpha' then self.applied=self.alpha end
                    if k=='getComponent(System.Type)' and v=='via.render.Mesh' then return self.mesh end
                    if k=='getComponent(System.Type)' and v=='app.MeshSetting' then return self end
                    return base(self,k,v)
                end
                return t
            end
            local face,hair,hidden,other=part(110,true,true),part(111,true,true),part(112,true,false),part(113,false,true)
            npc.child=face;face.child=hair;face.next=hidden;hidden.next=other
            local faded,partial=part(114,false,true),part(115,false,true)
            other.next=faded;faded.next=partial
            local suppressed=part(116,false,true)
            suppressed.visible_state=true
            partial.next=suppressed
            faded.alpha,partial.alpha,hidden.alpha=0,.4,0
            partial.mesh.enabled=true
            start_npc();assert(not face.mesh.enabled)
            assert(not faded.mesh.enabled and partial.alpha==.4)
            click('Stop');tick(.2)
            require('WildsDanceStudio.playback_controls').global.npc_at_hunter=true
            click('Play');tick(.3)
            assert(face.mesh.enabled and hair.mesh.enabled,report)
            assert(not hidden.mesh.enabled and not other.mesh.enabled)
            assert(suppressed.mesh.enabled,'visible NPC missing without a visibility trigger')
            assert(faded.mesh.enabled and faded.applied==1 and partial.applied==1 and hidden.alpha==0)
            callbacks.UpdateBehavior()
            assert(not face.mesh.enabled and not hair.mesh.enabled)
            assert(not suppressed.mesh.enabled)
            assert(not faded.mesh.enabled and faded.applied==0 and partial.mesh.enabled and partial.applied==.4)
            callbacks.PrepareRendering()
            assert(face.mesh.enabled)
            hair.id=120
            callbacks.reset()
            assert(not face.mesh.enabled and hair.mesh.enabled)
            assert(not suppressed.mesh.enabled)
            assert(not faded.mesh.enabled and faded.applied==0 and partial.mesh.enabled and partial.applied==.4)
        """)

    def test_hidden_npc_animation_wakes_only_for_relocation(self):
        self.lua.execute("""
            staging=true
            local lod={level=6,get_address=function()return 813 end}
            function lod:call(k,v)
                if k=='get_Level' then return self.level end
                if k=='applyLodSafe' then self.level=v end
                if k=='requestApply' then self.released=true end
            end
            local actor=component('app.HunterCharacter',0)
            function actor:call(k)if k=='get_AnimationLod' then return lod end end
            table.insert(npc.components,actor)
            local base=npc.call
            function npc:call(k,v)
                if k=='getComponent(System.Type)' and v=='app.HunterCharacter' then return actor end
                return base(self,k,v)
            end
            start_npc()
            assert(lod.level==6)
            click('Stop');tick(.2)
            require('WildsDanceStudio.playback_controls').global.npc_at_hunter=true
            click('Play');tick(.3)
            assert(lod.level==0 and motion.value==0,report)
            lod.level=6
            tick(.4)
            assert(lod.level==0)
            callbacks.reset()
            assert(lod.released and npc_motion.value==0)
        """)

    def test_npc_with_a_missing_face_does_not_borrow_hunter_sks(self):
        self.lua.execute("""
            local E=require('WildsDanceStudio.implementer_expression')
            local consulted=false
            E.supported=function() consulted=true;return true end
            local scan=require('WildsDanceStudio.implementer_library')
            local original=scan.scan
            scan.scan=function()
                local entries=original()
                for _,entry in ipairs(entries) do entry.expression='face.json' end
                return entries
            end
            json.load_file=function(path)
                if path=='face.json' then return {tracks={['あ']={{0,1}}}} end
                return data
            end
            click('Refresh');start_npc()
            assert(not consulted and report:find('NPC face unavailable'),report)
            assert(npc_motion.value==1 and motion.value==0)
            callbacks.reset()
        """)

    def test_search_category_radius_compose_with_sorted_results(self):
        self.lua.execute("""
            local D=require('WildsDanceStudio.dancers')
            local rows={{name='Dancer',kind='Palico',distance=1,code='Otomo_00'},selected}
            assert(#D.filter(rows,'All',4.99,'')==1)
            assert(D.filter(rows,'All',5,'npc_a')[1]==selected)
            assert(D.filter(rows,'Human NPC',5,'DAN')[1]==selected)
            assert(#D.filter(rows,'All',5,'[')==0)
        """)

    def test_reorder_pause_and_switch_back(self):
        self.lua.execute("""
            select_npc()
            local D=require('WildsDanceStudio.dancers')
            D.rows={{name='Other',kind='Human NPC',code='B',id=95,distance=1},selected}
            click('Play');tick(.1)
            assert(measured==77 and motion.value==0 and npc_motion.value==1 and npc.rate==0,report)
            click('Pause');tick(.2);assert(npc_motion.value==1 and report:find('NPC_A'))
            click('Stop');tick(.3);assert(npc_motion.value==0 and npc.rate==-1)
            click('Back to hunter');click('Play');tick(.4)
            assert(measured==3 and motion.value==1 and npc_motion.value==0,report)
            callbacks.reset()
        """)

    def test_camera_and_body_use_the_offset_npc_center(self):
        self.lua.execute("""
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local D=require('WildsDanceStudio.dancers')
            local rig={cog={position={x=.8,y=.97,z=0}},hip={x=0,y=0,z=0}}
            local actor={x=0,y=3,z=0}
            local root={w=0,x=0,y=1,z=0}
            local viewer={x=-4,y=3,z=0}
            local stage=D.stage(actor,root,rig,viewer)
            assert(Q.distance(stage.origin,{x=-.8,y=3,z=0})<1e-6)
            local look=Q.rotate(Q.mul(root,stage.turn),{x=0,y=0,z=-1})
            assert(Q.distance(look,{x=-1,y=0,z=0})<1e-6)
            assert(Q.angle(Q.mul(root,stage.turn),stage.yaw)<1e-5)
        """)

    def test_reset_or_movement_releases_npc_only(self):
        self.lua.execute("""
            start_npc();assert(npc_motion.value==1)
            callbacks.reset()
            assert(npc.rate==-1 and npc_motion.value==0 and motion.value==0)
            click('Play');tick(.2)
            npc.pos.x=4;tick(.3)
            assert(report:find('NPC moved') and npc.rate==-1 and npc_motion.value==0,report)
        """)

    def test_offline_npc_with_connection_enabled_and_no_lobby(self):
        self.lua.execute("""
            offline=true
            start_npc()
            assert(npc.rate==0 and npc_motion.value==1,report)
            online=true;tick(.2)
            assert(report:find('Solo only') and npc_motion.value==0 and npc.rate==-1,report)
        """)

    def test_missing_lobby_still_checks_session_activity(self):
        self.lua.execute("""
            local D=require('WildsDanceStudio.dancers')
            offline=true
            creating=true;assert(not D.solo());creating=false
            online_lobby=true;assert(not D.solo());online_lobby=false
            peers=1;assert(not D.solo());peers=0
            joined=true;assert(not D.solo())
        """)

    def test_busy_or_multiplayer_never_held(self):
        self.lua.execute("""
            online=true;start_npc()
            assert(npc.rate==-1 and writes==0 and #native_writes==0,report)
            online=false;talking=true;click('Play');tick(.2)
            assert(npc.rate==-1 and writes==0 and #native_writes==0,report)
        """)

    def test_join_while_playing_restores(self):
        self.lua.execute("""
            start_npc();online=true;tick(.2)
            assert(report:find('Solo only') and npc_motion.value==0 and npc.rate==-1,report)
        """)

    def test_invalid_character_with_live_original_can_restore(self):
        self.lua.execute("""
            start_npc();lost=true;tick(.2)
            assert(npc_motion.value==0 and npc.rate==-1 and motion.value==0,report)
        """)

    def test_reused_slot_never_takes_over_another_npc(self):
        self.lua.execute("""
            start_npc();local count=writes
            npc.context.id=85;npc.rate=.5;npc_motion.value=0;tick(.2)
            assert(writes==count and report:find('Dancer unavailable') and npc.rate==.5,report)
            click('Play');tick(.3)
            assert(writes==count and motion.value==0 and npc_motion.value==0)
        """)

    def test_partial_pause_failure_and_external_time_change(self):
        self.lua.execute("""
            npc_motion.fail_before=true;start_npc()
            assert(npc.rate==-1 and npc_motion.value==0 and motion.value==0,report)
            npc_motion.fail_before=false;click('Play');tick(.2)
            assert(npc_motion.value==1)
            npc.rate=.6;tick(.3)
            assert(npc.rate==.6 and npc_motion.value==0,report)
        """)
