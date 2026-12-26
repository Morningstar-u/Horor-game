#define CGLTF_IMPLEMENTATION
#include "cgltf.h"
#define STB_IMAGE_IMPLEMENTATION
#define STBI_NO_HDR
#include "stb_image.h"
#include "gltf_model.h"
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstring>
#include <unordered_map>

static GLuint makeWhiteTex() {
    uint8_t px[4] = {255, 255, 255, 255};
    GLuint t = 0;
    glGenTextures(1, &t);
    glBindTexture(GL_TEXTURE_2D, t);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 1, 1, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    return t;
}

static GLuint uploadTex(const cgltf_texture* tex, std::unordered_map<const cgltf_image*, GLuint>& cache, std::vector<GLuint>& owned, GLuint white) {
    if (!tex || !tex->image || !tex->image->buffer_view || !tex->image->buffer_view->buffer || !tex->image->buffer_view->buffer->data) return white;
    if (auto it = cache.find(tex->image); it != cache.end()) return it->second;
    auto* bv = tex->image->buffer_view;
    const uint8_t* src = static_cast<const uint8_t*>(bv->buffer->data) + bv->offset;
    int w = 0, h = 0, ch = 0;
    stbi_uc* px = stbi_load_from_memory(src, static_cast<int>(bv->size), &w, &h, &ch, 4);
    if (!px) return white;
    GLuint id = 0;
    glGenTextures(1, &id);
    glBindTexture(GL_TEXTURE_2D, id);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, px);
    glGenerateMipmap(GL_TEXTURE_2D);
    GLint ws = (tex->sampler && tex->sampler->wrap_s) ? tex->sampler->wrap_s : GL_REPEAT;
    GLint wt = (tex->sampler && tex->sampler->wrap_t) ? tex->sampler->wrap_t : GL_REPEAT;
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, ws);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, wt);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    stbi_image_free(px);
    cache[tex->image] = id;
    owned.push_back(id);
    return id;
}

static void finishPrimBuffers(GltfPrim& gp, const cgltf_primitive& pr, const cgltf_accessor* aP, const cgltf_accessor* aN, const cgltf_accessor* aU, const cgltf_accessor* aC, const cgltf_accessor* aJ, const cgltf_accessor* aW);
static GltfPrim buildPrim(const cgltf_primitive& pr, const cgltf_data* data) {
    GltfPrim gp{};
    gp.matIdx = pr.material ? (int)(pr.material - data->materials) : -1;
    const cgltf_accessor *aP=nullptr, *aN=nullptr, *aU=nullptr, *aC=nullptr, *aJ=nullptr, *aW=nullptr;
    for (cgltf_size i = 0; i < pr.attributes_count; ++i) {
        const auto& at = pr.attributes[i];
        if (at.type == cgltf_attribute_type_position) aP = at.data;
        else if (at.type == cgltf_attribute_type_normal) aN = at.data;
        else if (at.type == cgltf_attribute_type_texcoord && at.index == 0) aU = at.data;
        else if (at.type == cgltf_attribute_type_color && at.index == 0) aC = at.data;
        else if (at.type == cgltf_attribute_type_joints && at.index == 0) aJ = at.data;
        else if (at.type == cgltf_attribute_type_weights && at.index == 0) aW = at.data;
    }
    if (!aP || aP->count == 0) return gp;
    gp.skinned = (aJ != nullptr && aW != nullptr);
    finishPrimBuffers(gp, pr, aP, aN, aU, aC, aJ, aW);
    return gp;
}
static void finishPrimBuffers(GltfPrim& gp, const cgltf_primitive& pr, const cgltf_accessor* aP, const cgltf_accessor* aN, const cgltf_accessor* aU, const cgltf_accessor* aC, const cgltf_accessor* aJ, const cgltf_accessor* aW) {
    std::vector<GltfVert> v(aP->count);
    for (cgltf_size i = 0; i < aP->count; ++i) {
        GltfVert& o = v[i]; std::memset(&o, 0, sizeof(o));
        o.norm[1] = 1.0f; o.col[0]=o.col[1]=o.col[2]=o.col[3]=1.0f; o.wgt[0]=1.0f;
        cgltf_accessor_read_float(aP, i, o.pos, 3);
        if (aN) cgltf_accessor_read_float(aN, i, o.norm, 3);
        if (aU) cgltf_accessor_read_float(aU, i, o.uv, 2);
        if (aC) { float tmp[4]={1,1,1,1}; cgltf_accessor_read_float(aC,i,tmp,aC->type==cgltf_type_vec3?3:4); std::memcpy(o.col,tmp,16); }
        if (gp.skinned) {
            cgltf_uint ji[4]={0,0,0,0}; cgltf_accessor_read_uint(aJ, i, ji, 4);
            cgltf_accessor_read_float(aW, i, o.wgt, 4);
            float sum = o.wgt[0]+o.wgt[1]+o.wgt[2]+o.wgt[3];
            if (sum > 1e-6f) for (int k=0;k<4;++k){ o.wgt[k]/=sum; o.jnt[k]=(float)std::min<cgltf_uint>(ji[k],95); }
            else { o.jnt[0]=0; o.wgt[0]=1; o.wgt[1]=o.wgt[2]=o.wgt[3]=0; }
        }
    }
    std::vector<uint32_t> idx(pr.indices ? pr.indices->count : aP->count);
    for (size_t i = 0; i < idx.size(); ++i) idx[i] = pr.indices ? (uint32_t)cgltf_accessor_read_index(pr.indices, i) : (uint32_t)i;
    gp.idxCount = (GLsizei)idx.size();
    glGenVertexArrays(1, &gp.vao); glBindVertexArray(gp.vao);
    glGenBuffers(1, &gp.vbo); glBindBuffer(GL_ARRAY_BUFFER, gp.vbo);
    glBufferData(GL_ARRAY_BUFFER, (GLsizeiptr)(v.size()*sizeof(GltfVert)), v.data(), GL_STATIC_DRAW);
    glGenBuffers(1, &gp.ebo); glBindBuffer(GL_ELEMENT_ARRAY_BUFFER, gp.ebo);
    glBufferData(GL_ELEMENT_ARRAY_BUFFER, (GLsizeiptr)(idx.size()*sizeof(uint32_t)), idx.data(), GL_STATIC_DRAW);
    const GLsizei st = (GLsizei)sizeof(GltfVert);
    const size_t offs[6] = {offsetof(GltfVert,pos),offsetof(GltfVert,norm),offsetof(GltfVert,uv),offsetof(GltfVert,col),offsetof(GltfVert,jnt),offsetof(GltfVert,wgt)};
    const GLint dims[6] = {3,3,2,4,4,4};
    for (int k=0;k<6;++k){ glEnableVertexAttribArray(k); glVertexAttribPointer(k,dims[k],GL_FLOAT,GL_FALSE,st,(const void*)offs[k]); }
    glBindVertexArray(0);
}

static void calcNodeGlobal(std::vector<GltfNode>& nodes, std::vector<uint8_t>& vis, int i) {
    if (vis[i]) return;
    vis[i] = 1;
    Mat4 loc = nodes[i].hasMat ? nodes[i].baseMat : Mat4::trs(nodes[i].t, nodes[i].r, nodes[i].s);
    if (nodes[i].parent >= 0) { calcNodeGlobal(nodes, vis, nodes[i].parent); nodes[i].globalMat = Mat4::mul(nodes[nodes[i].parent].globalMat, loc); }
    else nodes[i].globalMat = loc;
}

static void loadAnims(const cgltf_data* data, std::vector<AnimClip>& anims) {
    anims.resize(data->animations_count);
    for (cgltf_size i = 0; i < data->animations_count; ++i) {
        const auto& sa = data->animations[i];
        AnimClip& cl = anims[i]; cl.name = sa.name ? sa.name : "";
        for (cgltf_size j = 0; j < sa.channels_count; ++j) {
            const auto& sc = sa.channels[j];
            if (!sc.target_node || !sc.sampler || !sc.sampler->input || !sc.sampler->output) continue;
            AnimChan ch; ch.nodeIdx = (int)(sc.target_node - data->nodes);
            ch.step = (sc.sampler->interpolation == cgltf_interpolation_type_step);
            if (sc.target_path == cgltf_animation_path_type_translation) ch.path = 0;
            else if (sc.target_path == cgltf_animation_path_type_rotation) ch.path = 1;
            else if (sc.target_path == cgltf_animation_path_type_scale) ch.path = 2;
            else continue;
            cgltf_size n = sc.sampler->input->count, nc = (ch.path == 1) ? 4 : 3;
            ch.times.resize(n); ch.vals.resize(n * nc);
            for (cgltf_size k = 0; k < n; ++k) {
                cgltf_accessor_read_float(sc.sampler->input, k, &ch.times[k], 1);
                cgltf_accessor_read_float(sc.sampler->output, k, &ch.vals[k * nc], nc);
            }
            if (!ch.times.empty()) cl.duration = std::max(cl.duration, ch.times.back());
            cl.chans.push_back(std::move(ch));
        }
    }
}
bool GltfModel::load(const uint8_t* bytes, size_t size) {
    cgltf_options opts{}; cgltf_data* data = nullptr;
    if (cgltf_parse(&opts, bytes, size, &data) != cgltf_result_success) return false;
    if (cgltf_load_buffers(&opts, data, nullptr) != cgltf_result_success) { cgltf_free(data); return false; }
    whiteTex = makeWhiteTex(); ownedTex.push_back(whiteTex);
    std::unordered_map<const cgltf_image*, GLuint> cache;
    mats.resize(data->materials_count);
    for (cgltf_size i = 0; i < data->materials_count; ++i) {
        const auto& sm = data->materials[i]; GltfMat& dm = mats[i];
        if (sm.has_pbr_metallic_roughness) {
            std::memcpy(dm.baseCol, sm.pbr_metallic_roughness.base_color_factor, 16);
            dm.baseTex = uploadTex(sm.pbr_metallic_roughness.base_color_texture.texture, cache, ownedTex, whiteTex);
        } else dm.baseTex = whiteTex;
        dm.emisTex = uploadTex(sm.emissive_texture.texture, cache, ownedTex, whiteTex);
        float es = sm.has_emissive_strength ? sm.emissive_strength.emissive_strength : 1.0f;
        for (int k = 0; k < 3; ++k) dm.emisCol[k] = sm.emissive_factor[k] * es;
        dm.alphaCut = sm.alpha_cutoff; dm.doubleSided = sm.double_sided;
        dm.alphaMode = (sm.alpha_mode == cgltf_alpha_mode_mask) ? 1 : (sm.alpha_mode == cgltf_alpha_mode_blend) ? 2 : 0;
    }
    meshes.resize(data->meshes_count);
    for (cgltf_size i = 0; i < data->meshes_count; ++i) {
        meshes[i].name = data->meshes[i].name ? data->meshes[i].name : "";
        for (cgltf_size p = 0; p < data->meshes[i].primitives_count; ++p)
            if (data->meshes[i].primitives[p].type == cgltf_primitive_type_triangles) {
                GltfPrim gp = buildPrim(data->meshes[i].primitives[p], data);
                if (gp.idxCount > 0) meshes[i].prims.push_back(gp);
            }
    }
    nodes.resize(data->nodes_count);
    for (cgltf_size i = 0; i < data->nodes_count; ++i) {
        const auto& sn = data->nodes[i]; GltfNode& dn = nodes[i];
        dn.name = sn.name ? sn.name : "";
        dn.parent = sn.parent ? (int)(sn.parent - data->nodes) : -1;
        dn.meshIdx = sn.mesh ? (int)(sn.mesh - data->meshes) : -1;
        dn.skinIdx = sn.skin ? (int)(sn.skin - data->skins) : -1;
        if (sn.has_matrix) { dn.hasMat = true; std::memcpy(dn.baseMat.m, sn.matrix, 64); }
        if (sn.has_translation) dn.t0 = dn.t = {sn.translation[0], sn.translation[1], sn.translation[2]};
        if (sn.has_rotation) dn.r0 = dn.r = {sn.rotation[0], sn.rotation[1], sn.rotation[2], sn.rotation[3]};
        if (sn.has_scale) dn.s0 = dn.s = {sn.scale[0], sn.scale[1], sn.scale[2]};
    }
    skins.resize(data->skins_count);
    for (cgltf_size i = 0; i < data->skins_count; ++i) {
        const auto& ss = data->skins[i]; GltfSkin& ds = skins[i];
        for (cgltf_size j = 0; j < ss.joints_count; ++j) {
            ds.joints.push_back((int)(ss.joints[j] - data->nodes));
            Mat4 ibm{}; if (ss.inverse_bind_matrices) cgltf_accessor_read_float(ss.inverse_bind_matrices, j, ibm.m, 16);
            ds.invBind.push_back(ibm);
        }
    }
    loadAnims(data, anims); cgltf_free(data); computeGlobals(); return true;
}
int GltfModel::findAnim(const char* name) const {
    for (size_t i = 0; i < anims.size(); ++i) if (anims[i].name == name) return (int)i;
    return -1;
}
void GltfModel::computeGlobals() {
    std::vector<uint8_t> vis(nodes.size(), 0);
    for (size_t i = 0; i < nodes.size(); ++i) calcNodeGlobal(nodes, vis, (int)i);
}
void GltfModel::updateAnim(int clipIdx, float timeSec, bool loop) {
    for (auto& n : nodes) { n.t = n.t0; n.r = n.r0; n.s = n.s0; }
    if (clipIdx < 0 || clipIdx >= (int)anims.size()) { computeGlobals(); return; }
    const auto& cl = anims[clipIdx];
    float t = (cl.duration > 1e-5f) ? (loop ? std::fmod(std::max(0.0f, timeSec), cl.duration) : std::min(std::max(0.0f, timeSec), cl.duration)) : 0.0f;
    for (const auto& ch : cl.chans) {
        if (ch.nodeIdx < 0 || ch.times.empty()) continue;
        GltfNode& nd = nodes[ch.nodeIdx]; nd.hasMat = false;
        size_t i = 0, n = ch.times.size(), nc = (ch.path == 1) ? 4 : 3;
        while (i + 1 < n && ch.times[i + 1] <= t) ++i;
        float a = 0.0f;
        if (!ch.step && i + 1 < n && ch.times[i + 1] > ch.times[i]) a = (t - ch.times[i]) / (ch.times[i + 1] - ch.times[i]);
        const float *v0 = &ch.vals[i * nc], *v1 = &ch.vals[(i + 1 < n ? i + 1 : i) * nc];
        if (ch.path == 0) nd.t = lerp({v0[0],v0[1],v0[2]}, {v1[0],v1[1],v1[2]}, a);
        else if (ch.path == 1) nd.r = slerp({v0[0],v0[1],v0[2],v0[3]}, {v1[0],v1[1],v1[2],v1[3]}, a);
        else nd.s = lerp({v0[0],v0[1],v0[2]}, {v1[0],v1[1],v1[2]}, a);
    }
    computeGlobals();
}
void GltfModel::draw(const SceneProg& sp, const Mat4& world, const Vec3& cam, const Vec3& lamp, int pass, const char* hideName) const {
    glUseProgram(sp.prog);
    glUniform3f(sp.uCamPos, cam.x, cam.y, cam.z);
    glUniform3f(sp.uLampPos, lamp.x, lamp.y, lamp.z);
    Mat4 jm[96];
    for (const auto& nd : nodes) {
        if (nd.meshIdx < 0) continue;
        if (hideName && nd.name == hideName) continue;
        const auto& m = meshes[nd.meshIdx];
        bool hasSkin = (nd.skinIdx >= 0 && nd.skinIdx < (int)skins.size());
        if (hasSkin) {
            const auto& sk = skins[nd.skinIdx];
            size_t cnt = std::min<size_t>(sk.joints.size(), 96);
            for (size_t j = 0; j < cnt; ++j) jm[j] = Mat4::mul(nodes[sk.joints[j]].globalMat, sk.invBind[j]);
            glBindBuffer(GL_UNIFORM_BUFFER, sp.boneUbo);
            glBufferSubData(GL_UNIFORM_BUFFER, 0, (GLsizeiptr)(cnt * sizeof(Mat4)), jm);
        }
        for (const auto& p : m.prims) {
            GltfMat defM{}; defM.baseTex = defM.emisTex = whiteTex;
            const GltfMat& mt = (p.matIdx >= 0 && p.matIdx < (int)mats.size()) ? mats[p.matIdx] : defM;
            if ((pass == 0 && mt.alphaMode == 2) || (pass == 1 && mt.alphaMode != 2)) continue;
            Mat4 M = (p.skinned && hasSkin) ? world : Mat4::mul(world, nd.globalMat);
            glUniformMatrix4fv(sp.uModel, 1, GL_FALSE, M.m);
            glUniform1i(sp.uSkinned, (p.skinned && hasSkin) ? 1 : 0);
            glUniform4fv(sp.uBaseCol, 1, mt.baseCol); glUniform3fv(sp.uEmisCol, 1, mt.emisCol);
            glUniform1f(sp.uAlphaCut, mt.alphaCut); glUniform1i(sp.uAlphaMode, mt.alphaMode);
            glActiveTexture(GL_TEXTURE0); glBindTexture(GL_TEXTURE_2D, mt.baseTex ? mt.baseTex : whiteTex);
            glActiveTexture(GL_TEXTURE1); glBindTexture(GL_TEXTURE_2D, mt.emisTex ? mt.emisTex : whiteTex);
            if (mt.doubleSided) glDisable(GL_CULL_FACE); else glEnable(GL_CULL_FACE);
            glBindVertexArray(p.vao); glDrawElements(GL_TRIANGLES, p.idxCount, GL_UNSIGNED_INT, nullptr);
        }
    }
}
void GltfModel::destroy() {
    for (auto& m : meshes) for (auto& p : m.prims) { if (p.vao) glDeleteVertexArrays(1,&p.vao); if (p.vbo) glDeleteBuffers(1,&p.vbo); if (p.ebo) glDeleteBuffers(1,&p.ebo); }
    for (GLuint t : ownedTex) if (t) glDeleteTextures(1, &t);
    ownedTex.clear(); mats.clear(); meshes.clear(); nodes.clear(); skins.clear(); anims.clear(); whiteTex = 0;
}

