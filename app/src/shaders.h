#pragma once
static const char* SCENE_VS = R"(#version 300 es
precision highp float;
layout(location=0) in vec3 aPos;
layout(location=1) in vec3 aNorm;
layout(location=2) in vec2 aUV;
layout(location=3) in vec4 aCol;
layout(location=4) in vec4 aJnt;
layout(location=5) in vec4 aWgt;
layout(std140) uniform Bones { mat4 uJoints[96]; };
uniform mat4 uVP, uModel;
uniform int uSkinned;
out vec3 vWPos, vWNorm;
out vec2 vUV;
out vec4 vCol;
void main() {
    mat4 M = uModel;
    if (uSkinned != 0) {
        ivec4 j = ivec4(clamp(aJnt, 0.0, 95.0));
        mat4 S = aWgt.x * uJoints[j.x] + aWgt.y * uJoints[j.y]
               + aWgt.z * uJoints[j.z] + aWgt.w * uJoints[j.w];
        M = uModel * S;
    }
    vec4 wp = M * vec4(aPos, 1.0);
    vWPos = wp.xyz; vWNorm = mat3(M) * aNorm; vUV = aUV; vCol = aCol;
    gl_Position = uVP * wp;
})";

static const char* SCENE_FS = R"(#version 300 es
precision mediump float;
in vec3 vWPos, vWNorm;
in vec2 vUV;
in vec4 vCol;
uniform sampler2D uBaseTex, uEmisTex;
uniform vec4 uBaseCol;
uniform vec3 uEmisCol, uCamPos, uLampPos;
uniform float uAlphaCut;
uniform int uAlphaMode;
out vec4 oCol;
void main() {
    vec4 t = texture(uBaseTex, vUV) * uBaseCol * vCol;
    if (uAlphaMode == 1 && t.a < uAlphaCut) discard;
    vec3 N0 = (length(vWNorm) > 1e-4) ? normalize(vWNorm) : vec3(0.0, 1.0, 0.0);
    vec3 N = gl_FrontFacing ? N0 : -N0;
    vec3 V = normalize(uCamPos - vWPos);
    vec3 alb = pow(max(t.rgb, vec3(0.0)), vec3(2.2));
    vec3 amb = mix(vec3(0.05,0.06,0.08), vec3(0.11,0.14,0.22), N.y*0.5+0.5);
    vec3 moon = vec3(0.24,0.31,0.46) * max(dot(N, normalize(vec3(0.35,0.85,0.4))), 0.0);
    vec3 L = uLampPos - vWPos;
    float att = clamp(16.0 / (dot(L, L) + 0.9), 0.0, 2.4);
    vec3 warm = vec3(1.0,0.89,0.70) * att * max(dot(N, normalize(L)), 0.0);
    vec3 emis = pow(max(texture(uEmisTex, vUV).rgb, vec3(0.0)), vec3(2.2)) * uEmisCol * 1.5;
    vec3 c = alb * (amb + moon + warm) + vec3(0.14,0.19,0.28) * pow(1.0-max(dot(N,V),0.0), 3.0) + emis;
    c = mix(c, vec3(0.02,0.028,0.048), clamp(1.0 - exp(-length(uCamPos-vWPos)*0.028), 0.0, 0.92));
    c = c / (c + vec3(1.0));
    oCol = vec4(pow(max(c, vec3(0.0)), vec3(1.0/2.2)), (uAlphaMode==2) ? t.a : 1.0);
})";

static const char* HUD_VS = R"(#version 300 es
layout(location=0) in vec2 aPos;
uniform vec4 uRect;
void main() { gl_Position = vec4(uRect.xy + aPos * uRect.zw, 0.0, 1.0); })";

static const char* HUD_FS = R"(#version 300 es
precision mediump float;
uniform vec4 uCol;
out vec4 oCol;
void main() { oCol = uCol; })";
