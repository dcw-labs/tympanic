/* CPU-only regression test for the opt-in microphone capture bridge. No audio device. */
#include "../native/live_audio_in.c"
#include <assert.h>
#include <errno.h>
#include <math.h>
#include <sched.h>
#include <stdbool.h>
#include <stdio.h>

#define TEST_FRAMES (1u << 18)

static _Atomic uint32_t in_done = 0u;

static void start_at(uint64_t frame) {
    atomic_store(&g_rpos, frame);
    atomic_store(&g_wpos, frame);
    atomic_store(&g_running, 1u);
}

static void ring_wrap_and_backpressure(void) {
    float out[64];
    start_at((uint64_t)UINT32_MAX - 3u);
    for (unsigned i = 0u; i < 40u; ++i) tymp_in_push((float)(i + 1u));
    assert(tymp_audio_in_read(out, 12u) == 12u);
    assert(tymp_audio_in_queued_frames() == 28u);
    for (unsigned i = 0u; i < 12u; ++i) assert(out[i] == (float)(i + 1u));
    assert(tymp_audio_in_read(out, 64u) == 28u);
    for (unsigned i = 0u; i < 28u; ++i) assert(out[i] == (float)(i + 13u));
    assert(tymp_audio_in_read(out, 64u) == 0u);
    for (unsigned i = 0u; i < TYMP_RING_FRAMES; ++i) tymp_in_push((float)i);
    assert(atomic_load(&g_dropped) == 0u);
    tymp_in_push(999.0f);
    assert(atomic_load(&g_dropped) == 1u);
    assert(tymp_audio_in_read(out, 64u) == 64u);
    for (unsigned i = 0u; i < 64u; ++i) assert(out[i] == (float)i);
    start_at((uint64_t)UINT32_MAX - 10u);
    for (unsigned i = 0u; i < 24u; ++i) tymp_in_push((float)(1000u + i));
    assert(tymp_audio_in_read(out, 64u) == 24u);
    for (unsigned i = 0u; i < 24u; ++i) assert(out[i] == (float)(1000u + i));
    assert(atomic_load(&g_dropped) == 1u);
}

static void decimation_and_sanitize(void) {
    float out[16];
    tymp_in_filter_init(48000);
    atomic_store(&g_dropped, 0u);
    start_at(0u);
    float block[257];
    for (unsigned i = 0; i < 257; i++) block[i] = 0.5f;
    tymp_in_decimate(block, 13);
    assert(tymp_audio_in_read(out, 16) == 2 && g_phase == 1);
    tymp_in_decimate(block, 5);
    assert(tymp_audio_in_read(out, 16) == 1 && g_phase == 0);
    tymp_in_decimate(block, 240);
    for (unsigned i = 0; i < 3; i++) assert(tymp_audio_in_read(out, 12) == 12);
    assert(tymp_audio_in_read(out, 16) == 4 && fabs(out[3] - 0.5) < 1e-5);
    tymp_in_decimate(block, 7);
    tymp_audio_in_clear();
    assert(tymp_audio_in_queued_frames() == 0);
    assert(tymp_audio_in_read(out, 16) == 0);
    tymp_in_filter_init(8000);
    start_at(0u);
    float bad[4] = { NAN, 2.0f, -2.0f, 0.5f };
    tymp_in_decimate(bad, 4u);
    assert(tymp_audio_in_read(out, 16u) == 4u);
    assert(out[0] == 0.0f && out[1] == 1.0f && out[2] == -1.0f && out[3] == 0.5f);
    assert(!isnan(out[0]));
}

/* Include filter startup in the gate bound. Every sliding 80-sample
 * RMS window must stay below HumSettings' default onset threshold. */
static void tone_response(unsigned hz, bool emit) {
    float block[257], out[8000];
    start_at(0);
    tymp_in_filter_init(48000);
    for (unsigned i = 0; i < 48000;) {
        unsigned n = 48000 - i < 257 ? 48000 - i : 257;
        for (unsigned j = 0; j < n; ++j)
            block[j] = (float)(0.25 * sin(2 * 3.141592653589793 * hz * (i + j) / 48000));
        tymp_in_decimate(block, n);
        i += n;
    }
    assert(tymp_audio_in_read(out, 8000) == 8000 && g_phase == 0);
    double energy = 0, window = 0, peak = 0;
    for (unsigned i = 0; i < 8000; ++i) {
        double square = (double)out[i] * out[i];
        if (i >= 800) energy += square;
        window += square;
        if (i >= 80) window -= (double)out[i - 80] * out[i - 80];
        if (window > peak) peak = window;
    }
    double db = 10 * log10(energy / (7200 * 0.25 * 0.25 / 2));
    if (emit) {
        /* Supply the real startup transient and steady output to the Blood
         * tracker regression. Only this standalone test executable emits it. */
        putchar('[');
        for (unsigned i = 0; i < 1600; ++i) printf("%s%.9g", i ? "," : "", out[i]);
        puts("]");
        return;
    }
    printf("%u Hz response %.2f dB, max gate RMS %.6f\n", hz, db, sqrt(peak / 80));
    if (hz == 7560) {
        assert(db <= -55);
        assert(sqrt(peak / 80) < 0.0005 + 0.25 * 0.020);
    } else assert(fabs(db) < 0.1);
}

static void *capture_reader(void *arg) {
    const uint32_t chunk = *(const uint32_t *)arg;
    float buf[TYMP_IN_MAX_CHUNK];
    float last = 0.0f;
    for (;;) {
        uint32_t end = atomic_load_explicit(&in_done, memory_order_acquire);
        uint32_t count = tymp_audio_in_read(buf, chunk);
        for (unsigned i = 0u; i < count; ++i) {
            assert(buf[i] > last);
            last = buf[i];
        }
        if (!count && end) break;
        if (!count) sched_yield();
    }
    assert(last == 0.5f);
    return NULL;
}

static void concurrent_stress(uint32_t chunk) {
    atomic_store(&in_done, 0u);
    atomic_store(&g_dropped, 0u);
    start_at(0u);
    pthread_t consumer;
    assert(pthread_create(&consumer, NULL, capture_reader, &chunk) == 0);
    unsigned frame = 0u;
    while (frame < TEST_FRAMES) {
        uint64_t w = atomic_load_explicit(&g_wpos, memory_order_relaxed);
        uint64_t r = atomic_load_explicit(&g_rpos, memory_order_acquire);
        if ((uint64_t)(w - r) >= TYMP_RING_FRAMES) { sched_yield(); continue; }
        float sample = (float)(++frame) / (2.0f * TEST_FRAMES);
        tymp_in_push(sample);
    }
    assert(frame == TEST_FRAMES && atomic_load(&g_dropped) == 0u);
    atomic_store_explicit(&in_done, 1u, memory_order_release);
    assert(pthread_join(consumer, NULL) == 0);
    assert(atomic_load_explicit(&g_wpos, memory_order_relaxed) ==
           atomic_load_explicit(&g_rpos, memory_order_acquire));
}

/* Mocks exercise parameter selection without touching libraries or devices. */
static unsigned int expected_us, pcm_opens, pcm_params, pcm_closes, pulse_opens, pulse_frees;
static unsigned int pcm_params_ok, pulse_read_error, pulse_open_ok, stall;
static _Atomic int waiting, woken;
static int loop, context, stream;
static _Atomic int32_t after_error = 0;

static int mock_pcm_open(void **pcm, const char *name, int stream, int mode) {
    assert(name && (strcmp(name, "pipewire") == 0 || strcmp(name, "default") == 0));
    assert(stream == TYMP_SND_PCM_STREAM_CAPTURE && mode == TYMP_SND_PCM_NONBLOCK);
    *pcm = &pcm_opens;
    ++pcm_opens;
    return atomic_load(&after_error);
}

static int mock_pcm_params(void *pcm, int format, int access, unsigned int channels,
                           unsigned int rate, int resample, unsigned int latency_us) {
    assert(pcm == &pcm_opens && format == TYMP_SND_PCM_FORMAT_FLOAT_LE);
    assert(access == TYMP_SND_PCM_ACCESS_RW_INTERLEAVED && channels == 1u && resample);
    assert(rate == 48000u && latency_us == expected_us);
    ++pcm_params;
    return pcm_params_ok ? 0 : -EINVAL;
}

static long mock_pcm_readi(void *pcm, void *buffer, unsigned long size) {
    (void)pcm;
    (void)buffer;
    assert(size == TYMP_ALSA_CHUNK);
    return stall ? -EAGAIN : -EIO;
}

static int mock_wait(void *pcm, int timeout) {
    assert(pcm == &pcm_opens && timeout > 0 && timeout <= 20);
    atomic_store(&waiting, 1);
    struct timespec delay = { 0, timeout * 1000000L };
    nanosleep(&delay, NULL);
    return 0;
}

static int mock_pcm_drop(void *pcm) {
    assert(pcm == &pcm_opens);
    return 0;
}

static int mock_pcm_close(void *pcm) {
    assert(pcm == &pcm_opens);
    ++pcm_closes;
    return 0;
}

static void *new_loop(void) { return &loop; }
static void *loop_api(void *p) { assert(p == &loop); return p; }
static void free_loop(void *p) { assert(p == &loop); }
static void wake_loop(void *p) { assert(p == &loop); atomic_store(&woken, 1); }
/* pa_mainloop_prepare takes microseconds (10 ms = 10000 us). */
static int prepare_loop(void *p, int us) { assert(p == &loop && us >= 1000 && us <= 20000); return 0; }
static int poll_loop(void *p) {
    assert(p == &loop);
    atomic_store(&waiting, 1);
    struct timespec delay = { 0, 1000000L };
    for (int i = 0; i < 100 && !atomic_load(&woken); ++i) nanosleep(&delay, NULL);
    return 0;
}
static int dispatch_loop(void *p) { assert(p == &loop); return 0; }
static void *new_context(void *api, const char *name) {
    assert(api == &loop && name);
    return &context;
}
static int connect_context(void *p, const char *server, int flags, const void *spawn) {
    assert(p == &context && !server && !flags && !spawn);
    return 0;
}
static int context_state(const void *p) { assert(p == &context); return TYMP_CONTEXT_READY; }
static int context_error(const void *p) { assert(p == &context); return (int)pulse_read_error; }
static void free_context(void *p) { assert(p == &context); }
static void *new_stream(void *p, const char *name, const tymp_pa_sample_spec *spec, const void *map) {
    assert(p == &context && name && !map);
    assert(spec->format == 5 && spec->rate == 48000u && spec->channels == 1u);
    ++pulse_opens;
    return pulse_open_ok ? &stream : NULL;
}
static int connect_stream(void *p, const char *dev, const tymp_pa_buffer_attr *attr, int flags) {
    assert(p == &stream && !dev && !flags);
    assert(attr->maxlength == UINT32_MAX && attr->tlength == UINT32_MAX);
    assert(attr->prebuf == UINT32_MAX && attr->minreq == UINT32_MAX);
    assert(attr->fragsize == TYMP_PA_CHUNK * sizeof(float));
    return 0;
}
static int stream_state(const void *p) { assert(p == &stream); return TYMP_STREAM_READY; }
static int fragments;
static int peek_stream(void *p, const void **data, size_t *bytes) {
    static const float audio[300] = { 0.25f };
    assert(p == &stream && data && bytes);
    if (!stall) return -1;
    *bytes = fragments < 2 ? sizeof(audio) : 0;
    *data = fragments == 0 ? audio : NULL;
    return 0;
}
static int drop_stream(void *p) { assert(p == &stream && fragments < 2); ++fragments; return 0; }
static int disconnect_stream(void *p) { assert(p == &stream); return 0; }
static void free_stream(void *p) { assert(p == &stream); ++pulse_frees; }

static void install_mocks(void) {
    pcm_opens = pcm_params = pcm_closes = 0u;
    pulse_opens = pulse_frees = pulse_open_ok = pcm_params_ok = stall = 0u;
    fragments = 0;
    atomic_store(&waiting, 0);
    atomic_store(&woken, 0);
    g_alsa_dl = &pcm_opens;
    g_alsa_open = mock_pcm_open;
    g_alsa_set_params = mock_pcm_params;
    g_alsa_readi = mock_pcm_readi;
    g_alsa_wait = mock_wait;
    g_alsa_drop = mock_pcm_drop;
    g_alsa_close = mock_pcm_close;
    g_dl = &pulse_opens;
    pa.mainloop_new = new_loop;
    pa.mainloop_get_api = loop_api;
    pa.mainloop_free = free_loop;
    pa.mainloop_wakeup = wake_loop;
    pa.mainloop_prepare = prepare_loop;
    pa.mainloop_poll = poll_loop;
    pa.mainloop_dispatch = dispatch_loop;
    pa.context_new = new_context;
    pa.context_connect = connect_context;
    pa.context_get_state = context_state;
    pa.context_errno = context_error;
    pa.context_disconnect = free_context;
    pa.context_unref = free_context;
    pa.stream_new = new_stream;
    pa.stream_connect_record = connect_stream;
    pa.stream_get_state = stream_state;
    pa.stream_peek = peek_stream;
    pa.stream_drop = drop_stream;
    pa.stream_disconnect = disconnect_stream;
    pa.stream_unref = free_stream;
    atomic_store(&g_running, 0u);
    atomic_store(&g_thread_started, 0u);
    atomic_store(&g_backend_kind, TYMP_BACKEND_NONE);
    atomic_store(&g_last_error, 0);
    atomic_store(&after_error, 0);
    tymp_in_filter_init(48000);
}

static void backend_modes(void) {
    install_mocks();
    unsetenv("TYMPANIC_NO_AUDIO");
    unsetenv("TYMPANIC_AUDIO_BACKEND");
    unsetenv("TYMPANIC_MIC_LATENCY_MS");
    expected_us = 16000u;
    assert(!tymp_audio_in_open(48000u));
    assert(pcm_opens == 2u && pcm_params == 2u && pcm_closes == 2u && pulse_opens == 1u);
    assert(!tymp_audio_in_is_open() && atomic_load(&g_last_error) < 0);

    setenv("TYMPANIC_MIC_LATENCY_MS", "bad", 1);
    assert(tymp_in_target_latency_us() == 16000u);
    setenv("TYMPANIC_MIC_LATENCY_MS", "8oops", 1);
    assert(tymp_in_target_latency_us() == 16000u);
    setenv("TYMPANIC_MIC_LATENCY_MS", "32", 1);
    assert(tymp_in_target_latency_us() == 32000u);
    setenv("TYMPANIC_MIC_LATENCY_MS", "2", 1);
    assert(tymp_in_target_latency_us() == 4000u);
    setenv("TYMPANIC_MIC_LATENCY_MS", "100", 1);
    assert(tymp_in_target_latency_us() == 40000u);
    unsetenv("TYMPANIC_MIC_LATENCY_MS");
    expected_us = 16000u;

    unsigned int opens = pcm_opens;
    setenv("TYMPANIC_NO_AUDIO", "1", 1);
    assert(!tymp_audio_in_open(48000u));
    assert(pcm_opens == opens && pulse_opens == 1u);
    assert(atomic_load(&g_last_error) == -ENODEV);
    unsetenv("TYMPANIC_NO_AUDIO");

    assert(!tymp_audio_in_open(44100u) && atomic_load(&g_last_error) == -EINVAL);
}

static void wait_for_close(void) {
    for (unsigned i = 0u; i < 1000000u; ++i) {
        if (!tymp_audio_in_is_open()) return;
        sched_yield();
    }
    assert(false);
}

static void lifecycle_errors(void) {
    install_mocks();
    unsetenv("TYMPANIC_NO_AUDIO");
    unsetenv("TYMPANIC_AUDIO_BACKEND");
    unsetenv("TYMPANIC_MIC_LATENCY_MS");
    expected_us = 16000u;
    pcm_params_ok = 1u;
    assert(tymp_audio_in_open(48000u));
    wait_for_close();
    assert(atomic_load(&g_last_error) == -EIO);
    assert(!tymp_audio_in_is_open());
    tymp_audio_in_close();
    assert(pcm_closes == 1u && atomic_load(&g_thread_started) == 0u);

    /* Clean repeated close and falling back to PulseAudio record. */
    install_mocks();
    setenv("TYMPANIC_AUDIO_BACKEND", "pulse", 1);
    pulse_open_ok = 1;
    pulse_read_error = EPIPE;
    assert(tymp_audio_in_open(48000u));
    wait_for_close();
    assert(atomic_load(&g_last_error) == -EPIPE);
    assert(tymp_audio_in_backend_kind() == TYMP_BACKEND_NONE);
    tymp_audio_in_close();
    assert(pulse_frees == 1u && atomic_load(&g_thread_started) == 0u);
    tymp_audio_in_close();
    assert(pulse_frees == 1u);
    unsetenv("TYMPANIC_AUDIO_BACKEND");
}

static void stalled_shutdown(int backend) {
    install_mocks();
    pcm_params_ok = backend == TYMP_BACKEND_ALSA;
    pulse_open_ok = stall = 1;
    assert(tymp_audio_in_open(48000));
    for (int i = 0; i < 1000000 && !atomic_load(&waiting); ++i) sched_yield();
    assert(atomic_load(&waiting) && tymp_audio_in_backend_kind() == backend);
    assert(tymp_audio_in_error() == 0);
    if (backend == TYMP_BACKEND_PULSE) {
        assert(pcm_closes == 2 && pulse_opens == 1);
        assert(atomic_load(&g_wpos) == 100); /* data plus a hole */
    }
    struct timespec before, after;
    clock_gettime(CLOCK_MONOTONIC, &before);
    tymp_audio_in_close();
    clock_gettime(CLOCK_MONOTONIC, &after);
    double ms = (after.tv_sec - before.tv_sec) * 1000 + (after.tv_nsec - before.tv_nsec) / 1e6;
    printf("Stalled %s shutdown %.3f ms\n", backend == TYMP_BACKEND_ALSA ? "ALSA" : "Pulse", ms);
    assert(ms < 50 && !atomic_load(&g_thread_started));
    assert(backend == TYMP_BACKEND_ALSA ? pcm_closes == 1 : pulse_frees == 1 && atomic_load(&woken));
    assert(!g_phase && !g_filter[0].z1 && !g_filter[0].z2);
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--alias-samples") == 0) {
        tone_response(7560, true);
        return 0;
    }
    install_mocks();
    assert(!tymp_audio_in_is_open() && tymp_audio_in_backend_kind() == TYMP_BACKEND_NONE);
    assert(tymp_audio_in_read(NULL, 0u) == 0u);
    float empty[4];
    assert(tymp_audio_in_read(empty, 4u) == 0u);
    tymp_audio_in_close();
    puts("Verified closed microphone default and safe headless shutdown.");
    ring_wrap_and_backpressure();
    decimation_and_sanitize();
    tone_response(220, false);
    tone_response(7560, false);
    concurrent_stress(31u);
    concurrent_stress(TYMP_IN_MAX_CHUNK);
    puts("Verified 8 kHz decimation, wrap, backpressure and concurrent mono frames.");
    backend_modes();
    lifecycle_errors();
    stalled_shutdown(TYMP_BACKEND_ALSA);
    stalled_shutdown(TYMP_BACKEND_PULSE);
    puts("Verified PipeWire/ALSA then PulseAudio fallback, latency override, error and join.");
    return 0;
}
