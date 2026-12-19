"""Spawn the measured Congalala as a temporary Mesh through the real UI callbacks."""
import unittest

from tests import test_dancers, test_implementer_player, test_monsters


SCENE=r"""
staging=true
viewer.pos={x=9,y=3,z=-6}
local singleton=sdk.get_managed_singleton
function sdk.get_managed_singleton(k)
    if k=='app.GameFlowManager' then return {call=function()return loading end} end
    if k=='app.MissionManager' then return {call=function(_,m)return m==questState end} end
    assert(k~='app.EnemyManager','Virtual playback entered the enemy manager')
    return singleton(k)
end
require('WildsDanceStudio.foot_terrain_probe').ground_reader=function()return function()return 3 end end
local scene={get_address=function()return 100 end}
function scene:call(k,name)
    assert(k=='findGameObject(System.String)')
    if model and model.code==name then return model end
end
sdk.get_native_singleton=function()return scene end
sdk.call_native_func=function(_,_,k)
    if k=='get_Loading' then return streaming end
    assert(k=='get_CurrentScene');return scene
end
created,destroyed,requests,releases=0,0,0,0
function sdk.create_resource(kind,path)
    if kind:find('via.motion.',1,true) and not secondary then return end
    local theme,item=path:match('^Art/WildsDanceStudio/Scenes/(%a+)/([^/]+)$')
    local sets={Veranda=true,Festival=true,Dock=true,Rooftop=true,Garden=true,Dollhouse=true,Castle=true,
        Sundown=true,Moonlit=true,Shared=true,DanceStudio=true}
    assert(sets[theme] and item:match('^%l+%d*%.m') or path=='Art/Model/Character/ch90/021/0000/ch90_021_0000.mesh' or
        kind=='via.character.CollisionShapePresetResource' and path=='Art/WildsDanceStudio/Scenes/Shared/floor.clsp' or
        path=='Art/Model/Character/ch90/021/0000/ch90_021_0000.mdf2' or
        path=='Art/WildsDanceStudio/WhiteStudio/studio.mesh' or
        path=='Art/WildsDanceStudio/WhiteStudio/studio.mdf2' or
        path=='Art/WildsDanceStudio/Nocturne/deck.mdf2' or
        path=='Art/WildsDanceStudio/Nocturne/electric.mdf2' or
        path=='Art/WildsDanceStudio/Nocturne/sweep.mdf2' or
        path=='Art/WildsDanceStudio/Nocturne/ripple.mdf2' or
        path=='Art/WildsDanceStudio/Nocturne/vault.mdf2' or
        path:match('^Art/WildsDanceStudio/Nocturne/%l+%.mesh$') or
        secondary and (path:match('%.chain2$') or path:match('%.jcns$')))
    requests=requests+1
    return {create_holder=function(_,t)
        assert(t==kind..'Holder')
        return {add_ref=function(self)return self end,call=function(_,k)
            assert(k=='get_ResourcePath');return path
        end}
    end,release=function()releases=releases+1 end}
end
function create(name)
    created=created+1
    local stage=name=='WDS Veranda' or name=='WDS Festival' or name=='WDS Dock'
        or name=='WDS Rooftop' or name=='WDS Garden'
        or name=='WDS Dollhouse' or name=='WDS Castle'
        or name=='WDS Sundown' or name=='WDS Moonlit' or name=='WDS DanceStudio'
    local effect=stage or name:match('^WDS %l+%d* %d+$')
    local a=animal(raw)
    a.code=name;a.id=800+created
    local call=a.call
    function a:call(k,v)
        if k=='get_Valid' then return true end
        if k=='set_DrawSelf' then self.draw=v;return end
        if k=='get_Position' then return self.p end
        if k=='set_Position' then self.p=v;return end
        if k=='set_LocalScale' then self.scale=v;return end
        if k=='set_Rotation' and (effect or name=='WDS Nocturne' or name=='WDS White Studio'
            or name:match('Studio Key') or name:match('Studio Fill') or name:match('Studio Rim')) then self.heading=v;return end
        if k=='get_Rotation' then return {w=1,x=0,y=0,z=0} end
        if secondary and v and (k=='createComponent(System.Type)' or k=='getComponent(System.Type)')
            and secondary[v] then
            if k=='createComponent(System.Type)' then
                assert(not self.draw and not self[v])
                self[v]=secondary[v]
            end
            return self[v]
        end
        if k=='createComponent(System.Type)' then
            assert(v=='via.render.Mesh' and self.draw==false)
            local id=1000+created
            self.mesh={get_address=function()return id end,call=function(mesh,m,x,y,z)
                if m=='set_Material' then assert(mesh.setMesh and not mesh[m] and not streaming and not missing) end
                if m=='setMesh' or m=='set_Material' then mesh[m]=x;return end
                if m=='get_HasJoint' then return not missing end
                if m=='getMesh' then return swapped or mesh.setMesh end
                if m=='get_ModelLocalAABB' then
                    local v=empty_bounds and -3.4e38 or 4
                    return {minpos={x=-v,y=-v,z=-v},maxpos={x=v,y=v,z=v}}
                end
                if m=='get_MaterialLinked' then return not unlinked end
                if m=='get_Material' then return mesh.set_Material end
                if name=='WDS DanceStudio' then
                    if m=='getMaterialVariableNum' then return 9 end
                    if m=='getMaterialVariableName' and y>=3 then
                        return ({'Ripple_Emit_Pos','Ripple_Color','Detail_Color_R','Detail_Color_G',
                            'Detail_Color_B','Detail_Color_A'})[y-2]
                    end
                    if m=='setMaterialFloat4' then mesh[y]=z;return end
                end
                if effect or name=='WDS Nocturne' or name=='WDS White Studio' or name:match('Studio Shade') then
                    if m=='getMaterialVariableNum' then return 3 end
                    if m=='getMaterialVariableName' then
                        if y==2 then return 'Emissive_Intensity' end
                        return y==(effect and 0 or 1) and not (x>0 and missing_bank) and 'Emissive_Power' or 'Other'
                    end
                    if m=='getMaterialFloat' then assert(y==2);return name:match('sweep') and 13 or 1 end
                    if m=='setMaterialFloat' and y==2 then
                        if name=='WDS White Studio' then mesh[x]=z
                        elseif x==0 then mesh.gain=z else mesh.bank_gain=z end
                        return
                    end
                end
                if effect then
                    if m=='getMaterialName' then
                        if stage then return 'Ground' end
                        local path=mesh.set_Material:call('get_ResourcePath')
                        return path:find('/sky.mdf2') and 'Vista' or path:find('/hull.mdf2') and 'Hull'
                            or (path:find('/screens.mdf2') or path:find('/trunk.mdf2') or path:find('/lake.mdf2') or path:find('/wall.mdf2')) and 'Pigment'
                            or path:find('/offices.mdf2') and 'Pigment'
                            or (path:find('/halo.mdf2') or path:find('/aura.mdf2')) and 'Warmth' or (path:find('/art.mdf2') or path:find('/trace.mdf2')) and 'Pigment' or name=='WDS vault 1' and 'Firmament' or 'Electric'
                    end
                    if m=='setMaterialFloat' then assert(x==0 and y==0);mesh.level=z;return end
                    if m:match('^set_') then assert(x==false);return end
                end
                if name=='WDS Nocturne' then
                    if m=='get_MaterialNum' then return 9 end
                    if m=='setMaterialsEnable' then
                        assert(x>=1 and x<=8)
                        mesh.visible=mesh.visible or {}
                        mesh.visible[x]=y;return
                    end
                    if m=='getMaterialName' then return x==0 and 'Nocturne' or 'Pulse'..(8-x) end
                    if m=='setMaterialFloat' then
                        assert(x>=1 and x<9 and y==1)
                        mesh[x]=z;mesh.updates=(mesh.updates or 0)+1;return
                    end
                    if m:match('^set_') then assert(x==false);return end
                end
                if name=='WDS White Studio' or name:match('Studio Shade') then
                    if m=='get_MaterialNum' then return cold and 0 or 5 end
                    if m=='getMaterialName' then
                        if name:match('Studio Shade') then return 'Ambient' end
                        return ({'WhiteStudio','Arcade','Arch','Opal','Halo'})[x+1]
                    end
                    if m:match('^set_') then assert(x==false);return end
                end
                if m=='get_MaterialNum' then return cold and 0 or 8 end
                if m=='get_ReadyToDraw' or m=='get_MaterialReady' or m=='get_MeshReady' then return true end
                error(m)
            end}
            return self.mesh
        end
        if k=='getComponent(System.Type)' and v=='via.render.Mesh' then return self.mesh end
        return call(self,k,v)
    end
    return a
end
function sdk.find_type_definition()
    return {get_method=function(_,m)
        return {call=function(_,_,v)
            if m=='create(System.String)' then
                assert(not model)
                model=create(v)
                return model
            end
            assert(m=='destroy(via.GameObject)' and model==v and not model.draw)
            destroyed=destroyed+1;model=nil
        end}
    end}
end
click('Dancers');pick_model('Em0021')
function prepare()
    click('Play');tick(time+.2)
    assert(model and not model.draw and viewer.draw,last_error)
    assert(model.mesh.setMesh and not model.mesh.set_Material)
    tick(time+.02)
    assert(not model.mesh.set_Material)
    tick(time+.02)
    assert(model.mesh.setMesh and model.mesh.set_Material)
end
function dance()
    prepare()
    tick(time+.1)
    assert(model.draw and not viewer.draw and model.p.x==9 and writes==0,last_error)
    assert(model.bones.Hip.pos~=model.bones.Hip.base)
end
"""


class VirtualDancerTest(unittest.TestCase):
    def setUp(self):
        test_implementer_player.PlayerTests.setUp(self)
        self.g.raw=self.lua.table_from(test_monsters.skeleton('Em0021'),recursive=True)
        self.lua.execute(test_dancers.SCENE+test_monsters.HARNESS+SCENE)

    def test_stop_replay_complete_and_recover_hunter(self):
        self.lua.execute("""
            assert(not model and requests==0)
            dance();click('Stop');tick(.5)
            assert(viewer.draw and destroyed==1 and not model and report:find('Stopped | Restored'),report)
            dance();tick(2);tick(2.1)
            assert(viewer.draw and destroyed==2 and not model and report:find('Completed | Restored'),report)
            assert(requests==4 and releases==4 and writes==0)
        """)

    def test_native_secondary_uses_display_only_and_preserves_pose(self):
        self.lua.execute("""
            local count,ready,updates,resets,held=0,false,0,0
            local function item(values)
                return {call=function(self,k,v)
                    if k:sub(1,4)=='set_' then values['get_'..k:sub(5)]=v;return end
                    assert(values[k]~=nil,k)
                    if type(values[k])=='function' then return values[k](v) end
                    return values[k]
                end}
            end
            local layers={item({}),item({})}
            local jc=item({setLayerCount=function(n)count=n end,
                getLayer=function(i)return layers[i+1] end,['update()']=function()
                    assert(model.bones.Hip.pos~=model.bones.Hip.base)
                end})
            local setup=false
            local chain=item({get_Setuped=function()return setup end,get_ValidSecondary=true,
                setupSecondary=function()setup=ready;return setup end,
                getGroupCount=25,resetInertia=function()resets=resets+1 end,
                ['update()']=function()
                    updates=updates+1
                    model.bones.Hip.rot={w=0,x=1,y=0,z=0}
                end})
            secondary={['via.motion.Motion']=item({get_JointsConstructed=true,get_JointCount=318,
                get_SkeletonConstructCount=1}),['via.motion.Chain2']=chain,['via.motion.JointConstraints']=jc}
            prepare();tick(.3);tick(.4);tick(.5);tick(.6)
            assert(model and not model.draw and viewer.draw and count==2 and updates==0,last_error)
            assert(chain:call('get_EnabledCollision')==false and chain:call('get_UpdateTiming')==5)
            ready=true;tick(.65)
            assert(model.draw and updates==1 and not viewer.draw and resets==1,last_error)
            assert(math.abs(model.bones.Hip.rot.x)<.01)
            click('Pause');tick(.68);tick(.8)
            assert(chain:call('get_FreezePose'))
            click('Resume');tick(.9);tick(.95)
            assert(not chain:call('get_FreezePose'))
            callbacks.reset()
            assert(not model and destroyed==1 and viewer.draw and releases==requests and requests==5)
        """)

    def test_no_native_material_binding_before_streaming_and_skeleton_ready(self):
        self.lua.execute("""
            streaming=true;click('Play');tick(.5)
            assert(requests==2 and not model and releases==0)
            streaming=false;missing=true;tick(.6);tick(1)
            assert(model.mesh.setMesh and not model.mesh.set_Material and not model.draw)
            missing=false;streaming=true;tick(2)
            assert(not model.mesh.set_Material and viewer.draw)
            click('Stop');tick(2.5)
            assert(not model and viewer.draw and releases==2)
        """)

    def test_unbuilt_mesh_and_unlinked_material_do_not_start_a_dance(self):
        self.lua.execute("""
            empty_bounds=true;click('Play');tick(.2);tick(.4);tick(.6)
            assert(model and not model.mesh.set_Material and viewer.draw)
            empty_bounds=false;unlinked=true;tick(.7);tick(.8);tick(.9)
            assert(model.mesh.set_Material and not model.draw and viewer.draw)
            unlinked=false;tick(1)
            assert(model.draw and not viewer.draw)
            click('Stop');tick(1.2)
            assert(not model and viewer.draw and releases==2)
        """)

    def test_model_swap_before_material_binding_aborts(self):
        self.lua.execute("""
            click('Play');tick(.2)
            local mesh=model.mesh
            swapped={call=function()return 'other.mesh' end}
            tick(.3);tick(.4)
            assert(not mesh.set_Material and not model and viewer.draw and releases==2)
        """)

    def test_catalog_search_and_selection_through_panel(self):
        self.lua.execute("""
            click('Back to hunter')
            imgui.input_text=function(id,v)
                if id=='##Model search' then return true,'Em0021' end
                assert(id=='##Nearby search' and v=='')
                return false,v
            end
            pick_model('Em0021')
            dance();click('Stop');tick(.6)
            assert(viewer.draw and destroyed==1)
        """)

    def test_virtual_mouth_and_wink_follow_the_embedded_track(self):
        self.lua.execute("""
            wds_import={refresh=function()end,poll=function()
                return {{name='Test',path='vmd.json',expression=true}}
            end}
            fs.glob=function()return {}end
            data.expression={tracks={['あ']={{0,0},{.25,1},{.5,0}},['ウィンク']={{0,0},{.25,1},{.5,0}}}}
            click('Library');click('Refresh');tick(.2)
            dance()
            local function angle(name)
                local q=model.bones[name].rot
                return math.deg(2*math.atan(q.x,q.w))
            end
            local first=angle('Jaw')
            assert(first<6,first)
            tick(time+.25)
            assert(angle('Jaw')>20 and angle('L_EyelidU')>15)
            assert(math.abs(angle('R_EyelidU'))<.01)
            click('Pause');tick(time+.01)
            local held=angle('Jaw')
            tick(time+.4);assert(math.abs(angle('Jaw')-held)<.001)
            click('Resume');tick(time+.01);tick(time+.26)
            assert(math.abs(angle('Jaw')-first)<.01)
            click('Stop');tick(time+.02)
            assert(not model and viewer.draw and destroyed==1 and writes==0)
        """)

    def test_no_track_breathes_only_when_expressions_enabled(self):
        self.lua.execute("""
            dance()
            local q=model.bones.Jaw.rot
            tick(time+.42)
            assert(Q.angle(q,model.bones.Jaw.rot)>.1)
            click('Stop');tick(time+.01)
            require('WildsDanceStudio.playback_controls').global.expression=false
            dance()
            local fixed=model.bones.Jaw.rot
            tick(time+.42)
            assert(Q.angle(fixed,model.bones.Jaw.rot)<.001)
        """)

    def test_blocked_models_and_absent_extension_do_not_request_resources(self):
        self.lua.execute("""
            local V=require('WildsDanceStudio.virtual_dancer')
            local singleton=sdk.get_managed_singleton
            function sdk.get_managed_singleton(name)
                if name~='app.EnemyManager' then return singleton(name) end
                local list={get_size=function()return 150 end}
                return {call=function()return {get_field=function()return list end} end}
            end
            for _,id in ipairs({63,72,150}) do
                local a=V.catalog[id+1]
                local ok,err=pcall(V.prepare,V.selection(a,a.name))
                assert(not ok and err:find(a.reason or 'Add-on missing',1,true),err)
            end
            assert(requests==0 and not model and viewer.draw)
        """)

    def test_material_request_failure_releases_the_pending_mesh(self):
        self.lua.execute("""
            local create=sdk.create_resource
            function sdk.create_resource(kind,path)
                if path:match('%.mdf2$') then return end
                return create(kind,path)
            end
            click('Play');tick(.4)
            assert(requests==1 and releases==1 and not model and viewer.draw)
        """)

    def test_lagiacrus_does_not_bind_material_on_a_different_skeleton(self):
        self.lua.execute("""
            local V=require('WildsDanceStudio.virtual_dancer')
            local a=V.catalog[9]
            local row=V.selection(a,a.name)
            sdk.create_resource=function(kind,path)
                requests=requests+1
                return {create_holder=function()
                    return {call=function()return path end,add_ref=function(h)return h end}
                end,release=function()releases=releases+1 end}
            end
            V.prepare(row)
            time=.4;V.ready(row);time=.6;V.ready(row)
            time=1.6
            local ok,err=pcall(V.ready,row)
            assert(not ok and err:find('Skeleton changed') and not model.mesh.set_Material)
            V.destroy(row)
            assert(not model and viewer.draw and releases==2)
        """)

    def test_material_table_delay_cancel_and_timeout(self):
        self.lua.execute("""
            cold=true;prepare();tick(.5)
            assert(viewer.draw and not model.draw)
            click('Stop');tick(.6)
            assert(viewer.draw and not model and destroyed==1)
            prepare();tick(10)
            assert(not model and viewer.draw and destroyed==2 and last_error:find('timed out'),last_error)
        """)

    def test_reset_during_load_and_pause(self):
        self.lua.execute("""
            prepare();callbacks.reset()
            assert(not model and destroyed==1 and viewer.draw)
            dance();click('Pause');tick(1);callbacks.reset()
            assert(not model and destroyed==2 and viewer.draw and report:find('Reset | Restored'))
        """)

    def test_offline_summon_releases_on_quest_join(self):
        self.lua.execute("""
            offline=true
            dance();online=true;tick(1)
            assert(not model and viewer.draw and report:find('Solo only'),report)
        """)

    def test_session_change_and_scene_loading(self):
        self.lua.execute("""
            online=true;click('Play');tick(.1)
            assert(requests==0 and not model and viewer.draw)
            online=false;prepare();online=true;tick(.4)
            assert(not model and viewer.draw)
            online=false;dance();online=true;tick(1)
            assert(not model and viewer.draw and report:find('Solo only'))
            online=false;prepare();loading=true;tick(1.5)
            assert(not model and viewer.draw and destroyed==3)
        """)

    def test_failed_bind_and_replaced_object(self):
        self.lua.execute("""
            prepare();model.bones.R_Foot2=nil;tick(.4)
            assert(not model and viewer.draw and destroyed==1 and last_error:find('Unsupported monster'),last_error)
            dance()
            local other=create(model.code)
            model=other;tick(.9)
            assert(model==other and viewer.draw and destroyed==1 and not other.p)
            click('Play');tick(1.1)
            assert(model==other and destroyed==1 and not other.p)
        """)

    def test_quest_finish_releases_before_hunter_movement_and_result_blocks_spawn(self):
        self.lua.execute("""
            dance()
            questState='get_IsFixQuestFinish';tick(.5)
            assert(not model and viewer.draw and report:find('Quest ended'),report)
            questState='get_IsQuestResult';click('Play');tick(.7)
            assert(not model and requests==2 and viewer.draw)
            questState=nil;prepare()
            questState='get_IsQuestEndShowing';tick(1)
            assert(not model and destroyed==2 and viewer.draw)
        """)
