/* Tympanic opt-in lock-free mono microphone capture bridge (Linux PipeWire/ALSA + PulseAudio fallback).
 *
 * Dynamically loads `libasound.so.2` (PipeWire's ALSA PCM first) and falls back to
 * `libpulse-simple.so.0` at runtime via `dlopen`, so builds require zero external
 * audio `-dev` header packages and degrade gracefully on headless machines.
 * The microphone stays closed until `tymp_audio_in_open` is explicitly called.
 * Capture is decimated to 8 kHz mono inside the producer thread and published
 * through a single-producer/single-consumer ring; no allocation on the pump path.
 */
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define TYMP_IN_RATE      8000u
#define TYMP_RING_FRAMES  8192u
#define TYMP_RING_MASK    (TYMP_RING_FRAMES - 1u)
#define TYMP_ALSA_CHUNK   256u
#define TYMP_PA_CHUNK     256u
#define TYMP_IN_MAX_CHUNK 512u

enum {
    TYMP_BACKEND_NONE  = 0,
    TYMP_BACKEND_ALSA  = 1,
    TYMP_BACKEND_PULSE = 2
};

/* Frozen ABI constants & signatures from ALSA <alsa/pcm.h>. */
#define TYMP_SND_PCM_STREAM_CAPTURE       1
#define TYMP_SND_PCM_ACCESS_RW_INTERLEAVED 3
#define TYMP_SND_PCM_FORMAT_FLOAT_LE      14

typedef int  (*fn_snd_pcm_open)(void **pcm, const char *name, int stream, int mode);
typedef int  (*fn_snd_pcm_set_params)(void *pcm, int format, int access,
    unsigned int channels, unsigned int rate, int soft_resample, unsigned int latency_us);
typedef long (*fn_snd_pcm_readi)(void *pcm, void *buffer, unsigned long size);
typedef int  (*fn_snd_pcm_recover)(void *pcm, int err, int silent);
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

typedef void *(*fn_pa_simple_new)(
    const char *server, const char *name, int dir, const char *dev,
    const char *stream_name, const tymp_pa_sample_spec *ss,
    const void *map, const tymp_pa_buffer_attr *attr, int *error);
typedef int  (*fn_pa_simple_read)(void *s, void *data, size_t bytes, int *error);
typedef void (*fn_pa_simple_free)(void *s);

static float            g_ring[TYMP_RING_FRAMES];
static _Atomic uint64_t g_rpos = 0u;
static _Atomic uint64_t g_wpos = 0u;
static _Atomic uint64_t g_dropped = 0u;
static _Atomic uint32_t g_running = 0u;
static _Atomic uint32_t g_thread_started = 0u;
static _Atomic int32_t  g_backend_kind = TYMP_BACKEND_NONE;
static _Atomic int32_t  g_last_error = 0;
static uint32_t         g_ratio = 6u;
static float            g_acc = 0.0f;
static uint32_t         g_acc_count = 0u;
static pthread_t        g_thread;

/* ALSA / PipeWire runtime handle */
static void                  *g_alsa_dl = NULL;
static void                  *g_alsa = NULL;
static fn_snd_pcm_open        g_alsa_open = NULL;
static fn_snd_pcm_set_params  g_alsa_set_params = NULL;
static fn_snd_pcm_readi       g_alsa_readi = NULL;
static fn_snd_pcm_recover     g_alsa_recover = NULL;
static fn_snd_pcm_drop        g_alsa_drop = NULL;
static fn_snd_pcm_close       g_alsa_close = NULL;

/* PulseAudio fallback runtime handle */
static void               *g_dl = NULL;
static void               *g_pa = NULL;
static fn_pa_simple_new    g_pa_new = NULL;
static fn_pa_simple_read   g_pa_read = NULL;
static fn_pa_simple_free   g_pa_free = NULL;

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

/* Average `g_ratio` input samples into one 8 kHz frame. */
static void tymp_in_decimate(const float *block, uint32_t frames) {
    uint32_t ratio = g_ratio ? g_ratio : 1u;
    for (uint32_t i = 0u; i < frames; ++i) {
        g_acc += tymp_sanitize(block[i]);
        ++g_acc_count;
        if (g_acc_count == ratio) {
            float out = g_acc / (float)ratio;
            g_acc = 0.0f;
            g_acc_count = 0u;
            tymp_in_push(out);
        }
    }
}

static void *tymp_in_thread(void *arg) {
    (void)arg;
    float block[TYMP_IN_MAX_CHUNK];
    int32_t kind = atomic_load_explicit(&g_backend_kind, memory_order_acquire);
    if (kind == TYMP_BACKEND_ALSA) {
        while (atomic_load_explicit(&g_running, memory_order_acquire)) {
            long rc = g_alsa_readi(g_alsa, block, TYMP_ALSA_CHUNK);
            if (rc > 0) {
                uint32_t got = (uint32_t)rc;
                if (got > TYMP_IN_MAX_CHUNK) got = TYMP_IN_MAX_CHUNK;
                tymp_in_decimate(block, got);
                continue;
            }
            if (rc == 0) {
                struct timespec ts = { 0, 2000000L };
                nanosleep(&ts, NULL);
                continue;
            }
            if (g_alsa_recover && g_alsa_recover(g_alsa, (int)rc, 1) >= 0) continue;
            atomic_store_explicit(&g_last_error, (int32_t)rc, memory_order_release);
            atomic_store_explicit(&g_running, 0u, memory_order_release);
            break;
        }
        return NULL;
    }

    while (atomic_load_explicit(&g_running, memory_order_acquire)) {
        int err = 0;
        if (g_pa_read(g_pa, block, TYMP_PA_CHUNK * sizeof(float), &err) < 0) {
            int32_t code = err < 0 ? (int32_t)err : (err > 0 ? -(int32_t)err : -EIO);
            atomic_store_explicit(&g_last_error, code, memory_order_release);
            atomic_store_explicit(&g_running, 0u, memory_order_release);
            break;
        }
        tymp_in_decimate(block, TYMP_PA_CHUNK);
    }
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
        g_alsa_recover    = (fn_snd_pcm_recover)dlsym(g_alsa_dl, "snd_pcm_recover");
        g_alsa_drop       = (fn_snd_pcm_drop)dlsym(g_alsa_dl, "snd_pcm_drop");
        g_alsa_close      = (fn_snd_pcm_close)dlsym(g_alsa_dl, "snd_pcm_close");
        if (!g_alsa_open || !g_alsa_set_params || !g_alsa_readi ||
            !g_alsa_recover || !g_alsa_close) {
            dlclose(g_alsa_dl);
            g_alsa_dl = NULL;
            atomic_store_explicit(&g_last_error, -ENOSYS, memory_order_release);
            return 0;
        }
    }
    const char *devices[2] = { "pipewire", "default" };
    for (int i = 0; i < 2; ++i) {
        void *pcm = NULL;
        int rc = g_alsa_open(&pcm, devices[i], TYMP_SND_PCM_STREAM_CAPTURE, 0);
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

static int tymp_open_pulse_in(uint32_t sample_rate) {
    if (!g_dl) {
        g_dl = dlopen("libpulse-simple.so.0", RTLD_LAZY | RTLD_LOCAL);
        if (!g_dl) g_dl = dlopen("libpulse-simple.so", RTLD_LAZY | RTLD_LOCAL);
        if (!g_dl) {
            atomic_store_explicit(&g_last_error, -ENOSYS, memory_order_release);
            return 0;
        }
        g_pa_new  = (fn_pa_simple_new)dlsym(g_dl, "pa_simple_new");
        g_pa_read = (fn_pa_simple_read)dlsym(g_dl, "pa_simple_read");
        g_pa_free = (fn_pa_simple_free)dlsym(g_dl, "pa_simple_free");
        if (!g_pa_new || !g_pa_read || !g_pa_free) {
            dlclose(g_dl);
            g_dl = NULL;
            atomic_store_explicit(&g_last_error, -ENOSYS, memory_order_release);
            return 0;
        }
    }
    tymp_pa_sample_spec ss;
    ss.format   = 5; /* PA_SAMPLE_FLOAT32LE */
    ss.rate     = sample_rate;
    ss.channels = 1u;

    tymp_pa_buffer_attr attr;
    attr.maxlength = (uint32_t)-1;
    attr.tlength   = (uint32_t)-1;
    attr.prebuf    = (uint32_t)-1;
    attr.minreq    = (uint32_t)-1;
    attr.fragsize  = TYMP_PA_CHUNK * sizeof(float);

    int err = 0;
    g_pa = g_pa_new(NULL, "Tympanic Studio", 2 /* PA_STREAM_RECORD */, NULL,
                    "Hum Input", &ss, NULL, &attr, &err);
    if (!g_pa) {
        atomic_store_explicit(&g_last_error, err < 0 ? err : (err > 0 ? -err : -ENODEV), memory_order_release);
        return 0;
    }
    atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_PULSE, memory_order_release);
    return 1;
}

static void tymp_in_cleanup_backends(void) {
    if (g_alsa && g_alsa_close) {
        if (g_alsa_drop) g_alsa_drop(g_alsa);
        g_alsa_close(g_alsa);
        g_alsa = NULL;
    }
    if (g_pa && g_pa_free) {
        g_pa_free(g_pa);
        g_pa = NULL;
    }
    atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_NONE, memory_order_release);
}

int32_t tymp_audio_in_open(uint32_t sample_rate) {
    if (atomic_load_explicit(&g_running, memory_order_acquire)) return 1;
    if (atomic_exchange_explicit(&g_thread_started, 0u, memory_order_acq_rel)) {
        pthread_join(g_thread, NULL);
    }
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
    tymp_in_cleanup_backends();
    g_ratio = rate / TYMP_IN_RATE;
    g_acc = 0.0f;
    g_acc_count = 0u;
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
    if (atomic_exchange_explicit(&g_thread_started, 0u, memory_order_acq_rel)) {
        pthread_join(g_thread, NULL);
    }
    tymp_in_cleanup_backends();
    g_acc = 0.0f;
    g_acc_count = 0u;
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
