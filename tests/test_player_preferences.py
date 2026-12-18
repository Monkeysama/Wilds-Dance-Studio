import unittest
from lupa.lua54 import LuaRuntime
from tests.test_implementer_player import ROOT


class PreferencesTest(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute("""
            package.path=base..';'..package.path
            song='WildsDanceStudio/song_settings.json'
            global='WildsDanceStudio/settings.json'
            writes=0
            saved={[song]={songs={['vmd/First']={volume=22,height=.1,camera=true,speed=2,loop=true}}}}
            fs={read=function(k) if saved[k] then return k end end}
            json={load_string=function(k) return saved[k] end,
                dump_file=function(k,v)
                    if fail then return false end
                    writes=writes+1
                    saved[k]=v
                    return true
                end}
            function reload()
                local module='WildsDanceStudio.playback_controls'
                package.loaded[module]=nil
                return require(module)
            end
            first={import={name='First'}}
            second={path='Songs/Other/motion.json'}
            c=reload()
        """)

    def test_free_camera_defaults_on_and_preserves_opt_out(self):
        self.lua.execute("""
            assert(c.global.free_camera and c.global.camera)
            saved[global]={camera=false}
            c=reload()
            assert(c.global.free_camera and not c.global.camera)
            assert(c.set_global('free_camera',false))
            c=reload()
            assert(not c.global.free_camera and not c.global.camera)
        """)

    def test_bindings_persist_and_reject_duplicates(self):
        self.lua.execute("""
            assert(c.global.kbd_play=='F5' and c.global.mod_pause=='Ctrl')
            assert(c.rebind('kbd_play','F6')=='Shortcut already in use')
            assert(c.rebind('pad_pause',c.global.pad_next)=='Shortcut already in use')
            assert(writes==0)
            assert(not c.rebind('mod_play','Shift'))
            assert(not c.rebind('kbd_play','F6'))
            assert(not c.rebind('pad_stop','R3 + B'))
            assert(c.rebind('mod_play','Ctrl')=='Shortcut already in use')
            fail=true
            assert(c.rebind('kbd_play','X')=='Save failed')
            c=reload()
            assert(c.global.kbd_play=='F6' and c.global.mod_play=='Shift' and c.global.pad_stop=='R3 + B')
            reframework={is_key_down=function(_,k)return k==16 or k==117 end}
            assert(c.shortcut()=='play')
        """)

    def test_pose_options_default_independently_and_survive_reload(self):
        self.lua.execute("""
            assert(c.global.hide_ui and not c.global.hide_pose_ui and c.global.pose_orbit)
            saved[global]={hide_ui=false}
            c=reload()
            assert(not c.global.hide_ui and not c.global.hide_pose_ui and c.global.pose_orbit)
            assert(c.set_global('hide_pose_ui',true) and c.set_global('pose_orbit',false))
            c=reload()
            assert(not c.global.hide_ui and c.global.hide_pose_ui and not c.global.pose_orbit)
        """)

    def test_reff_language_can_follow_or_override_without_changing_native_panel(self):
        self.lua.execute("""
            imgui={load_font=function()end}
            local methods
            package.loaded['reff.sdk']={register=function(_,plugin)methods=plugin.methods end}
            reff_native={is_visible=function()return true end}
            local v={entries={},errors={},cast=require('WildsDanceStudio.formation').new(),status='Ready'}
            require('WildsDanceStudio.reff_player').register(function()return v end)
            local state,act=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            local en=state({lang='en'})
            assert(en.lang=='en' and en.stages[1].name=='Current scene' and writes==0)
            local change={cmd='global',key='reff_language',value='zh',lang='en',language='en'}
            local zh=act(change)
            assert(zh.lang=='zh' and zh.stages[1].name=='当前场景' and zh.status=='就绪')
            assert(reload().global.reff_language=='zh' and not state({lang='en',language='zh'}).stages)
            change.value,change.lang,change.language='en','zh','zh'
            assert(act(change).lang=='en' and reload().global.language=='zh')
            change.value,change.language='auto','en'
            assert(act(change).lang=='zh' and state({lang='en'}).lang=='en')
        """)

    def test_shared_preferences_take_priority_and_survive_reload(self):
        self.lua.execute("""
            assert(c.global.language=='zh' and c.global.hide_ui)
            local o=c.select(first)
            assert(o.camera and not o.loop and o.speed==1 and o.volume==22)
            assert(writes==0)
            for k,v in pairs({music=false,camera=false,expression=false,contacts=false,speed=1.5,loop=true,language='en',hide_ui=false}) do
                assert(c.set_global(k,v))
                assert(saved[global][k]==v)
            end
            assert(writes==8 and o.speed==1.5 and o.loop)
            o.height=.35
            assert(c.save_song(o))
            local stored=saved[song].songs['vmd/First']
            assert(stored.height==.35 and not stored.music and stored.speed==nil and stored.camera==nil)
            c=reload()
            local b=c.select(second)
            assert(c.global.language=='en' and not c.global.hide_ui and stored.hide_ui==nil)
            assert(b.speed==1.5 and b.loop and not b.camera)
            assert(not c.select(first).camera)
            assert(c.set_global('camera',true) and reload().select(second).camera)
            assert(not b.music and not b.contacts and not b.expression)
            assert(b.volume==100 and b.height==0)
            assert(c.select(first).height==.35 and c.select(first).volume==22)
        """)

    def test_shared_volume_survives_reload_without_changing_song_values(self):
        self.lua.execute("""
            local a,b=c.select(first),c.select(second)
            assert(not c.global.shared_volume and c.volume_source(a).volume==22)
            fail=true
            assert(not c.set_global('shared_volume',true,a))
            assert(not c.global.shared_volume and c.global.volume==100)
            fail=false
            assert(c.set_global('shared_volume',true,a))
            assert(c.volume_source(b).volume==22)
            assert(c.set_global('volume',0))
            b.height=.25
            assert(c.save_song(b))
            c=reload()
            a,b=c.select(first),c.select(second)
            assert(c.volume_source(a).volume==0 and c.volume_source(b).volume==0)
            assert(c.set_global('shared_volume',false,b))
            assert(c.volume_source(a).volume==22 and c.volume_source(b).volume==100 and b.height==.25)
        """)

    def test_stage_brightness_is_shared_and_bounded(self):
        self.lua.execute("""
            assert(c.global.stage_brightness==100 and c.global.effect_brightness==100 and c.global.dancer_light==100)
            c.global.stage_brightness=40
            c.global.effect_brightness=0
            c.global.dancer_light=175
            c.global.fill_light=125
            c.global.key_angle=37
            c.global.key_height=0
            assert(c.save_global() and writes==1)
            c=reload()
            assert(c.select(first).stage_brightness==40 and c.select(second).effect_brightness==0)
            assert(c.select(second).dancer_light==175 and c.select(first).volume==22)
            assert(c.global.fill_light==125 and c.global.key_angle==37 and c.global.key_height==0)
            saved[global].stage_brightness=-1
            saved[global].effect_brightness=240
            saved[global].dancer_light=300
            saved[global].key_angle=-110
            saved[global].key_height=82
            c=reload()
            assert(c.global.stage_brightness==0 and c.global.effect_brightness==240 and c.global.dancer_light==250)
            assert(c.global.key_angle==-90 and c.global.key_height==75)
            c.reset_lights()
            assert(c.global.key_angle==-30 and c.global.key_height==25 and c.global.fill_light==100)
        """)

    def test_failed_write_does_not_claim_success(self):
        self.lua.execute("""
            fail=true
            assert(not c.set_global('music',false) and c.global.music)
            local o=c.select(first)
            o.volume=80
            assert(not c.save_song(o))
            assert(c.select(first).volume==22)
        """)
