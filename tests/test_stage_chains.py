"""Studio culling belongs to the active costume component, not the hunter LOD."""
import unittest
from tests import test_white_studio


class StageChainsTests(unittest.TestCase):
    def setUp(self):
        test_white_studio.WhiteStudioTests.setUp(self)
        self.lua.execute("""
            local original=transform.call
            local prev
            function part(id,hair)
                local t={id=id,hair=hair,cull=true,freeze=false,enabled=true,independent=true,writes=0,object=id+20}
                local go={get_address=function()return t.object end}
                function go:call(k,v)
                    if k=='get_Name' then return 'ch03_test_'..id end
                    if k=='get_DrawSelf' or k=='get_UpdateSelf' then return true end
                    if k=='get_Components' then return {} end
                    if k=='getComponent(System.Type)' then
                        if v=='app.ChainSetting' then return t end
                        if v=='app.HairAdjustController' and t.hair then return t end
                    end
                end
                function t:get_address()return self.id end
                function t:call(k,value)
                    if k=='get_GameObject' then return go end
                    if k=='get_Child' then return nil end
                    if k=='get_Next' then return self.next end
                    if k=='get_Chain2' then return self end
                    if k=='get_IsCullingEnable' then return self.cull end
                    if k=='get_FreezePose' then return self.freeze end
                    if k=='get_IsForceFreezePose' or k=='get_IsForceFreezePoseCulling' then return self.forced==true end
                    if k=='get_IsUpdateSelf' then return self.independent end
                    if k=='get_Enabled' or k=='get_IsEnable' or k=='get_Setuped' then return self.enabled end
                    if k=='set_IsCullingEnable' then
                        self.cull=value;self.writes=self.writes+1;return
                    end
                    error(k)
                end
                if prev then prev.next=t end
                prev=t
                return t
            end
            hair=part(100,true);body=part(101);empty=part(102,true);empty.freeze=true
            shared=part(103,true);shared.independent=false
            forced=part(104,true);forced.forced=true
            custom=part(105,true);custom.cull=false
            function transform:call(k,v)
                if k=='get_Child' then return hair end
                return original(self,k,v)
            end
            click('Back to hunter')
        """)

    def test_studio_protects_active_npc_parts_on_the_first_motion_tick(self):
        self.lua.execute("""
            -- Move the costume (including unused slots) to the nearby NPC.
            hair.next=nil
            local original=npc.call
            function npc:call(k,v)
                if k=='get_Child' then return body end
                return original(self,k,v)
            end
            member(2);click('Choose NPC_A');click('Play')
            for i=1,36 do
                tick(time+.1)
                if group() then break end
            end
            assert(group() and #group()==2,last_error or report)
            assert(not body.freeze and not body.cull and body.writes==1)
            assert(not group()[2].stage_chains.floor and not hair.cull)
            tick(time+.3)
            assert(body.writes==1 and empty.writes+shared.writes+forced.writes+custom.writes==0)
            click('Stop');tick(time+.05);returned()
            assert(body.cull and body.writes==2 and hair.cull)
            imgui.combo=function(k,v)if k=='##Stage' then return true,1 end;return false,v end
            click('Stage setup');click('Library');click('Play');tick(time+.1)
            assert(group() and #group()==2 and body.cull and body.writes==2)
            click('Stop');tick(time+.05);returned()
        """)

    def test_camera_cut_and_stop_only_touch_live_self_managed_parts(self):
        self.lua.execute("""
            click('Play');warmup()
            assert(group() and not hair.cull and hair.writes==1 and body.cull)
            body.freeze=true
            tick(time+.24)
            assert(not body.cull and hair.writes==1)
            click('Stop');tick(time+.1);returned()
            assert(hair.cull and body.cull and hair.writes==2 and body.writes==2)
            assert(empty.writes+shared.writes+forced.writes+custom.writes==0)
        """)

    def test_no_writes_outside_studio_or_to_replaced_parts(self):
        self.lua.execute("""
            imgui.combo=function(k,v)if k=='##Stage' then return true,1 end;return false,v end
            click('Stage setup');click('Library');click('Play');tick(.1)
            assert(group() and hair.writes==0)
            click('Stop');tick(.2);returned()
            local C=require('WildsDanceStudio.stage_chains')
            local state=C.capture(transform)
            C.update(state,transform)
            assert(hair.writes==1)
            hair.object=999
            C.restore(state,transform)
            assert(hair.writes==1 and not hair.cull)
        """)

    def test_reset_restores_stage_culling(self):
        self.lua.execute("""
            click('Play');warmup()
            assert(not hair.cull)
            callbacks.reset();returned()
            assert(hair.cull and hair.writes==2)
        """)

    def test_stage_floor_follows_render_pose_and_restores_native_ground(self):
        self.lua.execute("""
            local native={call=function()return 'Art/Model/Character/ch02/Common/Common_root_plane.clsp' end,
                add_ref=function(self)return self end}
            local p,q=Vector3f.new(3,.02,7),Quaternion.new(.8,.6,0,0)
            local function ground(id,active)
                local obj={id=id,p=p,q=q,h=native,get_address=function(self)return self.id end}
                function obj:call(k,v)
                    if k=='get_GameObject' or k=='getComponent(System.Type)' or k=='getCollisionShapePresetInfos' then return self end
                    if k=='get_Name' then return 'CLSP_Ground' end
                    if k=='get_Components' then return {} end
                    if k=='get_Child' then return nil end
                    if k=='get_Next' then return self.next end
                    if k=='getCollisionShapePresetInfosCount' then return 1 end
                    if k=='get_Enabled' then return active end
                    if k=='get_Global' then return false end
                    if k=='get_Resource' then return self.h end
                    if k=='set_Resource' then self.h=v;return end
                    if k=='get_LocalPosition' or k=='get_Position' then return self.p end
                    if k=='get_LocalRotation' then return self.q end
                    if k=='set_Position' or k=='set_LocalPosition' then self.p=v;return end
                    if k=='set_Rotation' or k=='set_LocalRotation' then self.q=v;return end
                    error(k)
                end
                return obj
            end
            local idle,live=ground(201,false),ground(202,true)
            custom.next,idle.next=idle,live
            click('Play');warmup()
            local stage=group()[1].formation
            assert(live.h==stage.plane and live.p.y==stage.origin.y and live.q.w==1)
            assert(idle.h==native and idle.p==p)
            live.p=p
            tick(time+.05)
            assert(live.p.y==stage.origin.y and live.p.x==p.x and live.p.z==p.z)
            callbacks.reset();returned()
            assert(live.h==native and live.p==p and live.q==q)
        """)
