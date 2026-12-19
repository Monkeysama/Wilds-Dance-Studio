using System.IO;
using System.Linq;
using UnityEditor;
using UnityEngine;
public static class SampleDance {
    public static void Run() {
        var file = Directory.GetFiles("Assets", "*.fbx").Single().Replace('\\','/');
        var clip = AssetDatabase.LoadAllAssetsAtPath(file).OfType<AnimationClip>().First(a=>!a.name.StartsWith("__"));
        var model = Object.Instantiate(AssetDatabase.LoadAssetAtPath<GameObject>(file));
        var animator = model.GetComponent<Animator>();
        if(animator) animator.enabled = false;
        var joints = model.GetComponentsInChildren<Transform>(true);
        using var writer = new StreamWriter("sample.tsv");
        writer.WriteLine(string.Join("\t", joints.Select(j=>j.name)));
        for(int i=-1; i<=Mathf.RoundToInt(clip.length*30); ++i) {
            if(i>=0) clip.SampleAnimation(model, Mathf.Min(i/30f,clip.length));
            foreach(var joint in joints) {
                var p=joint.position;
                var q=joint.rotation;
                writer.Write(System.FormattableString.Invariant($"{p.x:R} {p.y:R} {p.z:R} {q.x:R} {q.y:R} {q.z:R} {q.w:R}\t"));
            }
            writer.WriteLine();
        }
        Object.DestroyImmediate(model);
    }
}
