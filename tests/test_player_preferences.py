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

    def test_stage_brightness_is_shared_and_bounded(self):
        self.lua.execute("""
            assert(c.global.stage_brightness==100 and c.global.effect_brightness==100 and c.global.dancer_light==100)
            c.global.stage_brightness=40
            c.global.effect_brightness=0
            c.global.dancer_light=175
            assert(c.save_global() and writes==1)
            c=reload()
            assert(c.select(first).stage_brightness==40 and c.select(second).effect_brightness==0)
            assert(c.select(second).dancer_light==175 and c.select(first).volume==22)
            saved[global].stage_brightness=-1
            saved[global].effect_brightness=240
            c=reload()
            assert(c.global.stage_brightness==0 and c.global.effect_brightness==200)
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
