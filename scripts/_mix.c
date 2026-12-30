// Stereo blocks from the CLAP host. Accumulate post-fader sends and track
// telemetry in double precision, then write the unscaled floating-point master.
#include <math.h>
#include <stddef.h>

void mix_add(double *l, double *r, const float *in_l, const float *in_r,
             size_t n, double gain_l, double gain_r, double *stats) {
    for (size_t i = 0; i < n; ++i) {
        double a = in_l[i] * gain_l;
        double b = in_r[i] * gain_r;
        l[i] += a;
        r[i] += b;
        if (stats) {
            stats[0] += a * a + b * b;
            stats[1] = fmax(stats[1], fmax(fabs(a), fabs(b)));
        }
    }
}

void to_float(float *out, const double *in, size_t n) {
    for (size_t i = 0; i < n; ++i) out[i] = (float)in[i];
}

int interleave(float *out, const float *l, const float *r, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        if (!isfinite(l[i]) || !isfinite(r[i])) return 0;
        out[2 * i] = l[i];
        out[2 * i + 1] = r[i];
    }
    return 1;
}
