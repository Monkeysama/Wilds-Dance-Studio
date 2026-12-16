"""Production retargeting on the measured monster hierarchies."""
import json
from pathlib import Path
import unittest

from lupa.lua54 import LuaRuntime
from tests import test_dancers, test_implementer_player

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/'fixtures/MHWS_VMD_Player'
SURVEY=DATA/'p45_survey_2026-12-12'
LIVE=DATA/'p45_live_2026-12-12'
FAMILIES=DATA/'p45_families_2026-12-12'

def skeleton(name):
    for folder in (SURVEY,LIVE,FAMILIES,ROOT/'tests/rigs'):
        path=folder/(name+'.json')
        if path.is_file():
            return json.loads(path.read_bytes())
    raise FileNotFoundError(name)

HARNESS=r"""
package.path=base..';'..package.path
sdk=sdk or {typeof=function(s)return s end}
Monster=require('MHWS_VMD_Player.monsters')
Clip=require('MHWS_VMD_Player.implementer_clip')
Q=require('MHWS_VMD_Player.body_foot_orientation')
function animal(raw)
    local bones={}
    local xf={bones=bones,id=777,code=raw.model..'_00_0_12_3'}
    function xf:get_address()return self.id end
    function xf:call(m,k)
        if m=='get_GameObject' or m=='get_Transform' then return self end
        if m=='get_Name' then return self.code end
        if m=='getJointByName' then return self.bones[k] end
        if m=='get_Joints' then return self.bones end
        if m=='get_Scale' then return {x=1,y=1,z=1} end
        assert(m=='getComponent(System.Type)',m)
    end
    for i,b in ipairs(raw.joints) do
        local j={name=b.name,parent=b.parent}
        local p,q=b.p,b.q
        j.base={x=p[1],y=p[2],z=p[3]}
        j.rot={w=q[1],x=q[2],y=q[3],z=q[4]}
        j.bind=j.rot
        j.pos=b.pos and {x=b.pos[1],y=b.pos[2],z=b.pos[3]} or j.base
        function j:get_address()return i end
        function j:call(m,x)
            if m=='get_Parent' then return bones[self.parent] end
            if m=='get_Name' then return self.name end
            if m=='get_BaseLocalPosition' then return self.base end
            if m=='get_BaseLocalRotation' then return self.bind end
            if m=='get_LocalRotation' then return self.rot end
            if m=='get_LocalPosition' then return self.pos end
            if m=='set_LocalRotation' then self.rot=x;return end
            if m=='set_LocalPosition' then self.pos=x;return end
            if m=='get_Position' then return {x=0,y=0,z=0} end
            if m=='get_Rotation' then return {w=1,x=0,y=0,z=0} end
            error(m)
        end
        bones[j.name]=j
    end
    return xf,{code=xf.code,kind=raw.isBoss and 'Large monster' or raw.isAnimal and 'Wildlife' or 'Small monster'}
end
function sweep(data,raw)
    local xf,row=animal(data)
    local clip=Clip.open(raw)
    local rig,plan=Monster.bind(xf,clip,row)
    local result={min=math.huge,max=-math.huge,head=math.huge,top=0,peak=0,n=0,slip=0}
    local previous,last
    for i,frame in ipairs(clip.frames) do
        local w,at,idx,_,f=Clip.sample(clip,frame.time,rig.tracks)
        local p,h=Monster.pose(plan,w,at,idx,f)
        local world={root={p={x=0,y=0,z=0},q={x=0,y=0,z=0,w=1}}}
        for _,c in ipairs(rig.channels) do
            local key=c.name
            local j=xf.bones[key]
            local parent=world[j.parent]
            local q=p[key]
            assert(math.abs(q.w*q.w+q.x*q.x+q.y*q.y+q.z*q.z-1)<.00001,key)
            local v=plan.positions and plan.positions[key] or key=='Hip' and h or j.pos
            world[key]={p=Q.add(parent.p,Q.rotate(parent.q,v)),q=Q.mul(parent.q,q)}
            local delta=previous and Q.angle(previous[key],q) or 0
            if delta>result.peak then result.peak,result.joint,result.frame=delta,key,i end
        end
        previous=p
        result.n=result.n+1
        result.head=math.min(result.head,world.Head.p.y)
        result.top=math.max(result.top,world.Head.p.y)
        if plan.tiny then
            result.min=math.min(result.min,h.y)
            result.max=math.max(result.max,h.y)
        elseif plan.multi then
            for _,leg in ipairs(plan.contacts) do
                local actual=world[leg.tip].p
                result.min=math.min(result.min,actual.y)
                result.max=math.max(result.max,actual.y)
                local error=Q.distance(actual,leg.contact)
                result.padError=math.max(result.padError or 0,error)
                assert(error<plan.height*.001,leg.tip)
            end
        else
            local low=math.huge
            for _,k in ipairs({'L_','R_'}) do
                local r=plan[k].track[i]
                local toe=world[plan[k].tip].p
                low=math.min(low,toe.y)
                result.min=math.min(result.min,toe.y)
                if plan.front then
                    result.fore=math.min(result.fore or math.huge,world[plan.front[k].tip].p.y)
                    for _,limb in ipairs({plan.front[k],plan[k]}) do
                        result.padError=math.max(result.padError or 0,Q.distance(world[limb.tip].p,limb.contact))
                    end
                    assert(math.abs(Q.distance(world.Chest.p,world.Hip.p)-plan.span)<.00001)
                end
                if plan.wing then
                    local hand=world[k..'HandW0'].p
                    result.wingLow=math.min(result.wingLow or math.huge,hand.y)
                    result.wingHigh=math.max(result.wingHigh or -math.huge,hand.y)
                end
                if last and r.lift==0 and plan[k].track[i-1].lift==0
                    and Q.distance(r.goal,plan[k].track[i-1].goal)<.00001 then
                    local key=plan.front and plan[k].tip or k..'Foot2'
                    result.slip=math.max(result.slip,Q.distance(last[key].p,world[key].p))
                end
            end
            result.max=math.max(result.max,low)
        end
        last=world
    end
    return result
end
"""

@unittest.skipUnless((DATA/'p43_cats_2026-12-12/leg-samples.json').is_file(),'Local monster captures required')
class MonsterTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.g=self.lua.globals()
        self.g.base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute(HARNESS)
        self.clips=json.loads((DATA/'p43_cats_2026-12-12/leg-samples.json').read_bytes())

    def run_clip(self,name,raw):
        return self.g.sweep(self.lua.table_from(skeleton(name),recursive=True),
                            self.lua.table_from(raw,recursive=True))

    def test_stance_and_jump_from_real_ik(self):
        for key,clip in self.clips.items():
            s=self.run_clip('Em0021',clip)
            self.assertEqual(s.n,clip['frameCount'])
            self.assertAlmostEqual(s.min,.1,places=4)
            self.assertGreater(s.head,1)
            if key=='jump':
                self.assertGreater(s.max,.15)

    def test_gecko_has_no_distal_leg_chain(self):
        s=self.run_clip('Em5217',self.clips['jump'])
        self.assertGreater(s.min,.02)
        self.assertGreater(s.max-s.min,.001)
        self.assertGreater(s.head,0)

    def test_crouched_opening_without_ik_does_not_lift_both_feet(self):
        path=test_implementer_player.motion_file('Halloween Devil')
        if not path.exists():
            self.skipTest('Local Halloween Devil motion unavailable')
        s=self.run_clip('Em0021',json.loads(path.read_bytes()))
        self.assertLess(s.max,.14)

    def test_small_monster_footfalls_and_split_spine(self):
        for name in ('Em1151','Em1156'):
            s=self.run_clip(name,self.clips['jump'])
            self.assertAlmostEqual(s.min,.12 if name=='Em1156' else .1,places=4)
            self.assertGreater(s.max,s.min+.03)
            if name=='Em1156':
                self.assertAlmostEqual(s.fore,.12,places=4)

    def test_structure_selects_family_independently_of_species(self):
        families={'Primate':['Em0021','Em0022'],'Winged':['Em0001','Em0002'],
                  'Quadruped':['Em0082','Em0150','Em0157','Em1156'],'Biped':['Em1151'],
                  'Multi-legged':['Em0154'],'Lizard':['Em5217'],'Segmented':['Em5005']}
        for family,names in families.items():
            for name in names:
                with self.subTest(model=name):
                    self.g.xf,self.g.row=self.g.animal(self.lua.table_from(skeleton(name),recursive=True))
                    self.lua.execute("xf.code='another variant'")
                    self.assertEqual(self.lua.eval('Monster.classify(xf)'),family)

    def test_missing_or_inconsistent_bones_are_not_partial_matches(self):
        for name,change in [('Em0021',"R_Foot2.parent='R_Foot0'"),('Em0022','R_LegL0=nil'),
                            ('Em0154','L_Multi1_Leg3=nil'),('Em1156','root_2=nil'),
                            ('Em0001','L_WingL0=nil'),('Em0082','R_MiddleH1=nil'),
                            ('Em0021','L_ArmL0.base={x=0,y=-.18,z=0}'),
                            ('Em0002','R_WingL0.base={x=.52,y=0,z=0}'),
                            ('Em5217','R_ArmU0=nil'),('Em0150','L_Scapula_sub=nil')]:
            self.g.xf,self.g.row=self.g.animal(self.lua.table_from(skeleton(name),recursive=True))
            self.lua.execute('xf.bones.'+change)
            self.assertIsNone(self.lua.eval('Monster.classify(xf)'),name)

    def test_remeasure_live_lengths_and_reject_different_family(self):
        self.g.raw=self.lua.table_from(skeleton('Em0022'),recursive=True)
        self.g.clip=self.lua.table_from(self.clips['jump'],recursive=True)
        self.lua.execute("""
            local xf,row=animal(raw)
            local clip=Clip.open(clip)
            row.family='Primate'
            local _,plan=Monster.bind(xf,clip,row)
            local bone=xf.bones.L_Foot0
            assert(Q.distance(plan.L_.lower,bone.pos)<1e-6)
            assert(Q.distance(plan.L_.lower,bone.base)>.1)
            assert(plan.height>2.2)
            for _,k in ipairs({'L_','R_'}) do
                local foot=xf.bones[k..'Foot0']
                foot.pos=foot.base
            end
            local _,new=Monster.bind(xf,clip,row)
            assert(new.height<plan.height-.1)
            row.family='Winged'
            assert(not pcall(Monster.bind,xf,clip,row))
        """)

    def test_segmented_camera_covers_shell_outside_body_chain(self):
        self.g.raw=self.lua.table_from(skeleton('Em5005'),recursive=True)
        self.g.clip=self.lua.table_from(self.clips['jump'],recursive=True)
        self.lua.execute("""
            local xf,row=animal(raw)
            local browser={}
            function browser:call(method)
                if method=='get_Mesh' then return self end
                assert(method=='get_WorldAABB')
                return {minpos={x=-.55,y=-.2,z=-.48},maxpos={x=.53,y=.58,z=.55}}
            end
            local _,p=Monster.bind(xf,Clip.open(clip),row,browser)
            assert(p.radius>=.54 and p.height<.06)
        """)

    def test_new_families_follow_source_and_land(self):
        for name in ('Em0022','Em0001','Em0002','Em0150','Em0082','Em0157','Em0154','Em5005'):
            with self.subTest(model=name):
                s=self.run_clip(name,self.clips['jump'])
                self.assertGreater(s.min,0)
                self.assertGreater(s.max-s.min,.001)
                self.assertGreater(s.head,0)
                if name in ('Em0001','Em0002'):
                    self.assertGreater(s.wingLow,0)
                    self.assertGreater(s.wingHigh-s.wingLow,.1)
                if name in ('Em0082','Em0150','Em0157'):
                    self.assertGreater(s.fore,0)
                    self.assertLess(s.padError,.001)
                if name=='Em0154':
                    self.assertLess(s.padError,.001)


class MonsterPlaybackTests(unittest.TestCase):
    def setUp(self):
        test_implementer_player.PlayerTests.setUp(self)
        self.g.raw=self.lua.table_from(skeleton('Em0021'),recursive=True)
        self.lua.execute(test_dancers.SCENE+HARNESS+r"""
            staging=true
            local D=require('MHWS_VMD_Player.dancers')
            require('MHWS_VMD_Player.playback_controls').global.npc_at_hunter=true
            require('MHWS_VMD_Player.foot_terrain_probe').ground_reader=function()return function()return 0 end end
            local get=sdk.get_managed_singleton
            local items={}
            function items:get_element(i)return self[i+1]end
            function items:get_field()return self end
            function items:call(m)return #self end
            sdk.get_managed_singleton=function(k)
                if k=='app.EnemyManager' then return items end
                if k=='app.GameFlowManager' then return {call=function()return loading end} end
                return get(k)
            end
            function spawn(id)
                local a=animal(raw)
                a.id=id
                a.uid=id
                a.pos={x=4,y=1,z=0}
                local call=a.call
                function a:call(m,v)
                    if m=='get_Browser' or m=='get_Object' then return self end
                    if m=='get_Position' then return self.pos end
                    if m=='get_Rotation' then return {w=1,x=0,y=0,z=0} end
                    if m=='get_IsBoss' then return raw.isBoss end
                    if m=='get_IsZako' then return raw.isZako end
                    if m=='get_CharacterValid' or m=='get_Valid'
                        or m=='get_DrawSelf' or m=='get_UpdateSelf' then return true end
                    if m=='get_UniqueIndex' then return self.uid end
                    if m=='get_IsCombatPl' then return self.combat end
                    if m:find('^get_Is') or m=='get_Mesh' then return nil end
                    return call(self,m,v)
                end
                return a
            end
            target,peer=spawn(703),spawn(704)
            items[1],items[2]=target,peer
            selected={id=703,kind='Large monster',context=703,unique=703,monster=true,
                name='A',slot=0,distance=5,code=target.code}
            D.rows={selected}
            click('Dancers');click('Choose '..selected.code)
            function start_animal()
                click('Play');tick(.1)
                assert(not viewer.draw and target.bones.Hip.pos~=target.bones.Hip.base,report)
                assert(peer.bones.Hip.pos==peer.bones.Hip.base and writes==0)
            end
            function swap()items[1],items[2]=peer,target end
            function leave()items[1],items[2]=peer,nil end
        """)

    def test_reorder_keeps_owner_and_each_frame_returns_current_native_pose(self):
        self.lua.execute("""
            start_animal();swap();callbacks.UpdateBehavior()
            local hip=target.bones.Hip
            assert(hip.pos.y==hip.base.y and selected.slot==1)
            hip.pos={x=.3,y=1.6,z=.1}
            callbacks.LockScene();time=.25;callbacks.UpdateMotion()
            assert(hip.pos.x==.3 and hip.pos.y==1.6)
            callbacks.PrepareRendering();assert(hip.pos.x~=.3)
            callbacks.reset()
            assert(hip.pos.x==.3 and hip.pos.y==1.6 and viewer.draw and writes==0,report)
        """)

    def test_small_monster_reset_restores_both_body_carriers(self):
        self.g.raw=self.lua.table_from(skeleton('Em1156'),recursive=True)
        self.lua.execute("""
            local b=animal(raw)
            target.bones=b.bones;target.code=b.code
            selected.kind='Small monster';selected.code=b.code
            viewer.pos={x=20,y=5,z=-12}
            start_animal()
            local bones=target.bones
            assert(bones.root.pos==bones.root.base and bones.root_1.pos.x==20)
            assert(bones.root_2.pos.x==20 and bones.Spine1.pos.x==20)
            callbacks.reset()
            for _,j in pairs(bones) do assert(Q.distance(j.pos,j.base)<.0001,j.name) end
            assert(viewer.draw and report:find('Reset | Restored'),report)
        """)

    def test_curved_spine_returns_native_translations_after_each_frame(self):
        self.g.raw=self.lua.table_from(skeleton('Em0082'),recursive=True)
        self.lua.execute("""
            local b=animal(raw)
            target.bones=b.bones;target.code=b.code
            selected.family='Quadruped';selected.code=b.code
            local spine=b.bones.Spine2
            local original=spine.pos
            assert(math.abs(original.x)>.25)
            start_animal()
            assert(spine.pos.x==0 and spine.pos.z>.89)
            callbacks.UpdateBehavior()
            assert(Q.distance(original,spine.pos)<.0001)
            spine.pos={x=.12,y=.02,z=.88}
            tick(.3);callbacks.reset()
            assert(spine.pos.x==.12 and spine.pos.y==.02 and viewer.draw)
        """)

    def test_reused_address_with_new_unique_index_does_not_receive_restore(self):
        self.lua.execute("""
            start_animal()
            target.uid=705
            target.bones.Hip.pos={x=4,y=3,z=2}
            callbacks.UpdateBehavior();tick(.2)
            assert(target.bones.Hip.pos.y==3 and viewer.draw and report:find('Dancer unavailable'),report)
        """)

    def test_session_and_world_interruptions(self):
        for event,reason in [('online=true','Solo only'),('loading=true','Scene loading'),
                             ('target.combat=true','Monster busy'),('leave()','Dancer unavailable')]:
            with self.subTest(event=event):
                self.lua.execute('start_animal();callbacks.UpdateBehavior();'+event+"""
                    tick(.2)
                    assert(viewer.draw and not report:find('Playing'),report)
                    assert(target.bones.Hip.pos.y==target.bones.Hip.base.y and writes==0)
                    online=false;loading=false;target.combat=false
                """)
                self.assertIn(reason,self.g.report)

    def test_faded_mesh_is_returned_even_on_reset_before_render(self):
        self.lua.execute("""
            local original=target.call
            local state={alpha=.15,enabled=false,manager=true}
            function state:get_address()return 809 end
            function state:call(m,x)
                if m=='get_MeshSetting' then return self end
                if m=='get_VisibleOverall' or m=='get_Visible' then return true end
                if m=='get_VisibleManager' then return self.manager end
                if m=='get_AlphaOverall' then return self.alpha end
                if m=='get_Enabled' then return self.enabled end
                if m=='set_Enabled' then self.enabled=x;return end
                if m=='set_AlphaOverall' then self.alpha=x;return end
                assert(m=='updateAlpha',m)
            end
            function target:call(m,x)
                if m=='get_Mesh' or x=='app.EnemyCharacter' then return state end
                return original(self,m,x)
            end
            start_animal()
            assert(state.enabled and state.alpha==1)
            callbacks.UpdateBehavior()
            assert(not state.enabled and state.alpha==.15)
            state.manager=false
            tick(.2)
            assert(not state.enabled and state.alpha==.15)
            callbacks.UpdateBehavior();state.manager=true
            callbacks.UpdateMotion()
            assert(state.enabled and state.alpha==1)
            callbacks.reset()
            assert(viewer.draw and not state.enabled and state.alpha==.15)
        """)
