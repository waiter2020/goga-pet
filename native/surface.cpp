// CPU rasterizer for the front-facing desktop portrait. Pixel centres are at
// (x + .5, y + .5). Both the input and output use premultiplied RGBA bytes.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>
#include "mouse_pose.h"

#if (defined(__SSE2__) || defined(_M_X64)) && !defined(GOGA_PORTABLE_SAMPLER)
#include <emmintrin.h>
#define GOGA_SSE2 1
#else
#define GOGA_SSE2 0
#endif

#ifdef _WIN32
#define GOGA_EXPORT __declspec(dllexport)
#else
#define GOGA_EXPORT __attribute__((visibility("default")))
#endif

namespace {
struct Vertex {
    float x, y, z, u, v;
};

float smooth(float a, float b, float value) {
    const float t = std::clamp((value - a) / (b - a), 0.f, 1.f);
    return t * t * (3.f - 2.f * t);
}

// Interpolate premultiplied channels together to preserve transparent hair.
// Both paths round vertically first, then horizontally in 8.8 fixed point.
inline std::uint32_t sample(const unsigned char* tex, int n, float u, float v) {
    u = std::clamp(u, 0.f, n - 1.001f);
    v = std::clamp(v, 0.f, n - 1.001f);
    const int x = int(u), y = int(v);
    const auto* p = tex + 4 * (y * n + x);
    const int fx = int((u - x) * 256.f + .5f);
    const int fy = int((v - y) * 256.f + .5f);
#if GOGA_SSE2
    const auto row0 = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(p));
    const auto row1 = _mm_loadl_epi64(reinterpret_cast<const __m128i*>(p + 4 * n));
    const auto zero = _mm_setzero_si128();
    const auto full = _mm_set1_epi16(256), half = _mm_set1_epi16(128);
    const auto sy = _mm_set1_epi16(short(fy));
    const auto sx = _mm_set1_epi16(short(fx));
    const auto a = _mm_mullo_epi16(_mm_unpacklo_epi8(row0, zero), _mm_sub_epi16(full, sy));
    const auto b = _mm_mullo_epi16(_mm_unpacklo_epi8(row1, zero), sy);
    const auto pair = _mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(a, b), half), 8);
    const auto l = _mm_mullo_epi16(pair, _mm_sub_epi16(full, sx));
    const auto r = _mm_mullo_epi16(_mm_srli_si128(pair, 8), sx);
    const auto rgba = _mm_srli_epi16(_mm_add_epi16(_mm_add_epi16(l, r), half), 8);
    return _mm_cvtsi128_si32(_mm_packus_epi16(rgba, zero));
#else
    const auto* q = p + 4 * n;
    std::uint32_t pixel = 0;
    for (int c = 0; c < 4; ++c) {
        const int left  = (p[c] * (256 - fy) + q[c] * fy + 128) >> 8;
        const int right = (p[c+4] * (256 - fy) + q[c+4] * fy + 128) >> 8;
        const auto channel = (left * (256 - fx) + right * fx + 128) >> 8;
        pixel |= std::uint32_t(channel) << (8 * c);
    }
    return pixel;
#endif
}

// Lid contours in texels of the 440px front portrait, sampled every 2px
// from the outer to the inner canthus. Move the iris *under* these contours
// before projecting the face. The expression and lash line stay with the lids.
void look(unsigned char* dest, const unsigned char* src, float dx, float dy, int blink) {
    constexpr float top[] = {132.3f,131.6f,130.2f,129.1f,128.4f,128.2f,128.2f,128.5f,129.f,130.6f,133.9f};
    constexpr float bottom[] = {132.3f,133.2f,134.f,135.3f,135.9f,136.2f,136.2f,135.9f,135.4f,135.f,133.9f};
    constexpr float lidDrop[] = {0.f, 1.45f, 3.6f, 4.7f};
    const float drop = lidDrop[std::clamp(blink, 0, 3)];
    const float strength = smooth(0.f, .26f, std::hypot(dx, dy));
    for (int eye : {-1, 1}) {
        const float pupil = eye < 0 ? 200.3f : 248.6f;
        for (int col = 0; col <= 20; ++col) {
            const int x = eye < 0 ? 190 + col : 262 - col;
            const int i = col/2, j = (col+1)/2;
            const float shape = smooth(0.f, 6.f, float(std::min(col, 20-col)));
            const float upper = (top[i]+top[j])*.5f + (eye > 0 ? .35f : 0.f) + shape*drop;
            const float lower = (bottom[i]+bottom[j])*.5f + .25f*drop;
            const float u = (x - pupil - (eye > 0 ? 1.2f : -.35f) - dx*3.7f) / 6.2f;
            for (int y=127; y<=137; ++y) {
                const float lid = std::min(y-upper, lower-y);
                const float mask = strength * smooth(-.8f, .6f, lid);
                if (mask <= 0.f) continue;
                const float v = (y - 131.35f - dy*(dy < 0 ? 2.05f : 2.55f)) / 5.85f;
                const float radius = std::sqrt(u*u + v*v);
                const float iris = 1.f - smooth(.87f, 1.09f, radius);
                // Sample the original iris including its small, asymmetric
                // catchlights. Clamp the hidden polar cap below the upper lid.
                const float sx = pupil + std::clamp(u*5.f, -4.5f, 4.5f);
                const float sy = std::clamp(131.2f + v*5.f, 128.35f+drop, 134.8f);
                const auto texel = sample(src, 440, sx, sy);
                const float white = (87.f + 67.f*shape) * (.59f + .41f*smooth(0.f, 3.f, y-upper));
                const float sclera[] = {white+10.f, white, white-1.f};
                auto* out = dest + (y*440+x)*4;
                for (int c=0; c<3; ++c) {
                    const float color = sclera[c] + iris*(float((texel >> (c*8)) & 255)-sclera[c]);
                    out[c] = std::min(out[3], static_cast<unsigned char>(out[c] + mask*(color-out[c]) + .5f));
                }
            }
        }
    }
}

struct Raster {
    const unsigned char* texture;
    unsigned char* output;
    float* zbuf;
    int n, rows;

    // A half-open scanline rule gives identical shared-edge coverage even
    // when adjacent triangles have very different depths or orientations.
    void triangle(const Vertex& v0, const Vertex& v1, const Vertex& v2) const {
        const Vertex *a = &v0, *b = &v1, *c = &v2;
        if (b->y < a->y) std::swap(a, b);
        if (c->y < b->y) std::swap(b, c);
        if (b->y < a->y) std::swap(a, b);
        const int start = std::max(0, int(a->y + .5f));
        const int stop = std::min(rows, int(c->y + .5f));
        if (stop <= start) return;
        const float bx = b->x - a->x, by = b->y - a->y;
        const float cx = c->x - a->x, cy = c->y - a->y;
        const float det = bx * cy - cx * by;
        if (std::abs(det) < 1.e-6f) return;
        const float inv = 1.f / det;
        const float du = ((b->u - a->u) * cy - (c->u - a->u) * by) * inv;
        const float dv = ((b->v - a->v) * cy - (c->v - a->v) * by) * inv;
        const float dz = ((b->z - a->z) * cy - (c->z - a->z) * by) * inv;
        const float ac = 1.f / cy;
        const float ab = by > 0 ? 1.f / by : 0.f;
        const float bc = c->y > b->y ? 1.f / (c->y - b->y) : 0.f;
        for (int y = start; y < stop; ++y) {
            const float py = y + .5f;
            const float t = (py - a->y) * ac;
            const float x0 = a->x + cx * t;
            const float x1 = py <= b->y ? a->x + bx * ((py - a->y) * ab)
                                         : b->x + (c->x - b->x) * ((py - b->y) * bc);
            const int left = std::max(0, int(std::min(x0, x1) + .5f));
            const int right = std::min(n, int(std::max(x0, x1) + .5f));
            const float dx = left + .5f - x0;
            float u = a->u + (c->u - a->u) * t + dx * du;
            float v = a->v + (c->v - a->v) * t + dx * dv;
            float z = a->z + (c->z - a->z) * t + dx * dz;
            for (int x = left; x < right; ++x, u += du, v += dv, z += dz) {
                const int i = y * n + x;
                if (z < zbuf[i]) continue;
                const std::uint32_t pixel = sample(texture, n, u, v);
                if (pixel >> 24) {
                    zbuf[i] = z;
                    std::memcpy(output + 4 * i, &pixel, 4);
                }
            }
        }
    }
};
} // namespace

extern "C" GOGA_EXPORT int render_portrait_v3(
        const unsigned char* rgba, const unsigned char* depth, unsigned char* output,
        int side, int grid, int blink, int asleep, float yaw, float pitch, float breath, float eyeX, float eyeY,
        float handX, float handY) noexcept {
    if (!rgba || !depth || !output || output == rgba || output == depth ||
        side < 2 || side > 2048 || grid < 2 || grid > 512 ||
        !std::isfinite(yaw) || !std::isfinite(pitch) || !std::isfinite(breath) ||
        !std::isfinite(eyeX) || !std::isfinite(eyeY) ||
        !std::isfinite(handX) || !std::isfinite(handY)) return 0;
    const bool movingEyes = side == 440 && (std::abs(eyeX) + std::abs(eyeY) > .001f);
    const bool movingHand = side == 440 && (std::abs(handX) + std::abs(handY) > .001f);
    if (!movingEyes && !movingHand && yaw == 0 && pitch == 0 && breath == 0) {
        std::memcpy(output, rgba, 4 * side * side);
        return 1;
    }
    yaw = std::clamp(yaw, -.12f, .12f);
    pitch = std::clamp(pitch, -.08f, .08f);
    breath = std::clamp(breath, -1.f, 1.f);
    const float sy = std::sin(yaw), cy = std::cos(yaw);
    const float sp = std::sin(pitch), cp = std::cos(pitch);
    const float sr = std::sin(.21f*yaw), cr = std::cos(.21f*yaw);
    const int rows = int(.81f * side + .5f);
    try {
        // Per-thread scratch buffers avoid allocation on each repaint.
        thread_local std::vector<Vertex> vertices;
        thread_local std::vector<float> zbuf;
        thread_local std::vector<unsigned char> gaze;
        if (movingEyes || movingHand) {
            gaze.assign(rgba, rgba + 4*side*side);
            if (movingEyes) look(gaze.data(), rgba, eyeX, eyeY, blink);
            if (movingHand) blossom::move_mouse(gaze.data(), rgba, handX, handY);
            rgba = gaze.data();
        }
        vertices.resize(grid * grid);
        zbuf.assign(side * rows, -2.f);
        std::memset(output, 0, 4 * side * rows);
        const int offset = 4 * side * rows;
        std::memcpy(output + offset, rgba + offset, 4 * side * side - offset);
        const Raster render{rgba, output, zbuf.data(), side, rows};
        for (int j = 0; j < grid; ++j) {
            const float v = float(j) / (grid - 1);
            const float neck = 1 - smooth(.49f, .68f, v);
            const float chest = (1 - smooth(.63f, .79f, v)) * (.0027f + .0016f * smooth(.37f, .6f, v));
            for (int i = 0; i < grid; ++i) {
                const int k = j * grid + i;
                const float u = float(i) / (grid - 1);
                const float x = u - .5f, y = v - .27f;
                // The jaw, lips, nose and eyes belong to one rigid head.
                // Blend into the scanned surface only outside the facial oval.
                // This keeps noisy depth edges from pulling on the cheeks.
                const float brow = v - .32f;
                const float rim = smooth(.94f, 1.75f, 41.f*x*x + 29.f*brow*brow);
                const float z = .152f + rim*(.042f*(depth[k]/255.f-.5f) - .048f);
                const float weight = 1 - smooth(.23f, .45f, std::abs(x));
                const float joint = neck * weight;
                // Yaw first, then pitch in the camera's Y-down coordinates.
                const float tz = z * cy - x * sy;
                const float tx = x * cy + z * sy;
                const float ty = y * cp + tz * sp - .20f;
                const float px = u + joint * (tx * cr - ty * sr - x);
                // In the resting pose the cheek is supported by the forearms.
                // Only the exposed shoulder rises. Keep the hair, face, hands
                // and desk at their original texel centres throughout the cycle.
                const float lift = asleep
                    ? .0043f * smooth(.64f, .73f, u) * (1 - smooth(.78f, .90f, u))
                      * smooth(.40f, .49f, v) * (1 - smooth(.58f, .73f, v))
                    : chest * weight;
                float py = v + joint * (tx * sr + ty * cr + .20f - y) - lift * breath;
                if (movingEyes && v > .24f && v < .33f) {
                    // The upper lid follows the iris slightly, the lower lid less so.
                    const float lateral = std::abs(std::abs(u * side - 226.f) - 26.f);
                    const float lid = (1.f - smooth(4.f, 17.f, lateral)) *
                        (1.f - smooth(1.f, 12.f, std::abs(v * side - 128.f)));
                    py += lid * eyeY * (eyeY < 0 ? .85f : 1.15f) / side;
                }
                const float pz = z + joint * (tz * cp - y * sp - z);
                vertices[k] = {px * side, py * side, pz, u * side - .5f, v * side - .5f};
                if (!i || !j) continue;
                const auto* p = &vertices[k];
                render.triangle(p[-grid - 1], p[-grid], p[0]);
                render.triangle(p[-grid - 1], p[0], p[-1]);
            }
            if (v > .81f) break;
        }
        return 1;
    } catch (...) {
        return 0;
    }
}
