"""Drive the actual REF UI callbacks, P3 tracks and handoff on a deterministic clock."""
import unittest

from tests import test_implementer_player as player


class PlaybackControlsTest(unittest.TestCase):
    def setUp(self):
        self.h=player.PlayerTests()
        self.h.setUp()
        self.lua=self.h.lua
        self.lua.execute(r"""
            local storage={}
            menu=true
            changes=0
            reframework={
                is_drawing_ui=function()return menu end,
                mcp_set_draw_ui=function(_,open) changes=changes+1;menu=open end
            }
            local selected
            local sliders,combos={},{}
            function imgui.combo(key,index,values)
                key=key:gsub('^##','')
                local next=combos[key]
                combos[key]=nil
                if next then
                    for i,v in ipairs(values) do if v==next then return true,i end end
                    error('Unknown option: '..next)
                end
                return false,index
            end
            function imgui.slider_float(key,value)
                key=key:gsub('^##','')
                local next=sliders[key]
                sliders[key]=nil
                selected=key
                return next~=nil,next or value
            end
            function imgui.is_item_active()return selected=='Position (s)' and dragging end
            function slide(key,v)
                if key~='Position (s)' then click('Song settings') end
                sliders[key]=v;click(nil);assert(not sliders[key],key)
            end
            function choose(key,v)
                if key=='Speed' or key=='Loop' or key=='Camera' then click('Settings')
                elseif key=='Keep pitch' or key=='Music outro' then click('Song settings')
                else click('Library') end
                if key=='Loop' or key=='Camera' or key=='Keep pitch' or key=='Music outro' then
                    click(key)
                else
                    combos[key]=v;click(nil);assert(not combos[key],key)
                end
                click('Library')
            end
            function position()
                local clock=require('WildsDanceStudio.implementer_player')
                return select(2,clock())
            end
            function near(a,b)assert(a and math.abs(a-b)<.0001,tostring(a)..' ~= '..tostring(b))end
            function json.dump_file(path,values)
                storage[path]=values
                saved=path
                return true
            end
            local original=json.load_file
            function json.load_file(path)
                if path:find('song_settings') then return storage[path] end
                return original(path)
            end
        """)

    def test_choreography_is_saved_per_song(self):
        self.lua.execute('''
            local C=require('WildsDanceStudio.playback_controls')
            local a=C.select({path='a'})
            a.choreography,a.original_camera=2,false
            assert(C.save_song(a))
            local b=C.select({path='b'},a)
            assert(b.choreography==1 and b.original_camera)
            local restored=C.select({path='a'},b)
            assert(restored.choreography==2 and not restored.original_camera)
        ''')

    def test_play_shortcut_starts_selected_track_once_with_menu_closed(self):
        self.lua.execute("""
            local C=require('WildsDanceStudio.playback_controls')
            local Input=require('WildsDanceStudio.return_input')
            local keyboard={}
            reframework.is_key_down=function(_,k)return keyboard[k] end
            local focus=true
            Input.focused=function()return focus end
            local lookup=sdk.get_managed_singleton
            sdk.get_managed_singleton=function(name)
                if name~='app.GUIManager' then return lookup(name) end
            end
            click('Settings');click('Playback shortcuts')
            assert(C.global.shortcuts)
            keyboard[17],keyboard[116]=true,true
            tick(.01);tick(.02);assert(not position())
            keyboard[116]=nil;menu=false;tick(.03)
            keyboard[116]=true;focus=false;tick(.04);tick(.05);assert(not position())
            keyboard[116]=nil;focus=true;tick(.06)
            local shown=true
            reff_native={is_visible=function()return shown end,is_input_blocking=function()return true end}
            keyboard[116]=true;tick(.061);assert(not position())
            shown=false;tick(.062);assert(not position())
            keyboard[116]=nil;tick(.063)
            keyboard[116]=true;tick(.07);tick(.08);tick(.18)
            near(position(),.1)
            keyboard[116]=nil;keyboard[117]=true;tick(.2);tick(.3)
            local paused=position();tick(.4);near(position(),paused)
            keyboard[117]=nil;keyboard[118]=true;tick(.41)
            assert(not position() and not menu)
            keyboard[118]=nil;tick(.42)
            assert(not C.rebind('kbd_play','F9'))
            keyboard[116]=true;tick(.44);tick(.45);assert(not position())
            keyboard[116]=nil;keyboard[120]=true;tick(.46)
            keyboard[120]=nil;keyboard[118]=true;tick(.47);tick(.48)
            assert(not position())
            keyboard[118]=nil;keyboard[120]=true;tick(.49);tick(.50)
            assert(position())
        """)

    def test_reff_and_native_share_gaze_and_slope_controls(self):
        self.lua.execute("""
            local methods
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(_,web)methods=web.methods end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            require('WildsDanceStudio.implementer_player')
            local read,send=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            assert(read({}).settings.gaze_mode==2)
            click('Settings');click('Eye and mouth settings');click('Endfield vowels')
            click('Slope settings');click('Slope correction')
            assert(not read({}).settings.terrain and not read({}).settings.ef_mouth)
            assert(send({cmd='global',key='gaze_mode',value=3}).settings.gaze_mode==3)
            click(nil)
            assert(send({cmd='global',key='gaze_mode',value=5}).settings.gaze_mode==3)
            assert(send({cmd='global',key='gaze_blend',value=2}).settings.gaze_blend==.5)
            assert(send({cmd='global',key='terrain_gain',value=.7}).settings.terrain_gain==.7)
        """)

    def test_reff_and_native_volume_share_the_same_setting(self):
        self.lua.execute("""
            local methods
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(_,web)methods=web.methods end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            require('WildsDanceStudio.implementer_player')
            local read,send=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            assert(send({cmd='song',key='volume',value=37}).song.volume==37)
            click('Settings');click('Use one volume for all songs')
            assert(read({}).settings.shared_volume and read({}).song.volume==37)
            assert(send({cmd='song',key='volume',value=0}).song.volume==0)
            assert(saved=='WildsDanceStudio/settings.json')
            click('Library');slide('Volume (%)',63)
            assert(saved=='WildsDanceStudio/settings.json' and read({}).song.volume==63)
            send({cmd='song',key='height',value=.3})
            local state=send({cmd='global',key='shared_volume',value=false})
            assert(state.song.volume==37 and state.song.height==.3)
        """)

    def test_reff_uses_the_same_playback_without_opening_the_ref_menu(self):
        self.lua.execute("""
            local methods
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(id,web,native)
                assert(id=='monkeysama.wds' and native==reff_native)
                methods=web.methods
            end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            require('WildsDanceStudio.implementer_player')
            local read,send=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            local state=read({lang='zh'})
            assert(#state.rows==1 and #state.stages==14 and not read({revision=state.revision}).rows)
            assert(state.stages[12].name=='月夜花园' and state.stages[13].name=='深色舞台')
            assert(state.stages[14].name=='蓝色预览')
            assert(send({cmd='global',key='midnight',value=true}).settings.midnight)
            menu=false
            assert(send({cmd='Play'}).busy);tick(0)
            assert(send({cmd='pause',value=true}).playing.paused)
            near(send({cmd='seek',value=.5}).playing.time,.5)
            near(send({cmd='jump',value=.1}).playing.time,.6)
            tick(.05)
            near(read({}).playing.time,.6)
            click('Resume')
            assert(not read({}).playing.paused)
            send({cmd='Stop'});tick(.1)
            assert(not read({}).playing and not menu and changes==0)
        """)

    def test_hud_and_ref_menu_are_independent_during_playback(self):
        self.lua.execute("""
            assert(callbacks.gui and callbacks.gui()~=false)
            click('Play');assert(menu);tick(0)
            assert(not menu and changes==1 and callbacks.gui()==false)
            menu=true
            click('Pause');tick(.25);tick(.5)
            assert(menu and changes==1 and callbacks.gui()==false)
            click('Settings');click('Hide UI during dances')
            assert(callbacks.gui()~=false and saved=='WildsDanceStudio/settings.json')
            click('Hide UI during dances')
            assert(callbacks.gui()==false)
            click('Library');click('Resume');menu=false
            tick(.6);tick(2);assert(not menu and callbacks.gui()==false)
            tick(2.1);assert(menu and changes==2 and callbacks.gui()~=false)
            menu=false;tick(3);assert(not menu and changes==2)
        """)

    def test_disabled_hud_setting_does_not_disable_menu_control(self):
        self.lua.execute("""
            click('Settings');click('Hide UI during dances')
            click('Play');tick(0)
            assert(not menu and callbacks.gui()~=false)
            click('Stop');tick(.2)
            assert(menu and changes==2 and callbacks.gui()~=false)
        """)

    def test_visibility_on_start_failure_reset_and_failed_restore(self):
        self.lua.execute("""
            data.frameCount=7;click('Play');tick(0)
            assert(menu and changes==0 and callbacks.gui()~=false)
            data.frameCount=2;click('Play');tick(.1)
            assert(not menu and callbacks.gui()==false)
            callbacks.reset()
            assert(menu and callbacks.gui()~=false)
            click('Play');tick(.2)
            joints.COG.p=Vector3f.new(.1,-.3,.3)
            joints.COG.block_position=true
            click('Stop');tick(.3)
            assert(menu and callbacks.gui()~=false and report:find('Restore pending'))
            joints.COG.block_position=false
            click('Retry restore');tick(.4)
            assert(changes==4)
        """)

    def test_game_ui_without_the_menu_extension(self):
        self.lua.execute("""
            reframework.mcp_set_draw_ui=nil
            click('Play');tick(0)
            assert(menu and callbacks.gui()==false and motion.value==1)
            click('Stop');tick(.2)
            assert(callbacks.gui()~=false and motion.value==0)
        """)

    def test_pause_scrub_step_resume_and_rate(self):
        self.lua.execute("""
            click('Play');tick(10);tick(10.25)
            click('Pause');tick(10.26);tick(13)
            near(position(),.25)
            slide('Position (s)',.6);tick(13.2);near(position(),.6)
            near(joints.Hip.p.x,-.5)
            click('+1 frame');tick(14);near(position(),1)
            tick(15);near(position(),1)
            click('-1 frame');tick(16);near(position(),0)
            slide('Position (s)',.35);tick(17)
            choose('Speed','0.5x');click('Resume');tick(18);tick(18.2)
            near(position(),.45)
            choose('Speed','2x');tick(18.2);tick(18.3);near(position(),.65)
            click('Restart');tick(18.4);near(position(),0)
            click('Stop');tick(19)
        """)
        self.h.restored()

    def test_loop_retains_endpoint_and_releases_when_disabled(self):
        self.lua.execute("""
            choose('Loop','On')
            click('Play');tick(0);tick(1.05)
            assert(not menu and callbacks.gui()==false)
            near(position(),1);near(joints.Hip.p.y,2.2)
            tick(1.06);near(position(),0);assert(motion.value==1)
            assert(changes==1 and callbacks.gui()==false)
            tick(1.26);near(position(),.2)
            choose('Loop','Off')
            tick(2.2);tick(2.3);assert(report:find('Completed'))
            assert(menu and changes==2 and callbacks.gui()~=false)
        """)
        self.h.restored()

    def test_refrain_skips_the_intro_and_keeps_frame_overshoot(self):
        self.lua.execute("""
            data.loopStart=.25
            choose('Loop','On');click('Play');tick(0);tick(1.04)
            near(position(),.29)
            tick(1.78);near(position(),.28)
            click('Pause');tick(2);near(position(),.28)
            click('Restart');tick(2.1);near(position(),0)
            choose('Loop','Off');click('Resume');tick(2.2);tick(3.3);tick(3.4)
            assert(report:find('Completed'))
        """)
        self.h.restored()

    def test_decoder_wrap_is_not_a_seek(self):
        self.lua.execute("""
            local Clock=require('WildsDanceStudio.playback_clock')
            local api={}
            function api.set_loop(_,start) point=start;return true end
            local at=0
            function api.update(_,jump) last_seek=jump;return jump or at,'Playing' end
            local s={time=0,first=0,last=16,loops=0,last_clock=0,speed=1,volume=50,
                options={speed=1,volume=50,loop=true},clip={duration=16,loop_start=1},
                audio={stream=1,seconds=0,api=api,length=16}}
            s.time=Clock.sample(s,0);near(point,1)
            at=15.98;s.time=Clock.sample(s,at)
            at=1.02;s.time=Clock.sample(s,16.02)
            near(s.time,1.02);assert(s.loops==1 and last_seek==nil)
            s.seek=.2;s.time=Clock.sample(s,16.1);near(s.time,.2);assert(s.loops==1)
            s.first=.1;s.last=8;s.time=Clock.sample(s,16.2);assert(point==nil)
        """)

    def test_pause_freezes_the_last_presented_frame_while_bass_drains(self):
        self.lua.execute("""
            local Clock=require('WildsDanceStudio.playback_clock')
            local s={time=4,last_clock=2,paused=true,speed=2,volume=35,
                options={speed=2,volume=35},clip={duration=10},
                audio={stream=1,seconds=4,api={update=function(_,jump,hold)
                    if jump then requested=jump end
                    return 4.11,'Paused'
                end}}}
            s.time=Clock.sample(s,2.02)
            near(s.time,4);near(requested,4)
            near(Clock.sample(s,2.1),4)
        """)

    def test_song_settings_isolation_and_reselect(self):
        self.lua.execute(r"""
            fs.glob=function(pattern)
                if pattern:find('Songs',1,true) then
                    return {'WildsDanceStudio/Songs/Unity/See Tinh/motion.json','WildsDanceStudio/Songs/Unity/Away/motion.json'}
                end
                return {}
            end
            click('Refresh');choose('Dance','See Tinh')
            choose('Speed','0.5x');choose('Loop','On')
            slide('Volume (%)',27)
            assert(saved=='WildsDanceStudio/song_settings.json')
            choose('Dance','Away')
            click('Play');tick(1);tick(1.5);near(position(),.25)
            assert(report:find('Volume 100%%') and report:find('Loop On'))
            click('Stop');tick(2)
            choose('Dance','See Tinh')
            click('Play');tick(3);tick(3.5);near(position(),.25)
            assert(report:find('Volume 27%%') and report:find('Loop On'))
            callbacks.reset()
        """)
        self.h.restored()

    def test_reload_selects_import_by_source_name_even_if_cache_changed(self):
        self.lua.execute("""
            local module='WildsDanceStudio.playback_controls'
            local entry={path='cache/first',import={name='Dance.vmd'}}
            local controls=require(module)
            local options=controls.select(entry)
            local values={}
            function json.dump_file(path,data) values[path]=data end
            controls.set_global('camera',true)
            controls.set_global('speed',1.25)
            options.volume=22
            controls.set_global('loop',true)
            options.height=.2
            options.first=22.5;options.last=24.5
            options.music_delay=.35;options.camera_delay=.25;options.expression_delay=-.15
            options.pitch=true;options.outro=true
            controls.save_song(options)
            fs.read=function(path)return path end
            json.load_string=function(text)return values[text] end
            package.loaded[module]=nil
            controls=require(module)
            entry.path='cache/second'
            local restored=controls.select(entry)
            assert(restored.camera and restored.loop and restored.height==.2)
            assert(restored.volume==22 and restored.speed==1.25)
            assert(restored.pitch and restored.outro and restored.first==22.5 and restored.last==24.5)
            near(restored.music_delay,.35);near(restored.camera_delay,.25);near(restored.expression_delay,-.15)
            local other=controls.select({path='cache/second',import={name='Another.vmd'}},restored)
            assert(other.camera and other.loop and other.speed==1.25 and other.volume==100)
            assert(not other.pitch and not other.outro and other.first==0 and other.last==0)
            assert(other.music_delay==0 and other.camera_delay==0 and other.expression_delay==0)
        """)

    def test_range_start_seek_loop_and_endpoint(self):
        self.lua.execute("""
            data.loopStart=.35
            click('Song settings');click('Timing and range')
            slide('Start (s)',.2);slide('End (s)',.6)
            choose('Loop','On');click('Play');tick(0);near(position(),.2)
            tick(.45);near(position(),.6)
            tick(.46);near(position(),.2)
            click('Pause');tick(.47)
            click('+5 s');tick(.48);near(position(),.6)
            click('Restart');tick(.49);near(position(),.2)
            click('Song settings');slide('Position (s)',.3);tick(.5);click('Set start here')
            slide('Position (s)',.55);tick(.6);click('Set end here')
            click('Library');click('-5 s');tick(.7);near(position(),.3)
            choose('Loop','Off');click('Resume');tick(.8);tick(1.1);near(position(),.55)
            tick(1.2);assert(report:find('Completed'))
        """)
        self.h.restored()

    def test_invalid_range_never_takes_hunter(self):
        self.lua.execute("""
            click('Song settings');click('Timing and range');slide('Start (s)',2)
            click('Play');tick(0)
            assert(last_error:find('Invalid range') and writes==0)
            click('Reset timing');click('Play');tick(.1);near(position(),0)
            callbacks.reset()
        """)
        self.h.restored()

    def test_delays_preroll_scrub_and_outro(self):
        self.lua.execute("""
            local library=require('WildsDanceStudio.implementer_library')
            library.scan=function()return {{name='See Tinh',source=3,path='dance',music='song.mp3',
                     camera='camera',expression='face'}} end
            local camera=require('WildsDanceStudio.implementer_camera')
            camera.bind=function()return {} end
            camera.apply=function(_,t)camera_time=t end
            camera.restore=function()end
            local expr=require('WildsDanceStudio.implementer_expression')
            expr.open=function()return {status='ready'} end
            expr.supported=function()return true end
            expr.apply=function(_,t)face_time=t end
            expr.restore=function()end
            wds_audio={
                open=function(_,_,_,pitch,hold)assert(pitch and hold);audio_time=0;return 1,1.3 end,
                update=function(_,seek,hold)
                    paused=hold
                    if seek then audio_time=seek end
                    if audio_time>=1.3 then return 1.3,'Ended' end
                    return audio_time,hold and 'Paused' or 'Playing'
                end,
                close=function()closed=true end}
            local function frame(t)
                time=t;callbacks.UpdateMotion();callbacks.LockScene();callbacks.BeginRendering()
            end
            click('Refresh');assert(require('WildsDanceStudio.playback_controls').global.camera)
            click('Song settings');click('Timing and range')
            slide('Music delay (s)',.3);slide('Camera delay (s)',.2);slide('Expression delay (s)',-.1)
            choose('Keep pitch','On');choose('Music outro','On')
            click('Play');tick(0);frame(.1);near(position(),.1);assert(paused)
            near(camera_time,0);near(face_time,.2)
            frame(.32);near(audio_time,.02);assert(not paused)
            audio_time=.3;frame(.65);near(position(),.6);near(camera_time,.4);near(face_time,.7)
            click('Pause');frame(.7);slide('Position (s)',.15);frame(.8);assert(paused)
            slide('Music delay (s)',-.1);frame(.9);near(audio_time,.25)
            click('Resume');frame(1);audio_time=1.12;frame(1.9);near(position(),1)
            audio_time=1.18;frame(2);near(position(),1);assert(not closed)
            click('Pause');frame(2.01);near(audio_time,1.18)
            click('Resume');frame(2.1);audio_time=1.3;frame(2.2);frame(2.3)
            assert(closed and report:find('Completed'))
        """)
        self.h.restored()

    def test_media_clock_seek_loop_recovery_and_release(self):
        self.lua.execute("""
            local library=require('WildsDanceStudio.implementer_library')
            library.scan=function()return {{name='See Tinh',source=3,path='dance',music='song.ogg',
                     camera='camera',expression='face',background='bg'}} end
            local bg=require('WildsDanceStudio.implementer_background')
            bg.prepare=function()return {} end
            bg.bind=function()return {} end
            bg.apply=function(_,t)bg_time=t;return true end
            bg.restore=function()bg_stopped=true end
            local camera=require('WildsDanceStudio.implementer_camera')
            camera.bind=function()return {} end
            camera.apply=function(_,t)camera_time=t end
            camera.restore=function()camera_stopped=true end
            local expr=require('WildsDanceStudio.implementer_expression')
            expr.open=function()return {status='ready'} end
            expr.supported=function()return true end
            expr.apply=function(_,t)face_time=t end
            expr.restore=function()face_stopped=true end
            local original=joints.Hip.call
            function joints.Hip:call(method,arg)
                if method=='get_Position' then return {x=0,y=1,z=0} end
                return original(self,method,arg)
            end
            wds_audio={
                open=function() opens=(opens or 0)+1;return 51 end,
                update=function(handle,seek,hold,rate,gain)
                    assert(handle==51)
                    if seek then jumps=(jumps or 0)+1;audio_time=seek end
                    paused=hold;speed=rate;volume=gain
                    if audio_time>=.8 then return .8,'Ended' end
                    return audio_time,hold and 'Paused' or 'Playing'
                end,
                close=function(handle) assert(handle==51);closed=true end}
            local function frame(t)
                time=t;callbacks.UpdateMotion();callbacks.PrepareRendering()
                callbacks.LockScene();callbacks.BeginRendering()
            end
            function synced(t)
                near(position(),t);near(face_time,t);near(camera_time,t);near(bg_time,t)
            end
            click('Refresh');choose('Camera','Off');choose('Camera','On');choose('Loop','On')
            audio_time=0;click('Play');frame(0);frame(.1)
            audio_time=.3;frame(.4);synced(.3)
            dragging=true;slide('Position (s)',.6);frame(.41);synced(.6)
            assert(paused and not jumps)
            dragging=false;click(nil);frame(.42);synced(.6)
            assert(not paused and jumps==1)
            click('Pause');frame(.45)
            slide('Position (s)',.15);frame(.5);synced(.15);assert(paused)
            choose('Speed','2x');slide('Volume (%)',35);frame(.6)
            near(speed,2);near(volume,.35)
            click('Settings');click('Use one volume for all songs');click('Library')
            slide('Volume (%)',12);frame(.602);near(volume,.12)
            click('Settings');click('Use one volume for all songs');click('Library')
            frame(.604);near(volume,.35)
            click('Resume');frame(.61)
            slide('Position (s)',.9);frame(.65);synced(.9)
            frame(.76);synced(1)
            frame(.77);synced(0);near(audio_time,0)
            assert(not closed and opens==1 and not camera_stopped and not bg_stopped)
            click('Pause');frame(.8);callbacks.reset()
            assert(closed and camera_stopped and bg_stopped and face_stopped)
        """)
        self.h.restored()
