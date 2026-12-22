//@INPUT_STRUCT
// Base_ATOS_Emit_FX_Detail_DetailColLayer via room_target.py. Keep the
// native depth, normal and shadow passes for solid props.
cbuffer UserMaterial : register(b0) { float4 data[60]; }
cbuffer Tonemap : register(b2) { float4 tone; }
cbuffer RangeCompressInfo : register(b3) { float4 compression; }
SamplerState BilinearWrap : register(s0);
Texture2D<float4> BaseDielectricMap : register(t0);

void main(Input i, out float3 base : SV_Target0, out float3 emit : SV_Target1,
          out float roughness : SV_Target2) {
    float2 uv = float2(i.a.w, 1-i.b.x);
    float3 tex = BaseDielectricMap.SampleLevel(BilinearWrap, uv, 0).rgb;
    float3 albedo = lerp(1, tex, data[23].w) * data[0].rgb;
    float exposure = max(.00000001, tone.x*compression.x*compression.y);
    base = albedo * .72;
    emit = albedo * data[33].w / exposure;
    roughness = lerp(.8, .68, data[23].w);
}
