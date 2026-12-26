#pragma once
#include "math3d.h"
#include <GLES3/gl3.h>
#include <cstdint>
#include <string>
#include <vector>

struct GltfVert { float pos[3], norm[3], uv[2], col[4], jnt[4], wgt[4]; };
struct GltfMat {
    GLuint baseTex = 0, emisTex = 0;
    float baseCol[4] = {1, 1, 1, 1};
    float emisCol[3] = {0, 0, 0};
    float alphaCut = 0.5f;
    int alphaMode = 0;
    bool doubleSided = false;
};
struct GltfPrim {
    GLuint vao = 0, vbo = 0, ebo = 0;
    GLsizei idxCount = 0;
    int matIdx = -1;
    bool skinned = false;
};
struct GltfMesh {
    std::string name;
    std::vector<GltfPrim> prims;
};
struct GltfNode {
    std::string name;
    int parent = -1, meshIdx = -1, skinIdx = -1;
    Vec3 t0{0,0,0}, s0{1,1,1}, t{0,0,0}, s{1,1,1};
    Quat r0{0,0,0,1}, r{0,0,0,1};
    Mat4 baseMat{}, globalMat{};
    bool hasMat = false;
};
struct GltfSkin {
    std::vector<int> joints;
    std::vector<Mat4> invBind;
};
struct AnimChan {
    int nodeIdx = -1, path = 0;
    bool step = false;
    std::vector<float> times, vals;
};
struct AnimClip {
    std::string name;
    float duration = 0.0f;
    std::vector<AnimChan> chans;
};
struct SceneProg {
    GLuint prog = 0, boneUbo = 0;
    GLint uVP=-1, uModel=-1, uSkinned=-1, uBaseTex=-1, uEmisTex=-1;
    GLint uBaseCol=-1, uEmisCol=-1, uAlphaCut=-1, uAlphaMode=-1, uCamPos=-1, uLampPos=-1;
};
class GltfModel {
public:
    std::vector<GltfMat> mats; std::vector<GltfMesh> meshes; std::vector<GltfNode> nodes;
    std::vector<GltfSkin> skins; std::vector<AnimClip> anims; std::vector<GLuint> ownedTex;
    GLuint whiteTex = 0;
    bool load(const uint8_t* bytes, size_t size);
    int findAnim(const char* name) const;
    void updateAnim(int clipIdx, float timeSec, bool loop);
    void computeGlobals();
    void draw(const SceneProg& sp, const Mat4& world, const Vec3& cam, const Vec3& lamp, int pass, const char* hideName = nullptr) const;
    void destroy();
};
