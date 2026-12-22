"""Synthetic arm poses on a narrow-shouldered hunter, without song assets."""
from pathlib import Path
import unittest

from lupa.lua54 import LuaRuntime


class FortniteHandTests(unittest.TestCase):
    def setUp(self):
        lua = LuaRuntime()
        lua.globals().base = (Path(__file__).resolve().parents[1]/'autorun/?.lua').as_posix()
        lua.execute("package.path=base..';'..package.path")
        self.solve = lua.eval("""function(upper,lower,prayer,yaw)
            local Q=require('WildsDanceStudio.body_foot_orientation')
            local Arms=require('WildsDanceStudio.arm_retarget')
            local Hands=require('WildsDanceStudio.fortnite_hands')
            local function turn(axis,degrees)
                local half=math.rad(degrees)/2
                local q={w=math.cos(half),x=0,y=0,z=0}
                q[axis]=math.sin(half)
                return q
            end
            local chest=turn('y',yaw)
            local nodes,pose,world={},{},{Spine_2=chest}
            for side,sign in pairs({L_=1,R_=-1}) do
                local function joint(name,parent,length,rotation)
                    local key=side..name
                    nodes[key]={parent=parent,p={x=sign*length,y=0,z=0}}
                    world[key]=Q.mul(chest,rotation)
                    pose[key]=Q.mul(Q.inverse(world[parent]),world[key])
                end
                joint('Shoulder','Spine_2',.067,turn('y',0))
                joint('UpperArm',side..'Shoulder',.036,turn('y',-sign*upper))
                joint('Forearm',side..'UpperArm',.26,turn('y',-sign*lower))
                local wrist=Q.mul(turn('z',sign*(prayer and 100 or 90)),turn('x',prayer and 180 or 90))
                joint('Hand',side..'Forearm',.264,wrist)
                for _,finger in ipairs({'IndexF','MiddleF','RingF','PinkyF'}) do
                    joint(finger..1,side..'Hand',.08,wrist)
                    joint(finger..2,side..finger..1,.03,wrist)
                    joint(finger..3,side..finger..2,.025,wrist)
                end
            end
            local plan=Hands.bind({inverse=world},function(k)return nodes[k]end)
            local function measure()
                local a=Arms.hand_frame(plan,'L',pose,chest)
                local b=Arms.hand_frame(plan,'R',pose,chest)
                local function gap(l,r)return Q.rotate(Q.inverse(chest),Q.sub(l,r)).x end
                local function tip(frame,d)
                    return Q.add(frame.wrist.p,Q.rotate(frame.wrist.q,{x=d,y=0,z=0}))
                end
                return gap(a.wrist.p,b.wrist.p),gap(tip(a,.16),tip(b,-.16)),
                    Q.angle(a.wrist.q,world.L_Hand),Q.distance(a.shoulder.p,a.wrist.p)
            end
            local before,_,_,reach=measure()
            local finger=pose.L_MiddleF1
            Hands.apply(plan,pose,world)
            assert(pose.L_MiddleF1==finger)
            local after,tips,tilt,extended=measure()
            return before,after,tips,tilt,extended-reach
        end""")

    def test_side_by_side_hands_keep_their_order_and_rotation(self):
        for yaw in (0, 90, 170):
            before, after, _, tilt, _ = self.solve(70, 170, False, yaw)
            self.assertLess(before, 0)
            self.assertAlmostEqual(after, .083, delta=.003)
            self.assertLess(tilt, .001)

    def test_facing_fingertips_have_clearance(self):
        before, after, tips, tilt, _ = self.solve(75, 165, True, 30)
        self.assertLess(before, 0)
        self.assertGreater(after, .04)
        self.assertGreater(tips, .009)
        self.assertLess(tilt, 7)

    def test_open_and_deliberately_crossed_arms_are_unchanged(self):
        for upper, lower in [(20, 50), (115, 165)]:
            before, after, _, _, _ = self.solve(upper, lower, False, 130)
            self.assertEqual(before, after)

    def test_straight_arms_keep_reach(self):
        before, after, _, _, change = self.solve(104, 104, False, 20)
        self.assertLess(before, 0)
        self.assertGreater(after, 0)
        self.assertLess(abs(change), .0001)
