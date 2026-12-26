#pragma once
#include "math3d.h"
#include <cctype>
#include <cstdlib>
#include <string>
#include <vector>

struct AABB { Vec3 mn, mx; };
struct Sidewalk { float x0, z0, x1, z1, y; };

struct WorldData {
    Vec3 spawn{1.0f, 0.14f, 2.5f}, tasPos{2.5f, 0.14f, 1.7f}, hpPos{2.05f, 0.14f, 1.85f};
    std::vector<AABB> colliders;
    std::vector<Sidewalk> sidewalks;

    static float num(const std::string& s, size_t& i) {
        while (i < s.size() && (std::isspace((unsigned char)s[i]) || s[i]==':' || s[i]==',')) ++i;
        char* e = nullptr; float v = std::strtof(s.c_str() + i, &e);
        i = (e > s.c_str() + i) ? (size_t)(e - s.c_str()) : i + 1; return v;
    }
    static Vec3 vec3Key(const std::string& s, const char* k, Vec3 def) {
        size_t p = s.find(k);
        if (p == std::string::npos || (p = s.find('[', p)) == std::string::npos) return def;
        ++p; float x = num(s, p), y = num(s, p), z = num(s, p); return {x, y, z};
    }
    void loadJson(const std::string& js) {
        spawn = vec3Key(js, "\"spawn_point_gltf\"", spawn);
        tasPos = vec3Key(js, "\"pickup_tas_pos_gltf\"", tasPos);
        hpPos = vec3Key(js, "\"pickup_hp_pos_gltf\"", hpPos);
        size_t cp = js.find("\"colliders\""), ce = js.find("\"sidewalk_rects\"");
        size_t end = (ce != std::string::npos) ? ce : js.size();
        for (size_t p = cp; cp != std::string::npos && (p = js.find("\"min\"", p)) != std::string::npos && p < end; ) {
            size_t a = js.find('[', p); if (a == std::string::npos || a >= end) break;
            ++a; float x0=num(js,a), y0=num(js,a), z0=num(js,a); size_t q = js.find("\"max\"", a);
            if (q==std::string::npos || q>=end || (a=js.find('[', q))==std::string::npos) break;
            ++a; float x1=num(js,a), y1=num(js,a), z1=num(js,a);
            colliders.push_back({{x0, y0, z0}, {x1, y1, z1}}); p = a;
        }
        if (ce != std::string::npos && (ce = js.find('[', ce)) != std::string::npos) {
            for (size_t p = ce + 1; p < js.size(); ) {
                size_t sub = js.find('[', p), rb = js.find(']', p);
                if (sub==std::string::npos || rb==std::string::npos || rb<sub) break;
                size_t a = sub + 1; float x0=num(js,a),z0=num(js,a),x1=num(js,a),z1=num(js,a),y=num(js,a);
                sidewalks.push_back({x0,z0,x1,z1,y}); if ((p=js.find(']',a))==std::string::npos) break; ++p;
            }
        }
    }
    float floorY(float x, float z) const {
        for (const auto& sw : sidewalks)
            if (x >= sw.x0 && x <= sw.x1 && z >= sw.z0 && z <= sw.z1) return sw.y;
        return 0.0f;
    }
    bool blocked(float x, float z, float y, float r) const {
        for (const auto& c : colliders)
            if (c.mn.y <= y + 1.65f && c.mx.y >= y + 0.25f &&
                x + r > c.mn.x && x - r < c.mx.x && z + r > c.mn.z && z - r < c.mx.z) return true;
        return false;
    }
    void move(Vec3& pos, float dx, float dz, float r) const {
        if (!blocked(pos.x + dx, pos.z, pos.y, r)) pos.x += dx;
        if (!blocked(pos.x, pos.z + dz, pos.y, r)) pos.z += dz;
        pos.y = floorY(pos.x, pos.z);
    }
};
