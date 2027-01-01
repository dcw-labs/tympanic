/* Tympanic lock-free real-time stereo audio output bridge (Linux PipeWire/ALSA + PulseAudio fallback).
 *
 * Dynamically loads `libasound.so.2` (targeting PipeWire's native low-latency ALSA PCM first)
 * and falls back to `libpulse-simple.so.0` at runtime via `dlopen`, so builds require zero
 * external audio `-dev` header packages and degrade gracefully on headless machines.
 */
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef __linux__
#include <unistd.h>

/* Pick Vulkan before the first UI instance probes the available adapters.
 * Leave an explicitly configured backend alone. */
__attribute__((constructor))
static void tymp_default_backend(void) {
    (void)setenv("WGPU_BACKEND", "vulkan", 0);
    /* wgpu-native can still enumerate EGL adapters. With the proprietary
     * driver loaded, let GLVND use NVIDIA's EGL provider for this Vulkan
     * process so Mesa won't try to open the NVIDIA devices as DRI screens. */
    const char *backend = getenv("WGPU_BACKEND");
    const char *nvidia = "/usr/share/glvnd/egl_vendor.d/10_nvidia.json";
    if (backend && strcmp(backend, "vulkan") == 0 &&
        !getenv("__EGL_VENDOR_LIBRARY_DIRS") &&
        access("/proc/driver/nvidia/version", R_OK) == 0 && access(nvidia, R_OK) == 0) {
        (void)setenv("__EGL_VENDOR_LIBRARY_FILENAMES", nvidia, 0);
    }
}
#endif

#define TYMP_RING_FRAMES 16384u
#define TYMP_RING_MASK   (TYMP_RING_FRAMES - 1u)
#define TYMP_ALSA_CHUNK  128u
#define TYMP_PA_CHUNK    256u
#define TYMP_MAX_CHUNK   256u

enum {
    TYMP_BACKEND_NONE  = 0,
    TYMP_BACKEND_ALSA  = 1,
    TYMP_BACKEND_PULSE = 2
};

/* Frozen ABI constants & signatures from ALSA <alsa/pcm.h>. */
#define TYMP_SND_PCM_STREAM_PLAYBACK      0
#define TYMP_SND_PCM_ACCESS_RW_INTERLEAVED 3
#define TYMP_SND_PCM_FORMAT_FLOAT_LE      14

typedef int  (*fn_snd_pcm_open)(void **pcm, const char *name, int stream, int mode);
typedef int  (*fn_snd_pcm_set_params)(void *pcm, int format, int access,
    unsigned int channels, unsigned int rate, int soft_resample, unsigned int latency_us);
typedef long (*fn_snd_pcm_writei)(void *pcm, const void *buffer, unsigned long size);
typedef int  (*fn_snd_pcm_recover)(void *pcm, int err, int silent);
typedef int  (*fn_snd_pcm_delay)(void *pcm, long *delayp);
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
typedef int      (*fn_pa_simple_write)(void *s, const void *data, size_t bytes, int *error);
typedef uint64_t (*fn_pa_simple_get_latency)(void *s, int *error);
typedef void     (*fn_pa_simple_free)(void *s);

static float             g_ring[TYMP_RING_FRAMES * 2u];
/* Monotonic frame positions keep a clear boundary meaningful even after
 * the old 32-bit counters would have wrapped (about 25 hours at 48 kHz).
 * Only the consumer advances rpos. Only the producer publishes wpos/cut. */
static _Atomic uint64_t  g_rpos = 0u;
static _Atomic uint64_t  g_wpos = 0u;
static _Atomic uint64_t  g_cut = 0u;
static _Atomic uint32_t  g_running = 0u;
static _Atomic uint32_t  g_backend_delay = 0u;
static _Atomic int32_t   g_backend_kind = TYMP_BACKEND_NONE;
static uint32_t          g_sample_rate = 48000u;
static pthread_t         g_thread;

/* ALSA / PipeWire runtime handle */
static void                 *g_alsa_dl = NULL;
static void                 *g_alsa = NULL;
static fn_snd_pcm_open       g_alsa_open = NULL;
static fn_snd_pcm_set_params g_alsa_set_params = NULL;
static fn_snd_pcm_writei     g_alsa_writei = NULL;
static fn_snd_pcm_recover    g_alsa_recover = NULL;
static fn_snd_pcm_delay      g_alsa_delay = NULL;
static fn_snd_pcm_drop       g_alsa_drop = NULL;
static fn_snd_pcm_close      g_alsa_close = NULL;

/* PulseAudio fallback runtime handle */
static void                     *g_dl = NULL;
static void                     *g_pa = NULL;
static fn_pa_simple_new          g_pa_new = NULL;
static fn_pa_simple_write        g_pa_write = NULL;
static fn_pa_simple_get_latency  g_pa_latency = NULL;
static fn_pa_simple_free         g_pa_free = NULL;

static inline float tymp_clip(float x) {
    if (x > 0.98f) return 0.98f;
    if (x < -0.98f) return -0.98f;
    return x;
}

static uint32_t tymp_audio_pull_n(float *block, uint32_t chunk) {
    uint64_t r = atomic_load_explicit(&g_rpos, memory_order_relaxed);
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_acquire);
    uint64_t cut = atomic_load_explicit(&g_cut, memory_order_acquire);
    /* A concurrent seek can be newer than this snapshot of w. Consume
     * only published frames, leaving the first new downbeat in the ring. */
    if (cut > r) r = cut < w ? cut : w;
    uint32_t avail = (uint32_t)(w - r);
    uint32_t take = avail < chunk ? avail : chunk;
    for (uint32_t i = 0u; i < take; ++i) {
        uint32_t idx = (uint32_t)((r + i) & TYMP_RING_MASK) * 2u;
        block[i * 2u]      = tymp_clip(g_ring[idx]);
        block[i * 2u + 1u] = tymp_clip(g_ring[idx + 1u]);
    }
    memset(block + 2u * take, 0, (chunk - take) * 2u * sizeof(float));
    atomic_store_explicit(&g_rpos, r + take, memory_order_release);
    return take;
}

static void *tymp_audio_thread(void *arg) {
    (void)arg;
    float block[TYMP_MAX_CHUNK * 2u];
    int32_t kind = atomic_load_explicit(&g_backend_kind, memory_order_acquire);
    if (kind == TYMP_BACKEND_ALSA) {
        while (atomic_load_explicit(&g_running, memory_order_acquire)) {
            tymp_audio_pull_n(block, TYMP_ALSA_CHUNK);
            uint32_t done = 0u;
            while (done < TYMP_ALSA_CHUNK && atomic_load_explicit(&g_running, memory_order_acquire)) {
                long rc = g_alsa_writei(g_alsa, block + done * 2u, (unsigned long)(TYMP_ALSA_CHUNK - done));
                if (rc > 0) {
                    done += (uint32_t)rc;
                } else {
                    if (g_alsa_recover(g_alsa, (int)rc, 1) < 0) {
                        struct timespec ts = { 0, 2000000L };
                        nanosleep(&ts, NULL);
                        break;
                    }
                }
            }
            if (g_alsa_delay) {
                long delay = 0;
                if (g_alsa_delay(g_alsa, &delay) == 0 && delay >= 0) {
                    uint32_t clamped = delay > 48000L ? 48000u : (uint32_t)delay;
                    atomic_store_explicit(&g_backend_delay, clamped, memory_order_release);
                }
            }
        }
        return NULL;
    }

    uint32_t tick = 0u;
    while (atomic_load_explicit(&g_running, memory_order_acquire)) {
        tymp_audio_pull_n(block, TYMP_PA_CHUNK);
        int err = 0;
        if (g_pa_write(g_pa, block, TYMP_PA_CHUNK * 2u * sizeof(float), &err) < 0) {
            struct timespec ts = { 0, 5000000L };
            nanosleep(&ts, NULL);
        } else if (g_pa_latency && ((tick++ & 3u) == 0u)) {
            uint64_t lat_us = g_pa_latency(g_pa, &err);
            if (lat_us != (uint64_t)-1) {
                uint64_t frames = (lat_us * (uint64_t)g_sample_rate) / 1000000ull;
                uint32_t clamped = frames > 48000ull ? 48000u : (uint32_t)frames;
                atomic_store_explicit(&g_backend_delay, clamped, memory_order_release);
            }
        }
    }
    return NULL;
}

static unsigned int tymp_target_latency_us(void) {
    /* PipeWire can apply the shortest requested period to the whole graph.
     * Keep the desktop default even when the override is malformed. */
    const char *env = getenv("TYMPANIC_AUDIO_LATENCY_MS");
    if (env && env[0] != '\0') {
        char *end;
        long ms = strtol(env, &end, 10);
        if (*end == '\0' && ms > 0) {
            if (ms < 4L) ms = 4L;
            if (ms > 40L) ms = 40L;
            return (unsigned int)(ms * 1000L);
        }
    }
    return 24000u;
}

static int tymp_open_alsa(uint32_t sample_rate, unsigned int latency_us) {
    const char *pref = getenv("TYMPANIC_AUDIO_BACKEND");
    if (pref && strcmp(pref, "pulse") == 0) {
        return 0;
    }
    if (!g_alsa_dl) {
        g_alsa_dl = dlopen("libasound.so.2", RTLD_LAZY | RTLD_LOCAL);
        if (!g_alsa_dl) g_alsa_dl = dlopen("libasound.so", RTLD_LAZY | RTLD_LOCAL);
        if (!g_alsa_dl) return 0;
        g_alsa_open       = (fn_snd_pcm_open)dlsym(g_alsa_dl, "snd_pcm_open");
        g_alsa_set_params = (fn_snd_pcm_set_params)dlsym(g_alsa_dl, "snd_pcm_set_params");
        g_alsa_writei     = (fn_snd_pcm_writei)dlsym(g_alsa_dl, "snd_pcm_writei");
        g_alsa_recover    = (fn_snd_pcm_recover)dlsym(g_alsa_dl, "snd_pcm_recover");
        g_alsa_delay      = (fn_snd_pcm_delay)dlsym(g_alsa_dl, "snd_pcm_delay");
        g_alsa_drop       = (fn_snd_pcm_drop)dlsym(g_alsa_dl, "snd_pcm_drop");
        g_alsa_close      = (fn_snd_pcm_close)dlsym(g_alsa_dl, "snd_pcm_close");
        if (!g_alsa_open || !g_alsa_set_params || !g_alsa_writei ||
            !g_alsa_recover || !g_alsa_close) {
            dlclose(g_alsa_dl);
            g_alsa_dl = NULL;
            return 0;
        }
    }
    const char *devices[2] = { "pipewire", "default" };
    for (int i = 0; i < 2; ++i) {
        void *pcm = NULL;
        if (g_alsa_open(&pcm, devices[i], TYMP_SND_PCM_STREAM_PLAYBACK, 0) != 0 || !pcm) {
            continue;
        }
        if (g_alsa_set_params(pcm, TYMP_SND_PCM_FORMAT_FLOAT_LE,
                              TYMP_SND_PCM_ACCESS_RW_INTERLEAVED,
                              2u, sample_rate, 1, latency_us) == 0) {
            g_alsa = pcm;
            atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_ALSA, memory_order_release);
            return 1;
        }
        g_alsa_close(pcm);
    }
    return 0;
}

static int tymp_open_pulse(uint32_t sample_rate, uint32_t target_frames) {
    if (!g_dl) {
        g_dl = dlopen("libpulse-simple.so.0", RTLD_LAZY | RTLD_LOCAL);
        if (!g_dl) g_dl = dlopen("libpulse-simple.so", RTLD_LAZY | RTLD_LOCAL);
        if (!g_dl) return 0;
        g_pa_new     = (fn_pa_simple_new)dlsym(g_dl, "pa_simple_new");
        g_pa_write   = (fn_pa_simple_write)dlsym(g_dl, "pa_simple_write");
        g_pa_latency = (fn_pa_simple_get_latency)dlsym(g_dl, "pa_simple_get_latency");
        g_pa_free    = (fn_pa_simple_free)dlsym(g_dl, "pa_simple_free");
        if (!g_pa_new || !g_pa_write || !g_pa_free) {
            dlclose(g_dl);
            g_dl = NULL;
            return 0;
        }
    }
    tymp_pa_sample_spec ss;
    ss.format   = 5; /* PA_SAMPLE_FLOAT32LE */
    ss.rate     = sample_rate;
    ss.channels = 2u;

    /* PulseAudio expresses the buffer and refill request in bytes. */
    tymp_pa_buffer_attr attr;
    attr.maxlength = (uint32_t)-1;
    attr.tlength   = target_frames * 2u * sizeof(float);
    attr.prebuf    = (uint32_t)-1;
    attr.minreq    = (target_frames / 4u) * 2u * sizeof(float);
    attr.fragsize  = (uint32_t)-1;

    int err = 0;
    g_pa = g_pa_new(NULL, "Tympanic Studio", 1 /* PA_STREAM_PLAYBACK */, NULL,
                    "Live Synth Output", &ss, NULL, &attr, &err);
    if (!g_pa) return 0;
    atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_PULSE, memory_order_release);
    return 1;
}

static int32_t tymp_open_output(uint32_t sample_rate, unsigned int latency_us) {
    if (atomic_load_explicit(&g_running, memory_order_acquire)) {
        return 1;
    }
    const char *no_audio = getenv("TYMPANIC_NO_AUDIO");
    if (no_audio && no_audio[0] != '\0' && no_audio[0] != '0') {
        return 0;
    }
    g_sample_rate = sample_rate ? sample_rate : 48000u;

    uint32_t target_frames = (uint32_t)(((uint64_t)latency_us * g_sample_rate) / 1000000u);
    if (!tymp_open_alsa(g_sample_rate, latency_us) && !tymp_open_pulse(g_sample_rate, target_frames)) {
        return 0;
    }

    atomic_store_explicit(&g_backend_delay, target_frames, memory_order_relaxed);
    memset(g_ring, 0, sizeof(g_ring));
    atomic_store_explicit(&g_rpos, 0u, memory_order_relaxed);
    atomic_store_explicit(&g_wpos, 0u, memory_order_relaxed);
    atomic_store_explicit(&g_cut, 0u, memory_order_relaxed);
    atomic_store_explicit(&g_running, 1u, memory_order_release);
    if (pthread_create(&g_thread, NULL, tymp_audio_thread, NULL) != 0) {
        atomic_store_explicit(&g_running, 0u, memory_order_release);
        if (g_alsa && g_alsa_close) {
            if (g_alsa_drop) g_alsa_drop(g_alsa);
            g_alsa_close(g_alsa);
            g_alsa = NULL;
        }
        if (g_pa && g_pa_free) {
            g_pa_free(g_pa);
            g_pa = NULL;
        }
        atomic_store_explicit(&g_backend_delay, 0u, memory_order_relaxed);
        atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_NONE, memory_order_release);
        return 0;
    }
    return 1;
}

int32_t tymp_audio_open(uint32_t sample_rate) {
    return tymp_open_output(sample_rate, tymp_target_latency_us());
}

int32_t tymp_audio_open_low_latency(uint32_t sample_rate) {
    return tymp_open_output(sample_rate, 8000u);
}

void tymp_audio_close(void) {
    if (!atomic_exchange_explicit(&g_running, 0u, memory_order_acq_rel)) {
        return;
    }
    pthread_join(g_thread, NULL);
    if (g_alsa && g_alsa_close) {
        if (g_alsa_drop) g_alsa_drop(g_alsa);
        g_alsa_close(g_alsa);
        g_alsa = NULL;
    }
    if (g_pa && g_pa_free) {
        g_pa_free(g_pa);
        g_pa = NULL;
    }
    atomic_store_explicit(&g_backend_delay, 0u, memory_order_release);
    atomic_store_explicit(&g_backend_kind, TYMP_BACKEND_NONE, memory_order_release);
}

int32_t tymp_audio_is_open(void) {
    return atomic_load_explicit(&g_running, memory_order_acquire) ? 1 : 0;
}

int32_t tymp_audio_backend_kind(void) {
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return TYMP_BACKEND_NONE;
    return atomic_load_explicit(&g_backend_kind, memory_order_acquire);
}

uint32_t tymp_audio_queued_frames(void) {
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return 0u;
    uint64_t r = atomic_load_explicit(&g_rpos, memory_order_acquire);
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_relaxed);
    uint64_t cut = atomic_load_explicit(&g_cut, memory_order_relaxed);
    return (uint32_t)(w - (cut > r ? cut : r));
}

uint32_t tymp_audio_latency_frames(void) {
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return 0u;
    uint32_t queued = tymp_audio_queued_frames();
    uint32_t backend = atomic_load_explicit(&g_backend_delay, memory_order_acquire);
    return queued + backend;
}

void tymp_audio_clear(void) {
    /* Snapshot now. A boolean flush request could also discard everything
     * written after the seek but before the next consumer wakeup. */
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_relaxed);
    atomic_store_explicit(&g_cut, w, memory_order_release);
}

uint32_t tymp_audio_free_frames(void) {
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return 0u;
    uint64_t r = atomic_load_explicit(&g_rpos, memory_order_acquire);
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_relaxed);
    return TYMP_RING_FRAMES - (uint32_t)(w - r);
}

uint32_t tymp_audio_write(const float *interleaved_lr, size_t float_count) {
    if (!interleaved_lr || float_count < 2u) return 0u;
    if (!atomic_load_explicit(&g_running, memory_order_acquire)) return 0u;
    size_t frames = float_count / 2u;
    uint64_t w = atomic_load_explicit(&g_wpos, memory_order_relaxed);
    uint32_t free_frames = tymp_audio_free_frames();
    uint32_t put = frames < free_frames ? (uint32_t)frames : free_frames;
    for (uint32_t i = 0u; i < put; ++i) {
        uint32_t idx = ((w + i) & TYMP_RING_MASK) * 2u;
        g_ring[idx]      = interleaved_lr[i * 2u];
        g_ring[idx + 1u] = interleaved_lr[i * 2u + 1u];
    }
    if (put > 0u) {
        atomic_store_explicit(&g_wpos, w + put, memory_order_release);
    }
    return put;
}
