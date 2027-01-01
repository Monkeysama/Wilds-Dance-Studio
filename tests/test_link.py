"""The live player APIs are replaced only at the roster and transport boundaries."""
import unittest
import json
import shutil
from pathlib import Path
from lupa.lua54 import LuaRuntime
from tests import test_implementer_player as player
from tests import test_native_import as native

ROOT=Path(__file__).resolve().parents[1]


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.lua.globals().base=(ROOT/'autorun/?.lua').as_posix()
        self.lua.execute("""
            package.path=base..';'..package.path
            wds_import={hasDanceStudio=true}
            R=require('WildsDanceStudio.link_roster')
            S=require('WildsDanceStudio.link_sync')
            a='2-'..string.rep('a',64)
            b='2-'..string.rep('b',64)
            duet={name='Song',import={motionId=a},tracks={{motionId=a,path='one'},{motionId=b,path='two'}}}
            p={id=b,track=2,speed=1,time=40,first=4,last=60}
            peer={}
        """)

    def test_never_match_by_name_or_recycled_slot(self):
        self.lua.execute("""
            local me={hunter='m',user='u',short='one',slot=1,self=true,name='same',platform=2}
            local u={hunter='h',user='x',short='two',slot=2,self=false,name='same',platform=2}
            local master={hunter='m',slot=1,master=true,actor=1}
            local other={hunter='h',slot=2,master=false,visible=true,actor=7,index=9,object=8,info=10}
            local function scan()return R.match({me,u},{master,other}).peers.two end
            local old=assert(scan())
            assert(R.same(old,scan()))
            other.actor=nil
            local unloaded=R.match({me,u},{master,other})
            assert(unloaded.matched==2 and unloaded.loaded==1 and not unloaded.peers.two)
            assert(unloaded.members.two==u)
            assert(#unloaded.choices==1 and unloaded.choices[1]==u)
            u.quest=true;assert(not R.match({me,u},{master}).members.two)
            u.quest=false;u.restricted=true;assert(not R.match({me,u},{master}).members.two)
            u.restricted=false
            other.actor=7
            assert(not R.match({me,u},{master,other,other}).peers.two)
            assert(not R.match({me,u,u},{master,other}).peers.two)
            assert(not R.match({me,u},{other}).peers.two)
            other.actor=5;assert(not R.same(old,scan()))
            other.slot=1;assert(not scan())
            other.slot=2;other.hunter='h2';assert(not scan())
            u.hunter='h2';assert(not R.same(old,scan()))
            u.quest=true;assert(not scan())
            u.quest=false;u.platform=3;assert(not scan())
            u.platform=2;other.master=true;assert(not scan())
            other.master=false;u.short='one';assert(not scan())
        """)

    def test_back_mount_display_and_restore_ignore_originally_hidden_meshes(self):
        self.lua.execute("""
            local G=require('WildsDanceStudio.hunter_accessories')
            Quaternion={new=function(w,x,y,z)return {x=x,y=y,z=z,w=w}end}
            Vector3f={new=function(x,y,z)return {x=x,y=y,z=z}end}
            local zero=Vector3f.new(0,0,0)
            local q=Quaternion.new(1,0,0,0)
            local function obj(id)
                local x={id=id,p=zero,q=q,draw=true,get_address=function(self)return self.id end}
                function x:call(k,v)
                    if k=='get_GameObject' then return self end
                    if k=='get_Child' then return self.child end
                    if k=='get_Next' then return self.next end
                    if k=='get_Name' then return self.name end
                    if k=='get_DrawSelf' then return self.draw end
                    if k=='set_DrawSelf' then self.draw=v;return end
                    if k=='get_LocalPosition' then return self.p end
                    if k=='get_LocalRotation' then return self.q end
                    if k=='set_LocalPosition' then self.p=v;return end
                    if k=='set_LocalRotation' then self.q=v;return end
                    if k=='getJointByName' then return v=='Spine_2' and self.back or self end
                    error(k)
                end
                return x
            end
            local x,node,other=obj(1),obj(2),obj(3)
            x.back,x.child=obj(4),node
            node.name,node.child,node.next,node.p='Wp_Parent',obj(5),other,Vector3f.new(1,0,0)
            other.name,other.child='WpSub_Parent',obj(6);other.child.draw=false
            local state=G.bind(x)
            G.draw(state,x,true);assert(not node.child.draw)
            G.restore(state,x);assert(node.child.draw and not other.child.draw)
            x.back.p=Vector3f.new(0,60,2)
            x.back.q=Quaternion.new(0,0,1,0)
            G.draw(state,x,false)
            assert(node.p.x==-1 and node.p.y==60 and node.p.z==2 and node.q.y==1)
            G.restore(state,x);assert(node.p.x==1 and node.p.y==0 and node.q.w==1)
            node.child=obj(7);G.draw(state,x,true);assert(node.child.draw)
        """)

    def test_auto_pairing_requires_positive_steam_opt_in(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local a,b=76561198000000011,76561198000000012
            local me={short='A',hunter=1}
            local friend={short='B',hunter=2}
            local rows={me=me,members={B=friend},choices={friend},peers={B=friend},visible={friend,{short='ignored'}}}
            local opted,requests,dials,closed=false,0,0,0
            local api={self=function()return a end,advertise=function()return true end,
                available=function(id,request)
                    assert(id==b)
                    if request then requests=requests+1 end
                    return opted
                end,
                dial=function(id)assert(id==b);dials=dials+1;return 4 end,
                nonce=function()return '12345678'end,now=function()return 1 end,
                close=function(h)assert(h==4);closed=closed+1 end,stop=function()closed=closed+1 end}
            R.identify=function(_,own,key)
                assert(own==me and key==friend)
                return {key=key,id=b}
            end
            local s=assert(P.open(api,rows))
            for i=0,10 do P.discover(s,rows,i) end
            assert(requests==1 and dials==0)
            opted=true
            local p=assert(P.discover(s,rows,11))
            assert(s.peers[b]==p and dials==1)
            P.discover(s,rows,16)
            assert(dials==1)
            P.close(s)
            assert(not next(s.peers) and closed==2)
        """)

    def test_discovery_visits_every_unloaded_member_even_after_refresh_timer(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local users={{hunter=1,user=1,slot=1,short='A',platform=2,self=true}}
            for i=2,50 do users[i]={hunter=i,user=i,slot=i,short=tostring(i),platform=2} end
            local rows=R.match(users,{{hunter=1,slot=1,master=true,actor=1}})
            local id=76561198000000000
            local n=0
            R.identify=function(_,_,key)return {key=key,id=id+key.user}end
            local s=P.open({self=function()return id+1 end,advertise=function()return true end,
                available=function(remote,request)
                    if request then n=n+1;assert(remote==id+1+n) end
                    return request and remote==id+50
                end,
                nonce=function()return '12345678'end,now=function()return 25 end,
                dial=function(remote)assert(remote==id+50);return 8 end},rows)
            for i=1,49 do P.discover(s,rows,i*.5) end
            assert(n==49 and s.peers[id+50].hidden_since and #rows.visible==0)
        """)

    def test_unloaded_peer_keeps_clock_and_rebinds_at_current_time(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            package.loaded['WildsDanceStudio.player_widgets']={}
            local now,closed=1,0
            local remote=76561198000000011
            local api={self=function()return remote-1 end,now=function()return now end,
                nonce=function()return '12345678'end,dial=function()return 7 end,
                accept=function()end,state=function()return 3,remote end,send=function()return true end,
                receive=function()end,close=function()closed=closed+1 end}
            wds_link=api
            local C=require('WildsDanceStudio.link_client')
            local V=require('WildsDanceStudio.link_view')
            local me={hunter=1,user=1,slot=1,short='A',platform=2,self=true}
            local other={hunter=2,user=2,slot=2,short='B',platform=2,self=false}
            local master={hunter=1,slot=1,master=true,actor=1}
            local actor={hunter=2,slot=2,master=false,actor=21,visible=true}
            local function rows()return R.match({me,other},{master,actor})end
            local id=remote
            R.identify=function(_,_,key)return {key=key,id=id}end
            R.scan=rows
            C.session=P.open(api,rows())
            local p=P.approve(C.session,rows(),{key=other,id=remote})
            p.auth,p.offset,p.hello=true,0,1
            local opens,releases=0,0
            V.open=function(key,f)
                assert(key.actor==actor.actor and S.target(f,now)==now+10)
                opens=opens+1
                return {key=key,follow=f}
            end
            V.close=function(v)releases=releases+1 end
            local function tick(t)
                now=t
                p.last=t
                assert(S.receive(p,S.packet(1,t,t,{id=a,time=t+10,first=0,last=120,speed=1,track=1}),t))
                C.poll({duet})
            end
            tick(1);assert(opens==1)
            actor.visible=false
            tick(2);assert(releases==1 and p.hidden_since)
            actor.actor=nil
            for i=3,12 do tick(i) end
            assert(closed==0 and p.auth and not C.views[remote] and p.handle==7)
            actor.visible=true;actor.actor=22
            tick(13);assert(opens==2 and not p.hidden_since and p.key.actor==22)
            actor.actor=23
            tick(14);assert(releases==2 and opens==3 and p.key.actor==23)
            assert(p.auth and closed==0)
            actor.actor=24;id=remote+5
            tick(15);assert(closed==1 and not p.auth and releases==3)
        """)

    def test_pair_without_a_model_then_leave_lobby(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local A={short='A',hunter=1}
            local B={short='B',hunter=2,user=3,slot=1}
            local rows={count=2,me=A,choices={B},members={B=B},peers={}}
            local id=76561198000000011
            local closed=0
            local api={self=function()return id-1 end,now=function()return 1 end,
                nonce=function()return '12345678'end,dial=function()return 7 end,
                accept=function()end,state=function()return 1,id end,
                close=function(h)assert(h==7);closed=closed+1 end}
            assert(P.duo(rows)==B)
            local s=P.open(api,rows)
            local p=assert(P.approve(s,rows,{key=B,id=id}))
            P.poll(s,rows)
            assert(p.hidden_since and not p.auth and s.peers[id]==p)
            rows.members.B=nil
            P.poll(s,rows)
            assert(closed==1 and not s.peers[id])
        """)

    def test_direct_pair_rechecks_the_preview_and_never_picks_from_a_crowd(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local a,b=76561198000000011,76561198000000012
            local own={short='A',hunter=1}
            local friend={short='B',hunter=2,slot=3,actor=4}
            local rows={count=2,me=own,choices={friend},peers={B=friend},members={B=friend},visible={friend}}
            local sent,scans,checks=0,0,0
            package.loaded['WildsDanceStudio.player_widgets']={}
            wds_link={symmetric=true,advertise=function()return true end,listen=function()return true end,
                self=function()return a end,nonce=function()return '12345678' end,now=function()return 2 end,
                dial=function(id)assert(id==b);sent=sent+1;return 45 end}
            R.scan=function()scans=scans+1;return rows end
            R.identify=function(_,me,key)checks=checks+1;assert(key==friend);return {id=b,key=key}end
            local C=require('WildsDanceStudio.link_client')
            local preview=assert(P.duo(rows))
            C.open(preview)
            assert(not C.session and C.notice=='update' and sent==0)
            wds_link.protocol=8
            rows.count=3
            assert(not P.duo(rows))
            C.open(preview)
            assert(not C.session and sent==0)
            rows.count=2;rows.peers.B={short='B',hunter=2,slot=3,actor=6}
            C.open(preview)
            assert(not C.session and sent==0)
            rows.peers.B=friend
            scans=0
            C.open(preview)
            assert(C.session.listening and C.session.peers[b].handle==45 and sent==1)
            assert(scans==1 and checks==1)
        """)

    def test_unilateral_marker_still_allows_verified_incoming_request(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local a,b=76561198000000012,76561198000000011
            local me,other={short='A',hunter=1},{short='B',hunter=2}
            local rows={me=me,members={B=other},choices={other},visible={other},peers={B=other}}
            local queued,allowed,closed
            local api={advertise=function()return true end,listen=function()return true end,
                self=function()return a end,nonce=function()return '12345678' end,now=function()return 1 end,
                dial=function()error('must not dial without opt-in')end,
                available=function()return false end,state=function()return 1,b end,
                accept=function(list)allowed=list[b]~=nil;return queued end,
                close=function(h)closed=h end,stop=function()end}
            local id=b
            R.identify=function(_,own,key)return {key=key,id=id}end
            local s=assert(P.open(api,rows))
            P.discover(s,rows,0);P.poll(s,rows)
            assert(allowed and not next(s.peers) and s.discovery=='waiting')
            queued={[13]=b};id=a
            P.poll(s,rows)
            assert(closed==13 and not next(s.peers))
            id=b;s.blocked[other.hunter]=true;queued=nil
            P.poll(s,rows);assert(not allowed)
            s.blocked[other.hunter]=nil;queued={[14]=b}
            P.poll(s,rows)
            assert(s.peers[b].handle==14 and s.discovery=='incoming')
            P.close(s)
            assert(closed==14 and not next(s.peers))
        """)

    def test_auto_share_and_room_membership_only_for_connected_peers(self):
        self.lua.execute("""
            local sent={}
            local Room=require('WildsDanceStudio.link_room')
            package.loaded['WildsDanceStudio.player_widgets']={}
            package.loaded['WildsDanceStudio.playback_controls']={global={}}
            wds_link={now=function()return 19 end,send=function(h,msg)
                sent[h]=msg;return true
            end}
            local C=require('WildsDanceStudio.link_client')
            local partner={id=2,handle=32,key={short='SECOND'},auth=true,offset=0}
            local third={id=3,handle=33,key={short='THIRD'}}
            C.session={id=1,me={short='HOST'},peers={[2]=partner,[3]=third},
                api=wds_link,session=0,seq=0}
            C.publish({entry=duet,time=2,first=0,last=30,track=1,started=1,speed=1,options={}})
            local recv={}
            assert(S.receive(recv,sent[32],19) and recv.play.id==a and not sent[33])
            C.publish(nil)
            assert(S.receive(recv,sent[32],20) and not recv.play)
            partner.hidden_since=17
            C.create(duet,{layout=1,spacing=1})
            assert(#C.room.seats==1)
            C.disband()
            partner.hidden_since=nil;partner.key.distant=true
            C.create(duet,{layout=1,spacing=1})
            assert(#C.room.seats==1)
            C.disband()
            partner.key.distant=false
            C.create(duet,{layout=1,spacing=1,studio='Sakura'})
            assert(#C.room.seats==2 and not sent[33])
            local offer=assert(Room.read_offer(sent[32],{duet}))
            assert(offer.stage==4 and offer.seats[2].short=='SECOND' and offer.track==2)
            assert(not offer.seats[2].ready)
            C.disband()
            assert(sent[32]=='P6C' and not C.room)
        """)

    def test_publish_distinguishes_fast_playback_from_seek_and_loop_toggle(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local now=0
            local s={session=0,seq=0,peers={},api={now=function()return now end}}
            p.speed=2
            P.publish(s,p,p)
            now=.18;p.time=40.36;P.publish(s,p,p)
            assert(s.seq==1)
            now=.19;p.time=40.50;P.publish(s,p,p)
            assert(s.seq==2)
            now=.20;p.time=40.52;p.loop=true;P.publish(s,p,p)
            assert(s.seq==3)
        """)

    def test_free_follow_reports_only_to_leader_and_stops_without_feedback(self):
        self.lua.execute("""
            package.loaded['WildsDanceStudio.player_widgets']={}
            local now=20
            local function device(mine,remote)
                local sent={}
                local api={now=function()return now end,send=function(h,msg)sent[h]=msg;return true end}
                wds_link=api
                package.loaded['WildsDanceStudio.link_client']=nil
                local C=require('WildsDanceStudio.link_client')
                local partner={auth=true,handle=remote,key={short='peer'},id=remote,offset=0}
                C.session={id=mine,session=0,seq=0,api=api,peers={[remote]=partner,
                    [3]={auth=true,handle=3,key={short='other'},id=3,offset=0}}}
                return C,partner,sent
            end
            local A,guest,fromA=device(1,2)
            local B,host,fromB=device(2,1)
            local function actor()
                return {entry=duet,track=2,started=1,speed=1,options={},time=5,first=0,last=20}
            end
            local lead,follow=actor(),actor()
            lead.formation,lead.link_stage={studio='Nocturne'},A.session
            A.publish(lead)
            assert(S.receive(host,fromA[2],now,B.session) and host.play.stage==3)
            follow.follow=assert(B.follow(host,{duet}))
            B.publish(follow)
            local reply=fromB[1]
            assert(reply:sub(1,3)=='P8F' and not fromB[3])
            assert(not S.receive(guest,reply,now,B.session))
            assert(S.receive(guest,reply,now,A.session) and guest.play.leader==A.session.session)
            local view=assert(A.follow(guest,{duet}))
            assert(S.target(view,20.5)==5.5 and view.track==2)
            local echo=actor();echo.follow=view
            A.publish(echo)
            assert(fromA[2]:sub(1,3)=='P6X' and not guest.play)
            A.publish(lead)
            assert(not S.receive(guest,reply,now,A.session))
            assert(S.receive(host,fromA[2],now,B.session))
            follow=actor();follow.follow=assert(B.follow(host,{duet}))
            B.publish(follow)
            assert(S.receive(guest,fromB[1],now,A.session))
            now=21;follow.held=true;follow.time=11;B.publish(follow)
            assert(S.receive(guest,fromB[1],now,A.session))
            assert(guest.play.paused and S.sample(guest,now)==11)
            B.publish(nil)
            assert(fromB[1]:sub(1,3)=='P6X' and not fromB[3])
            assert(S.receive(guest,fromB[1],now,A.session) and not guest.play)
            A.publish(nil)
            assert(S.receive(host,fromA[2],now,B.session) and not host.play)
            B.publish(actor());assert(S.receive(guest,fromB[1],now,A.session))
            assert(not guest.play.leader)
        """)

    def test_stage_is_local_catalog_index_and_fixed_during_free_follow(self):
        self.lua.execute("""
            p.paused=true;p.loop=true
            for stage=1,14 do
                p.stage=stage
                assert(S.receive(peer,S.packet(stage,1,10,p),10))
                assert(peer.play.stage==stage and peer.play.paused and peer.play.loop)
                p.stage=stage%14+1
                assert(not S.receive(peer,S.packet(stage,2,10,p),10))
            end
            p.stage=15
            assert(not S.receive(peer,S.packet(15,1,10,p),10))
            local stages=require('WildsDanceStudio.formation').stages
            stages[13],stages[14]=nil,nil
            for stage=13,14 do
                p.stage=stage
                assert(not S.receive(peer,S.packet(16+stage,1,10,p),10))
            end
        """)

    def test_three_seats_receive_stage_names_track_changes_and_readiness(self):
        self.lua.execute("""
            local Room=require('WildsDanceStudio.link_room')
            local r=Room.new(1,'HOST',3)
            assert(Room.configure(r,duet,1,1,{1}))
            assert(Room.join(r,2,'GUEST') and Room.join(r,3,'THIRD'))
            local function offer(i)return assert(Room.read_offer(Room.offer(r,i),{duet}))end
            local inv=offer(2)
            assert(inv.stage==3 and inv.seats[1].short=='HOST' and inv.track==2)
            assert(inv.seats[2].short=='GUEST' and inv.seats[3].short=='THIRD' and not inv.seats[2].ready)
            assert(Room.receive_vote(r,2,Room.vote(inv,true)))
            assert(offer(3).seats[2].ready)
            assert(Room.configure(r,duet,2,1.25,{2,1,2},6))
            assert(not Room.receive_vote(r,2,Room.vote(inv,true)))
            inv=offer(2)
            assert(inv.track==1 and not inv.seats[2].ready and inv.stage==6 and inv.seats[1].track==2)
            local viewer={call=function(_,k)
                if k=='get_Position' then return {x=0,y=5,z=0} end
                if k=='get_Scale' then return {x=1,y=1,z=1} end
                return {x=0,y=0,z=0,w=1}
            end}
            local plan=Room.plan(inv,viewer)
            assert(plan.studio=='Eclipse' and plan.origin.y==101)
            local rig={hip={x=0,y=0,z=0},cog={position={x=0,y=.9,z=0}}}
            Room.place(rig,viewer,plan.points[2])
            assert(math.abs(rig.cog.stage.y-96.9)<.001)
            plan.points[2].origin.x=30
            assert(not pcall(Room.place,rig,viewer,plan.points[2]))
            for i,studio in ipairs({'Sunset Studio','Moonlit Garden','Dark stage','Blue preview'}) do
                assert(Room.configure(r,duet,1,1,{1,1,1},10+i))
                assert(Room.plan(offer(2),viewer).studio==studio)
            end
            assert(not Room.configure(r,duet,1,1,{1,1,1},15))
            local msg=Room.offer(r,3)
            for n=0,#msg-1 do assert(not Room.read_offer(msg:sub(1,n),{duet})) end
            local stages=require('WildsDanceStudio.formation').stages
            stages[13],stages[14]=nil,nil
            assert(not Room.read_offer(msg,{duet}))
            assert(not Room.configure(r,duet,1,1,{1,1,1},13))
        """)

    def test_room_readiness_seats_and_disconnect(self):
        self.lua.execute("""
            local Room=require('WildsDanceStudio.link_room')
            local r=Room.new('host')
            assert(Room.join(r,'A') and Room.join(r,'B') and not Room.join(r,'A'))
            assert(Room.configure(r,duet,3,1,{1,2,1}))
            local viewer={call=function(_,m)
                if m=='get_Position' then return {x=20,y=4,z=-1} end
                return {x=0,y=0,z=0,w=1}
            end}
            local plan=Room.plan(r,viewer)
            assert(plan.points[1].z<plan.points[2].z and plan.points[2].x==-plan.points[3].x)
            local function agree()
                for _,s in ipairs(r.seats) do assert(Room.ready(r,s.key,r.revision,s.id,true)) end
            end
            assert(not Room.ready(r,'B',r.revision,b,true))
            assert(not Room.start(r,0))
            agree()
            local old=r.revision
            assert(Room.start(r,1) and r.at==4)
            assert(not Room.ready(r,'A',old,b,1))
            assert(Room.ready(r,'A',old,b,false))
            assert(not Room.tick(r,4) and not Room.start(r,4))
            assert(not Room.ready(r,'A',old,b,true))
            for i=4,6 do assert(Room.join(r,i)) end
            assert(not Room.join(r,7))
            assert(not Room.configure(r,duet,3,1,{1,2,3,1,2,1}))
            assert(Room.configure(r,duet,3,1,{1,2,1,2,1,2}))
            agree()
            assert(Room.start(r,5) and not Room.tick(r,7.9) and Room.tick(r,8))
            assert(Room.leave(r,'A') and r.seats[3].key=='B' and not Room.join(r,'C'))
            Room.stop(r)
            assert(r.phase=='open' and #r.seats==5 and not Room.start(r,9))
            assert(Room.leave(r,'host') and r.phase=='closed' and not Room.join(r,'C'))
        """)

    def native_faces(self,script):
        self.lua.execute("""
            local native=require('WildsDanceStudio.implementer_native_face')
            local input
            local function actor(key)
                local a={get_address=function()return key end,values={[1]=.8,[2]=.7}}
                function a:call(k,n,v)
                    if k=='get_Name' then return 'Player_Face' end
                    if k=='getLayerCount' then return 1 end
                    if k=='get_ValueCount' then return 200 end
                    if k=='getValueIndexByNameHash(System.UInt32)' then return n end
                    if k=='getExtraValue(System.Int32)' then return self.values[n] or 0 end
                    if k=='setExtraValue(System.Int32, System.Single)' then self.values[n]=v;return end
                    return self
                end
                return a
            end
            local params={}
            for i=1,199 do params[i]={param=i,hash=i} end
            json={load_file=function()return {game='mhwilds',params=params}end}
            sdk={get_managed_singleton=function()end,typeof=function(n)return n end,
                 hook=function(_,cb)input=cb end,to_managed_object=function(o)return o end,
                 find_type_definition=function()return {get_method=function()return true end}end}
            local x,y,z=actor(11),actor(12),actor(13)
        """+script)

    def test_fortnite_native_face_preserves_blinks_and_tracks_both_eyes(self):
        self.native_faces("""
            local E=require('WildsDanceStudio.implementer_expression')
            local t=E.open({tracks={
                l_blink_pose={{0,1}},r_blink_pose={{0,0}},
                l_smile_pose={{0,1}},r_smile_pose={{0,.5}},
                l_upper_lip_lower_pose={{0,1}},l_lower_lip_down_pose={{0,2}},
                jaw_open_pose={{0,0},{1,1}},
                l_look_left_pose={{0,1},{1,0}},r_look_left_pose={{0,1},{1,0}},
                l_look_right_pose={{0,0},{1,1}},r_look_right_pose={{0,0},{1,1}},
                eye_convergence_pose={{0,.2}}}})
            local face=native.bind(t.tracks,x)
            native.apply(face,.5,E.sample)
            local w=face.weights
            assert(w[1]==1 and w[2]==0 and w[33]==.55 and w[34]==w[33]/2)
            assert(w[177]==.19 and w[41]==.27 and w[52]==.275)
            native.apply(face,0,E.sample)
            w=face.weights
            assert(w[7]==w[10] and w[7]>0 and w[8]==0 and w[9]<.05)
            native.apply(face,1,E.sample)
            w=face.weights
            assert(w[8]==w[9] and w[8]>0 and w[7]==0 and w[10]<.05)
            native.restore(face,x)
            local vmd=native.bind({{name='あ',keys={}}, {name='口角上げ',keys={}}},x)
            native.apply(vmd,0,function()return 1 end)
            assert(vmd.weights[52]==1 and vmd.weights[33]==1)
            native.restore(vmd,x)
        """)

    def test_native_vowels_open_on_cue_and_blend_through_transitions(self):
        self.native_faces("""
            local E=require('WildsDanceStudio.implementer_expression')
            local t=E.open({tracks={
                ['い']={{0,0},{1,1},{2,0},{3,0},{4,1}},
                ['う']={{0,0},{1,0},{2,1},{3,0},{4,1}},
                ['にこり']={{0,0},{1,.6},{2,0}},['にっこり']={{0,0},{1,0},{2,.4}},
                ['まばたき']={{0,.7}}}})
            local face=native.bind(t.tracks,x)
            local function jaw(at)
                native.apply(face,at,E.sample)
                input({[2]=x,[4]=x})
                assert(face.weights[1]==.7)
                return x.values[52]*100
            end
            local i=jaw(1)
            assert(face.weights[19]>0 and face.weights[33]==0)
            local u=jaw(2)
            assert(face.weights[19]==0 and face.weights[33]>0)
            assert(i>0 and u>0 and i~=u)
            assert(math.abs(jaw(1.5)-(i+u)/2)<1e-6)
            assert(math.abs(jaw(4)-(i+u)/2)<1e-6)
            assert(jaw(3)==0 and math.abs(jaw(.25)-.25*i)<1e-6)
            native.restore(face,x)
            assert(x.values[52]==0)
        """)

    def test_fortnite_npc_lip_closure_does_not_override_the_jaw(self):
        self.lua.globals().profile=self.lua.table_from(
            json.loads((ROOT/'profiles/npc_face.json').read_bytes()),recursive=True)
        self.native_faces("""
            json.load_file=function()return profile end
            local call=x.call
            function x:call(k,...)
                if k=='get_BaseLocalPosition' or k=='get_LocalPosition' then return {x=0,y=0,z=0} end
                if k=='get_BaseLocalRotation' or k=='get_LocalRotation' then return {w=1,x=0,y=0,z=0} end
                return call(self,k,...)
            end
            local face=native.bind({{name='jaw_open_pose',keys=.31},
                {name='l_upper_lip_lower_pose',keys=.87},{name='l_smile_pose',keys=.94},
                {name='l_blink_pose',keys=1}},x,'Human NPC')
            native.apply(face,0,function(v)return v end)
            local w=face.weights
            local lip=face.joints.L_loLip_LOD02.changes
            assert(w[1]==1 and w[33]>.4 and w[33]<.6)
            assert(lip[52][2]*w[52]+lip[177][2]*w[177]<0)
        """)

    def test_two_native_faces_are_isolated_and_restore_independently(self):
        self.native_faces("""
            local tracks={{name='まばたき',keys={}}}
            local first,second=native.bind(tracks,x),native.bind(tracks,y)
            native.apply(first,0,function()return .8 end)
            native.apply(second,0,function()return .2 end)
            for _,a in ipairs({x,y,z}) do input({[2]=a,[4]=a}) end
            assert(first.writes==1 and second.writes==1)
            assert(x.values[1]>y.values[1] and z.values[1]==.8)
            native.restore(first,x)
            assert(x.values[1]==.8 and x.values[2]==.7)
            input({[2]=x,[4]=x})
            input({[2]=y,[4]=y})
            assert(first.writes==1 and second.writes==2)
            native.restore(second,y)
            assert(y.values[1]==.8 and y.values[2]==.7)
        """)

    def test_room_offer_identity_vote_and_countdown(self):
        self.lua.execute("""
            local Room=require('WildsDanceStudio.link_room')
            local r=Room.new(10)
            assert(Room.join(r,20) and Room.configure(r,duet,2,.8,{1,2}))
            local bytes=Room.offer(r,2)
            local missing=Room.read_offer(bytes,{{import={motionId=a}}})
            assert(missing and not missing.entry and not Room.vote(missing,true))
            local inv=Room.read_offer(bytes,{duet})
            assert(inv.index==2 and inv.entry==duet and inv.seat==2 and inv.count==2)
            assert(not Room.read_offer(bytes..'X',{duet}))
            local vote=Room.vote(inv,true)
            assert(not Room.receive_vote(r,99,vote))
            assert(Room.ready(r,10,r.revision,a,true) and Room.receive_vote(r,20,vote))
            assert(Room.start(r,900))
            local count=Room.countdown(r)
            local peer={offset=890}
            assert(not Room.join_time(inv,peer,count,10))
            inv.ready=true
            assert(Room.join_time(inv,peer,count,10)==13)
            assert(Room.receive_vote(r,20,Room.vote(inv,false)))
            local changed=Room.read_offer(Room.offer(r,2),{duet})
            changed.ready=true
            assert(not Room.join_time(changed,peer,count,11))
            assert(not Room.receive_vote(r,20,vote))
            assert(not Room.tick(r,903))
        """)

    def test_ready_guest_preloads_all_tracks_before_countdown_and_can_cancel(self):
        self.lua.execute("""
            package.loaded['WildsDanceStudio.player_widgets']={}
            wds_link={now=function()return 0 end,send=function()return true end}
            local reads=0
            wds_import={read_cache=function(path,raw)reads=reads+1;raw.path=path;return true end}
            local C=require('WildsDanceStudio.link_client')
            local Cache=require('WildsDanceStudio.motion_cache')
            for _,row in ipairs(duet.tracks) do row.path='WildsDanceStudio/Cache/'..row.motionId..'.json' end
            duet.path=duet.tracks[1].path
            local inv={entry=duet,revision=1,id=b}
            local host={key={short='HOST'},auth=true,offset=0,invite=inv}
            C.session={peers={host}}
            C.next_action(true);Cache.tick();assert(reads==0)
            C.web_action({},'ready','HOST')
            for i=1,4 do Cache.tick();assert(not C.next_action(true));collectgarbage() end
            assert(reads==2 and Cache.ready(duet.path) and Cache.ready(duet.tracks[2].path))
            C.web_action({},'ready','HOST')
            assert(not C.joined and not inv.cached_tracks)
        """)

    def test_room_display_uses_local_leader_for_both_seats(self):
        self.lua.execute("""
            local Room=require('WildsDanceStudio.link_room')
            local function hunter(x)
                return {call=function(_,m)
                    if m=='get_Position' then return {x=x,y=2,z=0} end
                    if m=='get_Scale' then return {x=1,y=1,z=1} end
                    assert(m=='get_Rotation')
                    return {x=0,y=0,z=0,w=1}
                end}
            end
            local r=Room.new(10)
            assert(Room.join(r,20) and Room.configure(r,duet,1,1,{1,2}))
            local inv=Room.read_offer(Room.offer(r,2),{duet})
            local first=Room.plan(r,hunter(10))
            local second=Room.plan(inv,hunter(10))
            local F=require('WildsDanceStudio.formation')
            local clips={{origin={-2,1,1}},{origin={1,1,-1}}}
            local host=Room.plan(r,hunter(10),F.opening(clips,r.seats))
            local guest=Room.plan(inv,hunter(10),F.opening(clips,inv.seats))
            assert(host.points[1].origin.x==11.5 and guest.points[1].origin.x==11.5)
            assert(host.points[2].origin.z==-1 and guest.points[2].origin.z==-1)
            for i=1,2 do
                local orig=first.points[i].origin
                assert(math.abs(orig.x-second.points[i].origin.x)<1e-6)
                local rig={hip={x=0,y=0,z=0},cog={position={x=0,y=0,z=0}}}
                Room.place(rig,hunter(8),second.points[i])
                assert(math.abs(8+rig.cog.stage.x-orig.x)<1e-6)
                assert(not pcall(Room.place,rig,hunter(100),second.points[i]))
            end
        """)

    def test_clock_correction_keeps_pose_on_leader_and_limits_audio_seeks(self):
        self.lua.execute("""
            peer.offset=0
            local now=1
            assert(S.receive(peer,S.packet(1,1,1,p),now))
            local s={options={},time=0,last_clock=now,audio={}}
            s.follow=assert(S.follow(peer,{duet},now))
            s.follow.now=function()return now end
            local seeks=0
            local function sample(actor,t)
                if actor.seek then seeks=seeks+1;actor.seek=nil end
                actor.last_clock=t
                return 0
            end
            for i=0,59 do
                now=1+i/60
                s.time=S.drive(s,now,sample)
                assert(math.abs(s.time-40-i/60)<1e-6)
            end
            assert(seeks<=2)
            p.time=46;p.paused=true
            assert(S.receive(peer,S.packet(1,2,2,p),2))
            now=2
            assert(S.drive(s,now,sample)==46 and s.paused)
        """)

    def test_remote_stage_foot_contacts_retry_after_missing_terrain_and_clear_on_leave(self):
        h=player.PlayerTests()
        h.setUp()
        h.lua.execute("""
            wds_link={now=function()return time end}
            local link=require('WildsDanceStudio.link_client')
            local view=require('WildsDanceStudio.link_view')
            local rig=require('WildsDanceStudio.implementer_rig')
            local peer={key={short='guest'}}
            require('WildsDanceStudio.link_roster').resolve=function()return transform end
            local v=view.open(peer.key,{peer=peer,entry={path='song'}})
            local point={lift=60}
            link.room={seats={{key=1},{key=2}},points={{},point}}
            link.views[2]=v
            local calls=0
            rig.measure_ground=function()
                calls=calls+1
                if calls==1 then error('No standing terrain') end
                return {L={},R={}}
            end
            require('WildsDanceStudio.foot_plant').prepare=function(_,_,g)
                assert(g.L.floorFoot==0 and g.R.floorToe==0)
                return {L={},R={},ground=g}
            end
            link.prepare_floor();assert(not point.plant)
            time=.01;link.prepare_floor();assert(calls==1)
            time=1;link.prepare_floor()
            assert(calls==2 and point.plant and point.plant.contacts[2]==point.plant.R)
            time=2;link.prepare_floor();assert(calls==2)
            view.close(v);assert(not point.plant)
        """)

    def test_stage_lod_is_borrowed_for_only_the_same_remote_actor_and_released(self):
        self.lua.execute("""
            local V=require('WildsDanceStudio.link_view')
            local Rig=require('WildsDanceStudio.implementer_rig')
            sdk={typeof=function(name)return name end}
            local id,level,writes,releases=8,6,0,0
            local lod={get_address=function()return id end}
            function lod:call(m,v)
                if m=='get_Level' then return level end
                if m=='applyLodSafe' then level=v;writes=writes+1;return end
                if m=='requestApply' then releases=releases+1;return end
                error(m)
            end
            local xf={}
            function xf:call(m,v)
                if m=='get_GameObject' then return self end
                if m=='getComponent(System.Type)' and v=='app.HunterCharacter' then return self end
                if m=='get_AnimationLod' then return lod end
                error(m)
            end
            local visible=true
            R.resolve=function(_,restore)if visible or restore then return xf end end
            Rig.matches=function(actor)return actor==xf end
            local v={key={},rig={target={}}}
            V.refresh_lod(v,nil);V.refresh_lod(v,{})
            assert(writes==0 and not v.lod)
            V.refresh_lod(v,{lift=96});assert(level==0 and writes==1)
            V.refresh_lod(v,{lift=96});assert(writes==1)
            level=6;V.refresh_lod(v,{lift=96});assert(level==0 and writes==2)
            visible=false;V.close(v)
            assert(releases==1 and not v.lod)
            visible=true;level=6;V.refresh_lod(v,{lift=60})
            id=9;level=6;V.close(v)
            assert(level==6 and releases==1)
        """)

    def test_distant_remote_draw_is_restored_even_if_render_is_skipped(self):
        self.lua.execute("""
            local V=require('WildsDanceStudio.link_view')
            local Rig=require('WildsDanceStudio.implementer_rig')
            sdk={typeof=function(name)return name end}
            local enabled,alpha,level=false,0,6
            local obj={get_address=function()return 13 end}
            local xf={call=function(_,m)
                if m=='get_GameObject' or m=='get_Child' then return obj end
            end}
            function obj:call(m,v)
                if m=='get_GameObject' or m=='getComponent(System.Type)' or m=='get_AnimationLod' then return self end
                if m=='get_Name' then return 'ch03_051_0011' end
                if m=='get_Enabled' then return enabled end
                if m=='set_Enabled' then enabled=v end
                if m=='get_AlphaOverall' then return alpha end
                if m=='set_AlphaOverall' then alpha=v end
                if m=='get_Level' then return level end
                if m=='applyLodSafe' then level=v end
                if m=='requestApply' then level=6 end
                if m=='get_Draw' or m:match('^get_Visible') then return true end
            end
            R.resolve=function()return xf end
            Rig.matches=function()return true end
            local v={key={distant=true},rig={},follow={}}
            V.refresh_lod(v,nil)
            assert(level==0 and enabled and alpha==1)
            V.restore(v);assert(not enabled and alpha==0)
            V.refresh_lod(v,nil)
            V.close(v);assert(not enabled and alpha==0 and level==6)
        """)

    def test_leader_stop_after_poll_does_not_report_failed_rig(self):
        self.lua.execute("""
            package.loaded['WildsDanceStudio.player_widgets']={}
            wds_link={now=function()return 5 end}
            local link=require('WildsDanceStudio.link_client')
            local p={auth=true,id=2,key={short='other'},session=8}
            link.session={id=1,peers={[2]=p}}
            link.views[2]={follow={peer=p,session=8},key=p.key}
            link.render()
            assert(not link.views[2] and not p.error and not p.retry_view)
        """)

    def test_temporary_visibility_failure_rebinds_during_same_performance(self):
        self.lua.execute("""
            package.loaded['WildsDanceStudio.player_widgets']={}
            local now=5
            wds_link={now=function()return now end}
            local link=require('WildsDanceStudio.link_client')
            local P=require('WildsDanceStudio.link_peers')
            local V=require('WildsDanceStudio.link_view')
            local attempts=0
            V.open=function(key,follow)
                attempts=attempts+1
                return {key=key,follow=follow}
            end
            V.draw=function()if attempts>1 then return 121 end end
            P.poll=function()return true end
            local other={auth=true,id=2,key={short='other'},session=8,received=5,offset=0,
                play={id=a,track=1,time=3,speed=1,stamp=5,first=0,last=8}}
            link.session={id=1,peers={[2]=other}}
            link.next_scan=20
            link.poll({duet});link.render()
            assert(other.error=='rig' and not link.views[2])
            now=5.2;link.poll({duet});assert(attempts==1)
            now=6;link.poll({duet});link.render()
            assert(link.views[2] and attempts==2 and not other.error)
        """)

    def test_camera_suppression_does_not_unpair_or_reuse_a_replaced_slot(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local A,B={short='A',actor=21},{short='B',actor=24}
            local now,closed=1,0
            local api={now=function()return now end,self=function()return 55 end,
                accept=function()end,state=function()return 3,88 end,send=function()return true end,
                receive=function()end,close=function()closed=closed+1 end}
            local rows={me=A,peers={},members={B=B}}
            R.identify=function()return {id=88}end
            local s=P.open(api,rows)
            local p={id=88,handle=7,auth=true,key=B,hello=.5,last=1,offset=0,since=0}
            s.peers[88]=p
            P.poll(s,rows);assert(p.hidden_since and closed==0)
            now=1.5;rows.peers.B=B
            P.poll(s,rows);assert(not p.hidden_since and s.peers[88]==p)
            now=2;rows.peers.B=nil;rows.members.B={short='B',hunter=28}
            P.poll(s,rows);assert(closed==1 and not s.peers[88])
        """)

    def test_free_follow_frames_only_the_matching_partner_on_both_sides(self):
        self.lua.execute("""
            package.loaded['WildsDanceStudio.player_widgets']={}
            wds_link={now=function()return 1 end}
            local link=require('WildsDanceStudio.link_client')
            local camera=require('WildsDanceStudio.implementer_camera')
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local yaw={w=1,x=0,y=0,z=0}
            local function actor(x)
                return {get_address=function()return 23 end,call=function(_,m)
                    if m=='get_Position' then return {x=x,y=1,z=0} end
                    if m=='get_Rotation' then return yaw end
                    if m=='get_Child' then return end
                    error(m)
                end}
            end
            local source={camera={yaw=yaw}}
            local peer={play={leader=9}}
            local view={key={},follow={peer=peer}}
            link.session={session=9,source=source}
            link.views={[13]=view}
            R.resolve=function()return actor(3.65)end
            link.frame_followers(source,actor(0))
            local g=source.camera.followers
            assert(g and #g.points==2 and g.points[2].x==3.65 and not view.free_point)
            local shot=camera.frame_group(g,{q=yaw,fov=30},{x=0,y=0,z=0},16/9)
            for _,x in ipairs({0,3.65}) do
                for _,y in ipairs({0,2.05}) do
                    local v=Q.rotate(Q.inverse(shot.q),Q.sub({x=x,y=y,z=0},shot.p))
                    local h=-v.z*math.tan(math.rad(shot.fov/2))
                    assert(math.abs(v.x)<h*16/9 and math.abs(v.y)<h)
                end
            end
            source.link_stage=true;source.camera.dance_origin={x=0,y=97,z=0}
            link.frame_followers(source,actor(0))
            assert(view.free_point.lift==96 and view.free_point.origin.y==97)
            peer.play.leader=8
            link.frame_followers(source,actor(0));assert(not source.camera.followers and not view.free_point)
            source.link_stage=nil;source.camera.dance_origin=nil
            peer.play.leader=nil;peer.session=42
            source.follow={peer=peer,session=42}
            link.views[15]={key={},follow={peer={play={leader=9}}}}
            link.frame_followers(source,actor(0))
            assert(#source.camera.followers.points==2 and source.camera.followers.points[2]==view.framing)
            source.follow.invite={}
            link.frame_followers(source,actor(0));assert(not source.camera.followers)
            source.follow.invite=nil;peer.session=43
            link.frame_followers(source,actor(0));assert(not source.camera.followers)
        """)

    def test_spectator_never_pauses_player_and_releases_exact_locals(self):
        h=player.PlayerTests()
        h.setUp()
        h.lua.execute("""
            local R=require('WildsDanceStudio.link_roster')
            local V=require('WildsDanceStudio.link_view')
            local a='2-'..string.rep('a',64)
            local entry={tracks={{path='wrong'},{path='right',motionId=a}}}
            local peer={session=1,received=10,offset=0,play={stamp=10,time=.1,speed=1,last=1}}
            local f={entry=entry,peer=peer,session=1,track=2}
            local key={}
            R.resolve=function(k) assert(k==key);return transform end
            json.load_file=function(path)assert(path=='right');return data end
            local v=V.open(key,f)
            assert(V.draw(v,10.4) and motion.value==0 and not fsm.value)
            assert(math.abs(joints.Hip.p.x+.4)<1e-6)
            R.resolve=function(_,restoring)if restoring then return transform end end
            joints.Hip.block_position=true
            assert(not pcall(V.restore,v) and v.applied)
            joints.Hip.block_position=false
            V.restore(v)
            assert(math.abs(joints.Hip.p.x-.1)<1e-6)
            R.resolve=function()return transform end
            joints.Head.fail=true
            assert(not pcall(V.draw,v,10.5))
            V.restore(v)
            R.resolve=function()return nil end
            local before=writes
            assert(not V.draw(v,10.6) and writes==before)
        """)
        h.restored()

    def test_only_the_selected_live_steam_row_is_read_without_a_profile_or_connection(self):
        self.lua.execute("""
            local function object(t)
                t.get_field=function(self,k)return self[k]end
                t.call=function(self,k)
                    assert(self[k]~=nil,k)
                    return self[k]
                end
                return t
            end
            local function guid(n)
                return {mData1=n,mData2=0,mData3=0,mData4_0=0,mData4_1=0,mData4_2=0,mData4_3=0,
                    mData4_4=0,mData4_5=0,mData4_6=0,mData4_7=0}
            end
            local size=48
            local function row(i,short)
                local uid=object{get_Valid=true,get_ServiceType=2,get_address=function()return 100+i end,
                    get_type_definition=function()return {get_size=function()return size end,
                        get_full_name=function()return 'via.network.utility.UniqueId' end}end}
                local record=object{get_IsValid=true,get_IsSelf=i==0,get_IsSocialRestriction=false,
                    get_MemberIndex=i,get_PlatformId=5,get_IsQuest=false,get_PlName='Same name',
                    get_HunterId=guid(i+1),get_UserId=guid(i+10),get_ShortHunterId=short,get_UniqueId=uid}
                local key={short=short,hunter=string.pack('<I4',i+1)..string.rep(string.char(0),12),
                    user=string.pack('<I4',i+10)..string.rep(string.char(0),12),slot=i,platform=5,index_in_list=i}
                return record,key
            end
            local own,me=row(0,'ABC')
            local target,key=row(1,'DEF')
            local list={[0]=own,[1]=target,[2]=row(2,'XYZ'),get_size=function()return 3 end}
            local net=object{_UserInfoManager=object{_mlInfo=object{_ListInfo=list}}}
            local mission=object{get_IsActiveQuest=false,get_IsQuestResult=false}
            local managers={['app.NetworkManager']=net,['app.GameFlowManager']=object{get_Loading=false},
                ['app.MissionManager']=mission}
            sdk={get_managed_singleton=function(name)return assert(managers[name])end,
                find_type_definition=function(name)
                    assert(name=='via.network.ServiceType')
                    return {get_field=function()return {get_data=function()return 2 end}end}
                end}
            local calls,id=0,76561198000000012
            local api={partner_id=function(a,b)
                assert(a==100 and b==101)
                calls=calls+1
                return id
            end}
            local function read()return R.identify(api,me,key)end
            local result=assert(read())
            assert(result.key==key and result.id==id and calls==1)
            assert(select(2,R.identify({},me,key))=='update')
            assert(select(2,R.identify(api,me,nil))=='select')
            assert(not R.identify(api,me,me))
            list[1]=list[2];assert(not read());list[1]=target
            size=56;assert(not read());size=48
            for field,value in pairs{get_IsSelf=true,get_IsSocialRestriction=true,get_IsValid=false,
                get_MemberIndex=3,get_PlatformId=3,get_UserId=guid(8),get_HunterId=guid(9),get_ShortHunterId='XYZ'} do
                local old=target[field];target[field]=value;assert(not read(),field);target[field]=old
            end
            target.get_UniqueId.get_ServiceType=1;assert(not read());target.get_UniqueId.get_ServiceType=2
            own.get_UniqueId.get_Valid=false;assert(not read());own.get_UniqueId.get_Valid=true
            mission.get_IsActiveQuest=true;assert(not read());mission.get_IsActiveQuest=false
            assert(calls==1)
            id=nil;assert(select(2,read())=='profile_failed' and calls==2)
        """)

    def test_identity_must_still_match_before_wait_or_dial(self):
        self.lua.execute("""
            wds_link={}
            package.loaded['WildsDanceStudio.player_widgets']={}
            package.loaded['WildsDanceStudio.playback_controls']={global={}}
            local C=require('WildsDanceStudio.link_client')
            local me={short='ABC',hunter=1}
            local key={short='DEF',hunter=2}
            C.session={me=me}
            local rows={me=me,members={DEF=key},peers={DEF=key}}
            R.scan=function()return rows end
            R.identify=function()return {key=key,id=76561198000000013}end
            for _,id in ipairs({76561198000000011,76561198000000014}) do
                C.session.id=id
                C.profile={key=key,id=76561198000000012}
                C.connect()
                assert(C.notice=='profile_failed' and not C.profile)
            end
            rows.members.DEF=nil
            C.profile={key=key,id=76561198000000012}
            C.connect()
            assert(C.notice=='unavailable' and not C.profile)
        """)

    def test_wrong_steam_account_or_hunter_fails_before_clock_sync(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local a,b=76561198000000011,76561198000000012
            local A,B={short='A',hunter=1},{short='B',hunter=2}
            local rows={me=A,members={B=B},peers={B=B}}
            local sent=0
            local remote=a
            local msg
            local api={self=function()return a end,now=function()return 0 end,
                nonce=function()return '12345678' end,dial=function(id)assert(id==b);return 1 end,
                accept=function()end,state=function()return 3,remote end,close=function()end,
                send=function()sent=sent+1;return true end,receive=function()return msg end}
            local s=P.open(api,rows)
            local function connect()
                local p=assert(P.approve(s,rows,{key=B,id=b}))
                P.poll(s,rows)
                assert(not p.auth and not next(s.peers))
            end
            connect()
            assert(sent==0)
            remote=b
            msg='P6V12345678'..string.pack('s1s1','C','A')
            connect()
            assert(sent==1)
            msg='P6H0000000000000000'
            connect()
            assert(sent==2)
        """)

    def test_connect_timeout_keeps_steam_reason_and_can_retry_without_redial(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local a,b=76561198000000011,76561198000000012
            local A,B={short='A',hunter=1},{short='B',hunter=2}
            local rows={me=A,members={B=B},peers={B=B}}
            local now,state,code,calls,closed=0,1,0,0,0
            log={info=function(msg)assert(not msg:find('7656119'))end}
            local api={self=function()return a end,now=function()return now end,
                nonce=function()return '12345678'end,dial=function(id)
                    calls=calls+1;assert(id==b);return 10 end,
                accept=function()end,state=function()return state,b,code end,
                close=function(h)assert(h==10);closed=closed+1 end,
                send=function()return true end,receive=function()end}
            local s=P.open(api,rows)
            local p=assert(P.approve(s,rows,{id=b,key=B}))
            assert(p.phase=='connecting')
            now=9.6;state=5;code=5003
            local ok,fail=P.poll(s,rows)
            assert(ok and fail.reason=='transport' and fail.phase=='connecting' and fail.code==5003)
            assert(not next(s.peers) and closed==1)
            P.poll(s,rows);assert(calls==1)
            p=assert(P.approve(s,rows,fail))
            now=26;state=2;code=0;P.poll(s,rows)
            assert(s.peers[b]==p and p.phase=='routing' and calls==2)
            state=3;P.poll(s,rows);assert(p.phase=='verifying')
            now=32;ok,fail=P.poll(s,rows)
            assert(ok and fail.reason=='timeout' and fail.phase=='verifying' and closed==2)
            state=1;p=assert(P.approve(s,rows,fail))
            now=65;ok,fail=P.poll(s,rows)
            assert(ok and fail.reason=='timeout' and fail.phase=='connecting')
        """)

    def test_one_dial_for_simultaneous_pair_late_partner_and_reconnect(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local a,b=76561198000000011,76561198000000012
            local A,B={short='A',hunter=1},{short='B',hunter=2}
            local alice,bob={me=A,members={B=B},peers={B=B}},{me=B,members={A=A},peers={A=A}}
            local x,y,now,dials,accepts={},{},0,0,0
            R.identify=function(_,me,key)assert(me==B and key==A);return {key=A,id=a}end
            local function device(me,other,inbox,outbox)
                return {self=function()return me end,now=function()return now end,
                    nonce=function()return string.pack('<i8',me) end,
                    listen=function()assert(me==b);return true end,
                    dial=function(id)assert(me==a and id==b);dials=dials+1;return 42 end,
                    accept=function(allow)
                        if me==a then assert(not next(allow))
                        elseif allow[a] and dials>accepts then accepts=accepts+1;return {[43]=a} end
                    end,
                    state=function()return dials==accepts and 3 or 1,other,0 end,
                    close=function()end,
                    send=function(_,msg)outbox[#outbox+1]=msg;return true end,
                    receive=function()return table.remove(inbox,1)end}
            end
            local s,t=P.open(device(a,b,x,y),alice),P.open(device(b,a,y,x),bob)
            for attempt,delay in ipairs({0,17,-17}) do
                local left,right
                if delay<0 then
                    right=assert(P.approve(t,bob,{key=A,id=a}))
                    now=now-delay;P.poll(t,bob);assert(right.phase=='waiting')
                end
                left=assert(P.approve(s,alice,{key=B,id=b}))
                now=now+math.max(0,delay);P.poll(s,alice);assert(not left.auth and left.phase=='connecting')
                right=right or assert(P.approve(t,bob,{key=A,id=a}))
                assert(not P.approve(s,alice,{key=B,id=b}) and not P.approve(t,bob,{key=A,id=a}))
                for i=1,8 do
                    now=now+.02;assert(P.poll(s,alice) and P.poll(t,bob))
                end
                assert(dials==attempt and accepts==attempt and not next(t.allowed))
                assert(left.auth and right.auth and left.offset and right.offset)
                assert(left.phase=='connected' and right.phase=='connected')
                P.remove(s,left);P.remove(t,right)
                assert(not next(x) and not next(y))
            end
        """)

    def test_mutual_profiles_clock_follow_and_actor_replacement(self):
        self.lua.execute("""
            local P=require('WildsDanceStudio.link_peers')
            local left,right=76561198000000012,76561198000000011
            local now,opens=0,0
            local function device(me,other,offset,inbox,outbox)
                return {
                    self=function()return me end,nonce=function()return string.pack('<i8',me)end,
                    now=function()return now+offset end,
                    listen=function()opens=opens+1;return true end,
                    dial=function(id)assert(id==other);opens=opens+1;return 7 end,
                    accept=function(allowed)if allowed[other] then return {[8]=other} end end,
                    state=function()return 3,other end,
                    send=function(_,data)outbox[#outbox+1]=data;return true end,
                    receive=function()return table.remove(inbox,1)end,close=function()end,stop=function()end
                }
            end
            local x,y={},{}
            local A={short='A1',hunter=1,user=7,actor=3}
            local B={short='B1',hunter=2,user=9,actor=4}
            local alice={me=A,members={B1=B},peers={B1=B}}
            local bob={me=B,members={A1=A},peers={A1=A}}
            local host=assert(P.open(device(left,right,0,x,y),alice))
            local guest=assert(P.open(device(right,left,100,y,x),bob))
            assert(not host.code and not guest.code)
            assert(not P.approve(host,alice,{id=right,key=A}))
            assert(not P.approve(host,alice,{id=left,key=B}))
            assert(not P.approve(host,alice,{id=right,key={short='B1',hunter=7}}))
            assert(not P.approve(host,alice,nil))
            assert(opens==0)
            R.identify=function(_,me,key)if me==A and key==B then return {key=B,id=right} end end
            local fromB=assert(P.approve(host,alice,{id=right,key=B}))
            local fromA=assert(P.approve(guest,bob,{id=left,key=A}))
            for i=1,10 do
                now=i*.01
                assert(P.poll(host,alice) and P.poll(guest,bob))
            end
            assert(fromA.auth and fromB.auth and fromA.offset and fromB.offset)
            P.publish(host,p,p)
            now=now+.03
            assert(P.poll(guest,bob))
            local f=assert(S.follow(fromA,{duet},now+100))
            assert(f.track==2 and math.abs(S.target(f,now+100)-40.03)<.012)
            P.publish(host,nil,nil)
            P.poll(guest,bob)
            assert(not S.target(f,now+100))
            bob.peers.A1={short='A1',hunter=1,user=7,actor=5}
            P.poll(guest,bob)
            assert(not fromA.auth and not next(guest.peers))
            assert(not P.poll(host,nil) and not fromB.auth)
        """)

    def test_follow_camera_uses_local_settings_song_clock_and_restores(self):
        h=player.PlayerTests()
        h.setUp()
        h.lua.execute("""
            local id='2-'..string.rep('a',64)
            local row={path='one',name='Dance',motionId=id,camera=true}
            wds_link={now=function()return time+100 end,send=function()return true end}
            wds_import={refresh=function()end,poll=function()return {row} end}
            data.camera={frames={{time=0,pos={0,1,3},rot={0,1,0,0},fov=50},
                {time=1,pos={2,1,3},rot={0,1,0,0},fov=70}}}
            local q={w=1,x=0,y=0,z=0}
            local old=transform.call
            function transform:call(n,k)
                if n=='get_Position' then return {x=0,y=0,z=0} end
                if n=='get_Rotation' then return q end
                if n=='get_Scale' then return {x=1,y=1,z=1} end
                return old(self,n,k)
            end
            local hip=joints.Hip.call
            function joints.Hip:call(n,k)
                if n=='get_Position' then return {x=0,y=1,z=0} end
                return hip(self,n,k)
            end
            local cam={get_address=function()return 49 end,Position={x=1,y=2,z=3},Rotation=q,FOV=45}
            function cam:call(n,k)
                if n=='get_GameObject' or n=='get_Transform' then return self end
                if n:sub(1,4)=='set_' then self[n:sub(5)]=k else return self[n:sub(5)] end
            end
            sdk.get_primary_camera=function()return cam end
            package.loaded['WildsDanceStudio.implementer_player']=nil
            local observe=require('WildsDanceStudio.implementer_player')
            tick(.01)
            local l=require('WildsDanceStudio.link_client')
            local prefs=require('WildsDanceStudio.playback_controls').global
            local p={auth=true,handle=17,key={short='hunter'},id=7,session=3,received=100,offset=-100,
                play={stamp=0,time=.25,paused=true,track=1,id=id,speed=1,first=0,last=1}}
            l.session={api=wds_link,peers={[7]=p},session=0,seq=0}
            l.rows={me={},peers={},choices={},visible={},count=2}
            l.poll=function()end
            l.render=function()end
            local function check(expected)
                tick(time+.01);callbacks.LockScene()
                local t=table.pack(observe())
                assert(t[1] and cam.FOV==expected,tostring(t[12])..' fov '..cam.FOV..' '..tostring(last_error))
                assert((t[11]~=nil)==(expected~=45))
                return t[t.n][1]
            end
            local function leave()
                click('Leave dance');tick(time+.01)
                assert(not observe() and cam.FOV==45 and cam.Position.x==1 and cam.Rotation.w==1)
            end
            click('Link');tick(.02);assert(not observe() and cam.FOV==45)
            click('Follow');check(55)
            p.play.time=.75;check(65);check(65)
            leave()
            prefs.camera=false;click('Follow');check(45);leave()
            prefs.camera=true;row.camera=nil;click('Library');click('Refresh');tick(.10)
            click('Link');click('Follow');check(50);leave()
        """)
        h.restored()

    def test_player_follow_button_targets_second_track_no_playlist_or_restart(self):
        h=player.PlayerTests()
        h.setUp()
        g=h.lua.globals()
        g.duet_data=h.lua.table_from(player.small_clip(),recursive=True)
        h.lua.execute("""
            local out={}
            wds_link={now=function()return time+100 end,send=function(h,msg)
                assert(h==17);out[#out+1]=msg;return true
            end}
            local id='2-'..string.rep('b',64)
            local first='2-'..string.rep('a',64)
            wds_import={refresh=function()end,poll=function()
                return {{path='one',name='Duet',motionId=first,tracks={
                    {path='one',motionId=first},{path='two',motionId=id}}}}
            end}
            duet_data.frames[2].bones.Hip.wpos={2,4,6}
            json.load_file=function(path)if path=='two' then return duet_data end;return data end
            package.loaded['WildsDanceStudio.implementer_player']=nil
            local observe=require('WildsDanceStudio.implementer_player')
            tick(.01)
            local l=require('WildsDanceStudio.link_client')
            local p={auth=true,handle=17,key={short='hunter'},id=7,session=3,received=100,offset=-100,
                play={stamp=0,time=.25,track=2,id=id,speed=1,first=0,last=1}}
            l.session={api=wds_link,peers={[7]=p},allowed={},session=0,seq=0}
            l.rows={me={},peers={},choices={},visible={},count=2}
            l.poll=function()end
            l.render=function()end
            click('Link');click('Follow')
            tick(.25)
            assert(report and report:find('Duet'),tostring(report)..tostring(last_error))
            local reading=table.pack(observe())
            assert(math.abs(reading[2]-.5)<1e-6 and reading[reading.n][1].track==2)
            assert(math.abs(joints.Hip.p.x+.9)<1e-5)
            time=.34
            callbacks.PrepareRendering()
            assert(math.abs(select(2,observe())-.59)<1e-6)
            assert(math.abs(joints.Hip.p.x+1.08)<1e-5)
            p.play.paused=true;p.play.time=.7
            tick(.35)
            assert(math.abs(select(2,observe())-.7)<1e-6)
            click('Leave dance');tick(.40)
            assert(not observe() and report:find('Restored'))
            assert(out[1]:sub(1,3)=='P8F' and out[#out]:sub(1,3)=='P6X')
            tick(.9)
            assert(not observe())
        """)
        h.restored()

    @unittest.skipUnless(native.HOST.is_file() and (player.SONGS/'VMD/BrooklynBloodPop!').is_dir(),
                         'Requires the native host and local two-track dance')
    def test_live_library_second_track_joins_from_current_frame(self):
        host=native.NativeImport()
        host.setUp()
        self.addCleanup(host.doCleanups)
        src=player.SONGS/'VMD/BrooklynBloodPop!'
        shutil.copytree(src,host.songs/'Duet')
        shutil.copyfile(src/'Motion 2.vmd',host.songs/'Renamed.vmd')
        rows=host.scan()
        first,second=host.ids['Duet']
        self.assertEqual(second,host.ids['Renamed.vmd'][0])
        self.assertNotEqual(first,second)
        h=player.PlayerTests()
        h.setUp()
        g=h.lua.globals()
        g.first_id,g.second_id=first,second
        g.actual=h.lua.table_from(json.loads(rows['Motion 2.vmd'][1].read_bytes()),recursive=True)
        h.lua.execute("""
            local S=require('WildsDanceStudio.link_sync')
            local V=require('WildsDanceStudio.link_view')
            local R=require('WildsDanceStudio.link_roster')
            R.resolve=function()return transform end
            json.load_file=function(path)assert(path=='motion2');return actual end
            local entry={tracks={{path='motion1',motionId=first_id},{path='motion2',motionId=second_id}}}
            local p={id=second_id,track=2,time=4,first=0,last=actual.duration,speed=1}
            local peer={offset=100}
            assert(S.receive(peer,S.packet(1,5,109,p),9.04))
            local follow=assert(S.follow(peer,{entry},9.04))
            local v=V.open({},follow)
            assert(follow.track==2)
            local frame=V.draw(v,10)
            assert(frame==151 and math.abs(actual.frames[frame].time-5)<1e-6)
            V.restore(v)
        """)
        h.restored()

    def test_late_join_pause_loop_seek_and_stop(self):
        self.lua.execute("""
            -- Remote clock is 100 s ahead, 35 ms transit, then a slow sample.
            local ping=S.ping(peer,9.93)
            assert(not S.ping(peer,9.94))
            local pong=assert(S.pong(ping,109.965))
            assert(S.measure(peer,pong,10))
            assert(not S.measure(peer,pong,10))
            assert(S.measure(peer,S.pong(S.ping(peer,10),110.05),10.4))
            assert(math.abs(peer.offset-100)<1e-8)
            local start=S.packet(1,1,111,p)
            assert(S.receive(peer,start,11.035))
            assert(not S.follow(peer,{{name='Song',import={motionId=a}}},11.1))
            local f=assert(S.follow(peer,{duet},11.5))
            local time,paused=S.target(f,11.5)
            assert(f.entry==duet and f.track==2 and math.abs(time-40.5)<1e-8 and not paused)
            p.paused=true;p.time=47
            assert(S.receive(peer,S.packet(1,2,112,p),12.035))
            time,paused=S.target(f,12.5)
            assert(time==47 and paused)
            p.paused=false;p.loop=true;p.speed=2;p.time=59
            assert(S.receive(peer,S.packet(1,3,113,p),13.035))
            assert(math.abs(S.target(f,14)-5)<1e-8)
            assert(not S.receive(peer,start,14))
            assert(S.receive(peer,S.packet(1,4,114,nil),14.035))
            assert(not S.target(f,14.1))
            assert(not S.receive(peer,S.packet(1,5,115,p),15))
            assert(S.receive(peer,S.packet(2,1,115,p),15.1))
            assert(not S.target(f,15.1))
            assert(not S.sample(peer,18.2))
            assert(not S.receive(peer,S.packet(3,1,500,p),18.2))
            assert(S.receive(peer,S.packet(2,2,118.2,p),18.2))
            assert(not S.target({session=2,peer=peer},18.2))
        """)

    def test_reject_invalid_updates_and_keep_independent_clocks(self):
        self.lua.execute("""
            peer.offset=0
            local other={offset=0}
            local m=S.packet(1,1,0,p)
            for n=0,#m-1 do assert(not S.receive(peer,m:sub(1,n),0)) end
            assert(not S.receive(peer,m..'x',0))
            assert(S.receive(peer,m,0))
            p.id=a;p.track=1;p.time=5;p.speed=1.5
            assert(S.receive(other,S.packet(1,1,0,p),0))
            assert(S.sample(peer,1)==41 and S.sample(other,1)==6.5)
            assert(not S.receive(peer,S.packet(1,2,0,p),1))
            for _,bad in ipairs({0/0,math.huge,-1,61}) do
                p.time=bad;assert(not S.receive(other,S.packet(1,2,0,p),1))
            end
            assert(S.sample(other,1)==6.5)
            local renamed={name='Different',import={motionId=b}}
            local catalog={duet,renamed}
            assert(S.find(catalog,b,2)==duet and S.find(catalog,b,1)==renamed)
            assert(S.find(catalog,b,3)==renamed)
            local entry,n=S.find({renamed},b,2)
            assert(entry==renamed and n==1)
            assert(not S.find({{import={motionId=b},pose=true}},b,1))
        """)
