"""Prepare the supplied Unity StageLight fragment for the Wilds ExpTransparent PS."""
import argparse
from pathlib import Path
import re


# Line quads meet at their centreline endpoints, leaving open wedges around
# bends. Integrate the segment over two soft windows along its length. Adjacent
# collinear segments then add to one, even when a segment is shorter than a cap.
RIBBON = '''{
            float pad=max(saturate(k),.00001);
            float2 ends=p.x+float2(1-pad,pad-1);
            float2 halo=smoothstep(-pad,pad,ends);
            float2 core=smoothstep(-.27*pad,.27*pad,ends);
            float y2=p.y*p.y;
            strength=.56*exp(-5*y2)*(halo.x-halo.y)
                     +.72*exp(-68*y2)*(core.x-core.y);
            white=.32*exp(-56*y2)*(core.x-core.y);
        }'''


def fragment(shader, lamps):
    helpers = shader[shader.index('float edge('):shader.index('float4 frag(')]
    body = shader[shader.index('if(shape==0)'):shader.index('return float4((strength*c')]
    body = re.sub(r'//[^\n]*', '', body)
    # Flatten the star's shared distance field and two finishes before DXIL
    # splicing. Wilds already uses selector 22 for textured and plain props.
    head, stars = body.split('if(shape==22||shape==23){')
    field, finishes = stars.split('if(shape==22){')
    panel, rest = finishes.split('}else{')
    outline, tail = rest.split('}else if(shape==24)')
    body = (head+'if(shape==28){'+field+panel+'}else if(shape==23){'+field+outline+
            'else if(shape==24)'+tail)
    cases = re.split(r'(?:else\s+)?if\(shape==(\d+)\)', body)
    assert list(map(int, cases[1::2])) == [*range(22), 28, 23, 24, 27]
    result = ['''//@INPUT_STRUCT
cbuffer UserMaterial : register(b0) { float4 params[34]; }
SamplerState BilinearWrap : register(s0);
Texture2D<float4> BaseDielectricMap : register(t0);
''', helpers, lamps, '''
void main(Input i, out float4 surface : SV_Target0, out float mixWeight : SV_Target1) {
    float2 uv=float2(i.a.w,i.b.x);
    float2 p=uv*2-1;
    p.x=-p.x;
    float2 q=abs(p);
    float r=length(p), k=params[8].z, g=exp(-5*r*r);
    float shape=params[8].y;
    float4 color=params[9];
    float a=atan2(p.y,p.x+.000001), d=max(q.x,q.y);
    float4 result=0;''']
    # Splicing keeps the game's resource interface. No new control-flow edges.
    for number, code in zip(cases[1::2], cases[2::2]):
        if number == '2':
            code = RIBBON
        elif number == '4':
            # Keep the cone's mean gain without the moving radial stripes.
            ripple = '.91+.09*sin(55*p.x/(1-.85*t)+k)'
            assert ripple in code, 'Unexpected StageLight shaft profile'
            code = code.replace(ripple, '.91')
        result.extend(['    { float strength=0,white=0,cover=0; float3 c=color.rgb;',
                       '        '+code.strip(),
                       '        float4 vout=float4((strength*c+white)*color.a,saturate(cover*color.a));',
                       f'        result=lerp(result,vout,1-step(.5,abs(shape-{number}))); }}'])
    result.append('''
    result=lerp(result,lampLens(p,color),1-step(.5,abs(shape-25)));
    result=lerp(result,lampShaft(p,color),1-step(.5,abs(shape-26)));
    // The mesh writer flips GLB V. Restore the atlas coordinates only for
    // prop textures, leaving StageLight's procedural quad space unchanged.
    float3 tex=BaseDielectricMap.SampleLevel(BilinearWrap,float2(uv.x,1-uv.y),0).rgb;
    float3 prop=lerp(1,tex,params[8].w)*color.rgb;
    // INTERPOLATOR0.xyz carries the world normal. Keep untextured props
    // legible in both the white studio and dark stages.
    float3 n=i.a.xyz*rsqrt(max(dot(i.a.xyz,i.a.xyz),.00001));
    float diffuse=saturate(dot(n,float3(-.41,.81,.418))*.58+.42);
    float3 light=lerp(float3(.18,.22,.32),float3(1.25,1.21,1.14),diffuse);
    prop*=lerp(light,.55+.65*light,params[8].w);
    result=lerp(result,float4(prop*color.a,color.a),1-step(.5,abs(shape-22)));
    float alpha=max(result.a,saturate(.045*max(result.r,max(result.g,result.b))));
    surface=float4(result.rgb/max(alpha,.0001),alpha);
    mixWeight=1;
}''')
    return '\n'.join(result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shader', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    lamps = args.shader.with_name('StageLamp.cginc')
    args.output.write_text(fragment(args.shader.read_text(encoding='utf8'), lamps.read_text(encoding='utf8')), encoding='utf8')
