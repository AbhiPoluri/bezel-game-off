// Native city.search() (perf 2026-11-21): the Dijkstra over (surface, entry point, speed, heading)
// with what it calls: approach, points, lanes_at, spawn_run, landing, touchdown, Graph.step,
// can_turn, heading, run_time / run_speed, reach, Rect.clamp and math.dist. Loaded by city.py
// (_native_search) next to movegraph.cpp, a plain C ABI.
//
// The Python in city.py is the source of truth; this must give the same result bit for bit:
// - IEEE doubles in Python's order (built with -ffp-contract=off, no fast-math);
// - Python's min()/max() tie-breaks (min(a, b): b if b < a else a; max: b if b > a else a);
// - round() is half-to-even (nearbyint under the default rounding mode), int() truncates;
// - math.dist is CPython 3.11's vector_norm (Dekker split, three compensated sums), not hypot;
// - the heap pops by (t, seen): seen is unique, so the order is total, as heapq's is.

#include <cfloat>
#include <cmath>
#include <cstdint>
#include <queue>
#include <unordered_set>
#include <vector>

namespace {

inline double pmin(double a, double b) { return b < a ? b : a; }
inline double pmax(double a, double b) { return b > a ? b : a; }

// CPython 3.11 Modules/mathmodule.c vector_norm (math.dist / math.hypot)
double vector_norm(int n, double* vec, double max, bool found_nan) {
    const double T27 = 134217729.0;
    double x, scale, oldcsum, csum = 1.0, frac1 = 0.0, frac2 = 0.0, frac3 = 0.0;
    double t, hi, lo, h;
    int max_e;
    if (std::isinf(max)) return max;
    if (found_nan) return NAN;
    if (max == 0.0 || n <= 1) return max;
    std::frexp(max, &max_e);
    if (max_e < -1023) {
        for (int i = 0; i < n; i++) vec[i] /= DBL_MIN;
        return DBL_MIN * vector_norm(n, vec, max / DBL_MIN, found_nan);
    }
    scale = std::ldexp(1.0, -max_e);
    for (int i = 0; i < n; i++) {
        x = vec[i];
        x *= scale;
        t = x * T27;
        hi = t - (t - x);
        lo = x - hi;
        x = hi * hi;
        oldcsum = csum;
        csum += x;
        frac1 += (oldcsum - csum) + x;
        x = 2.0 * hi * lo;
        oldcsum = csum;
        csum += x;
        frac2 += (oldcsum - csum) + x;
        frac3 += lo * lo;
    }
    h = std::sqrt(csum - 1.0 + (frac1 + frac2 + frac3));
    x = h;
    t = x * T27;
    hi = t - (t - x);
    lo = x - hi;
    x = -hi * hi;
    oldcsum = csum;
    csum += x;
    frac1 += (oldcsum - csum) + x;
    x = -2.0 * hi * lo;
    oldcsum = csum;
    csum += x;
    frac2 += (oldcsum - csum) + x;
    x = -lo * lo;
    oldcsum = csum;
    csum += x;
    frac3 += (oldcsum - csum) + x;
    x = csum - 1.0 + (frac1 + frac2 + frac3);
    return (h + x / (2.0 * h)) / scale;
}

double pdist(double px, double pz, double qx, double qz) {
    double d[2];
    double max = 0.0;
    bool nan = false;
    d[0] = std::fabs(px - qx);
    nan |= std::isnan(d[0]);
    if (d[0] > max) max = d[0];
    d[1] = std::fabs(pz - qz);
    nan |= std::isnan(d[1]);
    if (d[1] > max) max = d[1];
    return vector_norm(2, d, max, nan);
}

struct K {     // the constants search reads (city.py's globals at the call)
    double V_MAX, V_SPAWN, V_START, CLIMB_V, FALL_G, JUMP_MARGIN, GEAR_MARGIN, A_LAT, SIDE_TAN, RUNUP,
        TURN_V, CARVE, CARVE_OFF90, CARVE_A, CARVE_V_SHARP, CARVE_PLANT_V, CARVE_RUNUP_K;
    double MINS[3], CAPS[3];
};

enum { M_WALK = 0, M_VAULT, M_CLIMB, M_DROP, M_JUMP, M_DROPJUMP, M_WALLRUN, M_OTHER };

struct Edge {
    int64_t to;
    int move, nx, nz;
    int64_t band, fband;
    double t0, t1, l0, l1, gap, dy, depth, span;
    bool haslat;
    double lat;
    int wkind;          // 1: ("w", k), a placed wall
    int64_t widx;
    int64_t lanes_off, lanes_n;   // lanes: lanes_n entries at lanes_off: [vc, k, a0, b0, ...]
    int64_t stops_off, stops_n;   // stops: pairs at stops_off
};

struct Reach {        // reach()'s tables: speeds in order, each one's falling segments
    std::vector<double> vs, last_d;
    std::vector<std::vector<double>> segs;    // [d0, y0, d1, y1, ...]
};

struct G {
    std::vector<int64_t> off, cnt;   // per surface index: its out list (cnt -1: no key in graph.out)
    std::vector<Edge> E;
    std::vector<double> lanes, stops;
    int64_t max_to = -1;
    Reach R;
};

struct Rect { double x0, z0, x1, z1; };

struct P2 { double x, z; };

P2 clamp(const Rect& R, double x, double z) {          // Rect.clamp(x, z, inset=0.6)
    double ix = pmin(0.6, (R.x1 - R.x0) / 2 - 0.05);
    double iz = pmin(0.6, (R.z1 - R.z0) / 2 - 0.05);
    return {pmin(pmax(x, R.x0 + ix), R.x1 - ix), pmin(pmax(z, R.z0 + iz), R.z1 - iz)};
}

double run_speed(const K& k, double v, double d) {
    int64_t n = (int64_t)d;
    for (int64_t i = 0; i < n; i++) {
        if (v < k.V_MAX) v = pmin(k.V_MAX, v + 1.17 / pmax(v, 1.0));
        else break;           // (stays: v < V_MAX never holds again)
    }
    return v;
}

double run_time(const K& k, double v, double d) {
    double t = 0.0;
    int64_t n = (int64_t)d;
    for (int64_t i = 0; i < n; i++) {
        double v2 = run_speed(k, v, 1);
        t += 2.0 / (v + v2);
        v = v2;
    }
    return t + (d - (double)n) / pmax(v, 1.0);
}

double reach_tab(const Reach& R, int k, double dy) {
    const std::vector<double>& s = R.segs[k];
    for (size_t i = 0; i < s.size(); i += 4) {
        double d0 = s[i], y0 = s[i + 1], d1 = s[i + 2], y1 = s[i + 3];
        if (y0 >= dy && dy >= y1) return d0 + (d1 - d0) * (y0 - dy) / (y0 - y1);
    }
    return dy > 0 ? 0.0 : R.last_d[k];
}

double reach(const Reach& R, double v, double dy) {
    const std::vector<double>& vs = R.vs;
    int n = (int)vs.size();
    if (v <= vs[0]) return reach_tab(R, 0, dy) * v / vs[0];
    for (int i = 0; i + 1 < n; i++) {
        double a = vs[i], b = vs[i + 1];
        if (a <= v && v <= b) {
            double t = (v - a) / (b - a);
            return reach_tab(R, i, dy) * (1 - t) + reach_tab(R, i + 1, dy) * t;
        }
    }
    return reach_tab(R, n - 1, dy);
}

struct Ctx {
    const G* g;
    const K* k;
    std::vector<Rect> S;
    std::vector<int64_t> band;
    std::vector<int64_t> wband;
};

// lanes_at(e, v) -> (offset of its first pair, count)
void lanes_at(const Ctx& c, const Edge& e, double v, int64_t& off, int64_t& n) {
    const double* L = c.g->lanes.data() + e.lanes_off;
    int64_t p = 0, last = 0;
    for (int64_t i = 0; i < e.lanes_n; i++) {
        double vc = L[p];
        int64_t k = (int64_t)L[p + 1];
        last = p;
        if (v <= vc + 0.05) { off = e.lanes_off + p + 2; n = k; return; }
        p += 2 + 2 * k;
    }
    off = e.lanes_off + last + 2;
    n = (int64_t)L[last + 1];
}

// city.points(S, a, e, p, v)
void points(const Ctx& c, int64_t a, const Edge& e, P2 p, double v, P2& tp, P2& lp) {
    double u = 0.0;
    if (e.move == M_WALLRUN && e.haslat) {
        u = e.lat - (e.nx ? e.t1 : e.t0);
    } else if (e.lanes_n) {
        double c0 = e.nx ? e.t1 : e.t0;
        double want = e.nx ? p.z : p.x;
        bool have = false;
        double best = 0.0;
        int64_t off, n;
        lanes_at(c, e, v, off, n);
        const double* L = c.g->lanes.data() + off;
        for (int64_t i = 0; i < n; i++) {
            double a_ = L[2 * i], b_ = L[2 * i + 1];
            double q = pmax(a_, pmin(b_, want));
            if (!have || std::fabs(q - want) < std::fabs(best - want)) { best = q; have = true; }
        }
        u = (have ? best : c0) - c0;
    } else if (e.move != M_WALLRUN) {
        double half = pmax(0.0, e.span / 2 - 0.8);
        u = e.nx ? (p.z - e.t1) : (p.x - e.t0);
        u = pmax(-half, pmin(half, u));
    }
    P2 t, l;
    if (e.nx) { t = {e.t0, e.t1 + u}; l = {e.l0, e.l1 + u}; }
    else { t = {e.t0 + u, e.t1}; l = {e.l0 + u, e.l1}; }
    tp = clamp(c.S[a], t.x, t.z);
    lp = clamp(c.S[e.to], l.x, l.z);
}

double spawn_run(const Ctx& c, int64_t a, const Edge& e) {
    const Rect& A = c.S[a];
    P2 t0 = clamp(A, e.t0, e.t1);
    P2 cs[4] = {{A.x0 + 1.0, A.z0 + 1.0}, {A.x1 - 1.0, A.z0 + 1.0}, {A.x0 + 1.0, A.z1 - 1.0}, {A.x1 - 1.0, A.z1 - 1.0}};
    int bi = 0;
    double bd = pdist(cs[0].x, cs[0].z, t0.x, t0.z);
    for (int i = 1; i < 4; i++) {
        double d = pdist(cs[i].x, cs[i].z, t0.x, t0.z);
        if (d > bd) { bd = d; bi = i; }
    }
    return run_speed(*c.k, c.k->V_SPAWN, pdist(cs[bi].x, cs[bi].z, t0.x, t0.z));
}

double carve_runup(const K& k, double v) {
    double off = v * v / k.CARVE_OFF90;
    double r = v * v / k.CARVE_A;
    double bend = 2 * std::sqrt(pmax(r * off - off * off / 4, 0.0));
    return pmax(k.RUNUP, (off + bend) * k.CARVE_RUNUP_K + 2.0);
}

const int DX[5] = {0, 1, -1, 0, 0}, DZ[5] = {0, 0, 0, 1, -1};      // din codes: 0 None

// city.approach -> false for None
bool approach(const Ctx& c, int64_t a, const Edge& e, P2 p, double v, int din, bool spawn,
              P2& tp, P2& lp, double& vt, double& k) {
    const K& K_ = *c.k;
    double n0 = e.nx, n1 = e.nz;
    double v_est = run_speed(K_, v, pdist(p.x, p.z, e.t0, e.t1));
    points(c, a, e, p, v_est, tp, lp);
    if (e.lanes_n) {
        int64_t off, n;
        lanes_at(c, e, v_est, off, n);
        if (n == 0) return false;
    }
    double d = pdist(p.x, p.z, tp.x, tp.z);
    double dx = tp.x - p.x, dz = tp.z - p.z;
    double along = dx * n0 + dz * n1;
    double lat = std::fabs(dx * n1 - dz * n0);
    // dot_in: an int in Python (ints times ints); only compared
    double dot_in = din ? (double)(DX[din] * e.nx + DZ[din] * e.nz) : 1.0;
    bool turn = din && dot_in < 0.5;
    bool side = e.move != M_WALK && d > 1.0 && lat > 0.3 + K_.SIDE_TAN * pmax(along, 0.0);
    bool air = e.move == M_JUMP || e.move == M_DROPJUMP || e.move == M_DROP || e.move == M_WALLRUN || e.move == M_VAULT;
    if (air && din && along < -0.05) return false;
    if (e.move != M_WALK) {
        if (turn && along < ((!K_.CARVE || dot_in < -0.5) ? K_.RUNUP : carve_runup(K_, v))) return false;
        if (side && !turn) {
            double r = v_est * v_est / K_.A_LAT;
            double need = (lat < 2 * r ? 2 * std::sqrt(pmax(r * lat - lat * lat / 4, 0.0)) : 2 * r + (lat - 2 * r)) + 2.0;
            if (along < need) return false;
        }
    }
    vt = spawn ? spawn_run(c, a, e) : run_speed(K_, v, d);
    if (turn) {
        vt = pmin(vt, run_speed(K_, pmin(v, K_.TURN_V), pmin(d, 8.0)));
        if (K_.CARVE && dot_in < -0.5) vt = pmin(vt, run_speed(K_, K_.CARVE_PLANT_V, d));
        else if (K_.CARVE && dot_in < -0.17) vt = pmin(vt, run_speed(K_, v * K_.CARVE_V_SHARP, pmin(d, 8.0)));
    }
    k = 0.0;
    if (!(turn || side) && along > 0.5 && lat > 0.3) {
        k = (e.nx ? dz : dx) / along;
        if ((e.move == M_JUMP || e.move == M_DROPJUMP) && e.gap * std::sqrt(1 + k * k) > reach(c.g->R, vt, e.dy) * K_.JUMP_MARGIN) return false;
    }
    return true;
}

// Graph.step -> ok
bool step(const Ctx& c, const Edge& e, double v_take, double& v, double& t) {
    const K& K_ = *c.k;
    bool ok = false;
    v = 0.0; t = 0.0;
    switch (e.move) {
    case M_WALK: ok = true; v = v_take; t = 0.0; break;
    case M_VAULT: ok = true; v = pmax(8.0, v_take - 1.0); t = 0.25; break;
    case M_CLIMB: ok = e.fband < 1; v = K_.CLIMB_V; t = 0.6; break;
    case M_DROP: {
        double tf = std::sqrt(2 * -e.dy / K_.FALL_G);
        ok = e.depth >= 0.6 * v_take * tf; v = v_take; t = tf;
        break;
    }
    case M_JUMP: case M_DROPJUMP:
        ok = e.gap <= reach(c.g->R, v_take, e.dy) * K_.JUMP_MARGIN && (e.dy > -2.5 ? e.depth >= 1.4 : e.depth >= 4.0);
        v = v_take; t = e.gap / pmax(v_take, 1.0) + 0.2;
        break;
    case M_WALLRUN:
        ok = v_take >= 8.0;
        if (ok && e.wkind == 1 && c.wband[e.widx] >= 1) {
            int64_t wb = c.wband[e.widx];
            ok = v_take >= K_.MINS[wb] + K_.GEAR_MARGIN;
            v_take = pmin(v_take, K_.CAPS[wb]);
        }
        v = pmax(11.2, pmin(v_take + 1.2, 15.0)); t = e.gap / pmax(v_take, 1.0) + 0.3;
        break;
    default: break;
    }
    if (ok && e.band >= 1) {
        if (v < K_.MINS[e.band] + K_.GEAR_MARGIN) return false;
        v = pmin(v, K_.CAPS[e.band]);
    }
    return ok;
}

P2 touchdown(const Ctx& c, const Edge& e, P2 lp, double vt) {
    double over;
    if (e.move == M_JUMP || e.move == M_DROPJUMP) over = pmax(0.0, reach(c.g->R, vt, e.dy) - e.gap);
    else if (e.move == M_DROP) over = vt * std::sqrt(2 * -e.dy / c.k->FALL_G);
    else return lp;
    return clamp(c.S[e.to], lp.x + e.nx * over, lp.z + e.nz * over);
}

// city.landing -> false for None
bool landing(const Ctx& c, const Edge& e, P2 lp, double vt, double k, P2& q) {
    if (!(e.move == M_JUMP || e.move == M_DROPJUMP || e.move == M_DROP)) { q = touchdown(c, e, lp, vt); return true; }
    double out;
    if (e.move == M_DROP) out = vt * std::sqrt(2 * -e.dy / c.k->FALL_G) - 0.5;
    else out = reach(c.g->R, vt, e.dy) - e.gap - 1.0;
    const Rect& B = c.S[e.to];
    int ax = e.nx ? 0 : 1;
    int sg = e.nx ? e.nx : e.nz;
    double far = ax == 0 ? (sg > 0 ? B.x1 : B.x0) : (sg > 0 ? B.z1 : B.z0);
    double room = (far - (ax == 0 ? lp.x : lp.z)) * (double)sg - 0.4;
    double lat0 = e.nx ? lp.z : lp.x;
    if (out > room) {
        bool any = false;
        const double* st = c.g->stops.data() + e.stops_off;
        for (int64_t i = 0; i < e.stops_n; i++)
            if (st[2 * i] - 0.4 <= lat0 && lat0 <= st[2 * i + 1] + 0.4) { any = true; break; }
        if (!any) return false;
    }
    q = touchdown(c, e, lp, vt);
    if (k != 0.0) {
        double lat = lat0 + k * (e.gap + 1.0 + pmax(out, 0.0));
        double lo = e.nx ? B.z0 : B.x0, hi = e.nx ? B.z1 : B.x1;
        if (!(lo + 0.6 <= lat && lat <= hi - 0.6)) return false;
        if (e.lanes_n) {
            int64_t off, n;
            lanes_at(c, e, vt, off, n);
            const double* L = c.g->lanes.data() + off;
            bool any = false;
            for (int64_t i = 0; i < n; i++) {
                double a = L[2 * i], b = L[2 * i + 1];
                if (a <= lat0 && lat0 <= b && a - 0.3 <= lat && lat <= b + 0.3) { any = true; break; }
            }
            if (!any) return false;
        }
        if (e.nx) q = {q.x, lat}; else q = {lat, q.z};
    }
    return true;
}

bool can_turn(const Rect& A, P2 p, double v, int din, int nx, int nz, const K& K_) {
    int dot = DX[din] * nx + DZ[din] * nz;
    if (dot > 0.5) return true;
    double r = v * v / K_.A_LAT;
    int d0 = DX[din], d1 = DZ[din];
    double ahead = d0 ? (d0 > 0 ? A.x1 - p.x : p.x - A.x0) : (d1 > 0 ? A.z1 - p.z : p.z - A.z0);
    if (ahead < 0.8 * r) return false;
    if (dot < -0.5) {
        double across = d0 ? (A.z1 - A.z0) : (A.x1 - A.x0);
        return across >= 1.2 * r;
    }
    return true;
}

inline int ncode(int nx, int nz) { return nx == 1 ? 1 : nx == -1 ? 2 : nz == 1 ? 3 : 4; }

struct Node {
    double t;
    int64_t seen, a;
    P2 p;
    double v;
    int64_t back;       // the accepted node it came from (-1: the start)
    int64_t ea, ej;     // the move: graph.out[ea][ej]
    double vt;
    int din;
};

struct Key {
    int64_t a, r0, r1, iv;
    int din;
    bool operator==(const Key& o) const { return a == o.a && r0 == o.r0 && r1 == o.r1 && iv == o.iv && din == o.din; }
};
struct KeyHash {
    size_t operator()(const Key& k) const {
        uint64_t h = (uint64_t)k.a * 0x9E3779B97F4A7C15ull;
        h ^= (uint64_t)k.r0 + 0x632BE59BD9B4E019ull + (h << 6) + (h >> 2);
        h ^= (uint64_t)k.r1 + 0x85157AF5ull + (h << 6) + (h >> 2);
        h ^= (uint64_t)k.iv + 0x1B873593ull + (h << 6) + (h >> 2);
        h ^= (uint64_t)k.din + (h << 6) + (h >> 2);
        return (size_t)h;
    }
};

struct Result {
    int kind = 0;               // 0 reach-all: pairs (a, t); 1 found: t + triples (from, j, vt); 2 none
    double t = 0.0;
    std::vector<double> out;
};

}  // namespace

extern "C" {

// One graph's edges (its out lists as flat records), kept for every search on it.
// er: per edge 21 doubles: to, move, nx, nz, band, fband, t0, t1, l0, l1, gap, dy, depth, span,
//     haslat, lat, wkind, widx, lanes_n, stops_n (offsets follow from the counts), pad.
// cnt: per surface index its out list's length (-1: no key). rv/rs: reach()'s speeds and segments.
void* ms_graph(int64_t nkeys, const int64_t* cnt, int64_t ne, const double* er,
               int64_t nl, const double* lanes, int64_t nst, const double* stops,
               int64_t nv, const double* rv, const int64_t* rseg_n, const double* rsegs, const double* rlast) {
    G* g = new G();
    g->off.resize(nkeys);
    g->cnt.assign(cnt, cnt + nkeys);
    int64_t o = 0;
    for (int64_t i = 0; i < nkeys; i++) {
        g->off[i] = o;
        if (cnt[i] > 0) o += cnt[i];
    }
    g->E.resize(ne);
    int64_t lo = 0, so = 0;
    for (int64_t i = 0; i < ne; i++) {
        const double* r = er + 21 * i;
        Edge& e = g->E[i];
        e.to = (int64_t)r[0]; e.move = (int)r[1]; e.nx = (int)r[2]; e.nz = (int)r[3];
        e.band = (int64_t)r[4]; e.fband = (int64_t)r[5];
        e.t0 = r[6]; e.t1 = r[7]; e.l0 = r[8]; e.l1 = r[9]; e.gap = r[10]; e.dy = r[11]; e.depth = r[12]; e.span = r[13];
        e.haslat = r[14] != 0; e.lat = r[15]; e.wkind = (int)r[16]; e.widx = (int64_t)r[17];
        e.lanes_n = (int64_t)r[18]; e.stops_n = (int64_t)r[19];
        e.lanes_off = lo;
        for (int64_t j = 0; j < e.lanes_n; j++) lo += 2 + 2 * (int64_t)lanes[lo + 1];
        e.stops_off = so; so += 2 * e.stops_n;
        if (e.to > g->max_to) g->max_to = e.to;
    }
    g->lanes.assign(lanes, lanes + nl);
    g->stops.assign(stops, stops + nst);
    g->R.vs.assign(rv, rv + nv);
    g->R.last_d.assign(rlast, rlast + nv);
    int64_t p = 0;
    for (int64_t i = 0; i < nv; i++) {
        g->R.segs.emplace_back(rsegs + p, rsegs + p + 4 * rseg_n[i]);
        p += 4 * rseg_n[i];
    }
    return g;
}

void ms_graph_free(void* g) { delete (G*)g; }

// city.search. sr: per surface x0, z0, x1, z1; sb: their bands; wb: the walls' bands.
// goal < 0: None (every surface reached -> pairs). avoid / forbid: per surface 0/1, or null.
// din0: 0 None, 1-4 (1, 0), (-1, 0), (0, 1), (0, -1). kk: the K constants in order.
// -> 0 ok (result in *out), -1 something Python would raise on (the caller runs the Python).
int ms_search(void* gp, int64_t ns, const double* sr, const int64_t* sb, int64_t nw, const int64_t* wb,
              int64_t start, int64_t goal, const uint8_t* avoid, double avoid_k, const uint8_t* forbid,
              double p0x, double p0z, double v0, int fresh, int din0, const double* kk, void** out) {
    const G* g = (const G*)gp;
    *out = nullptr;
    if (g->max_to >= ns || start < 0 || start >= ns) return -1;
    K k;
    double* kp = &k.V_MAX;
    for (int i = 0; i < 17; i++) kp[i] = kk[i];
    for (int i = 0; i < 3; i++) { k.MINS[i] = kk[17 + i]; k.CAPS[i] = kk[20 + i]; }
    Ctx c;
    c.g = g; c.k = &k;
    c.S.resize(ns);
    for (int64_t i = 0; i < ns; i++) c.S[i] = {sr[4 * i], sr[4 * i + 1], sr[4 * i + 2], sr[4 * i + 3]};
    c.band.assign(sb, sb + ns);
    c.wband.assign(wb, wb + nw);
    for (const Edge& e : g->E) {
        if (e.band > 2 || (e.wkind == 1 && (e.widx < 0 || e.widx >= nw))) return -1;
    }
    for (int64_t i = 0; i < ns; i++) if (c.band[i] > 2) return -1;
    for (int64_t i = 0; i < nw; i++) if (c.wband[i] > 2) return -1;

    Result* R = new Result();
    std::vector<Node> nodes;
    nodes.reserve(1024);
    auto cmp = [&nodes](int64_t x, int64_t y) {
        const Node& a = nodes[x];
        const Node& b = nodes[y];
        if (a.t != b.t) return a.t > b.t;
        return a.seen > b.seen;
    };
    std::priority_queue<int64_t, std::vector<int64_t>, decltype(cmp)> pq(cmp);
    std::unordered_set<Key, KeyHash> best;
    std::vector<int64_t> reached_idx(ns, -1);    // reached_all, in insertion order
    std::vector<int64_t> order;
    std::vector<double> reached_t(ns, 0.0);
    nodes.push_back({0.0, 0, start, {p0x, p0z}, v0, -1, -1, -1, 0.0, din0});
    pq.push(0);
    int64_t seen = 0;
    while (!pq.empty()) {
        int64_t ni = pq.top();
        pq.pop();
        Node cur = nodes[ni];
        Key key{cur.a, (int64_t)std::nearbyint(cur.p.x), (int64_t)std::nearbyint(cur.p.z), (int64_t)(cur.v * 2), cur.din};
        if (best.count(key)) continue;
        best.insert(key);
        if (cur.a < 0 || cur.a >= ns || cur.a >= (int64_t)g->cnt.size() || g->cnt[cur.a] < 0) { delete R; return -1; }   // S[a] / graph.out[a]: Python raises
        if (goal < 0) {
            if (reached_idx[cur.a] < 0) { reached_idx[cur.a] = 0; order.push_back(cur.a); reached_t[cur.a] = cur.t < 1e9 ? cur.t : 1e9; }
            else if (cur.t < reached_t[cur.a]) reached_t[cur.a] = cur.t;
        }
        if (cur.a == goal) {
            std::vector<int64_t> chain;
            for (int64_t x = ni; nodes[x].back >= 0; x = nodes[x].back) chain.push_back(x);
            R->kind = 1;
            R->t = cur.t;
            for (auto it = chain.rbegin(); it != chain.rend(); ++it) {
                const Node& n = nodes[*it];
                R->out.push_back((double)n.ea);
                R->out.push_back((double)n.ej);
                R->out.push_back(n.vt);
            }
            *out = R;
            return 0;
        }
        const Rect& A = c.S[cur.a];
        int64_t Ab = c.band[cur.a];
        int64_t back_a = cur.back >= 0 ? nodes[cur.back].a : -1;   // back[3]: the surface it came from
        bool spawn = fresh && cur.back < 0;
        int64_t o = g->off[cur.a], n_e = g->cnt[cur.a];
        for (int64_t j = 0; j < n_e; j++) {
            const Edge& e = g->E[o + j];
            if (forbid && forbid[e.to]) continue;
            if (cur.din && !can_turn(A, cur.p, cur.v, cur.din, e.nx, e.nz, k)) continue;
            if (cur.din && Ab >= 1 && DX[cur.din] * e.nx + DZ[cur.din] * e.nz < 0.5 && k.TURN_V < k.MINS[Ab] + 0.5) continue;
            if (Ab >= 1 && e.band != Ab && (e.move == M_WALK || e.move == M_VAULT)) continue;
            if (e.move == M_WALK && cur.back >= 0 && e.to == back_a) continue;
            P2 tp, lp;
            double vt, kq;
            if (!approach(c, cur.a, e, cur.p, cur.v, cur.din, spawn, tp, lp, vt, kq)) continue;
            double d = pdist(cur.p.x, cur.p.z, tp.x, tp.z);
            double tt = run_time(k, cur.v, d) * ((avoid && avoid[cur.a]) ? avoid_k : 1.0);
            double vl, air;
            if (!step(c, e, vt, vl, air)) continue;
            P2 q;
            if (!landing(c, e, lp, vt, kq, q)) continue;
            seen += 1;
            // heading(din, e)
            int nd = ncode(e.nx, e.nz);
            if (e.move == M_WALK && cur.din && DX[cur.din] * e.nx + DZ[cur.din] * e.nz >= 0.5) nd = cur.din;
            nodes.push_back({cur.t + tt + air, seen, e.to, q, vl, ni, cur.a, j, vt, nd});
            pq.push((int64_t)nodes.size() - 1);
        }
    }
    if (goal < 0) {
        R->kind = 0;
        for (int64_t a : order) { R->out.push_back((double)a); R->out.push_back(reached_t[a]); }
    } else {
        R->kind = 2;
    }
    *out = R;
    return 0;
}

void ms_result(void* r, int* kind, double* t, int64_t* n, const double** d) {
    Result* R = (Result*)r;
    *kind = R->kind;
    *t = R->t;
    *n = (int64_t)R->out.size();
    *d = R->out.data();
}

void ms_free(void* r) { delete (Result*)r; }

double ms_dist(double px, double pz, double qx, double qz) { return pdist(px, pz, qx, qz); }

}  // extern "C"
