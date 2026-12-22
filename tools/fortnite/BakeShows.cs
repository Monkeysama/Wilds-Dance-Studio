using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using MotionStudio;
using UnityEngine;
using UnityEditor;
using Object=UnityEngine.Object;

// Place under Assets/Editor in an isolated copy of DanceStudio.
// StagePlayer evaluates the segment cuts, audio envelope, sockets and trail history.
public static class BakeShows {
    // Exit-only bursts are appended to the score, never sampled by a loop.
    public const int ExitFrames=28; // 0.92 s (puffs) at 30 Hz
    public static StageEffects ExitTrack(StagePlayer player) {
        if(!player.Track.fx.Any(f=>f.onExit))return null;
        return (StageEffects)typeof(StagePlayer).GetField("effects",
            System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic).GetValue(player);
    }
    public static void Sample(StagePlayer player,StageEffects exit,int i,int samples) {
        if(i<samples)player.Sample(i/30.0,true);
        else {
            exit.ExitAge=(i-samples)/30f;
            player.Sample(player.Track.end-.0001,true);
        }
    }
    static void Write(BinaryWriter w,Vector3 v) {
        w.Write(v.x); w.Write(v.y); w.Write(v.z);
    }
    static void Write(BinaryWriter w,Quaternion q) {
        w.Write(q.x); w.Write(q.y); w.Write(q.z); w.Write(q.w);
    }
    static void Lights(BinaryWriter w,Mesh mesh) {
        int n=mesh ? mesh.vertexCount : 0;
        w.Write(n/4);
        if(n==0)return;
        var uv=new List<Vector4>();
        mesh.GetUVs(0,uv);
        var vertices=mesh.vertices;
        var colors=mesh.colors;
        for(int i=0;i<n;i+=4) {
            var x=(vertices[i+1]-vertices[i])*.5f;
            var y=(vertices[i+3]-vertices[i])*.5f;
            var p=(vertices[i]+vertices[i+2])*.5f;
            // Reflect stage X. Negating the local right vector keeps a right-handed basis.
            var r=new Vector3(x.x,-x.y,-x.z);
            y.x=-y.x;
            var normal=Vector3.Cross(r,y);
            // A sheared beam has to keep its longitudinal axis, otherwise
            // its base slides away from the lens as it sweeps sideways.
            var up=uv[i].z==4 || uv[i].z==26 ? y : Vector3.Cross(normal,r);
            var q=normal.sqrMagnitude<1e-20f || up.sqrMagnitude<1e-20f ? Quaternion.identity :
                Quaternion.LookRotation(normal/normal.magnitude,up/up.magnitude);
            w.Write(-p.x);w.Write(p.y);w.Write(p.z);
            Write(w,q);
            w.Write(x.magnitude);w.Write(y.magnitude);
            w.Write(uv[i].z);w.Write(uv[i].w);
            w.Write(colors[i].r);w.Write(colors[i].g);w.Write(colors[i].b);w.Write(colors[i].a);
        }
    }
    static void Bake(StagePlayer player,string file,string[] joints,float duration) {
        var track=player.Track;
        var light=player.GetComponentsInChildren<MeshRenderer>(true)
            .FirstOrDefault(r=>r.sharedMaterial && r.sharedMaterial.shader.name=="Studio/StageLight");
        var mesh=light ? light.GetComponent<MeshFilter>().sharedMesh : null;
        var skins=player.Props.Select(p=>p.model.GetComponentInChildren<SkinnedMeshRenderer>(true)).ToArray();
        var bones=skins.Select(s=>s ? s.bones : null).ToArray();
        var poses=skins.Select(s=>s ? s.sharedMesh.bindposes : null).ToArray();
        int count=(int)Math.Ceiling(track.end*30-.0001);
        int samples=mesh ? Math.Max(count,(int)Math.Ceiling(duration*30-.0001)) : count;
        using var stream=new BinaryWriter(new BufferedStream(File.Create(file),65536));
        var exit=ExitTrack(player);
        int total=samples+(exit==null?0:ExitFrames);
        stream.Write(count);stream.Write(total);
        for(int j=0;j<skins.Length;j++)stream.Write(bones[j]?.Length??1);
        for(int i=0;i<total;i++) {
            Sample(player,exit,i,samples);
            if(i<count) {
                Write(stream,player.Character.Center);
                foreach(var key in joints)Write(stream,player.Character.Bone(key).rotation);
                for(int j=0;j<skins.Length;j++) {
                    var model=player.Props[j].model;
                    stream.Write(model.activeSelf);
                    if(!model.activeSelf)continue;
                    for(int k=0;k<(bones[j]?.Length??1);k++) {
                        var m=skins[j] ? bones[j][k].localToWorldMatrix*poses[j][k] : model.transform.localToWorldMatrix;
                        // Some prop tracks hide parts with a singular transform.
                        // Unity cannot extract a rotation until they reappear.
                        Write(stream,m.MultiplyPoint3x4(Vector3.zero));
                        if(Mathf.Abs(m.determinant)<1e-12f) {
                            Write(stream,Quaternion.identity);Write(stream,Vector3.zero);
                        } else {
                            Write(stream,m.rotation);Write(stream,m.lossyScale);
                        }
                    }
                }
            }
            Lights(stream,mesh);
        }
    }
    public static void Run() {
        var player=new GameObject("Sampling").AddComponent<StagePlayer>();
        var joints=File.ReadAllLines("joints.txt");
        using var log=new StreamWriter("baked.log"){AutoFlush=true};
        int index=0;
        foreach(var line in File.ReadLines("shows.tsv")) {
            var fields=line.Split('\t');
            var file="../Bake/"+fields[0]+".bin";
            if(File.Exists(file))continue;
            try {
                player.Choose(fields[0]);
                if(player.Current.id!=fields[0])throw new Exception("Missing take");
                Bake(player,file+".tmp",joints,float.Parse(fields[1],System.Globalization.CultureInfo.InvariantCulture));
                File.Move(file+".tmp",file);
                log.WriteLine(fields[0]);
            } catch(Exception e) { log.WriteLine("FAIL "+fields[0]+" "+e); }
            if(++index%25==0)EditorUtility.UnloadUnusedAssetsImmediate();
        }
        Object.DestroyImmediate(player.gameObject);
    }
}
