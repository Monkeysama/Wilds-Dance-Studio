import re
import unittest
from lupa.lua54 import LuaRuntime
from tests import test_playback_controls as controls
from tests.test_implementer_player import ROOT


class UnifiedLibraryTests(unittest.TestCase):
    def test_credits_follow_imported_song_on_refresh(self):
        lua=LuaRuntime()
        lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        lua.execute("""
            package.path=base..';'..package.path
            local path='WildsDanceStudio/Songs/Unity/A/credits.json'
            fs={glob=function()return {path} end}
            json={load_file=function(p)
                assert(p==path)
                return {motion_author='Maker',camera_author='Lens',original_credit='作者 / Maker'}
            end}
            local lib=require('WildsDanceStudio.implementer_library')
            local imports={{category='Unity',name='A',path='cached',motion='motion.anim',nested=true},
                           {category='Unity',name='B',path='other'}}
            local songs=lib.scan(imports)
            local c=songs[1].credits
            assert(c.motion_author=='Maker' and c.camera_author=='Lens' and c.original_credit=='作者 / Maker')
            assert(not songs[2].credits)
            json.load_file=function()error('broken json')end
            songs=lib.scan(imports)
            assert(#songs==2 and not songs[1].credits and songs[1].path=='cached')
        """)

    def test_assets_and_saved_ids_share_the_player_directory(self):
        lua=LuaRuntime()
        lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        files=[r'WildsDanceStudio\Songs\Unity\Example\motion.json',
               r'WildsDanceStudio\Songs\Unity\Example\camera.json',
               r'WildsDanceStudio\Songs\Unity\Example\expression.json',
               r'WildsDanceStudio\Songs\Unity\Example\background.json',
               r'WildsDanceStudio\Songs\Unity\Example\music.ogg',
               r'WildsDanceStudio\Songs\Unity\Example\music.mp3',
               r'WildsDanceStudio\Songs\VMD\Full\motion.vmd',
               r'WildsDanceStudio\Songs\VMD\Full\music.ogg',
               r'WildsDanceStudio\Songs\Unity\Example\backup\motion.json',
               r'WildsDanceStudio\animation\Example_bones.json',
               r'MMD Implementer\animation\Example_bones.json']
        lua.globals().glob=lambda regex: lua.table_from([p for p in files if re.fullmatch(regex,p)])
        lua.execute(r"""
            package.path=base..';'..package.path
            local old=[[WildsDanceStudio\Songs\Unity\Example\motion.json]]
            local raw={path='WildsDanceStudio/Cache/2-example.json',name='Full'}
            fs={glob=glob,read=function(path)return path end}
            json={load_string=function(path)
                if path:find('song_settings') then
                    return {songs={[old]={height=.17},['vmd/Full']={volume=34}}}
                end
                return {Favorites={old},Recent={'[VMD] Full',old},
                    Playlist={old,'[VMD] Full'}}
            end}
            local controls=require('WildsDanceStudio.playback_controls')
            local lib=require('WildsDanceStudio.implementer_library')
            local entries=lib.scan({raw})
            assert(#entries==2)
            local entry=entries[2]
            local dir='WildsDanceStudio/Songs/Unity/Example/'
            assert(entry.path==dir..'motion.json',entry.path)
            assert(entry.camera==dir..'camera.json')
            assert(entry.expression==dir..'expression.json')
            assert(entry.background==dir..'background.json')
            assert(entry.music==dir..'music.ogg')
            assert(lib.index('Favorites',entry)==1 and lib.index('Recent',entry)==2)
            local playlist=lib.filter(entries,7,'')
            assert(playlist[1]==entry and playlist[2].import==raw)
            assert(controls.select(entry).height==.17 and controls.select(entries[1]).volume==34)
        """)
        files[:9]=[]
        lua.execute("""
            assert(#require('WildsDanceStudio.implementer_library').scan()==0)
        """)


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.player=controls.PlaybackControlsTest()
        self.player.setUp()
        self.lua=self.player.lua
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            local input=require('WildsDanceStudio.return_input')
            input.poll=function()return false end
            lib.scan=function()return {{source=2,name='a',path='a'},{source=2,name='b',path='b'}}end
            click('Refresh');choose('Dance','a')
        """)

    def test_cache_follows_selected_song_while_footer_keeps_status_and_credit(self):
        self.lua.execute("""
            local panel=require('WildsDanceStudio.player_panel')
            local W=require('WildsDanceStudio.player_widgets')
            local prefs=require('WildsDanceStudio.playback_controls').global
            prefs.language='en'
            wds_import={}
            local v={cast={{}},index=1,group=1,entries={{source=2,name='one',import={cached=true}},
                {source=2,name='two',import={cached=false}},{source=2,name='three'}},
                names={'one','two','three'},query='',options={},status='Ready',errors={}}
            local draw,labels=W.text
            W.text=function(x,y,label,...)
                if label then labels[label]=y end
                return draw(x,y,label,...)
            end
            for i=1,3 do
                labels={};v.index=i
                panel.draw(v)
                assert(labels.Dance and labels.Ready and labels.Dance<labels.Ready)
                assert(labels.Cached==(i==1 and labels.Dance or nil))
                assert(labels.Imported==(i==2 and labels.Dance or nil))
                assert(labels['Version: v1.3.4  ·  Author: MK']==labels.Ready)
            end
            prefs.language='zh'
            labels={};panel.draw(v)
            assert(labels['就绪'] and labels['版本：v1.3.4  ·  作者：MK']==labels['就绪'])
        """)

    def test_song_controls_are_inline_and_stay_on_the_current_track(self):
        self.lua.execute("""
            local W=require('WildsDanceStudio.player_widgets')
            local old_tab,old_slider=W.tab,W.slider
            local tabs,volumes={},{}
            W.tab=function(id,...)
                tabs[#tabs+1]=id
                return old_tab(id,...)
            end
            W.slider=function(id,x,y,w,value,...)
                if id=='Volume (%)' then volumes[#volumes+1]=value end
                return old_slider(id,x,y,w,value,...)
            end
            click(nil)
            assert(table.concat(tabs,',')=='Library,Dancers,Stage setup,Settings')
            assert(#volumes==0)
            click('Song settings');slide('Volume (%)',37)
            choose('Dance','b');click(nil)
            assert(volumes[#volumes]==100)
            choose('Dance','a');click(nil)
            assert(volumes[#volumes]==37)
            click('Hide song settings')
            local n=#volumes
            click(nil);click('Settings');click('Song settings')
            assert(#volumes==n)
            click('Library');click('Song settings')
            assert(#volumes>n)
        """)

    def test_shared_volume_follows_track_changes_and_restores_per_song_levels(self):
        self.lua.execute("""
            local W=require('WildsDanceStudio.player_widgets')
            local slider,last=W.slider
            W.slider=function(id,x,y,w,value,...)
                if id=='Volume (%)' then last=value end
                return slider(id,x,y,w,value,...)
            end
            slide('Volume (%)',37)
            click('Settings');click('Use one volume for all songs');click('Library')
            choose('Dance','b');click(nil);near(last,37)
            slide('Volume (%)',14)
            choose('Dance','a');click(nil);near(last,14)
            click('Settings');click('Use one volume for all songs');click('Library')
            click(nil);near(last,37)
            choose('Dance','b');click(nil);near(last,100)
        """)

    def test_link_nav_and_full_width_background_across_room_states(self):
        self.lua.execute("""
            wds_link={now=function()return 3 end}
            local link=require('WildsDanceStudio.link_client')
            local panel=require('WildsDanceStudio.player_panel')
            local W=require('WildsDanceStudio.player_widgets')
            local tab,box,finish=W.tab,W.box,W.finish
            local tabs,covered
            local draw_button=W.button
            W.button=function(id,...)
                assert(id~='Show invite' and id~='Hide invite' and id~='Manual profile' and id~='Cancel profile')
                assert(id~='Recognize hunter' and id~='Wait peer' and id~='Share motion')
                return draw_button(id,...)
            end
            W.tab=function(id,...)
                tabs[#tabs+1]=id
                return tab(id,...)
            end
            W.box=function(x,y,w,h,c,...)
                if x==0 and w==W.width and (c==W.slate or c==W.ink) then
                    assert(y<=covered,'transparent gap before '..y)
                    covered=math.max(covered,y+h)
                end
                return box(x,y,w,h,c,...)
            end
            W.finish=function(h)
                assert(h<=covered,'transparent footer')
                return finish(h)
            end
            local v={link=link,entries={},catalog={},index=1,cast={{}}}
            local function render()
                tabs,covered={},0
                button='##Link';panel.draw(v);button=nil
                assert(table.concat(tabs,',')=='Library,Dancers,Stage setup,Link,Settings')
            end
            for _,width in ipairs({380,910}) do
                imgui.calc_item_width=function()return width end
                link.session,link.notice,link.room,v.current=nil,nil,nil,nil
                render()
                link.notice='lobby';render()
                local p={key={short='ABC'},id=42,auth=true,offset=0}
                link.session={peers={[42]=p},id=1}
                link.rows={count=2,visible={},peers={},choices={{short='ABC',name='Same Name'}}}
                link.notice=nil;render()
                link.notice='profile_failed';render()
                link.notice=nil;link.profile={key=p.key,id=42};render()
                link.rows.peers.ABC=p.key;render()
                link.failure={phase='connecting',reason='transport',code=5003};render()
                link.failure=nil
                p.phase,p.offset,p.since,p.auth='routing',nil,1,nil
                render()
                p.phase,p.offset,p.auth='connected',0,true
                link.profile=nil
                link.room={entry={name='Test',tracks={{},{}}},seats={{short='SELF',key=1,track=1},{key=42,track=2}},
                           layout=1,spacing=1,phase='open',stage=3}
                render()
                link.room.phase,link.room.at='countdown',5;render()
                link.room=nil
                p.invite={entry={name='Test'},track=2,layout=1,seat=2,stage=3,spacing=1,
                    seats={{short='ABC',track=1},{short='SELF',track=2}}};render()
                v.current={follow={},time=1,speed=1,entry={name='Test'}};render()
            end
        """)

    def test_language_and_cleanup_are_available_without_any_songs(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {}end
            wds_import={canClean=true,refresh=function(clean) cleaned=clean end,poll=function()return {}end}
            click('Refresh');tick(.2)
            click('Settings');click('Chinese')
            local config=require('WildsDanceStudio.playback_controls').global
            assert(config.language=='zh')
            click('Library');choose('Source','VMD')
            click('Clean unused cache')
            assert(cleaned)
            click('Language')
            assert(config.language=='en')
        """)

    def test_edit_playing_song_from_both_panels_even_after_removing_its_row(self):
        self.lua.execute("""
            local methods
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(_,web)methods=web.methods end}
            package.loaded['WildsDanceStudio.implementer_player']=nil
            require('WildsDanceStudio.implementer_player')
            local read,send=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            local function edit(cmd,id) return send({cmd=cmd,value=id}) end
            click('Add to playlist');choose('Dance','b');click('Add to playlist')
            choose('Source','Playlist');choose('Dance','a')
            click('Play');tick(.1);tick(.35)
            local before=read({}).playing.time
            local empty=edit('source',5)
            assert(empty.index==0 and #empty.rows==0 and empty.track.name=='a')
            assert(not edit('Favorite','b').track.favorite)
            local added=edit('Favorite','a')
            assert(added.track.favorite and added.index==1 and #added.rows==1 and saved=='WildsDanceStudio/library.json')
            assert(edit('source',7).index==1)
            local narrowed=edit('search','b')
            assert(narrowed.index==0 and #narrowed.rows==1 and narrowed.track.name=='a')
            assert(narrowed.playing.time==before and not narrowed.busy)
            assert(edit('search','').index==1)
            local moved=edit('down','a')
            assert(moved.index==2 and moved.rows[1].name=='b')
            click('Move up');assert(read({}).index==1)
            local v=edit('Add to playlist','a')
            assert(v.index==0 and #v.rows==1 and v.track.name=='a' and not v.track.listed)
            assert(not v.busy and not v.playing.paused and v.playing.time==before)
            click('Pause');click('Unfavorite');click('Add to playlist')
            tick(.5)
            v=read({})
            assert(v.index==2 and v.rows[2].name=='a' and v.track.listed and not v.track.favorite)
            assert(v.playing.paused and v.playing.time==before and motion.value==1)
            click('Remove from playlist')
            assert(edit('Favorite','a').track.favorite)
            assert(edit('Next').busy);tick(.6);tick(.7)
            v=read({})
            assert(v.playing and v.track.name=='b' and v.index==1 and #v.rows==1)
            assert(not edit('Favorite','a').track.favorite)
            click('Stop');tick(.8)
            choose('Source','Favorites');choose('Dance','a')
        """)

    def test_removing_active_favorite_keeps_successor_and_stops_on_empty_repeat(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=2,name='a',path='a'},{source=2,name='b',path='b'},
                {source=2,name='c',path='c'}}end
            click('Refresh')
            for _,name in ipairs({'a','b','c'}) do choose('Dance',name);click('Favorite') end
            choose('Source','Favorites');choose('Dance','b');choose('Playback order','In order')
            click('Play');tick(.1);click('Unfavorite')
            tick(1.2);tick(1.3)
            assert(position() and report:find('\\nc\\n'),report)
            click('Unfavorite');click('Previous');tick(1.4);tick(1.5)
            assert(position() and report:find('\\na\\n'),report)
            require('WildsDanceStudio.playback_controls').global.order=3
            click('Unfavorite');click('Next');tick(1.6)
            assert(position() and motion.value==1)
            tick(2.6);tick(2.8);tick(4)
            assert(not position() and motion.value==0,report)
        """)

    def test_playlist_keeps_motion_paused_between_songs_and_stop_cancels(self):
        self.lua.execute("""
            click('Favorite');click('Add to playlist');choose('Dance','b');click('Add to playlist')
            choose('Source','Playlist');choose('Dance','a');choose('Playback order','Repeat list')
            click('Play');tick(.1);tick(1.2);tick(1.3)
            assert(report:find('\\nb\\n') and motion.value==1,report)
            assert(callbacks.gui()==false and changes==1 and not menu)
            tick(1.8);tick(1.9);assert(report:find('\\nb\\n') and motion.value==1)
            assert(callbacks.gui()==false and changes==1 and not menu)
            click('Next');tick(2.1);click('Stop');tick(3);tick(4)
            assert(menu and callbacks.gui()~=false and changes==2)
            assert(motion.value==0)
            choose('Source','Favorites');choose('Dance','a');click('Unfavorite')
            choose('Source','Recent');choose('Dance','b')
        """)
    def test_pose_holds_indefinitely_and_never_advances_playlist(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='pose',path='pose',pose=true},{source=3,name='next',path='next'}}end
            local config=require('WildsDanceStudio.playback_controls').global
            config.order=3;config.loop=true
            data.frames[2].bones=data.frames[1].bones
            click('Refresh');click('Play');tick(.1);tick(11);tick(3600)
            assert(motion.value==1 and report:find('pose') and not report:find('Completed'),report)
            click('Stop');tick(3601);tick(3603)
            assert(motion.value==0 and report:find('Stopped | Restored',1,true),report)
        """)

    def test_pose_playlist_navigation_from_both_panels(self):
        self.lua.execute("""
            local methods
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(_,web)methods=web.methods end}
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=4,name='one',path='one',pose=true},
                {source=4,name='two',path='two',pose=true},{source=4,name='three',path='three',pose=true},
                {source=3,name='dance',path='dance'}}end
            package.loaded['WildsDanceStudio.implementer_player']=nil
            require('WildsDanceStudio.implementer_player')
            local read,send=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            local function check(name)
                tick(time+.1);tick(time+.05)
                local v=read({})
                assert(v.playing and not v.busy and v.track.name==name and motion.value==1,report)
            end
            for _,name in ipairs({'three','one','two'}) do choose('Dance',name);click('Add to playlist') end
            choose('Dance','three');click('Play');check('three')
            assert(send({cmd='source',value=7}).index==1)
            click('Previous');check('two')
            click('Next');check('three')
            choose('Dance','one');check('one')
            assert(send({cmd='Next'}).busy);check('two')
            assert(send({cmd='Previous'}).busy);check('one')
            assert(send({cmd='select',value=3}).busy);check('two')
            choose('Source','Unity dance')
            assert(read({}).index==0)
            choose('Dance','dance');check('dance')
            assert(send({cmd='search',value='one'}).index==0)
            assert(send({cmd='source',value=4}).index==0)
            assert(send({cmd='Next'}).busy);check('one')
            assert(not send({cmd='Next'}).busy)
            click('Stop');tick(time+.1)
            assert(motion.value==0)
        """)

    def test_shuffle_never_repeats_the_current_track(self):
        self.lua.execute("""
            local lib=require('WildsDanceStudio.implementer_library')
            assert(lib.next_index(1,1,4)==1)
            assert(not lib.next_index(1,0,4,1))
            assert(lib.next_index(1,1,4,1)==1)
            for i=1,10 do
                local auto,manual=lib.next_index(i,10,4),lib.next_index(i,10,4,1)
                assert(auto~=i and auto>=1 and auto<=10)
                assert(manual~=i and manual>=1 and manual<=10)
            end
            assert(lib.next_index(1,3,4,-1)==3)
            for mode=1,3 do assert(lib.next_index(3,3,mode,1)==1) end
            assert(not lib.next_index(2,2,2))
        """)

    def test_shuffle_next_uses_the_filtered_list_from_both_panels_and_shortcut(self):
        self.lua.execute("""
            local methods
            reff_native={is_visible=function()return true end}
            package.loaded['reff.sdk']={register=function(_,web)methods=web.methods end}
            local lib=require('WildsDanceStudio.implementer_library')
            lib.scan=function()return {{source=2,name='a',path='a'},{source=2,name='b',path='b'},
                {source=2,name='c',path='c'},{source=3,name='d',path='d'}}end
            package.loaded['WildsDanceStudio.implementer_player']=nil
            require('WildsDanceStudio.implementer_player')
            local read,send=methods['monkeysama.wds.state'],methods['monkeysama.wds.action']
            choose('Source','VMD');choose('Dance','a')
            click('Play');tick(.1)
            assert(send({cmd='global',key='order',value=4}).settings.order==4)
            local draws={}
            math.random=function(n) draws[#draws+1]=n;return n end
            assert(send({cmd='Next'}).busy);tick(.2);tick(.25)
            assert(read({}).track.name=='c','REFF Next ignored shuffle')
            choose('Playback order','In order');assert(read({}).settings.order==2)
            choose('Playback order','Shuffle');assert(read({}).settings.order==4)
            click('Next');tick(.3);tick(.35)
            assert(read({}).track.name=='b','REF Next ignored shuffle')
            local controls=require('WildsDanceStudio.playback_controls')
            controls.global.shortcuts=true
            require('WildsDanceStudio.return_input').focused=function()return true end
            controls.shortcut=function()return 'next' end
            tick(.4);controls.global.shortcuts=false;tick(.45)
            assert(read({}).track.name=='a','shortcut ignored shuffle')
            assert(send({cmd='select',value=2}).busy);tick(.5);tick(.55)
            assert(read({}).track.name=='b')
            assert(send({cmd='source',value=3}).index==0)
            assert(send({cmd='Next'}).busy);tick(.6);tick(.65)
            assert(read({}).track.name=='d')
            assert(send({cmd='source',value=2}).index==0)
            assert(send({cmd='Next'}).busy);tick(.7);tick(.75)
            assert(read({}).track.name=='c','shuffle excluded a row when the playing track was filtered out')
            tick(1.8);tick(1.9)
            assert(read({}).track.name=='b','auto-advance ignored shuffle')
            assert(table.concat(draws,',')=='2,2,2,1,3,2')
        """)

    def test_controller_shortcuts_fire_once(self):
        self.lua.execute("""
            local keys=require('WildsDanceStudio.playback_controls')
            local bits={LStickPush=8,LUp=4,LRight=2,LDown=1,LLeft=16,RStickPush=32,RDown=64}
            local held,connected=12,true
            reframework={is_key_down=function()return false end}
            sdk.get_native_singleton=function()return {}end
            sdk.find_type_definition=function()return {get_field=function(_,k)
                return {get_data=function()return bits[k]end} end}end
            sdk.call_native_func=function()return {call=function(_,m)
                if m=='get_Connecting' then return connected end
                return held end}end
            assert(keys.shortcut()=='pause');assert(not keys.shortcut())
            held=10;assert(keys.shortcut()=='next')
            held=9;assert(keys.shortcut()=='stop')
            connected=false;assert(not keys.shortcut())
            connected=true;assert(not keys.shortcut(),'held while reconnecting')
            held=0;assert(not keys.shortcut())
            held=12;assert(keys.shortcut()=='pause')
            held=0;assert(not keys.shortcut())
            held=24;assert(keys.shortcut()=='play');assert(not keys.shortcut())
            json.dump_file=function()return true end
            assert(not keys.rebind('pad_play','R3 + A'))
            assert(not keys.shortcut())
            held=96;assert(keys.shortcut()=='play')
            reframework.is_key_down=function(_,n)return n==17 or n==118 end
            assert(keys.shortcut()=='stop')
        """)
