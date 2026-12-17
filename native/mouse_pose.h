#pragma once
#include <algorithm>
#include <cmath>

namespace blossom {

// In mouse.webp frames 28..30 the sleeve, thumb and mouse are separated
// from the torso and keyboard by a narrow transparent gutter. Split there
// before filtering, so a subpixel shift never drags a key along with it.
inline int grip_edge(int y) {
    if (y <= 338) return 312;
    if (y < 383) return 312 + (y - 338) / 2;
    if (y < 403) return 335 + (y - 382) / 2;
    return 346 + std::min(4, y - 403);
}

// Both buffers are 440 x 440 premultiplied RGBA. dest already contains
// the original portrait. Always sample the same grip, never the last draw.
inline void move_mouse(unsigned char* dest, const unsigned char* src, float dx, float dy) {
    if ((dx == 0.f && dy == 0.f) || !std::isfinite(dx) || !std::isfinite(dy)) return;
    constexpr int side = 440, stride = side*4;
    // The child faces the viewer. A forward push comes towards the camera
    // along the desk. Use the keyboard's front/back width ratio for depth.
    const float forward = -std::clamp(dy, -1.f, 1.f);
    const float scale = 1.f / (1.f - .034f*forward);
    const float ty = 6.7f * forward * scale;
    const float tx = (9.3f * std::clamp(dx, -1.f, 1.f) + 2.5f * forward) * scale;
    const auto ease = [](float t) {
        t = std::clamp(t, 0.f, 1.f);
        return t*t*(3.f - 2.f*t);
    };

    // Pin the shoulder and inner seam. End both ramps at the displaced
    // wrist so the cuff, fingers and mouse travel together as a rigid unit.
    const float across = 1.f / (35.f + tx + .18f*ty);
    const float along = 1.f / (96.f + ty + .30f*tx);
    for (int y = 240; y < side; ++y) {
        const int edge = grip_edge(y);
        for (int x = 306; x < side; ++x) {
            const float weight = ease((x - 312.f + .18f*(y - 338.f))*across)
                               * ease((y - 248.f + .30f*(x - 350.f))*along);
            if (weight == 0.f) continue;
            const float inv = 1.f / (1.f + weight*(scale-1.f));
            const float u = std::min(side - 2.f, 386.f + (x - 386.f - weight*tx)*inv);
            const float v = std::min(side - 2.f, 396.f + (y - 396.f - weight*ty)*inv);
            const int i = int(u), j = int(v);
            const int fx = int((u - i)*256.f + .5f), fy = int((v - j)*256.f + .5f);
            const int top = grip_edge(j), bottom = grip_edge(j + 1);
            const int a = i >= top ? (256 - fx)*(256 - fy) : 0;
            const int b = i + 1 >= top ? fx*(256 - fy) : 0;
            const int c = i >= bottom ? (256 - fx)*fy : 0;
            const int d = i + 1 >= bottom ? fx*fy : 0;
            const auto* p = src + j*stride + i*4;
            auto* out = dest + y*stride + x*4;
            const auto filtered = [&](int k) {
                return (a*p[k] + b*p[k+4] + c*p[k+stride] + d*p[k+stride+4] + 32768) >> 16;
            };
            // The thumb can cover the corner of the keyboard at far left.
            // Composite over the fixed keys, clearing only the old grip.
            const int behind = x < edge ? 255 - filtered(3) : 0;
            for (int k = 0; k < 4; ++k)
                out[k] = static_cast<unsigned char>(filtered(k) + (out[k]*behind + 127)/255);
        }
    }
}

} // namespace blossom
