#pragma once
#include <cmath>
#include <cstring>

struct Vec3 {
    float x = 0, y = 0, z = 0;
    Vec3 operator+(const Vec3& o) const { return {x + o.x, y + o.y, z + o.z}; }
    Vec3 operator-(const Vec3& o) const { return {x - o.x, y - o.y, z - o.z}; }
    Vec3 operator*(float s) const { return {x * s, y * s, z * s}; }
};
inline float dot(const Vec3& a, const Vec3& b) { return a.x*b.x + a.y*b.y + a.z*b.z; }
inline Vec3 cross(const Vec3& a, const Vec3& b) {
    return {a.y*b.z - a.z*b.y, a.z*b.x - a.x*b.z, a.x*b.y - a.y*b.x};
}
inline Vec3 norm(const Vec3& v) {
    float l = std::sqrt(dot(v, v));
    return l > 1e-6f ? v * (1.0f / l) : Vec3{0, 0, 0};
}
inline Vec3 lerp(const Vec3& a, const Vec3& b, float t) { return a * (1 - t) + b * t; }

struct Quat { float x = 0, y = 0, z = 0, w = 1; };
inline Quat quatY(float r) { return {0, std::sin(r * 0.5f), 0, std::cos(r * 0.5f)}; }
inline Quat slerp(Quat a, Quat b, float t) {
    float d = a.x*b.x + a.y*b.y + a.z*b.z + a.w*b.w;
    if (d < 0.0f) { d = -d; b = {-b.x, -b.y, -b.z, -b.w}; }
    Quat r = (d > 0.9995f)
        ? Quat{a.x+(b.x-a.x)*t, a.y+(b.y-a.y)*t, a.z+(b.z-a.z)*t, a.w+(b.w-a.w)*t}
        : [&]{ float th = std::acos(d), s = std::sin(th);
               float w1 = std::sin((1-t)*th)/s, w2 = std::sin(t*th)/s;
               return Quat{a.x*w1+b.x*w2, a.y*w1+b.y*w2, a.z*w1+b.z*w2, a.w*w1+b.w*w2}; }();
    float l = std::sqrt(r.x*r.x + r.y*r.y + r.z*r.z + r.w*r.w);
    return l > 1e-6f ? Quat{r.x/l, r.y/l, r.z/l, r.w/l} : Quat{};
}

struct Mat4 {
    float m[16] = {1,0,0,0, 0,1,0,0, 0,0,1,0, 0,0,0,1};
    static Mat4 mul(const Mat4& a, const Mat4& b) {
        Mat4 r{}; std::memset(r.m, 0, sizeof(r.m));
        for (int c = 0; c < 4; c++)
            for (int k = 0; k < 4; k++)
                for (int i = 0; i < 4; i++) r.m[c*4+i] += a.m[k*4+i] * b.m[c*4+k];
        return r;
    }
    static Mat4 trs(const Vec3& t, const Quat& q, const Vec3& s) {
        Mat4 r{};
        float xx=q.x*q.x, yy=q.y*q.y, zz=q.z*q.z, xy=q.x*q.y, xz=q.x*q.z, yz=q.y*q.z;
        float wx=q.w*q.x, wy=q.w*q.y, wz=q.w*q.z;
        r.m[0]=(1-2*(yy+zz))*s.x; r.m[1]=2*(xy+wz)*s.x;     r.m[2]=2*(xz-wy)*s.x;     r.m[3]=0;
        r.m[4]=2*(xy-wz)*s.y;     r.m[5]=(1-2*(xx+zz))*s.y; r.m[6]=2*(yz+wx)*s.y;     r.m[7]=0;
        r.m[8]=2*(xz+wy)*s.z;     r.m[9]=2*(yz-wx)*s.z;     r.m[10]=(1-2*(xx+yy))*s.z;r.m[11]=0;
        r.m[12]=t.x; r.m[13]=t.y; r.m[14]=t.z; r.m[15]=1;
        return r;
    }
    static Mat4 persp(float fovDeg, float asp, float n, float f) {
        float t = 1.0f / std::tan(fovDeg * 0.5f * 3.14159265f / 180.0f);
        Mat4 r{}; std::memset(r.m, 0, sizeof(r.m));
        r.m[0]=t/asp; r.m[5]=t; r.m[10]=(f+n)/(n-f); r.m[11]=-1; r.m[14]=2*f*n/(n-f);
        return r;
    }
    static Mat4 lookAt(const Vec3& e, const Vec3& c, const Vec3& up) {
        Vec3 f = norm(c - e), s = norm(cross(f, up)), u = cross(s, f);
        Mat4 r{};
        r.m[0]=s.x; r.m[4]=s.y; r.m[8]=s.z;   r.m[12]=-dot(s, e);
        r.m[1]=u.x; r.m[5]=u.y; r.m[9]=u.z;   r.m[13]=-dot(u, e);
        r.m[2]=-f.x;r.m[6]=-f.y;r.m[10]=-f.z; r.m[14]=dot(f, e);
        return r;
    }
};
