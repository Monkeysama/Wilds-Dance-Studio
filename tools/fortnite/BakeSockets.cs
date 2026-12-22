using System;
using System.IO;
using System.Collections.Generic;
using System.Globalization;
using MotionStudio;
using UnityEngine;
using Object=UnityEngine.Object;

// Installed temporarily by bake_sockets.py in the isolated sampling project.
public static class BakeSockets {
    static readonly string[] bones={
        "hand_l","hand_r","middle_01_l","middle_01_r","head","spine_05","pelvis",
        "foot_l","foot_r","ball_l","ball_r","lowerarm_l","lowerarm_r","index_03_l","index_03_r"
    };

    public static void Run() {
        var player=new GameObject("Socket sampling").AddComponent<StagePlayer>();
        var output=Path.GetFullPath("../Sockets");
        File.WriteAllLines(Path.Combine(output,"bones.txt"),bones);
        using var log=new StreamWriter(Path.Combine(output,"sample.log")){AutoFlush=true};
        int index=0;
        foreach(var line in File.ReadLines("shows.tsv")) {
            var fields=line.Split('\t');
            string file=Path.Combine(output,fields[0]+".bin");
            try {
                var take=Store.Read<Show>("Shows/"+fields[0]).takes[0];
                if(take.fx.Length+take.props.Length==0)continue;
                player.Choose(fields[0]);
                if(player.Current.id!=fields[0])throw new Exception("Missing take");
                float duration=float.Parse(fields[1],CultureInfo.InvariantCulture);
                int count=(int)Math.Ceiling(take.end*30-.0001);
                int samples=take.fx.Length>0?Math.Max(count,(int)Math.Ceiling(duration*30-.0001)):count;
                var exit=BakeShows.ExitTrack(player);
                int total=samples+(exit==null?0:BakeShows.ExitFrames);
                var groups=new List<(int end,string socket,int prop,int layer,Vector3 point)>();
                StageEffects.OnLayer=(end,bone,prop,layer,point)=>{
                    if(end==0 || groups.Count>0 && groups[groups.Count-1].end==end)return;
                    if(bone=="step")bone=player.Character.Bone("ball_l").position.y<
                        player.Character.Bone("ball_r").position.y?"ball_l":"ball_r";
                    groups.Add((end,bone,prop,layer,point));
                };
                using(var w=new BinaryWriter(new BufferedStream(File.Create(file+".tmp"),65536))) {
                    w.Write(count);w.Write(total);
                    for(int i=0;i<total;i++) {
                        groups.Clear();
                        BakeShows.Sample(player,exit,i,samples);
                        foreach(var key in bones) {
                            var p=player.Character.Bone(key).position;
                            w.Write(-p.x);w.Write(p.y);w.Write(p.z);
                        }
                        w.Write(groups.Count);
                        foreach(var g in groups) {
                            w.Write(g.end);w.Write(g.socket??"");w.Write(g.prop);
                            w.Write(g.layer);
                            w.Write(-g.point.x);w.Write(g.point.y);w.Write(g.point.z);
                        }
                    }
                }
                if(File.Exists(file))File.Delete(file);
                File.Move(file+".tmp",file);
                log.WriteLine(fields[0]);
            } catch(Exception e) { log.WriteLine("FAIL "+fields[0]+" "+e); }
            finally { StageEffects.OnLayer=null; }
            if(++index%25==0)UnityEditor.EditorUtility.UnloadUnusedAssetsImmediate();
        }
        Object.DestroyImmediate(player.gameObject);
    }
}
