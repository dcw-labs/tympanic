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
    g_ratio = 6u;
    g_acc = 0.0f;
    g_acc_count = 0u;
    atomic_store(&g_dropped, 0u);
    start_at(0u);
    float block[13] = { 0.5f, 0.5f, 0.5f, 0.5f, 0.5f, 0.5f,
                        -0.25f, -0.25f, -0.25f, -0.25f, -0.25f, -0.25f, 0.125f };
    tymp_in_decimate(block, 13u);
    assert(tymp_audio_in_read(out, 16u) == 2u);
    assert(out[0] == 0.5f && out[1] == -0.25f);
    float tail[5] = { 0.125f, 0.125f, 0.125f, 0.125f, 0.125f };
    tymp_in_decimate(tail, 5u);
    assert(tymp_audio_in_read(out, 16u) == 1u);
    assert(out[0] == 0.125f);

    g_ratio = 1u;
    g_acc = 0.0f;
    g_acc_count = 0u;
    start_at(0u);
    float bad[4] = { NAN, 2.0f, -2.0f, 0.5f };
    tymp_in_decimate(bad, 4u);
    assert(tymp_audio_in_read(out, 16u) == 4u);
    assert(out[0] == 0.0f && out[1] == 1.0f && out[2] == -1.0f && out[3] == 0.5f);
    assert(!isnan(out[0]));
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
static unsigned int expected_us, pcm_opens, pcm_params, pcm_closes, pulse_opens, pulse_frees, pulse_reads;
static unsigned int pcm_params_ok, pulse_read_error;
static _Atomic int32_t after_error = 0;

static int mock_pcm_open(void **pcm, const char *name, int stream, int mode) {
    assert(name && (strcmp(name, "pipewire") == 0 || strcmp(name, "default") == 0));
    assert(stream == TYMP_SND_PCM_STREAM_CAPTURE && mode == 0);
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
    ++pulse_reads;
    return -EIO;
}

static int mock_pcm_recover(void *pcm, int err, int silent) {
    (void)pcm;
    (void)silent;
    assert(err == -EIO);
    return -EIO;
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

static void *mock_pulse_open(const char *server, const char *name, int dir, const char *dev,
                             const char *stream, const tymp_pa_sample_spec *spec, const void *map,
                             const tymp_pa_buffer_attr *attr, int *error) {
    assert(!server && name && dir == 2 && !dev && stream && !map && error);
    assert(spec->format == 5 && spec->rate == 48000u && spec->channels == 1u);
    assert(attr->maxlength == (uint32_t)-1 && attr->tlength == (uint32_t)-1);
    assert(attr->prebuf == (uint32_t)-1 && attr->minreq == (uint32_t)-1);
    assert(attr->fragsize == TYMP_PA_CHUNK * sizeof(float));
    ++pulse_opens;
    return NULL;
}

static void *mock_pulse_open_ok(const char *server, const char *name, int dir, const char *dev,
                                const char *stream, const tymp_pa_sample_spec *spec, const void *map,
                                const tymp_pa_buffer_attr *attr, int *error) {
    assert(server == NULL && name && dir == 2 && dev == NULL && stream && map == NULL && error);
    assert(spec->format == 5 && spec->rate == 48000u && spec->channels == 1u);
    assert(attr->fragsize == TYMP_PA_CHUNK * sizeof(float));
    ++pulse_opens;
    return &pulse_opens;
}

static int mock_pulse_read(void *s, void *data, size_t bytes, int *error) {
    assert(s == &pulse_opens && data && bytes == TYMP_PA_CHUNK * sizeof(float) && error);
    ++pulse_reads;
    *error = (int)pulse_read_error;
    return -1;
}

static void mock_pulse_free(void *s) {
    assert(s == &pulse_opens);
    ++pulse_frees;
}

static void install_mocks(void) {
    pcm_opens = pcm_params = pcm_closes = 0u;
    pulse_opens = pulse_frees = pulse_reads = 0u;
    g_alsa_dl = &pcm_opens;
    g_alsa_open = mock_pcm_open;
    g_alsa_set_params = mock_pcm_params;
    g_alsa_readi = mock_pcm_readi;
    g_alsa_recover = mock_pcm_recover;
    g_alsa_drop = mock_pcm_drop;
    g_alsa_close = mock_pcm_close;
    g_dl = &pulse_opens;
    g_pa_new = mock_pulse_open;
    g_pa_read = mock_pulse_read;
    g_pa_free = mock_pulse_free;
    g_alsa = NULL;
    g_pa = NULL;
    atomic_store(&g_running, 0u);
    atomic_store(&g_thread_started, 0u);
    atomic_store(&g_backend_kind, TYMP_BACKEND_NONE);
    atomic_store(&g_last_error, 0);
    atomic_store(&after_error, 0);
    g_ratio = 6u;
    g_acc = 0.0f;
    g_acc_count = 0u;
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
    g_pa_new = mock_pulse_open_ok;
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

int main(void) {
    install_mocks();
    assert(!tymp_audio_in_is_open() && tymp_audio_in_backend_kind() == TYMP_BACKEND_NONE);
    assert(tymp_audio_in_read(NULL, 0u) == 0u);
    float empty[4];
    assert(tymp_audio_in_read(empty, 4u) == 0u);
    tymp_audio_in_close();
    puts("Verified closed microphone default and safe headless shutdown.");
    ring_wrap_and_backpressure();
    decimation_and_sanitize();
    concurrent_stress(31u);
    concurrent_stress(TYMP_IN_MAX_CHUNK);
    puts("Verified 8 kHz decimation, wrap, backpressure and concurrent mono frames.");
    backend_modes();
    lifecycle_errors();
    puts("Verified PipeWire/ALSA then PulseAudio fallback, latency override, error and join.");
    return 0;
}
