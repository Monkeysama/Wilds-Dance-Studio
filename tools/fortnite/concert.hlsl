// ExpTransparent surface fragment. UVs are in panel space except on the ring,
// where they store the segment's angular and radial coordinates.
//@INPUT_STRUCT
cbuffer UserMaterial : register(b0) { float4 params[34]; }
SamplerState BilinearWrap : register(s0);
Texture2D<float4> EmissiveMap : register(t0);
Texture2D<float4> AlphaTranslucentOcclusionSSSMap : register(t1);
Texture2D<float4> BaseDielectricMap : register(t2);

float aa(float d) { return saturate(.5-d/max(fwidth(d),.0001)); }

void main(Input i, out float4 surface : SV_Target0, out float mixWeight : SV_Target1) {
    float2 uv=float2(i.a.w,i.b.x);
    float2 p=uv*2-1;
    float4 color=params[9];
    float clock=params[8].x, shape=params[8].y, k=params[8].z, y=params[8].w;
    float wave=EmissiveMap.SampleLevel(BilinearWrap,float2(uv.x+clock*.125,.5),0).r;
    float stripe=sin((uv.y-.993)*620+clock*5);
    float scan=lerp(1,.65+.35*stripe,smoothstep(.3,.8,sin(18.85*uv.x+clock*1.5)));
    float3 lit=lerp(float3(.005,.72,.92),float3(.13,.97,1),wave);
    float4 result=float4(lit*(.86+.14*k),.64)*scan*smoothstep(.04,.55,clock);

    float frame=max(abs(p.x),abs(p.y))-.728;
    float outline=aa(abs(frame)-.021);
    float3 edge=lerp(color.rgb,float3(.15,.94,1),.22)*(.44*outline+.095*exp(-abs(frame)*22));
    float cell=floor(k*.5+.01);
    float h=.16+.71*(k-cell*2)+.24*EmissiveMap.SampleLevel(BilinearWrap,float2(cell/27-clock*.26,.5),0).r;
    float dist=max(abs(p.x)-.386,abs(p.y+.724-h*.5)-h*.5);
    float fill=aa(dist);
    float3 core=float3(.006,.697,.82)*fill*(.977+.023*cos((y+p.y*.103)*635+clock*12));
    core+=float3(.24,.52,.55)*aa(abs(dist)-.021)+float3(0,.18,.29)*exp(-max(dist,0)*8)*.53;
    float opacity=saturate(color.a*3.2);
    result=lerp(result,float4(core*opacity+edge*color.a,opacity*fill*.89),step(.5,shape));

    float d=max(abs(p.x)*.866+p.y*.5,-p.y)-.414;
    float v=y+p.y*.046;
    float noise=AlphaTranslucentOcclusionSSSMap.SampleLevel(BilinearWrap,float2(k*.19,floor(v*171)/64+clock*.22),0).r;
    float band=smoothstep(.62,.78,sin(v*450+clock*21));
    float3 tri=lerp(color.rgb,1,.13)*(.57+.28*noise+.21*band)*aa(d);
    tri+=lerp(color.rgb,1,.61)*aa(abs(d)-.038)*.88+color.rgb*.36*exp(-abs(d)*8);
    result=lerp(result,float4(tri,aa(d)*.68)*color.a,step(1.5,shape));

    float beam=saturate(1-abs(p.x-k*p.y)/(.67-.29*p.y));
    float3 tint=BaseDielectricMap.SampleLevel(BilinearWrap,float2(y+clock*.084,.5),0).rgb;
    float strength=.14*(beam*beam+.32*beam)*(1-smoothstep(.52,1,abs(p.y)));
    result=lerp(result,float4(lerp(color.rgb,tint,.24)*strength*color.a,0),step(2.5,shape));
    float glow=pow(saturate(1-dot(p,p)),3);
    result=lerp(result,float4(color.rgb*glow*color.a,0),step(3.5,shape));
    result=lerp(result,float4(color.rgb*color.a,.83)*glow*smoothstep(0,.46,.965+p.y*2.12),step(4.5,shape));

    // Minimal003. Keep the tilted lens antialiased when seen almost edge-on.
    float r=length(p), gap=abs(r-.77), width=max(.038,.62*fwidth(r));
    float rim=(1-smoothstep(0,width*1.9,gap))*(.032/width);
    float lens=.73*rim+.19*exp(-14*gap)+.061*exp(-3*r*r);
    lens*=.84+.16*cos(3*atan2(p.y,.0001-p.x));
    result=lerp(result,float4(color.rgb*lens,.13*rim)*color.a,step(5.5,shape));
    float height=uv.y;
    float x=p.x/(.231+.71*height);
    float shaft=.257*(exp(-3.1*x*x)+.14*exp(-1.1*x*x))+.15*exp(-12*x*x-9*height);
    shaft*=smoothstep(0,.024,height)*(1-smoothstep(.16,.99,height))*(1-.57*height);
    result=lerp(result,float4(color.rgb*shaft*color.a,0),step(6.5,shape));

    // The engine premultiplies emission. Keep a small coverage for additive light.
    float a=max(result.a,.04*max(result.r,max(result.g,result.b)));
    surface=float4(result.rgb/max(a,.0001),a);
    mixWeight=1;
}
