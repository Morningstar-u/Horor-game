#include "gltf_model.h"
#include "shaders.h"
#include "world.h"
#include <android/asset_manager.h>
#include <android/asset_manager_jni.h>
#include <android/log.h>
#include <jni.h>
#include <algorithm>
#include <chrono>
#include <cmath>
#include <string>
#include <vector>

#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "HororGame", __VA_ARGS__)
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "HororGame", __VA_ARGS__)

static jobject gAmRef = nullptr;
static AAssetManager* gAm = nullptr;
static int gW = 1280, gH = 720;
static SceneProg gSp{};
static GLuint gHudProg = 0, gDiscVao = 0, gDiscVbo = 0;
static GLint gHudRect = -1, gHudCol = -1;
static WorldData gWorld;
static GltfModel gStage, gLinda, gTas, gHp;
static bool gReady = false, gHasTas = false, gHasHp = false;
static int gAnimIdle=-1, gAnimWalk=-1, gAnimRun=-1, gAnimAct=-1, gCurAnim=-1;
static float gAnimT = 0.0f, gActT = 0.0f, gPickupSpin = 0.0f;
static int gPendingPick = 0;
static Vec3 gPos{1.0f, 0.14f, 2.5f};
static float gYaw = 3.14159265f, gCamYaw = 0.0f, gCamPitch = 0.22f;
static int gJoyId = -1, gCamId = -1;
static float gJoyX = 0.0f, gJoyY = 0.0f, gJoyMag = 0.0f;
static float gCamLastX = 0.0f, gCamLastY = 0.0f;
static auto gLastTp = std::chrono::steady_clock::now();

static bool readAsset(const char* name, std::vector<uint8_t>& out) {
    if (!gAm) return false;
    AAsset* a = AAssetManager_open(gAm, name, AASSET_MODE_BUFFER);
    if (!a) { LOGE("Asset missing: %s", name); return false; }
    size_t n = (size_t)AAsset_getLength(a), got = 0;
    out.resize(n);
    while (got < n) {
        int r = AAsset_read(a, out.data() + got, n - got);
        if (r <= 0) break;
        got += (size_t)r;
    }
    AAsset_close(a);
    return got == n;
}

static GLuint compileShader(GLenum type, const char* src) {
    GLuint s = glCreateShader(type);
    glShaderSource(s, 1, &src, nullptr);
    glCompileShader(s);
    GLint ok = 0; glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
    if (!ok) { char b[512]; glGetShaderInfoLog(s, 512, nullptr, b); LOGE("Shader err: %s", b); }
    return s;
}

static GLuint linkProg(const char* vs, const char* fs) {
    GLuint v = compileShader(GL_VERTEX_SHADER, vs), f = compileShader(GL_FRAGMENT_SHADER, fs);
    GLuint p = glCreateProgram();
    glAttachShader(p, v); glAttachShader(p, f); glLinkProgram(p);
    GLint ok = 0; glGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok) { char b[512]; glGetProgramInfoLog(p, 512, nullptr, b); LOGE("Link err: %s", b); }
    glDeleteShader(v); glDeleteShader(f);
    return p;
}
static void initProgramsAndHud() {
    gSp.prog = linkProg(SCENE_VS, SCENE_FS);
    gSp.uVP = glGetUniformLocation(gSp.prog, "uVP");
    gSp.uModel = glGetUniformLocation(gSp.prog, "uModel");
    gSp.uSkinned = glGetUniformLocation(gSp.prog, "uSkinned");
    gSp.uBaseTex = glGetUniformLocation(gSp.prog, "uBaseTex");
    gSp.uEmisTex = glGetUniformLocation(gSp.prog, "uEmisTex");
    gSp.uBaseCol = glGetUniformLocation(gSp.prog, "uBaseCol");
    gSp.uEmisCol = glGetUniformLocation(gSp.prog, "uEmisCol");
    gSp.uAlphaCut = glGetUniformLocation(gSp.prog, "uAlphaCut");
    gSp.uAlphaMode = glGetUniformLocation(gSp.prog, "uAlphaMode");
    gSp.uCamPos = glGetUniformLocation(gSp.prog, "uCamPos");
    gSp.uLampPos = glGetUniformLocation(gSp.prog, "uLampPos");
    glUseProgram(gSp.prog);
    glUniform1i(gSp.uBaseTex, 0); glUniform1i(gSp.uEmisTex, 1);
    GLuint bi = glGetUniformBlockIndex(gSp.prog, "Bones");
    if (bi != GL_INVALID_INDEX) glUniformBlockBinding(gSp.prog, bi, 0);
    glGenBuffers(1, &gSp.boneUbo);
    glBindBuffer(GL_UNIFORM_BUFFER, gSp.boneUbo);
    glBufferData(GL_UNIFORM_BUFFER, 96 * sizeof(Mat4), nullptr, GL_DYNAMIC_DRAW);
    glBindBufferBase(GL_UNIFORM_BUFFER, 0, gSp.boneUbo);
    gHudProg = linkProg(HUD_VS, HUD_FS);
    gHudRect = glGetUniformLocation(gHudProg, "uRect");
    gHudCol = glGetUniformLocation(gHudProg, "uCol");
    float verts[26 * 2]; verts[0] = 0.0f; verts[1] = 0.0f;
    for (int i = 0; i <= 24; ++i) {
        float a = (float)i * 6.2831853f / 24.0f;
        verts[(i + 1) * 2] = std::cos(a); verts[(i + 1) * 2 + 1] = std::sin(a);
    }
    glGenVertexArrays(1, &gDiscVao); glBindVertexArray(gDiscVao);
    glGenBuffers(1, &gDiscVbo); glBindBuffer(GL_ARRAY_BUFFER, gDiscVbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof(verts), verts, GL_STATIC_DRAW);
    glEnableVertexAttribArray(0);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 8, nullptr);
    glBindVertexArray(0);
}

static void drawDisc(float px, float py, float rPx, float r, float g, float b, float a) {
    float nx = (px / (float)gW) * 2.0f - 1.0f;
    float ny = 1.0f - (py / (float)gH) * 2.0f;
    glUniform4f(gHudRect, nx, ny, rPx * 2.0f / (float)gW, rPx * 2.0f / (float)gH);
    glUniform4f(gHudCol, r, g, b, a);
    glDrawArrays(GL_TRIANGLE_FAN, 0, 26);
}

static void releaseAll() {
    gStage.destroy(); gLinda.destroy(); gTas.destroy(); gHp.destroy();
    if (gSp.boneUbo) { glDeleteBuffers(1, &gSp.boneUbo); gSp.boneUbo = 0; }
    if (gSp.prog) { glDeleteProgram(gSp.prog); gSp.prog = 0; }
    if (gHudProg) { glDeleteProgram(gHudProg); gHudProg = 0; }
    if (gDiscVao) { glDeleteVertexArrays(1, &gDiscVao); gDiscVao = 0; }
    if (gDiscVbo) { glDeleteBuffers(1, &gDiscVbo); gDiscVbo = 0; }
    gReady = false;
}

static int nearestPickup() {
    auto d2 = [&](const Vec3& p) { float dx=p.x-gPos.x, dz=p.z-gPos.z; return dx*dx+dz*dz; };
    float best = 2.0f * 2.0f; int who = 0;
    if (!gHasTas && d2(gWorld.tasPos) < best) { best = d2(gWorld.tasPos); who = 1; }
    if (!gHasHp && d2(gWorld.hpPos) < best) who = 2;
    return who;
}
static void updateAndDraw() {
    auto now = std::chrono::steady_clock::now();
    float dt = std::min(std::max(std::chrono::duration<float>(now - gLastTp).count(), 0.001f), 0.05f);
    gLastTp = now; gPickupSpin += dt * 1.1f;

    int targetAnim = gAnimIdle;
    if (gCurAnim == gAnimAct && gAnimAct >= 0) {
        gActT += dt;
        float dur = gLinda.anims[gAnimAct].duration;
        if (gPendingPick != 0 && gActT >= 0.55f) {
            if (gPendingPick == 1) gHasTas = true;
            else if (gPendingPick == 2) gHasHp = true;
            gPendingPick = 0;
        }
        gLinda.updateAnim(gAnimAct, gActT, false);
        if (gActT >= dur) { gCurAnim = gAnimIdle; gAnimT = 0.0f; }
    } else {
        if (gJoyMag > 0.12f) {
            bool run = (gJoyMag >= 0.72f);
            float spd = run ? 3.9f : 1.85f;
            Vec3 fwd{-std::sin(gCamYaw), 0.0f, -std::cos(gCamYaw)};
            Vec3 right{std::cos(gCamYaw), 0.0f, -std::sin(gCamYaw)};
            Vec3 dir = norm(right * gJoyX + fwd * gJoyY);
            gWorld.move(gPos, dir.x * spd * dt, dir.z * spd * dt, 0.32f);
            float dYaw = std::remainder(std::atan2(dir.x, dir.z) - gYaw, 6.2831853f);
            gYaw += dYaw * std::min(1.0f, dt * 10.0f);
            targetAnim = (run && gAnimRun >= 0) ? gAnimRun : gAnimWalk;
        }
        if (targetAnim != gCurAnim) { gCurAnim = targetAnim; gAnimT = 0.0f; }
        gAnimT += dt;
        gLinda.updateAnim(gCurAnim, gAnimT, true);
    }

    float cd = 3.1f, cp = std::cos(gCamPitch), sp = std::sin(gCamPitch);
    Vec3 tgt{gPos.x, gPos.y + 1.32f, gPos.z};
    Vec3 cam{tgt.x + std::sin(gCamYaw) * cp * cd, tgt.y + sp * cd + 0.18f, tgt.z + std::cos(gCamYaw) * cp * cd};
    Vec3 lamp{gPos.x + 0.6f, gPos.y + 2.8f, gPos.z + 0.9f};
    Mat4 vp = Mat4::mul(Mat4::persp(60.0f, (float)gW / (float)std::max(1, gH), 0.1f, 110.0f), Mat4::lookAt(cam, tgt, {0,1,0}));
    Mat4 id{}, lWorld = Mat4::trs(gPos, quatY(gYaw), {1,1,1});
    Mat4 tasW = Mat4::trs(gWorld.tasPos, quatY(gPickupSpin), {1,1,1});
    Mat4 hpW = Mat4::trs({gWorld.hpPos.x, gWorld.hpPos.y + 0.02f, gWorld.hpPos.z}, quatY(-gPickupSpin), {1.6f,1.6f,1.6f});
    const char* hideTas = gHasTas ? nullptr : "Linda_Tas_Equipped";

    glViewport(0, 0, gW, gH);
    glClearColor(0.02f, 0.028f, 0.048f, 1.0f);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    glUseProgram(gSp.prog);
    glUniformMatrix4fv(gSp.uVP, 1, GL_FALSE, vp.m);
    glEnable(GL_DEPTH_TEST); glDepthMask(GL_TRUE); glDisable(GL_BLEND);
    gStage.draw(gSp, id, cam, lamp, 0);
    gLinda.draw(gSp, lWorld, cam, lamp, 0, hideTas);
    if (!gHasTas) gTas.draw(gSp, tasW, cam, lamp, 0);
    if (!gHasHp) gHp.draw(gSp, hpW, cam, lamp, 0);
    glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA); glDepthMask(GL_FALSE);
    gStage.draw(gSp, id, cam, lamp, 1);
    gLinda.draw(gSp, lWorld, cam, lamp, 1, hideTas);
    glDepthMask(GL_TRUE);
}
static void drawHud() {
    float u = (float)std::min(gW, gH);
    float jx = u * 0.22f, jy = (float)gH - u * 0.24f, jr = u * 0.14f;
    float bx = (float)gW - u * 0.20f, by = (float)gH - u * 0.24f, br = u * 0.105f;
    glDisable(GL_DEPTH_TEST); glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    glUseProgram(gHudProg); glBindVertexArray(gDiscVao);
    drawDisc(jx, jy, jr, 0.08f, 0.11f, 0.16f, 0.35f);
    drawDisc(jx + gJoyX * jr * 0.72f, jy - gJoyY * jr * 0.72f, jr * 0.42f, 0.85f, 0.90f, 0.96f, 0.55f);
    bool np = (nearestPickup() != 0);
    if (np) drawDisc(bx, by, br * 1.18f, 1.0f, 0.78f, 0.25f, 0.42f);
    drawDisc(bx, by, br, np ? 0.95f : 0.22f, np ? 0.68f : 0.28f, np ? 0.18f : 0.36f, np ? 0.80f : 0.48f);
    drawDisc(u * 0.08f, u * 0.08f, u * 0.025f, gHasTas ? 0.3f : 0.4f, gHasTas ? 0.9f : 0.4f, gHasTas ? 0.45f : 0.4f, 0.85f);
    drawDisc(u * 0.15f, u * 0.08f, u * 0.025f, gHasHp ? 0.3f : 0.4f, gHasHp ? 0.85f : 0.4f, gHasHp ? 1.0f : 0.4f, 0.85f);
    glBindVertexArray(0);
}

static void triggerInteract() {
    if (gAnimAct < 0 || gCurAnim == gAnimAct) return;
    gPendingPick = nearestPickup();
    if (gPendingPick != 0) {
        const Vec3& p = (gPendingPick == 1) ? gWorld.tasPos : gWorld.hpPos;
        gYaw = std::atan2(p.x - gPos.x, p.z - gPos.z);
    }
    gCurAnim = gAnimAct; gActT = 0.0f;
}

extern "C" JNIEXPORT void JNICALL Java_com_hororgame_app_MainActivity_nativeInit(JNIEnv* env, jclass, jobject am) {
    if (gAmRef) env->DeleteGlobalRef(gAmRef);
    gAmRef = env->NewGlobalRef(am); gAm = AAssetManager_fromJava(env, gAmRef);
    releaseAll(); initProgramsAndHud();
    std::vector<uint8_t> buf;
    if (readAsset("stage_colliders.json", buf)) gWorld.loadJson(std::string(buf.begin(), buf.end()));
    gPos = gWorld.spawn;
    if (readAsset("konbini_stage.glb", buf)) gStage.load(buf.data(), buf.size());
    if (readAsset("linda_seragam.glb", buf)) gLinda.load(buf.data(), buf.size());
    if (readAsset("pickup_tas.glb", buf)) gTas.load(buf.data(), buf.size());
    if (readAsset("pickup_hp.glb", buf)) gHp.load(buf.data(), buf.size());
    gAnimIdle = gLinda.findAnim("Idle"); gAnimWalk = gLinda.findAnim("Walk");
    gAnimRun = gLinda.findAnim("Run"); gAnimAct = gLinda.findAnim("Interact");
    gCurAnim = gAnimIdle; gReady = !gLinda.nodes.empty();
    gLastTp = std::chrono::steady_clock::now();
    LOGI("Ready=%d colliders=%zu spawn=(%.2f,%.2f,%.2f)", gReady, gWorld.colliders.size(), gPos.x, gPos.y, gPos.z);
}

extern "C" JNIEXPORT void JNICALL Java_com_hororgame_app_MainActivity_nativeResize(JNIEnv*, jclass, jint w, jint h) {
    gW = std::max(1, (int)w); gH = std::max(1, (int)h);
}
extern "C" JNIEXPORT void JNICALL Java_com_hororgame_app_MainActivity_nativeDraw(JNIEnv*, jclass) {
    if (gReady) { updateAndDraw(); drawHud(); }
}
extern "C" JNIEXPORT void JNICALL Java_com_hororgame_app_MainActivity_nativeTouch(JNIEnv*, jclass, jint act, jint id, jfloat x, jfloat y, jint w, jint h) {
    float u = (float)std::min(w, h), jx = u * 0.22f, jy = (float)h - u * 0.24f, jr = u * 0.14f;
    float bx = (float)w - u * 0.20f, by = (float)h - u * 0.24f, br = u * 0.105f;
    auto updJoy = [&](){ float dx=(x-jx)/jr, dy=(jy-y)/jr, m=std::hypot(dx,dy); gJoyMag=std::min(1.0f,m); if(m>1.0f){dx/=m;dy/=m;} gJoyX=dx; gJoyY=dy; };
    if (act == 0) {
        if (std::hypot(x - bx, y - by) < br * 1.3f) { triggerInteract(); return; }
        if (x < w * 0.45f && gJoyId < 0) { gJoyId = id; updJoy(); }
        else if (gCamId < 0) { gCamId = id; gCamLastX = x; gCamLastY = y; }
    } else if (act == 2) {
        if (id == gJoyId) updJoy();
        else if (id == gCamId) { gCamYaw -= (x-gCamLastX)*0.0055f; gCamPitch = std::clamp(gCamPitch+(y-gCamLastY)*0.004f, -0.35f, 0.85f); gCamLastX=x; gCamLastY=y; }
    } else {
        if (id == gJoyId) { gJoyId = -1; gJoyX = gJoyY = gJoyMag = 0.0f; }
        if (id == gCamId) gCamId = -1;
    }
}
