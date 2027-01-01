"""Mapped game movement drives held poses, without leaking locomotion."""
from tests import test_formation
import unittest


class PoseInputTests(unittest.TestCase):
    def setUp(self):
        test_formation.DuoPlaybackTests.setUp(self)
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='pose',path='pose',pose=true}} end
            require('WildsDanceStudio.foot_plant').pose=function()end
            data.frames[2].bones=data.frames[1].bones
            local input=require('WildsDanceStudio.return_input')
            local pad={call=function(_,k)
                if k=='get_RStickMagnitude' then return right_power or 0 end
                if k=='get_RStick' then return right_stick end
                if k=='get_LStickMagnitude' then return power or 0 end
                if k=='get_LStick' then return stick end
                error(k)
            end}
            local pc={call=function(_,k,id)
                assert(k=='getKey(System.Int32)')
                return {call=function(_,key)assert(key=='get_On');return keys[id] end}
            end}
            local merged={call=function(_,k)
                if k=='get_LStickMagnitude' then return 0 end
                assert(k=='clearLStick');cleared=cleared+1
            end}
            local command={get_address=function()return 92 end,
                get_type_definition=function()return {get_method=function(_,n)return n end} end}
            function command:call(k,v)
                if k=='get_VirtualInput' then return pad end
                if k=='get_VirtualInputPc' then return pc end
                if k=='get_MergedVirtualInput' then return merged end
                if k=='clearLStick' then return end
                assert(k=='lStickToWorldDir' and v.x==0 and v.y==0,k)
                neutral=neutral+1
            end
            input.command=function()return command end
            local singleton=sdk.get_managed_singleton
            local hud={call=function(self,k,id)
                if k=='isOpenFullScreenUI' then return blocked end
                if k=='get_IsHighHudInput' then return overlay~=nil end
                if k=='get_CurInput' then return overlay end
                if k=='isOpenGUI' then return id=='UI040001' and voice end
                if k=='get_TextInput' then return self end
                if k=='isInputting' or k=='isOpenIme' then return typing end
                error(k)
            end}
            local map={{_InputIndex='MOVE_RIGHT',_KeyIndex=73},{_InputIndex='MOVE_FRONT_SUB',_KeyIndex=44}}
            local manager={call=function(self,k,i)
                if k=='get_MouseWheelDelta' then return wheel end
                if k=='get_MouseRawDeltaPos' then return mouse end
                if k=='get_PcPlayerInput' or k=='getMouseKeyboardInfo(System.Int32)' then return self end
                if k=='getPadInfo(System.Int32)' then return pad end
                if k=='isOn(ace.ACE_MKB_KEY.INDEX)' then return device[i] end
                error(k)
            end}
            function manager:get_field(k)
                assert(k=='_GameKeyInfoMKBArray')
                return {get_size=function()return #map end,get_element=function(_,i)
                    return {get_field=function(_,k)return map[i+1][k] end}
                end}
            end
            sdk.get_managed_singleton=function(n)
                if n=='app.GUIManager' then return hud end
                if n=='app.GameInputManager' or n=='app.AppMouseKeyboardManager' or n=='ace.PadManager' then return manager end
                return singleton(n)
            end
            sdk.find_type_definition=function()
                return {get_field=function(_,k)return {get_data=function()return k end} end}
            end
            sdk.hook=function(k,f)assert(k=='updateCommand' and not hook);hook=f end
            sdk.to_int64=function(p)return p end
            sdk.to_managed_object=function(p)assert(p==92);return command end
            reframework={is_drawing_ui=function()return menu end}
            view={w=1,x=0,y=0,z=0}
            sdk.get_primary_camera=function()
                return {call=function(self,k) if k=='get_Rotation' then return view end;return self end}
            end
            function move(dt,id)
                time=time+dt
                callbacks.UpdateBehavior()
                hook({nil,id or 92})
                callbacks.UpdateMotion();callbacks.PrepareRendering();callbacks.LockScene();callbacks.BeginRendering()
            end
            function near(a,b)assert(math.abs(a-b)<.00001,tostring(a)..' vs '..b)end
            cleared,neutral,keys,menu,device=0,0,{},false,{}
            click('Refresh');click('Play');tick(.1)
        """)

    def test_dance_consumes_locomotion_until_stop_without_pose_translation(self):
        self.lua.execute("""
            click('Stop');tick(time+.02)
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=2,name='dance',path='dance'}} end
            click('Refresh');click('Play');tick(time+.02)
            assert(group() and not group()[1].placement)
            for _,key in ipairs({'MOVE_FRONT','MOVE_BACK','MOVE_LEFT','MOVE_RIGHT_SUB'}) do
                keys={[key]=true};move(.02)
            end
            keys={};power=1;stick={x=.6,y=.8};move(.02)
            assert(group() and cleared==5 and neutral==5)
            click('Stop');tick(time+.02);returned()
            hook({nil,92});assert(cleared==5)
        """)

    def test_pose_ui_is_independent_of_dance_ui_and_updates_live(self):
        self.lua.execute("""
            json.dump_file=function()return true end
            assert(group() and callbacks.gui()~=false)
            click('Settings');click('Hide UI during poses');assert(callbacks.gui()==false)
            click('Hide UI during dances');assert(callbacks.gui()==false)
            click('Hide UI during poses');assert(callbacks.gui()~=false)
            click('Hide UI during poses');assert(callbacks.gui()==false)
            click('Stop');tick(time+.1);assert(callbacks.gui()~=false)
        """)

    def test_mouse_and_right_stick_orbit_respect_interface_and_setting(self):
        self.lua.execute("""
            local input=require('WildsDanceStudio.pose_input')
            local m=group()[1].placement
            local function step(enabled)
                time=time+.02;input.step(m,time,enabled)
            end
            mouse={x=20,y=-10}
            menu=true;step(true);menu=false
            typing=true;step(true);typing=false
            blocked=true;step(true);blocked=false
            step(false);assert(not m.look_x)
            step(true);near(m.look_x,.06);near(m.look_y,.03)
            mouse=nil;right_power=.1;step(true);near(m.look_x,.06)
            right_power=1;right_stick={x=1,y=0};step(true)
            near(m.look_x,.108);near(m.look_y,.03)
        """)

    def test_fixed_view_zooms_only_outside_menus(self):
        self.lua.execute("""
            local input=require('WildsDanceStudio.pose_input')
            local v={zoom=1}
            local focused=false
            require('WildsDanceStudio.return_input').focused=function()return focused end
            wheel=120;input.fixed_view(v,time);near(v.zoom,1)
            focused=true
            wheel=120;menu=true;input.fixed_view(v,time);near(v.zoom,1)
            menu=false;input.fixed_view(v,time);near(v.zoom,1)
            input.fixed_view(v,time+.02);near(v.zoom,.92)
            wheel=-1;input.fixed_view(v,time);near(v.zoom,1)
        """)

    def install_lens(self):
        self.lua.execute("""
            pos={x=1,y=2,z=3}
            local lens={get_address=function()return 99 end}
            function lens:call(k,v)
                if k=='get_GameObject' or k=='get_Transform' then return self end
                if k=='get_Position' then return pos end
                if k=='set_Position' then pos=v end
                if k=='get_Rotation' then return view end
                if k=='set_Rotation' then view=v end
                if k=='get_FOV' then return 45 end
            end
            sdk.get_primary_camera=function()return lens end
            json.dump_file=function()return true end
            require('WildsDanceStudio.return_input').focused=function()return not background end
        """)

    def test_free_camera_routes_pose_input_and_turns_in_place(self):
        self.install_lens()
        self.lua.execute("""
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local g=require('WildsDanceStudio.playback_controls').global
            assert(g.free_camera and not group()[1].free_view)
            g.camera=false
            click('Settings');move(.02)
            keys={MOVE_FRONT=true,MOVE_RIGHT=true};move(.05)
            near(pos.x,1+.1/math.sqrt(2));near(pos.z,3-.1/math.sqrt(2))
            near(joints.COG.p.x,.1);near(joints.COG.p.z,.3)
            local before=pos
            menu=true;move(.04);menu=false
            background=true;move(.04);background=false
            keys={};move(.04)
            mouse={x=math.pi/.006,y=0};move(.02);mouse=nil
            near(Q.distance(pos,before),0)
            power=1;stick={x=0,y=1};move(.05);power=0
            near(pos.x,before.x+.1);near(pos.z,before.z)
            wheel=120;move(.02);wheel=0;move(.02)
            near(pos.x,before.x+.3)
            click('Free camera');move(.02);near(pos.x,1);near(pos.z,3)
            keys={MOVE_FRONT=true};move(.05);near(joints.COG.p.z,.25)
            click('Stop');tick(time+.02);returned()
        """)

    def test_free_camera_during_paused_dance_and_stop(self):
        self.install_lens()
        self.lua.execute("""
            click('Stop');tick(time+.02)
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=2,name='dance',path='song'}} end
            local g=require('WildsDanceStudio.playback_controls').global
            g.camera=false;g.free_camera=true
            click('Refresh');click('Play');tick(time+.02);move(.02)
            group()[1].paused=true
            mouse={x=0,y=-100};keys={MOVE_FRONT=true};move(.05)
            assert(pos.y>2 and pos.z<3 and group()[1].free_view)
            near(viewer.pos.x,0);near(viewer.pos.z,0)
            click('Stop');tick(time+.02);returned()
            near(pos.y,2);near(pos.z,3);near(view.w,1)
        """)

    def test_free_camera_recovers_when_hidden_reff_still_owns_a_key(self):
        self.install_lens()
        self.lua.execute("""
            local g=require('WildsDanceStudio.playback_controls').global
            local input=require('WildsDanceStudio.pose_input')
            local shown=true
            reff_native={is_visible=function()return shown end,
                is_input_blocking=function()return true end}
            g.camera=false
            mouse={x=50,y=0};keys={MOVE_FRONT=true}
            move(.04);move(.04)
            near(pos.z,3);near(view.w,1)
            shown=false
            move(.04);near(view.w,1)
            move(.04)
            assert(pos.z<3 and view.w<1)
            assert(input.can_start())

            local p,q=pos,view
            shown=true;assert(not input.can_start());move(.04)
            shown=false;background=true;move(.04)
            background=false;menu=true;move(.04);menu=false
            typing=true;move(.04);typing=false
            blocked=true;move(.04);blocked=false
            near(pos.z,p.z);near(view.w,q.w)
            move(.04);near(view.w,q.w)
            move(.04);assert(pos.z<p.z and view.w<q.w)
        """)

    def test_native_camera_can_lock_unlock_and_restore_on_stop(self):
        self.install_lens()
        self.lua.execute("""
            click('Settings');click('Rotate camera during poses');move(.02)
            pos.x=4;view={x=0,y=1,z=0,w=0};move(.02)
            near(pos.x,1);near(view.w,1)
            click('Rotate camera during poses');move(.02)
            near(pos.x,4);near(view.y,1)
            click('Rotate camera during poses');move(.02)
            pos.x=5;move(.02);near(pos.x,4)
            click('Stop');tick(time+.05);near(pos.x,5);returned()
        """)

    def test_movement_is_per_second_and_stops_on_release(self):
        self.lua.execute("""
            keys={MOVE_FRONT=true,MOVE_RIGHT_SUB=true}
            move(.02)
            near(joints.COG.p.x,.1+.02/math.sqrt(2))
            near(joints.COG.p.z,.3-.02/math.sqrt(2))
            for i=1,49 do move(.02) end
            near(joints.COG.p.x,.1+1/math.sqrt(2))
            near(joints.COG.p.z,.3-1/math.sqrt(2))
            assert(cleared==50 and neutral==50)
            keys={};move(.02)
            view={w=math.sqrt(.5),x=0,y=math.sqrt(.5),z=0};move(.02)
            near(joints.COG.p.x,.1+1/math.sqrt(2))
            keys={MOVE_FRONT=true};move(.04)
            near(joints.COG.p.x,.1+1/math.sqrt(2)-.04)
            assert(viewer.pos.x==0 and viewer.pos.z==0)
            click('Stop');tick(time+.01);returned()
            hook({nil,92});assert(cleared==51)
        """)

    def test_switch_keeps_pose_offset_and_rebinds_movement_across_dances(self):
        self.lua.execute("""
            click('Stop');tick(time+.02)
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='one',path='one',pose=true},
                {source=4,name='two',path='two',pose=true},{source=3,name='dance',path='dance'}}end
            click('Refresh');click('Play');tick(time+.02)
            local function next_track(name,x)
                click('Next');tick(time+.02);tick(time+.02)
                assert(group()[1].name==name,report)
                near(joints.COG.p.x,x)
            end
            keys={MOVE_RIGHT=true};move(.02)
            next_track('two',.12)
            move(.02);near(joints.COG.p.x,.14)
            click('Reset position');tick(time+.02);near(joints.COG.p.x,.1)
            move(.02);near(joints.COG.p.x,.12)
            next_track('dance',.1)
            move(.02);near(joints.COG.p.x,.1)
            next_track('one',.1)
            move(.02);near(joints.COG.p.x,.12)
            click('Stop');tick(time+.02);returned()
        """)

    def test_voice_overlay_does_not_swallow_mapped_inputs_or_require_command_hook(self):
        self.lua.execute("""
            voice=true;overlay='PRIO_55'
            device[73]=true
            time=time+.02;callbacks.UpdateMotion();callbacks.PrepareRendering()
            near(joints.COG.p.x,.12)
            move(.02);near(joints.COG.p.x,.14)
            keys.MOVE_RIGHT=true;move(.02);near(joints.COG.p.x,.16)
            typing=true;move(.02);typing=false
            menu=true;move(.02);menu=false
            blocked=true;move(.02);blocked=false
            voice=false;move(.02);voice=true
            overlay='PRIO_60';move(.02)
            near(joints.COG.p.x,.16)
            overlay='PRIO_55';keys={};device={[44]=true};move(.02)
            near(joints.COG.p.z,.28)
            device={};move(.02);near(joints.COG.p.z,.28)
            power=.59;stick={x=-1,y=0}
            time=time+.04;callbacks.UpdateMotion();callbacks.PrepareRendering()
            near(joints.COG.p.x,.14)
            power=0;overlay=nil;device={[73]=true}
            move(.04);near(joints.COG.p.x,.14)
            click('Stop');tick(time+.02);returned()
        """)

    def test_pad_strength_menus_other_players_and_reset(self):
        self.lua.execute("""
            power=.1;stick={x=1,y=0};move(.02)
            power=.59;move(.02,99)
            blocked=true;move(.02);blocked=false
            near(joints.COG.p.x,.1);assert(cleared==0)
            menu=true;move(.02);menu=false
            near(joints.COG.p.x,.1)
            move(.02);near(joints.COG.p.x,.11)
            power=1;move(.02);near(joints.COG.p.x,.13)
            power=0;move(.1);near(joints.COG.p.x,.13)
            click('Reset position');move(.02);near(joints.COG.p.x,.1)
            keys={MOVE_LEFT=true};for i=1,90 do move(.05) end
            near(joints.COG.p.x,-2.9)
            callbacks.reset();returned()
            local count=cleared;hook({nil,92});assert(cleared==count)
        """)
