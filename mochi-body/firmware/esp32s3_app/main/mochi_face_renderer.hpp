#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace mochi::face {

enum class Mood : uint8_t {
    IdleCalm = 0,
    HappyPet,
    Tickled,
    Dizzy,
    Surprised,
    Sleepy,
    Listening,
    Thinking,
    Speaking
};

struct FrameParams {
    Mood mood = Mood::IdleCalm;
    uint32_t anim_tick = 0;    // increments continuously for animation
    float blink_amt = 0.0f;    // 0.0 = open, 1.0 = fully closed
    float look_x = 0.0f;       // -1.0 .. +1.0 subtle eye glance
    float look_y = 0.0f;       // -1.0 .. +1.0 subtle eye glance
};

struct Rgb {
    float r, g, b;
};

inline Rgb lerp_rgb(const Rgb& a, const Rgb& b, float t) {
    t = std::clamp(t, 0.0f, 1.0f);
    return {a.r + (b.r - a.r) * t, a.g + (b.g - a.g) * t, a.b + (b.b - a.b) * t};
}

inline Rgb blend_over(const Rgb& dst, const Rgb& src, float alpha) {
    alpha = std::clamp(alpha, 0.0f, 1.0f);
    if (alpha <= 0.001f) return dst;
    return {
        dst.r + (src.r - dst.r) * alpha,
        dst.g + (src.g - dst.g) * alpha,
        dst.b + (src.b - dst.b) * alpha,
    };
}

inline float smoothstep(float e0, float e1, float x) {
    float t = std::clamp((x - e0) / (e1 - e0), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

// Signed distance to a line segment from (ax,ay) to (bx,by)
inline float sd_segment(float px, float py, float ax, float ay, float bx, float by) {
    const float pax = px - ax, pay = py - ay;
    const float bax = bx - ax, bay = by - ay;
    const float denom = bax * bax + bay * bay;
    const float h = (denom > 1e-5f) ? std::clamp((pax * bax + pay * bay) / denom, 0.0f, 1.0f) : 0.0f;
    const float dx = pax - bax * h;
    const float dy = pay - bay * h;
    return std::sqrt(dx * dx + dy * dy);
}

// 4-point cute diamond star sparkle
inline float star_alpha(float px, float py, float cx, float cy, float size) {
    const float dx = std::fabs(px - cx);
    const float dy = std::fabs(py - cy);
    if (dx > size + 2.0f || dy > size + 2.0f) return 0.0f;
    // Star metric: sqrt(dx) + sqrt(dy) <= sqrt(size)
    const float s = std::sqrt(dx) + std::sqrt(dy);
    const float lim = std::sqrt(size);
    return 1.0f - smoothstep(lim - 0.35f, lim + 0.35f, s);
}

// Draw cute letter 'Z' via 3 crisp anti-aliased segments
inline float glyph_z_alpha(float px, float py, float cx, float cy, float h) {
    const float w = h * 0.72f;
    const float x0 = cx - w * 0.5f, x1 = cx + w * 0.5f;
    const float y0 = cy - h * 0.5f, y1 = cy + h * 0.5f;
    const float d1 = sd_segment(px, py, x0, y0, x1, y0);
    const float d2 = sd_segment(px, py, x1, y0, x0, y1);
    const float d3 = sd_segment(px, py, x0, y1, x1, y1);
    const float d = std::min(d1, std::min(d2, d3));
    return 1.0f - smoothstep(1.6f, 3.0f, d);
}

// Palette faithfully matching Mochi references/01 & 02
inline constexpr Rgb kBgVisor      = {23.0f, 20.0f, 29.0f};    // #17141D glossy dark visor
inline constexpr Rgb kIrisRim      = {118.0f, 62.0f, 224.0f};  // deep royal purple
inline constexpr Rgb kIrisMid      = {158.0f, 96.0f, 245.0f};  // vibrant violet
inline constexpr Rgb kIrisGlow     = {224.0f, 196.0f, 255.0f}; // bright lavender crescent
inline constexpr Rgb kPupilDark    = {42.0f, 20.0f, 78.0f};    // soft deep violet pupil
inline constexpr Rgb kWhite        = {255.0f, 255.0f, 255.0f};
inline constexpr Rgb kCoralMouth   = {244.0f, 122.0f, 134.0f}; // #F47A86 coral smile
inline constexpr Rgb kMouthDark    = {185.0f, 68.0f, 88.0f};
inline constexpr Rgb kBlushPink    = {245.0f, 118.0f, 152.0f};
inline constexpr Rgb kAmberGold    = {255.0f, 194.0f, 84.0f};
inline constexpr Rgb kSleepLav     = {206.0f, 174.0f, 252.0f};

inline uint16_t pack_rgb565_be(const Rgb& c) {
    const uint8_t r = static_cast<uint8_t>(std::clamp(c.r, 0.0f, 255.0f));
    const uint8_t g = static_cast<uint8_t>(std::clamp(c.g, 0.0f, 255.0f));
    const uint8_t b = static_cast<uint8_t>(std::clamp(c.b, 0.0f, 255.0f));
    const uint16_t v = static_cast<uint16_t>(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
    return static_cast<uint16_t>((v >> 8) | (v << 8));
}

// Render one horizontal scanline strip [y0, y0 + rows) of the 320x240 Mochi face into out_be
inline void render_strip(uint16_t* out_be, int y0, int rows, const FrameParams& fp) {
    const float phase = static_cast<float>(fp.anim_tick) * 0.35f;
    const float bob_y = (fp.mood == Mood::Tickled)
                            ? (std::sin(phase * 2.4f) * 4.5f)
                            : (std::sin(phase * 0.55f) * 2.0f);

    const float eye_lx = 98.0f + fp.look_x * 6.0f;
    const float eye_rx = 222.0f + fp.look_x * 6.0f;
    const float eye_y  = 106.0f + bob_y + fp.look_y * 4.0f;
    const float mouth_y = 166.0f + bob_y;

    const uint16_t bg_be = pack_rgb565_be(kBgVisor);

    for (int r = 0; r < rows; ++r) {
        const int yi = y0 + r;
        const float py = static_cast<float>(yi);
        uint16_t* row_ptr = out_be + r * 320;

        // Fast skip pure background top/bottom bands
        if (yi < 24 || yi > 218) {
            for (int x = 0; x < 320; ++x) row_ptr[x] = bg_be;
            continue;
        }

        for (int xi = 0; xi < 320; ++xi) {
            if (xi < 26 || xi > 294) {
                row_ptr[xi] = bg_be;
                continue;
            }
            const float px = static_cast<float>(xi);
            Rgb col = kBgVisor;

            // --- Soft rosy cheek blush glow + 3 cute diagonal dashes (/// on both cheeks) ---
            const float blush_y = 148.0f + bob_y;
            const float blush_boost = (fp.mood == Mood::HappyPet || fp.mood == Mood::Tickled) ? 1.35f : 0.85f;
            for (int side = 0; side < 2; ++side) {
                const float bx = (side == 0) ? 58.0f : 262.0f;
                const float dx = (px - bx) / 26.0f;
                const float dy = (py - blush_y) / 13.0f;
                const float d2 = dx * dx + dy * dy;
                if (d2 < 1.3f) {
                    const float glow = std::max(0.0f, 1.0f - d2) * 0.34f * blush_boost;
                    col = blend_over(col, kBlushPink, glow);
                }
                // 3 crisp diagonal blush dashes matching references/01 & 02
                if (std::fabs(px - bx) < 18.0f && std::fabs(py - blush_y) < 10.0f) {
                    for (int k = -1; k <= 1; ++k) {
                        const float sx = bx + static_cast<float>(k) * 7.5f;
                        const float sd = sd_segment(px, py, sx - 2.0f, blush_y + 3.2f, sx + 2.0f, blush_y - 3.2f);
                        const float da = (1.0f - smoothstep(0.9f, 1.9f, sd)) * 0.72f;
                        col = blend_over(col, kBlushPink, da);
                    }
                }
            }

            // --- Eyes by mood ---
            if (fp.mood == Mood::IdleCalm || fp.mood == Mood::Surprised ||
                fp.mood == Mood::Listening || fp.mood == Mood::Thinking || fp.mood == Mood::Speaking) {
                const bool is_listening = (fp.mood == Mood::Listening);
                const bool is_thinking  = (fp.mood == Mood::Thinking);
                const bool is_speaking  = (fp.mood == Mood::Speaking);
                const float rx = (fp.mood == Mood::Surprised || is_listening) ? 39.0f : 36.0f;
                const float ry_open = (fp.mood == Mood::Surprised || is_listening) ? 43.0f : 40.0f;
                const float ry = std::max(4.5f, ry_open * (1.0f - fp.blink_amt * 0.88f));
                const float g_lx = is_thinking ? 0.75f : fp.look_x;
                const float g_ly = is_thinking ? -0.65f : fp.look_y;

                for (int side = 0; side < 2; ++side) {
                    const float ex = (side == 0) ? eye_lx : eye_rx;
                    const float dx = px - ex;
                    const float dy = py - eye_y;
                    if (std::fabs(dx) > rx + 12.0f || std::fabs(dy) > ry + 12.0f) continue;

                    const float nx = dx / rx;
                    const float ny = dy / ry;
                    const float dist = std::sqrt(nx * nx + ny * ny);

                    // Soft outer glow halo (brighter cyan-violet when Listening!)
                    if (dist < 1.28f) {
                        const float halo = (1.0f - smoothstep(0.92f, 1.28f, dist)) * (is_listening ? 0.55f : 0.35f);
                        const Rgb halo_col = is_listening ? Rgb{110.0f, 195.0f, 255.0f} : kIrisRim;
                        col = blend_over(col, halo_col, halo);
                    }

                    if (fp.blink_amt > 0.78f) {
                        // Smooth curved closed blink line
                        const float arc_y = eye_y + 3.0f - (dx * dx) * 0.0045f;
                        const float dline = std::fabs(py - arc_y);
                        if (std::fabs(dx) <= rx) {
                            const float aa = 1.0f - smoothstep(2.5f, 4.5f, dline);
                            col = blend_over(col, kIrisGlow, aa);
                        }
                    } else if (dist < 1.04f) {
                        const float mask = 1.0f - smoothstep(0.95f, 1.03f, dist);
                        const float grad_t = std::clamp((ny + 1.0f) * 0.5f, 0.0f, 1.0f);
                        Rgb iris = lerp_rgb(kIrisRim, kIrisMid, grad_t);
                        if (is_listening) {
                            iris = lerp_rgb(iris, Rgb{135.0f, 210.0f, 255.0f}, 0.28f);
                        }

                        const float cres = std::sqrt(nx * nx + (ny - 0.16f) * (ny - 0.16f));
                        const float cres_m = 1.0f - smoothstep(0.35f, 0.78f, cres);
                        iris = lerp_rgb(iris, kIrisGlow, cres_m * 0.88f);

                        const float p_rad = (fp.mood == Mood::Surprised) ? 0.34f : (is_listening ? 0.48f : 0.44f);
                        const float pd = std::sqrt((nx - g_lx * 0.18f) * (nx - g_lx * 0.18f) +
                                                   (ny - g_ly * 0.16f) * (ny - g_ly * 0.16f));
                        const float pm = 1.0f - smoothstep(p_rad - 0.08f, p_rad + 0.08f, pd);
                        iris = lerp_rgb(iris, kPupilDark, pm * 0.78f);

                        const float s1 = std::sqrt((dx + rx * 0.32f) * (dx + rx * 0.32f) +
                                                   (dy + ry * 0.32f) * (dy + ry * 0.32f));
                        const float s1a = 1.0f - smoothstep(7.5f, 10.5f, s1);
                        iris = blend_over(iris, kWhite, s1a);

                        const float s2 = std::sqrt((dx - rx * 0.30f) * (dx - rx * 0.30f) +
                                                   (dy - ry * 0.32f) * (dy - ry * 0.32f));
                        const float s2a = 1.0f - smoothstep(3.2f, 5.2f, s2);
                        iris = blend_over(iris, kWhite, s2a * (is_speaking ? 1.0f : 0.92f));

                        col = blend_over(col, iris, mask);
                    }
                }

                // Thinking animated dots top-right
                if (is_thinking) {
                    const int active_dot = static_cast<int>(fp.anim_tick / 2U) % 3;
                    for (int k = 0; k < 3; ++k) {
                        const float dcx = 236.0f + static_cast<float>(k) * 16.0f;
                        const float dcy = 44.0f - (k == active_dot ? 4.0f : 0.0f);
                        const float dd = std::sqrt((px - dcx) * (px - dcx) + (py - dcy) * (py - dcy));
                        const float da = 1.0f - smoothstep(3.5f, 5.5f, dd);
                        col = blend_over(col, (k == active_dot) ? kAmberGold : kIrisGlow, da);
                    }
                }

                // Surprised cute tiny arched eyebrows
                if (fp.mood == Mood::Surprised) {
                    for (int side = 0; side < 2; ++side) {
                        const float ex = (side == 0) ? eye_lx : eye_rx;
                        const float dx = px - ex;
                        if (std::fabs(dx) < 22.0f) {
                            const float by = eye_y - 52.0f + (dx * dx) * 0.014f;
                            const float ba = 1.0f - smoothstep(2.0f, 3.8f, std::fabs(py - by));
                            col = blend_over(col, kIrisGlow, ba * 0.9f);
                        }
                    }
                }
            } else if (fp.mood == Mood::HappyPet) {
                // Smooth glowing "^ ^" arch smiling eyes matching references/01 & 02
                for (int side = 0; side < 2; ++side) {
                    const float ex = (side == 0) ? eye_lx : eye_rx;
                    const float dx = px - ex;
                    const float dy = py - (eye_y + 14.0f);
                    if (std::fabs(dx) < 42.0f && std::fabs(dy) < 42.0f) {
                        const float r = std::sqrt(dx * dx + dy * dy);
                        if (dy <= 6.0f) {
                            const float ring = std::fabs(r - 28.0f);
                            const float glow = (1.0f - smoothstep(4.0f, 12.0f, ring)) * 0.45f;
                            const float core = 1.0f - smoothstep(3.8f, 6.2f, ring);
                            col = blend_over(col, kIrisMid, glow);
                            col = blend_over(col, kWhite, core * 0.92f);
                            col = blend_over(col, kIrisGlow, core * 0.35f);
                        }
                    }
                }
                // Animated twinkling sparkles top-left & top-right
                const float pulse = 1.0f + 0.25f * std::sin(phase * 2.2f);
                const float st1 = star_alpha(px, py, 50.0f, 64.0f + bob_y, 13.0f * pulse);
                const float st2 = star_alpha(px, py, 270.0f, 58.0f + bob_y, 16.0f / pulse);
                col = blend_over(col, kAmberGold, st1 * 0.95f);
                col = blend_over(col, kWhite, st2 * 0.95f);
            } else if (fp.mood == Mood::Tickled) {
                // Playful glowing "> <" giggling eyes
                const float d_l = std::min(
                    sd_segment(px, py, eye_lx - 26.0f, eye_y - 22.0f, eye_lx + 20.0f, eye_y),
                    sd_segment(px, py, eye_lx - 26.0f, eye_y + 22.0f, eye_lx + 20.0f, eye_y));
                const float d_r = std::min(
                    sd_segment(px, py, eye_rx + 26.0f, eye_y - 22.0f, eye_rx - 20.0f, eye_y),
                    sd_segment(px, py, eye_rx + 26.0f, eye_y + 22.0f, eye_rx - 20.0f, eye_y));
                const float d = std::min(d_l, d_r);
                if (d < 13.0f) {
                    col = blend_over(col, kIrisMid, (1.0f - smoothstep(4.5f, 12.5f, d)) * 0.55f);
                    col = blend_over(col, kIrisGlow, 1.0f - smoothstep(4.2f, 6.4f, d));
                }
            } else if (fp.mood == Mood::Dizzy) {
                // Smoothly spinning "@_@" golden-amber & lavender spiral eyes!
                for (int side = 0; side < 2; ++side) {
                    const float ex = (side == 0) ? eye_lx : eye_rx;
                    const float dx = px - ex;
                    const float dy = py - eye_y;
                    const float r = std::sqrt(dx * dx + dy * dy);
                    if (r < 40.0f) {
                        const float ang = std::atan2(dy, dx);
                        const float dir = (side == 0) ? 1.0f : -1.0f;
                        const float v = std::sin(r * 0.52f - ang * dir - phase * 2.2f);
                        const float band = smoothstep(0.18f, 0.62f, v) * (1.0f - smoothstep(34.0f, 39.5f, r));
                        const Rgb sp_col = lerp_rgb(kAmberGold, kIrisGlow, r / 40.0f);
                        col = blend_over(col, sp_col, band);
                    }
                }
            } else if (fp.mood == Mood::Sleepy) {
                // Peaceful downward curved "U U" closed eyes + floating animated Zz
                for (int side = 0; side < 2; ++side) {
                    const float ex = (side == 0) ? eye_lx : eye_rx;
                    const float dx = px - ex;
                    const float dy = py - (eye_y - 6.0f);
                    if (std::fabs(dx) < 38.0f && std::fabs(dy) < 38.0f && dy >= -4.0f) {
                        const float r = std::sqrt(dx * dx + dy * dy);
                        const float ring = std::fabs(r - 24.0f);
                        const float glow = (1.0f - smoothstep(3.5f, 10.0f, ring)) * 0.35f;
                        const float core = 1.0f - smoothstep(3.0f, 5.2f, ring);
                        col = blend_over(col, kIrisRim, glow);
                        col = blend_over(col, kSleepLav, core * 0.92f);
                    }
                }
                const float z_off = std::sin(phase * 0.8f) * 4.0f;
                const float z1 = glyph_z_alpha(px, py, 260.0f, 52.0f + z_off, 20.0f);
                const float z2 = glyph_z_alpha(px, py, 236.0f, 68.0f - z_off * 0.6f, 13.0f);
                col = blend_over(col, kIrisGlow, std::max(z1, z2 * 0.75f));
            }

            // --- Cute Coral Mouth ---
            if (fp.mood == Mood::Dizzy) {
                // Wavy squiggly mouth
                if (std::fabs(px - 160.0f) < 28.0f) {
                    const float wy = mouth_y + std::sin((px - 160.0f) * 0.28f + phase) * 4.5f;
                    const float ma = 1.0f - smoothstep(2.2f, 4.0f, std::fabs(py - wy));
                    col = blend_over(col, kCoralMouth, ma);
                }
            } else if (fp.mood == Mood::Surprised) {
                // Small cute round "o" mouth
                const float md = std::sqrt(((px - 160.0f) / 11.0f) * ((px - 160.0f) / 11.0f) +
                                           ((py - mouth_y) / 13.0f) * ((py - mouth_y) / 13.0f));
                if (md < 1.12f) {
                    const float m_out = 1.0f - smoothstep(0.92f, 1.08f, md);
                    const float m_in  = 1.0f - smoothstep(0.45f, 0.62f, md);
                    col = blend_over(col, kCoralMouth, m_out);
                    col = blend_over(col, kMouthDark, m_in * 0.7f);
                }
            } else if (fp.mood == Mood::Sleepy) {
                // Tiny calm breathing oval mouth
                const float breath = 1.0f + 0.16f * std::sin(phase * 0.8f);
                const float md = std::sqrt(((px - 160.0f) / (9.0f * breath)) * ((px - 160.0f) / (9.0f * breath)) +
                                           ((py - mouth_y) / (6.5f * breath)) * ((py - mouth_y) / (6.5f * breath)));
                col = blend_over(col, kCoralMouth, (1.0f - smoothstep(0.85f, 1.05f, md)) * 0.75f);
            } else if (fp.mood == Mood::Speaking) {
                // Lively animated talking coral mouth opening & closing!
                const float talk = 0.5f + 0.5f * std::sin(phase * 3.8f);
                const float mw = 16.0f + talk * 8.0f;
                const float mh = 7.0f + talk * 13.0f;
                const float dx = px - 160.0f;
                const float dy = py - (mouth_y - 2.0f);
                if (dy >= -2.0f && std::fabs(dx) < mw + 4.0f && dy < mh + 4.0f) {
                    const float md = std::sqrt((dx / mw) * (dx / mw) + (dy / mh) * (dy / mh));
                    const float top_clip = smoothstep(-2.0f, 0.5f, dy);
                    const float ma = (1.0f - smoothstep(0.92f, 1.04f, md)) * top_clip;
                    const Rgb mcol = lerp_rgb(kMouthDark, kCoralMouth, std::clamp(dy / mh, 0.0f, 1.0f));
                    col = blend_over(col, mcol, ma);
                }
            } else if (fp.mood == Mood::Thinking) {
                // Small thoughtful pursed mouth shifted slightly right
                const float md = std::sqrt(((px - 166.0f) / 10.0f) * ((px - 166.0f) / 10.0f) +
                                           ((py - mouth_y) / 4.5f) * ((py - mouth_y) / 4.5f));
                col = blend_over(col, kCoralMouth, 1.0f - smoothstep(0.85f, 1.05f, md));
            } else {
                // Happy D-shaped coral smile mouth (wider when HappyPet or Tickled)
                const float mw = (fp.mood == Mood::HappyPet || fp.mood == Mood::Tickled) ? 24.0f : 16.0f;
                const float mh = (fp.mood == Mood::HappyPet || fp.mood == Mood::Tickled) ? 17.0f : 13.0f;
                const float dx = px - 160.0f;
                const float dy = py - (mouth_y - 4.0f);
                if (dy >= -2.0f && std::fabs(dx) < mw + 4.0f && dy < mh + 4.0f) {
                    const float md = std::sqrt((dx / mw) * (dx / mw) + (dy / mh) * (dy / mh));
                    const float top_clip = smoothstep(-2.0f, 0.5f, dy);
                    const float ma = (1.0f - smoothstep(0.92f, 1.04f, md)) * top_clip;
                    const Rgb mcol = lerp_rgb(kMouthDark, kCoralMouth, std::clamp(dy / mh, 0.0f, 1.0f));
                    col = blend_over(col, mcol, ma);
                }
            }

            row_ptr[xi] = pack_rgb565_be(col);
        }
    }
}

}  // namespace mochi::face
