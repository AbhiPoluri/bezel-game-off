// Native core of city.py's Graph.__init__ pair loop (perf 2026-11-20): facing(), blocked(),
// Graph._wall / wall_line / _wall_lands, Graph._lanes (its arc sampling and _arc_y) and the two
// _Grid spatial indexes. A plain C ABI loaded with ctypes (city.py: _native_graph).
//
// The Python in city.py is the source of truth; this file must give the same edges bit for bit:
// - the same IEEE double operations in the same order (built with -ffp-contract=off, no fast-math);
// - Python's min()/max() tie-breaks (min(a, b): b if b < a else a; max: b if b > a else a);
// - Python's float floor division (the grid cells) and bisect_left (the arc's segments);
// - the same iteration order (surfaces in list order, grid hits sorted, masses in list order).
// Python None (a surface's bld, a mass's bld / sid) is passed as NONE.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <unordered_map>
#include <vector>

namespace {

const int64_t NONE = INT64_MIN;

// CPython's float ** calls libm pow(), which (Apple libm) is not always x * x for x ** 2 (2576 in
// 2M samples differ by an ulp); clang folds std::pow(x, 2.0) to x * x, so call it opaquely.
double (*volatile libm_pow)(double, double) = static_cast<double (*)(double, double)>(::pow);

inline double pmin(double a, double b) { return b < a ? b : a; }
inline double pmax(double a, double b) { return b > a ? b : a; }

// CPython 3.11 float_floor_div (_float_div_mod).
double py_floordiv(double vx, double wx) {
    double mod = std::fmod(vx, wx);
    double div = (vx - mod) / wx;
    if (mod) {
        if ((wx < 0) != (mod < 0)) {
            mod += wx;
            div -= 1.0;
        }
    }
    double fd;
    if (div) {
        fd = std::floor(div);
        if (div - fd > 0.5) fd += 1.0;
    } else {
        fd = std::copysign(0.0, vx / wx);
    }
    return fd;
}

inline int64_t cell_of(double v) { return (int64_t)py_floordiv(v, 16.0); }

struct Box { double x0, z0, x1, z1; };

// city._Grid
struct Grid {
    std::unordered_map<uint64_t, std::vector<int>> cells;
    int64_t lox = 0, loz = 0, hix = 0, hiz = 0;
    std::vector<int> stamp;
    int cur = 0;

    static uint64_t key(int64_t cx, int64_t cz) { return ((uint64_t)(uint32_t)cx << 32) | (uint32_t)cz; }

    void build(const std::vector<Box>& rs) {
        bool any = false;
        for (int i = 0; i < (int)rs.size(); i++) {
            const Box& R = rs[i];
            int64_t a0 = cell_of(R.x0), a1 = cell_of(R.x1), b0 = cell_of(R.z0), b1 = cell_of(R.z1);
            for (int64_t cx = a0; cx <= a1; cx++)
                for (int64_t cz = b0; cz <= b1; cz++) {
                    cells[key(cx, cz)].push_back(i);
                    if (!any) { lox = hix = cx; loz = hiz = cz; any = true; }
                    lox = std::min(lox, cx); hix = std::max(hix, cx);
                    loz = std::min(loz, cz); hiz = std::max(hiz, cz);
                }
        }
        stamp.assign(rs.size(), 0);
    }
    void begin() { cur++; }
    // adds the hits not yet seen since begin() to out (unsorted)
    void query(double x0, double z0, double x1, double z1, std::vector<int>& out) {
        int64_t cx0 = std::max(cell_of(x0), lox), cx1 = std::min(cell_of(x1), hix);
        int64_t cz0 = std::max(cell_of(z0), loz), cz1 = std::min(cell_of(z1), hiz);
        for (int64_t cx = cx0; cx <= cx1; cx++)
            for (int64_t cz = cz0; cz <= cz1; cz++) {
                auto it = cells.find(key(cx, cz));
                if (it == cells.end()) continue;
                for (int i : it->second)
                    if (stamp[i] != cur) { stamp[i] = cur; out.push_back(i); }
            }
    }
};

enum { I_X0 = 1, I_Z0 = 2, I_X1 = 4, I_Z1 = 8, I_H = 16 };
enum { F_SKIP = 1, F_BRIDGE = 2, F_PASSAGE = 4, F_ROOF = 8, F_LEDGE = 16, F_LPD = 32, F_LOW = 64, F_SLOT = 128 };

// ints: which of x0, z0, x1, z1, h (bits 1, 2, 4, 8, 16) are Python ints, not floats (a stored
// gap / dy / span / depth or a backstop keeps Python's type: 0 vs 0.0 in the JSON)
struct Surf { double x0, z0, x1, z1, h, slot_h, cx, cz; int64_t id, bld, flags, obj, ints; };
struct LotR { double x0, z0, x1, z1, h; int64_t id, filler; };
struct WallR { double x0, z0, x1, z1, h, cx, cz; };
struct Mass { double x0, z0, x1, z1, top; int64_t bld, sid, iv0, ivn, ints; };

struct Ctx {
    std::vector<Surf> S;
    std::vector<LotR> lots;
    std::vector<WallR> walls;
    std::vector<Mass> masses;
    const double* ivs;
    std::vector<double> seg_d0, seg_y0, seg_d1, seg_y1, ends;
    double last = 0.0;
    double VAULT_MAX, CLIMB_MAX, DROP_MAX, WG0, WG1, EDGE_CLEAR, SIDE_CLEAR, WALL_LAND, FALL_G;
    std::vector<double> lane_v;
    Grid sgrid, mgrid, lgrid;
    bool lgrid_ok = false;      // no inverted lot (a grid can't hold one; blocked() then scans them all)
    std::vector<int> lhits;
    std::vector<int> tall;
    std::vector<int> near;
    // out
    std::vector<double> E, D;
};

const int ESTRIDE = 20;
enum { M_WALK = 0, M_VAULT, M_CLIMB, M_DROP, M_JUMP, M_DROPJUMP, M_WALLRUN };

// city._arc_y on the cached segments
double arc_y(const Ctx& c, double d) {
    if (d <= 0) return 0.0;
    int n = (int)c.ends.size();
    int lo = 0, hi = n;     // bisect.bisect_left
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (c.ends[mid] < d) lo = mid + 1; else hi = mid;
    }
    int i = lo;
    if (i < n) {
        double d0 = c.seg_d0[i], y0 = c.seg_y0[i], d1 = c.seg_d1[i], y1 = c.seg_y1[i];
        if (d0 <= d && d <= d1) return y0 + (y1 - y0) * (d - d0) / pmax(d1 - d0, 1e-6);
        for (int k = 0; k < n; k++) {
            d0 = c.seg_d0[k]; y0 = c.seg_y0[k]; d1 = c.seg_d1[k]; y1 = c.seg_y1[k];
            if (d0 <= d && d <= d1) return y0 + (y1 - y0) * (d - d0) / pmax(d1 - d0, 1e-6);
        }
    }
    return c.last;
}

struct Facing { double gap, t0, t1, l0, l1, span, depth; int nx, nz; int ints; };   // ints: 1 gap, 4 span, 8 depth

// city.facing(A, B, min_over); ints tracks which results Python would give as ints
inline bool isi(const Surf& R, int bit) { return (R.ints & bit) != 0; }

bool facing(const Surf& A, const Surf& B, double min_over, Facing& f) {
    // max(B.x0 - A.x1, A.x0 - B.x1, 0.0): the first of the largest, with its type
    double gx = B.x0 - A.x1; bool gxi = isi(B, I_X0) && isi(A, I_X1);
    { double e = A.x0 - B.x1; if (e > gx) { gx = e; gxi = isi(A, I_X0) && isi(B, I_X1); } }
    if (0.0 > gx) { gx = 0.0; gxi = false; }
    double gz = B.z0 - A.z1; bool gzi = isi(B, I_Z0) && isi(A, I_Z1);
    { double e = A.z0 - B.z1; if (e > gz) { gz = e; gzi = isi(A, I_Z0) && isi(B, I_Z1); } }
    if (0.0 > gz) { gz = 0.0; gzi = false; }
    if (gx > 0 && gz > 0) return false;
    if ((gz == 0 && gx > 0) ||
        (gx == 0 && gz == 0 && (pmin(A.z1, B.z1) - pmax(A.z0, B.z0)) >= (pmin(A.x1, B.x1) - pmax(A.x0, B.x0)))) {
        bool b0 = B.z0 > A.z0, b1 = B.z1 < A.z1;
        double z0 = b0 ? B.z0 : A.z0, z1 = b1 ? B.z1 : A.z1;
        if (z1 - z0 < min_over) return false;
        double z = (z0 + z1) / 2;
        f.gap = gx; f.t1 = z; f.l1 = z; f.span = z1 - z0; f.depth = B.x1 - B.x0; f.nz = 0;
        f.ints = (gxi ? 1 : 0) | ((isi(b0 ? B : A, I_Z0) && isi(b1 ? B : A, I_Z1)) ? 4 : 0)
            | ((isi(B, I_X1) && isi(B, I_X0)) ? 8 : 0);
        if (B.cx >= A.cx) { f.t0 = A.x1 - 0.5; f.l0 = B.x0 + 0.5; f.nx = 1; }
        else { f.t0 = A.x0 + 0.5; f.l0 = B.x1 - 0.5; f.nx = -1; }
        return true;
    }
    bool b0 = B.x0 > A.x0, b1 = B.x1 < A.x1;
    double x0 = b0 ? B.x0 : A.x0, x1 = b1 ? B.x1 : A.x1;
    if (x1 - x0 < min_over) return false;
    double x = (x0 + x1) / 2;
    f.gap = gz; f.t0 = x; f.l0 = x; f.span = x1 - x0; f.depth = B.z1 - B.z0; f.nx = 0;
    f.ints = (gzi ? 1 : 0) | ((isi(b0 ? B : A, I_X0) && isi(b1 ? B : A, I_X1)) ? 4 : 0)
        | ((isi(B, I_Z1) && isi(B, I_Z0)) ? 8 : 0);
    if (B.cz >= A.cz) { f.t1 = A.z1 - 0.5; f.l1 = B.z0 + 0.5; f.nz = 1; }
    else { f.t1 = A.z0 + 0.5; f.l1 = B.z1 - 0.5; f.nz = -1; }
    return true;
}

// city.blocked(lots, t, l, half, y, skip={a, b})
// (an any(): order doesn't matter, so only the lots the grid finds touching the corridor, which
// every lot that can stand in it does)
inline bool blocks(const LotR& C, double y, int64_t s0, int64_t s1, double x0, double z0, double x1, double z1) {
    if (C.id == s0 || C.id == s1 || C.filler || C.h <= y) return false;
    return C.x0 < x1 - 0.05 && C.x1 > x0 + 0.05 && C.z0 < z1 - 0.05 && C.z1 > z0 + 0.05;
}

bool blocked(Ctx& c, const Facing& f, double half, double y, int64_t s0, int64_t s1) {
    double x0 = pmin(f.t0, f.l0) - half, x1 = pmax(f.t0, f.l0) + half;
    double z0 = pmin(f.t1, f.l1) - half, z1 = pmax(f.t1, f.l1) + half;
    if (c.lgrid_ok) {
        c.lhits.clear();
        c.lgrid.begin();
        c.lgrid.query(x0, z0, x1, z1, c.lhits);
        for (int i : c.lhits)
            if (blocks(c.lots[i], y, s0, s1, x0, z0, x1, z1)) return true;
        return false;
    }
    for (const LotR& C : c.lots)
        if (blocks(C, y, s0, s1, x0, z0, x1, z1)) return true;
    return false;
}

// Graph._wall (+ wall_line over the tall lots). wkind: 0 none, 1 placed wall k, 2 lot id.
bool wall(Ctx& c, const Surf& A, const Surf& B, const Facing& f, int& wkind, int64_t& wval, bool& haslat, double& lat) {
    double top = pmax(A.h, B.h) + 3.0;
    haslat = false;
    for (int k = 0; k < (int)c.walls.size(); k++) {
        const WallR& W = c.walls[k];
        if (W.h < top) continue;
        if (f.nx) {
            if (W.x0 <= pmin(f.t0, f.l0) + 1 && W.x1 >= pmax(f.t0, f.l0) - 1 && 0.8 <= std::fabs(W.cz - f.t1) && std::fabs(W.cz - f.t1) <= 3.3) {
                wkind = 1; wval = k; return true;
            }
        } else {
            if (W.z0 <= pmin(f.t1, f.l1) + 1 && W.z1 >= pmax(f.t1, f.l1) - 1 && 0.8 <= std::fabs(W.cx - f.t0) && std::fabs(W.cx - f.t0) <= 3.3) {
                wkind = 1; wval = k; return true;
            }
        }
    }
    double olo, ohi;
    if (f.nx) { olo = pmax(A.z0, B.z0); ohi = pmin(A.z1, B.z1); }
    else { olo = pmax(A.x0, B.x0); ohi = pmin(A.x1, B.x1); }
    bool have = false;
    double bd = 0, blat = 0;
    int64_t bid = 0;
    for (const LotR& C : c.lots) {
        if (C.filler || !(C.h >= top)) continue;      // tall = [C for C in lots if not filler and C.h >= top]
        double fc0, fc1;
        if (f.nx) {
            if (!(C.x0 <= pmin(f.t0, f.l0) + 2 && C.x1 >= pmax(f.t0, f.l0) - 2)) continue;
            fc0 = C.z0; fc1 = C.z1;
        } else {
            if (!(C.z0 <= pmin(f.t1, f.l1) + 2 && C.z1 >= pmax(f.t1, f.l1) - 2)) continue;
            fc0 = C.x0; fc1 = C.x1;
        }
        for (int q = 0; q < 2; q++) {
            double fc = q ? fc1 : fc0;
            double sg = q ? 1.0 : -1.0;
            double la = pmin(pmax(fc + sg * 1.6, olo + 0.6), ohi - 0.6);
            double d = (la - fc) * sg;
            if (0.8 <= d && d <= 3.0 && (!have || d < bd)) { have = true; bd = d; bid = C.id; blat = la; }
        }
    }
    if (!have) return false;
    haslat = true; lat = blat; wkind = 2; wval = bid;
    return true;
}

// Graph._wall_lands. returns -1 on a Python IndexError (lots[id] out of range).
int wall_lands(const Ctx& c, const Surf& B, int wkind, int64_t wval, bool haslat, double lat, const Facing& f) {
    int ax = f.nx ? 1 : 0;
    double tax = ax ? f.t1 : f.t0;
    double lo_w, hi_w, face;
    if (wkind == 1) {
        const WallR& W = c.walls[wval];
        double c0 = tax;
        if (ax == 1) { lo_w = W.z0; hi_w = W.z1; } else { lo_w = W.x0; hi_w = W.x1; }
        face = c0 > hi_w ? hi_w : lo_w;
    } else {
        int64_t n = (int64_t)c.lots.size(), idx = wval < 0 ? wval + n : wval;
        if (idx < 0 || idx >= n) return -1;
        const LotR& C = c.lots[idx];
        if (ax == 1) { lo_w = C.z0; hi_w = C.z1; } else { lo_w = C.x0; hi_w = C.x1; }
        double ref = haslat ? lat : tax;
        face = std::fabs(ref - hi_w) < std::fabs(ref - lo_w) ? hi_w : lo_w;
    }
    double ref = haslat ? lat : tax;
    double run = face + (ref > face ? 0.45 : -0.45);
    double lo, hi;
    if (ax == 1) { lo = B.z0; hi = B.z1; } else { lo = B.x0; hi = B.x1; }
    return (lo + c.WALL_LAND <= run && run <= hi - c.WALL_LAND) ? 1 : 0;
}

struct Cand { double d0, d1, rl0, rl1; int64_t iv0, ivn; };

// Graph._lanes -> appends to D: per lane speed [k, a0, b0, ...]; then the stops [k, a0, b0, ints0, ...]
// (ints: 1 a is a Python int, 2 b is).
// Returns whether any lane has a free line.
bool lanes(Ctx& c, const Surf& A, const Surf& B, int m, const Facing& f, double dy, std::vector<double>& D) {
    int ax = f.nx ? 0 : 1;
    int sgi = f.nx ? f.nx : f.nz;
    double sg = (double)sgi;
    double tax = ax == 0 ? f.t0 : f.t1;
    double lip = tax + sg * 0.5;
    double far = ax == 0 ? (sgi > 0 ? B.x1 : B.x0) : (sgi > 0 ? B.z1 : B.z0);
    double near_b = ax == 0 ? (sgi > 0 ? B.x0 : B.x1) : (sgi > 0 ? B.z0 : B.z1);
    double cc = ax == 0 ? f.t1 : f.t0;
    const double SC = c.SIDE_CLEAR;
    double half = pmax(0.0, f.span / 2 - c.EDGE_CLEAR - (dy < -2.5 ? 1.0 : 0.0));
    const double BIG = 1e9;
    Box st, ca;
    double clo = cc - half - SC - 0.01, chi = cc + half + SC + 0.01;
    if (ax == 0) {
        st = sgi > 0 ? Box{far - 0.06, -BIG, far + 0.81, BIG} : Box{far - 0.81, -BIG, far + 0.06, BIG};
        ca = sgi > 0 ? Box{lip - 1.11, clo, BIG, chi} : Box{-BIG, clo, lip + 1.11, chi};
    } else {
        st = sgi > 0 ? Box{-BIG, far - 0.06, BIG, far + 0.81} : Box{-BIG, far - 0.81, BIG, far + 0.06};
        ca = sgi > 0 ? Box{clo, lip - 1.11, chi, BIG} : Box{clo, -BIG, chi, lip + 1.11};
    }
    c.near.clear();
    c.mgrid.begin();
    c.mgrid.query(st.x0, st.z0, st.x1, st.z1, c.near);
    c.mgrid.query(ca.x0, ca.z0, ca.x1, ca.z1, c.near);
    std::sort(c.near.begin(), c.near.end());
    std::vector<Cand> cands;
    std::vector<double> stops;
    double minh = pmin(A.h, B.h);
    for (int mi : c.near) {
        const Mass& R = c.masses[mi];
        if (R.sid != NONE && (R.sid == A.id || R.sid == B.id)) continue;
        if (R.sid == NONE && R.bld != NONE &&
            ((A.bld == R.bld && !(A.flags & F_LEDGE)) || (B.bld == R.bld && !(B.flags & F_LEDGE)))) continue;
        double ra0 = ax == 0 ? R.x0 : R.z0, ra1 = ax == 0 ? R.x1 : R.z1;
        double rl0 = ax == 0 ? R.z0 : R.x0, rl1 = ax == 0 ? R.z1 : R.x1;
        double top = R.top;
        if (top > B.h + 1.0 && ((sgi > 0 && far - 0.05 <= ra0 && ra0 <= far + 0.8) || (sgi < 0 && far - 0.8 <= ra1 && ra1 <= far + 0.05))) {
            int i0 = ax == 0 ? I_Z0 : I_X0, i1 = ax == 0 ? I_Z1 : I_X1;
            stops.push_back(rl0); stops.push_back(rl1);
            stops.push_back((double)(((R.ints & i0) ? 1 : 0) | ((R.ints & i1) ? 2 : 0)));
        }
        double d0 = sgi > 0 ? (ra0 - lip) * sg : (lip - ra1);
        double d1 = sgi > 0 ? (ra1 - lip) * sg : (lip - ra0);
        if (d1 <= -1.1 || top <= minh + 0.3) continue;
        if (rl1 + SC <= cc - half || rl0 - SC >= cc + half) continue;
        cands.push_back({pmax(d0, -1.1), d1, rl0, rl1, R.iv0, R.ivn});
    }
    double nb = (near_b - lip) * sg;
    double nf = (far - lip) * sg;
    bool anyfree = false;
    std::vector<std::pair<double, double>> fr, nxt;
    for (double v : c.lane_v) {
        fr.assign(1, {cc - half, cc + half});
        for (const Cand& k : cands) {
            bool hit = false;
            double x = k.d0;
            while (x <= k.d1 + 1e-6 && !hit) {
                double feet;
                if (m == M_DROP) feet = A.h - 0.5 * c.FALL_G * libm_pow(pmax(x, 0.0) / v, 2.0);
                else feet = A.h + arc_y(c, (x + 0.5 + 0.6) * 10.0 / v);
                if (x >= nb && feet <= B.h) break;
                if (x > nf + 0.5 && feet < B.h - 3.0) break;
                const double* iv = c.ivs + 2 * k.iv0;
                bool h = false;
                for (int64_t q = 0; q < k.ivn; q++)
                    if (iv[2 * q] < feet + 1.8 && iv[2 * q + 1] > feet + 0.3) { h = true; break; }
                hit = h;
                x += 0.3;
            }
            if (!hit) continue;
            double f0 = k.rl0 - SC, f1 = k.rl1 + SC;
            nxt.clear();
            for (auto& ab : fr) {
                double a_ = ab.first, b_ = ab.second;
                if (f1 <= a_ || f0 >= b_) { nxt.push_back(ab); continue; }
                if (f0 > a_) nxt.push_back({a_, f0});
                if (f1 < b_) nxt.push_back({f1, b_});
            }
            fr.swap(nxt);
            if (fr.empty()) break;
        }
        if (!fr.empty()) anyfree = true;
        D.push_back((double)fr.size());
        for (auto& ab : fr) { D.push_back(ab.first); D.push_back(ab.second); }
    }
    D.push_back((double)(stops.size() / 3));
    D.insert(D.end(), stops.begin(), stops.end());
    return anyfree;
}

}  // namespace

extern "C" {

// Returns 0 ok (results via mg_result), -1 on an input the port can't follow (caller falls back).
int mg_build(int ns, const double* sf, const int64_t* si,
             int nl, const double* lf, const int64_t* li,
             int nw, const double* wf,
             int nm, const double* mf, const int64_t* mi, const double* ivs,
             int nt, const double* traj,
             const double* k, int nv, const double* lane_v, void** handle) {
    Ctx* c = new Ctx();
    *handle = c;
    c->S.resize(ns);
    for (int i = 0; i < ns; i++) {
        const double* p = sf + 8 * i;
        const int64_t* q = si + 5 * i;
        c->S[i] = {p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], q[0], q[1], q[2], q[3], q[4]};
    }
    c->lots.resize(nl);
    for (int i = 0; i < nl; i++) {
        const double* p = lf + 5 * i;
        c->lots[i] = {p[0], p[1], p[2], p[3], p[4], li[2 * i], li[2 * i + 1]};
    }
    c->walls.resize(nw);
    for (int i = 0; i < nw; i++) {
        const double* p = wf + 7 * i;
        c->walls[i] = {p[0], p[1], p[2], p[3], p[4], p[5], p[6]};
    }
    c->masses.resize(nm);
    for (int i = 0; i < nm; i++) {
        const double* p = mf + 5 * i;
        const int64_t* q = mi + 5 * i;
        c->masses[i] = {p[0], p[1], p[2], p[3], p[4], q[0], q[1], q[2], q[3], q[4]};
    }
    c->ivs = ivs;
    // _arc_y's segments: zip([(0, 0)] + traj, traj)
    for (int i = 0; i < nt; i++) {
        c->seg_d0.push_back(i ? traj[2 * (i - 1)] : 0.0);
        c->seg_y0.push_back(i ? traj[2 * (i - 1) + 1] : 0.0);
        c->seg_d1.push_back(traj[2 * i]);
        c->seg_y1.push_back(traj[2 * i + 1]);
        c->ends.push_back(traj[2 * i]);
    }
    c->last = traj[2 * (nt - 1) + 1];
    c->VAULT_MAX = k[0]; c->CLIMB_MAX = k[1]; c->DROP_MAX = k[2]; c->WG0 = k[3]; c->WG1 = k[4];
    c->EDGE_CLEAR = k[5]; c->SIDE_CLEAR = k[6]; c->WALL_LAND = k[7]; c->FALL_G = k[8];
    c->lane_v.assign(lane_v, lane_v + nv);

    std::vector<Box> sb(ns), mb(nm);
    for (int i = 0; i < ns; i++) sb[i] = {c->S[i].x0, c->S[i].z0, c->S[i].x1, c->S[i].z1};
    for (int i = 0; i < nm; i++) mb[i] = {c->masses[i].x0, c->masses[i].z0, c->masses[i].x1, c->masses[i].z1};
    c->sgrid.build(sb);
    c->mgrid.build(mb);
    std::vector<Box> lb(nl);
    c->lgrid_ok = true;
    for (int i = 0; i < nl; i++) {
        const LotR& L = c->lots[i];
        lb[i] = {L.x0, L.z0, L.x1, L.z1};
        if (!(L.x0 <= L.x1 && L.z0 <= L.z1)) c->lgrid_ok = false;
    }
    if (c->lgrid_ok) c->lgrid.build(lb);

    std::vector<int> hits;
    for (int ai = 0; ai < ns; ai++) {
        const Surf& A = c->S[ai];
        if (A.flags & F_SKIP) continue;
        hits.clear();
        c->sgrid.begin();
        c->sgrid.query(A.x0 - 16.05, A.z0 - 16.05, A.x1 + 16.05, A.z1 + 16.05, hits);
        std::sort(hits.begin(), hits.end());
        for (int bi : hits) {
            const Surf& B = c->S[bi];
            if (B.obj == A.obj || (B.flags & F_SKIP)) continue;     // B is A
            Facing f;
            if (!facing(A, B, 1.2, f)) continue;
            double gap = f.gap;
            if (gap > 16.0) continue;
            double dy = B.h - A.h;
            int m = -1, wkind = 0;
            int64_t wval = 0;
            bool haslat = false;
            double lat = 0.0;
            if (((A.flags | B.flags) & F_BRIDGE) && !((A.flags | B.flags) & F_LOW)) {
                if (gap < 1.0 && std::fabs(dy) <= 0.6) m = M_WALK;
            } else if (gap < 0.6) {
                if (std::fabs(dy) <= 0.3) m = M_WALK;
                else if (0.3 < dy && dy <= c->VAULT_MAX) m = M_VAULT;
                else if (c->VAULT_MAX < dy && dy <= c->CLIMB_MAX) m = M_CLIMB;
                else if (-c->DROP_MAX <= dy && dy < -0.3) m = M_DROP;
            } else if (gap <= 9.0 && -c->DROP_MAX <= dy && dy <= 1.2) {
                m = dy > -2.0 ? M_JUMP : M_DROPJUMP;
            } else if (c->WG0 <= gap && gap <= c->WG1 && -3.0 <= dy && dy <= 1.0) {
                if (wall(*c, A, B, f, wkind, wval, haslat, lat)) m = M_WALLRUN;
            }
            if (m < 0) continue;
            if ((B.flags & F_PASSAGE) && (B.flags & F_SLOT) && A.bld != B.bld && A.h + 1.7 > B.h + B.slot_h) continue;
            if (m == M_WALLRUN) {
                int r = wall_lands(*c, B, wkind, wval, haslat, lat, f);
                if (r < 0) return -1;
                if (!r) continue;
            }
            if (gap >= 0.6 && blocked(*c, f, 0.6, pmin(A.h, B.h) - 1.0, A.bld, B.bld)) continue;
            if (A.bld != NONE && A.bld == B.bld && (A.flags & F_ROOF) && (B.flags & F_LPD)) continue;
            size_t dmark = c->D.size();
            double loff = -1;
            if (m == M_JUMP || m == M_DROPJUMP || m == M_DROP) {
                loff = (double)dmark;
                if (!lanes(*c, A, B, m, f, dy, c->D)) { c->D.resize(dmark); continue; }
            }
            double rec[ESTRIDE] = {(double)ai, (double)bi, (double)m, gap, dy, f.t0, f.t1, f.l0, f.l1,
                                   (double)f.nx, (double)f.nz, f.span, f.depth, (double)wkind, (double)wval,
                                   haslat ? 1.0 : 0.0, lat, loff,
                                   (double)(f.ints | ((isi(A, I_H) && isi(B, I_H)) ? 2 : 0)), 0};   // 1 gap 2 dy 4 span 8 depth
            c->E.insert(c->E.end(), rec, rec + ESTRIDE);
        }
    }
    return 0;
}

void mg_result(void* h, int64_t* ne, const double** e, int64_t* nd, const double** d) {
    Ctx* c = (Ctx*)h;
    *ne = (int64_t)(c->E.size() / ESTRIDE);
    *e = c->E.data();
    *nd = (int64_t)c->D.size();
    *d = c->D.data();
}

void mg_free(void* h) { delete (Ctx*)h; }

int mg_stride() { return ESTRIDE; }

}  // extern "C"
