/* Tympanic opt-in lock-free mono microphone capture bridge (Linux PipeWire/ALSA + PulseAudio fallback).
 *
 * Dynamically loads `libasound.so.2` (PipeWire's ALSA PCM first) and falls back to
 * `libpulse.so.0` at runtime via `dlopen`, so builds require zero external
 * audio `-dev` header packages and degrade gracefully on headless machines.
 * The microphone stays closed until `tymp_audio_in_open` is explicitly called.
 * Capture is decimated to 8 kHz mono inside the producer thread and published
 * through a single-producer/single-consumer ring; no allocation on the pump path.
 */
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define TYMP_IN_RATE      8000u
#define TYMP_RING_FRAMES  8192u
#define TYMP_RING_MASK    (TYMP_RING_FRAMES - 1u)
#define TYMP_WAIT_MS      10
#define TYMP_WAIT_US      (TYMP_WAIT_MS * 1000)
#define TYMP_ALSA_CHUNK   256u
#define TYMP_PA_CHUNK     256u
#define TYMP_IN_MAX_CHUNK 512u

enum {
    TYMP_BACKEND_NONE  = 0,
    TYMP_BACKEND_ALSA  = 1,
    TYMP_BACKEND_PULSE = 2
};

/* Frozen ABI constants & signatures from ALSA <alsa/pcm.h>. */
#define TYMP_SND_PCM_NONBLOCK            1
#define TYMP_SND_PCM_STREAM_CAPTURE       1
#define TYMP_SND_PCM_ACCESS_RW_INTERLEAVED 3
#define TYMP_SND_PCM_FORMAT_FLOAT_LE      14

typedef int  (*fn_snd_pcm_open)(void **pcm, const char *name, int stream, int mode);
typedef int  (*fn_snd_pcm_set_params)(void *pcm, int format, int access,
    unsigned int channels, unsigned int rate, int soft_resample, unsigned int latency_us);
typedef long (*fn_snd_pcm_readi)(void *pcm, void *buffer, unsigned long size);
typedef int  (*fn_snd_pcm_wait)(void *pcm, int timeout);
typedef int  (*fn_snd_pcm_prepare)(void *pcm);
typedef int  (*fn_snd_pcm_drop)(void *pcm);
typedef int  (*fn_snd_pcm_close)(void *pcm);

/* Frozen ABI structs from PulseAudio <pulse/sample.h> and <pulse/def.h> (emulated by PipeWire). */
typedef struct {
    int      format;   /* PA_SAMPLE_FLOAT32LE = 5 */
    uint32_t rate;
    uint8_t  channels;
} tymp_pa_sample_spec;

typedef struct {
    uint32_t maxlength;
    uint32_t tlength;
    uint32_t prebuf;
    uint32_t minreq;
    uint32_t fragsize;
} tymp_pa_buffer_attr;

enum { TYMP_CONTEXT_READY = 4, TYMP_STREAM_READY = 2 };
static struct {
    void *(*mainloop_new)(void);
    void *(*mainloop_get_api)(void *);
    int (*mainloop_prepare)(void *, int);
    int (*mainloop_poll)(void *);
    int (*mainloop_dispatch)(void *);
    void (*mainloop_wakeup)(void *);
    void (*mainloop_free)(void *);
    void *(*context_new)(void *, const char *);
    int (*context_connect)(void *, const char *, int, const void *);
    int (*context_get_state)(const void *);
    int (*context_errno)(const void *);
    void (*context_disconnect)(void *);
    void (*context_unref)(void *);
    void *(*stream_new)(void *, const char *, const tymp_pa_sample_spec *, const void *);
    int (*stream_connect_record)(void *, const char *, const tymp_pa_buffer_attr *, int);
    int (*stream_get_state)(const void *);
    int (*stream_peek)(void *, const void **, size_t *);
    int (*stream_drop)(void *);
    int (*stream_disconnect)(void *);
    void (*stream_unref)(void *);
} pa;
static void *g_dl, *g_loop, *g_context, *g_stream;

static float            g_ring[TYMP_RING_FRAMES];
static _Atomic uint64_t g_rpos = 0u;
static _Atomic uint64_t g_wpos = 0u;
static _Atomic uint64_t g_dropped = 0u;
static _Atomic uint32_t g_running = 0u;
static _Atomic uint32_t g_thread_started = 0u;
static _Atomic int32_t  g_backend_kind = TYMP_BACKEND_NONE;
static _Atomic int32_t  g_last_error = 0;
static uint32_t         g_ratio = 6u;
static uint32_t         g_phase;
#define TYMP_SECTIONS 5
static struct biquad { double b, a1, a2, z1, z2; } g_filter[TYMP_SECTIONS];
static pthread_t        g_thread;

/* ALSA / PipeWire runtime handle */
static void                  *g_alsa_dl = NULL;
static void                  *g_alsa = NULL;
static fn_snd_pcm_open        g_alsa_open = NULL;
static fn_snd_pcm_set_params  g_alsa_set_params = NULL;
static fn_snd_pcm_readi       g_alsa_readi = NULL;
static fn_snd_pcm_wait        g_alsa_wait = NULL;
static fn_snd_pcm_prepare     g_alsa_prepare = NULL;
static fn_snd_pcm_drop        g_alsa_drop = NULL;
static fn_snd_pcm_close       g_alsa_close = NULL;

static inline float tymp_sanitize(float x) {
    if (!(x == x)) return 0.0f;
    if (x > 1.0f) return 1.0f;
    if (x < -1.0f) return -1.0f;
    return x;
}

static void tymp_in_push(float sample) {
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_relaxed);
    uint64_t r = atomic_load_explicit(&g_rpos, memory_order_acquire);
    if ((uint64_t)(w - r) >= TYMP_RING_FRAMES) {
        atomic_fetch_add_explicit(&g_dropped, 1u, memory_order_relaxed);
        return;
    }
    g_ring[(uint32_t)w & TYMP_RING_MASK] = sample;
    atomic_store_explicit(&g_wpos, w + 1u, memory_order_release);
}

/* Tenth-order Butterworth at 3.1 kHz, bilinear transform with prewarping.
 * Cascade from low to high Q. Compute coefficients only at device open. */
static void tymp_in_filter_init(uint32_t rate) {
    g_phase = 0;
    g_ratio = rate / TYMP_IN_RATE;
    const double pi = 3.141592653589793;
    double k = tan(pi * 3100.0 / rate);
    for (unsigned i = 0; i < TYMP_SECTIONS; ++i) {
        double damping = 2 * cos(pi * (2 * i + 1) / (4 * TYMP_SECTIONS));
        double norm = 1 / (1 + damping * k + k * k);
        g_filter[i] = (struct biquad){
            .b = k * k * norm, .a1 = 2 * (k * k - 1) * norm,
            .a2 = (1 - damping * k + k * k) * norm
        };
    }
}

static void tymp_in_decimate(const float *block, uint32_t frames) {
    for (uint32_t i = 0; i < frames; ++i) {
        double x = block ? tymp_sanitize(block[i]) : 0; /* Pulse hole */
        if (g_ratio > 1) {
            for (unsigned j = 0; j < TYMP_SECTIONS; ++j) {
                struct biquad *f = &g_filter[j];
                double y = f->b * x + f->z1;
                f->z1 = 2 * f->b * x - f->a1 * y + f->z2;
                f->z2 = f->b * x - f->a2 * y;
                x = y;
            }
        }
        if (++g_phase == g_ratio) {
            g_phase = 0;
            tymp_in_push(tymp_sanitize((float)x));
        }
    }
}

static int tymp_pulse_error(void) {
    int err = g_context ? pa.context_errno(g_context) : 0;
    return err > 0 ? -err : -EIO;
}

static int tymp_pulse_poll(void) {
    if (pa.mainloop_prepare(g_loop, TYMP_WAIT_US) < 0 ||
        pa.mainloop_poll(g_loop) < 0 || pa.mainloop_dispatch(g_loop) < 0)
        return tymp_pulse_error();
    return 0;
}

static int tymp_pulse_capture(void) {
    while (atomic_load(&g_running)) {
        if (pa.context_get_state(g_context) != TYMP_CONTEXT_READY ||
            pa.stream_get_state(g_stream) != TYMP_STREAM_READY) return tymp_pulse_error();
        const void *data = NULL;
        size_t bytes = 0;
        if (pa.stream_peek(g_stream, &data, &bytes) < 0) return tymp_pulse_error();
        if (!bytes) {
            int rc = tymp_pulse_poll();
            if (rc < 0) return rc;
            continue;
        }
        const float *samples = data;
        for (size_t n = bytes / sizeof(float); n && atomic_load(&g_running); ) {
            uint32_t chunk = n > TYMP_PA_CHUNK ? TYMP_PA_CHUNK : (uint32_t)n;
            tymp_in_decimate(samples, chunk);
            if (samples) samples += chunk;
            n -= chunk;
        }
        if (pa.stream_drop(g_stream) < 0) return tymp_pulse_error();
    }
    return 0;
}

static int tymp_alsa_capture(void) {
    float block[TYMP_ALSA_CHUNK];
    while (atomic_load(&g_running)) {
        long rc = g_alsa_readi(g_alsa, block, TYMP_ALSA_CHUNK);
        if (rc > 0) {
            tymp_in_decimate(block, (uint32_t)rc);
            continue;
        }
        if (rc == 0 || rc == -EAGAIN) rc = g_alsa_wait(g_alsa, TYMP_WAIT_MS);
        if (rc >= 0 || rc == -EINTR || rc == -EAGAIN) continue;
        /* Recover an overrun, but never enter snd_pcm_recover's suspended
         * device retry loop. A disconnected device terminates capture. */
        if (rc == -EPIPE && atomic_load(&g_running)) rc = g_alsa_prepare(g_alsa);
        if (rc < 0) return (int)rc;
    }
    return 0;
}

static void *tymp_in_thread(void *arg) {
    (void)arg;
    int rc = atomic_load(&g_backend_kind) == TYMP_BACKEND_ALSA
        ? tymp_alsa_capture() : tymp_pulse_capture();
    if (rc < 0 && atomic_load(&g_running)) atomic_store(&g_last_error, rc);
    atomic_store(&g_running, 0);
    return NULL;
}

static unsigned int tymp_in_target_latency_us(void) {
    const char *env = getenv("TYMPANIC_MIC_LATENCY_MS");
    if (env && env[0] != '\0') {
        char *end;
        long ms = strtol(env, &end, 10);
        if (*end == '\0' && ms > 0) {
            if (ms < 4L) ms = 4L;
            if (ms > 40L) ms = 40L;
            return (unsigned int)(ms * 1000L);
        }
    }
    return 16000u;
}

static int tymp_open_alsa_in(uint32_t sample_rate, unsigned int latency_us) {
    const char *pref = getenv("TYMPANIC_AUDIO_BACKEND");
    if (pref && strcmp(pref, "pulse") == 0) return 0;
    if (!g_alsa_dl) {
        g_alsa_dl = dlopen("libasound.so.2", RTLD_LAZY | RTLD_LOCAL);
        if (!g_alsa_dl) g_alsa_dl = dlopen("libasound.so", RTLD_LAZY | RTLD_LOCAL);
        if (!g_alsa_dl) {
            atomic_store_explicit(&g_last_error, -ENOSYS, memory_order_release);
            return 0;
        }
        g_alsa_open       = (fn_snd_pcm_open)dlsym(g_alsa_dl, "snd_pcm_open");
        g_alsa_set_params = (fn_snd_pcm_set_params)dlsym(g_alsa_dl, "snd_pcm_set_params");
        g_alsa_readi      = (fn_snd_pcm_readi)dlsym(g_alsa_dl, "snd_pcm_readi");
        g_alsa_wait       = (fn_snd_pcm_wait)dlsym(g_alsa_dl, "snd_pcm_wait");
        g_alsa_prepare    = (fn_snd_pcm_prepare)dlsym(g_alsa_dl, "snd_pcm_prepare");
        g_alsa_drop       = (fn_snd_pcm_drop)dlsym(g_alsa_dl, "snd_pcm_drop");
        g_alsa_close      = (fn_snd_pcm_close)dlsym(g_alsa_dl, "snd_pcm_close");
        if (!g_alsa_open || !g_alsa_set_params || !g_alsa_readi ||
            !g_alsa_wait || !g_alsa_prepare || !g_alsa_drop || !g_alsa_close) {
            dlclose(g_alsa_dl);
            g_alsa_dl = NULL;
            atomic_store_explicit(&g_last_error, -ENOSYS, memory_order_release);
            return 0;
        }
    }
    const char *devices[2] = { "pipewire", "default" };
    for (int i = 0; i < 2; ++i) {
        void *pcm = NULL;
        int rc = g_alsa_open(&pcm, devices[i], TYMP_SND_PCM_STREAM_CAPTURE, TYMP_SND_PCM_NONBLOCK);
        if (rc != 0 || !pcm) {
            atomic_store_explicit(&g_last_error, rc != 0 ? rc : -ENODEV, memory_order_release);
            continue;
        }
        rc = g_alsa_set_params(pcm, TYMP_SND_PCM_FORMAT_FLOAT_LE,
                               TYMP_SND_PCM_ACCESS_RW_INTERLEAVED,
                               1u, sample_rate, 1, latency_us);
        if (rc == 0) {
            g_alsa = pcm;
            atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_ALSA, memory_order_release);
            return 1;
        }
        atomic_store_explicit(&g_last_error, rc < 0 ? rc : -EINVAL, memory_order_release);
        g_alsa_close(pcm);
    }
    return 0;
}

static int tymp_load_pulse(void) {
    if (g_dl) return 1;
    g_dl = dlopen("libpulse.so.0", RTLD_LAZY | RTLD_LOCAL);
    if (!g_dl) return 0;
#define LOAD(name) if (!(pa.name = dlsym(g_dl, "pa_" #name))) goto missing
    LOAD(mainloop_new);
    LOAD(mainloop_get_api);
    LOAD(mainloop_prepare);
    LOAD(mainloop_poll);
    LOAD(mainloop_dispatch);
    LOAD(mainloop_wakeup);
    LOAD(mainloop_free);
    LOAD(context_new);
    LOAD(context_connect);
    LOAD(context_get_state);
    LOAD(context_errno);
    LOAD(context_disconnect);
    LOAD(context_unref);
    LOAD(stream_new);
    LOAD(stream_connect_record);
    LOAD(stream_get_state);
    LOAD(stream_peek);
    LOAD(stream_drop);
    LOAD(stream_disconnect);
    LOAD(stream_unref);
#undef LOAD
    return 1;
missing:
    dlclose(g_dl);
    g_dl = NULL;
    return 0;
}

/* Bound connection setup too, including servers that never reply. */
static int tymp_pulse_ready(void) {
    struct timespec start, now;
    clock_gettime(CLOCK_MONOTONIC, &start);
    for (;;) {
        int context = pa.context_get_state(g_context);
        if (context > TYMP_CONTEXT_READY) return 0;
        if (context == TYMP_CONTEXT_READY) {
            if (!g_stream) return 1;
            int state = pa.stream_get_state(g_stream);
            if (state >= TYMP_STREAM_READY) return state == TYMP_STREAM_READY;
        }
        if (tymp_pulse_poll() < 0) return 0;
        clock_gettime(CLOCK_MONOTONIC, &now);
        if ((now.tv_sec - start.tv_sec) * 1000 + (now.tv_nsec - start.tv_nsec) / 1000000 >= 500)
            return 0;
    }
}

static int tymp_open_pulse_in(uint32_t sample_rate) {
    if (!tymp_load_pulse()) {
        atomic_store(&g_last_error, -ENOSYS);
        return 0;
    }
    tymp_pa_sample_spec ss = { 5, sample_rate, 1 };
    tymp_pa_buffer_attr attr = { UINT32_MAX, UINT32_MAX, UINT32_MAX, UINT32_MAX,
                                 TYMP_PA_CHUNK * sizeof(float) };
    g_loop = pa.mainloop_new();
    if (!g_loop) goto failed;
    g_context = pa.context_new(pa.mainloop_get_api(g_loop), "Tympanic Studio");
    if (!g_context || pa.context_connect(g_context, NULL, 0, NULL) < 0 ||
        !tymp_pulse_ready()) goto failed;
    g_stream = pa.stream_new(g_context, "Hum Input", &ss, NULL);
    if (!g_stream || pa.stream_connect_record(g_stream, NULL, &attr, 0) < 0 ||
        !tymp_pulse_ready()) goto failed;
    atomic_store(&g_backend_kind, TYMP_BACKEND_PULSE);
    return 1;
failed:
    atomic_store(&g_last_error, tymp_pulse_error());
    return 0;
}

static void tymp_in_cleanup_backends(void) {
    if (g_alsa && g_alsa_close) {
        if (g_alsa_drop) g_alsa_drop(g_alsa);
        g_alsa_close(g_alsa);
        g_alsa = NULL;
    }
    if (g_stream) {
        pa.stream_disconnect(g_stream);
        pa.stream_unref(g_stream);
        g_stream = NULL;
    }
    if (g_context) {
        pa.context_disconnect(g_context);
        pa.context_unref(g_context);
        g_context = NULL;
    }
    if (g_loop) {
        pa.mainloop_free(g_loop);
        g_loop = NULL;
    }
    atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_NONE, memory_order_release);
}

int32_t tymp_audio_in_open(uint32_t sample_rate) {
    if (atomic_load_explicit(&g_running, memory_order_acquire)) return 1;
    if (atomic_exchange_explicit(&g_thread_started, 0u, memory_order_acq_rel)) {
        pthread_join(g_thread, NULL);
    }
    tymp_in_cleanup_backends();
    const char *no_audio = getenv("TYMPANIC_NO_AUDIO");
    if (no_audio && no_audio[0] != '\0' && no_audio[0] != '0') {
        atomic_store_explicit(&g_last_error, -ENODEV, memory_order_release);
        return 0;
    }
    uint32_t rate = sample_rate ? sample_rate : 48000u;
    if (rate < TYMP_IN_RATE || rate > 192000u || (rate % TYMP_IN_RATE) != 0u) {
        atomic_store_explicit(&g_last_error, -EINVAL, memory_order_release);
        return 0;
    }
    tymp_in_filter_init(rate);
    atomic_store_explicit(&g_last_error, 0, memory_order_release);
    atomic_store_explicit(&g_dropped, 0u, memory_order_relaxed);
    atomic_store_explicit(&g_rpos, 0u, memory_order_relaxed);
    atomic_store_explicit(&g_wpos, 0u, memory_order_relaxed);
    memset(g_ring, 0, sizeof(g_ring));

    unsigned int latency_us = tymp_in_target_latency_us();
    if (!tymp_open_alsa_in(rate, latency_us) && !tymp_open_pulse_in(rate)) {
        tymp_in_cleanup_backends();
        if (atomic_load_explicit(&g_last_error, memory_order_acquire) == 0) {
            atomic_store_explicit(&g_last_error, -ENODEV, memory_order_release);
        }
        return 0;
    }
    atomic_store(&g_last_error, 0); /* A successful fallback supersedes ALSA errors. */
    atomic_store_explicit(&g_running, 1u, memory_order_release);
    if (pthread_create(&g_thread, NULL, tymp_in_thread, NULL) != 0) {
        atomic_store_explicit(&g_running, 0u, memory_order_release);
        atomic_store_explicit(&g_last_error, -EAGAIN, memory_order_release);
        tymp_in_cleanup_backends();
        return 0;
    }
    atomic_store_explicit(&g_thread_started, 1u, memory_order_release);
    return 1;
}

void tymp_audio_in_close(void) {
    atomic_store_explicit(&g_running, 0u, memory_order_release);
    /* Only wakeup is concurrent with the Pulse mainloop. ALSA waits are
     * capped at 10 ms. Drop/close after join so handles cannot race I/O. */
    if (g_loop) pa.mainloop_wakeup(g_loop);
    if (atomic_exchange_explicit(&g_thread_started, 0u, memory_order_acq_rel)) {
        pthread_join(g_thread, NULL);
    }
    tymp_in_cleanup_backends();
    g_phase = 0;
    memset(g_filter, 0, sizeof(g_filter));
}

int32_t tymp_audio_in_is_open(void) {
    return atomic_load_explicit(&g_running, memory_order_acquire) ? 1 : 0;
}

int32_t tymp_audio_in_backend_kind(void) {
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return TYMP_BACKEND_NONE;
    return atomic_load_explicit(&g_backend_kind, memory_order_acquire);
}

int32_t tymp_audio_in_error(void) {
    return atomic_load_explicit(&g_last_error, memory_order_acquire);
}

uint64_t tymp_audio_in_dropped_frames(void) {
    return atomic_load_explicit(&g_dropped, memory_order_acquire);
}

/* A long UI tick can leave more than one batch in the queue. The consumer
 * dates each hop relative to the newest capture, including unread frames. */
uint32_t tymp_audio_in_queued_frames(void) {
    uint64_t r = atomic_load_explicit(&g_rpos, memory_order_relaxed);
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_acquire);
    return (uint32_t)(w - r);
}

/* Consumer-only seek to the current producer position. */
void tymp_audio_in_clear(void) {
    atomic_store_explicit(&g_rpos, atomic_load_explicit(&g_wpos, memory_order_acquire), memory_order_release);
}

uint32_t tymp_audio_in_read(float *out, size_t max_frames) {
    if (!out || max_frames == 0u) return 0u;
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return 0u;
    uint64_t r = atomic_load_explicit(&g_rpos, memory_order_relaxed);
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_acquire);
    uint64_t avail = w - r;
    uint32_t take = avail < (uint64_t)max_frames ? (uint32_t)avail : (uint32_t)max_frames;
    for (uint32_t i = 0u; i < take; ++i) {
        out[i] = g_ring[(uint32_t)((r + i) & TYMP_RING_MASK)];
    }
    if (take > 0u) {
        atomic_store_explicit(&g_rpos, r + take, memory_order_release);
    }
    return take;
}
