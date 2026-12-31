/* CPU-only regression test for the private SPSC bridge. No audio device. */
#include "../native/live_audio.c"
#include <assert.h>
#include <sched.h>
#include <stdio.h>

#define TEST_FRAMES (1u << 20)
static _Atomic uint32_t done = 0u;

static void start_at(uint64_t frame) {
    atomic_store(&g_rpos, frame);
    atomic_store(&g_wpos, frame);
    atomic_store(&g_cut, frame);
    atomic_store(&g_running, 1u);
}

static void seek_order(uint32_t chunk) {
    float old[TYMP_MAX_CHUNK * 2u] = {0.75f};
    float attack[4] = {0.25f, 0.5f, -0.375f, -0.125f};
    float output[TYMP_MAX_CHUNK * 2u];
    /* Cross both the physical wrap and the 32-bit frame boundary. */
    start_at((uint64_t)UINT32_MAX - chunk);
    assert(tymp_audio_write(old, chunk * 2u) == chunk);
    tymp_audio_clear();
    assert(tymp_audio_queued_frames() == 0u);
    assert(tymp_audio_write(attack, 4) == 2u);
    assert(tymp_audio_queued_frames() == 2u);
    assert(tymp_audio_pull_n(output, chunk) == 2u);
    assert(memcmp(output, attack, sizeof(attack)) == 0);
    for (unsigned i = 4; i < chunk * 2u; ++i) assert(output[i] == 0.0f);
    assert(tymp_audio_queued_frames() == 0u);
    for (unsigned i = 0; i < TYMP_RING_FRAMES / chunk; ++i) {
        assert(tymp_audio_write(old, chunk * 2u) == chunk);
        tymp_audio_clear();
    }
    assert(tymp_audio_queued_frames() == 0u);
    assert(tymp_audio_free_frames() == 0u);
    assert(tymp_audio_write(attack, 4) == 0u);
    assert(tymp_audio_pull_n(output, chunk) == 0u);
    assert(tymp_audio_free_frames() == TYMP_RING_FRAMES);
    assert(tymp_audio_write(old, 4) == 2u);
    tymp_audio_clear();
    assert(tymp_audio_write(old, 4) == 2u);
    tymp_audio_clear();
    assert(tymp_audio_write(attack, 4) == 2u);
    assert(tymp_audio_pull_n(output, chunk) == 2u);
    assert(memcmp(output, attack, sizeof(attack)) == 0);
}

static void *reader(void *arg) {
    const uint32_t chunk = *(const uint32_t *)arg;
    float buf[TYMP_MAX_CHUNK * 2u];
    float last = 0.0f;
    for (;;) {
        uint32_t end = atomic_load_explicit(&done, memory_order_acquire);
        uint32_t count = tymp_audio_pull_n(buf, chunk);
        for (unsigned i = 0; i < count; ++i) {
            assert(buf[2u * i] > last);
            last = buf[2u * i];
            assert(buf[2u * i + 1u] == -last);
        }
        if (!count && end) break;
        if (!count) sched_yield();
    }
    assert(last == 0.5f);
    return NULL;
}

static void stress(uint32_t chunk) {
    atomic_store(&done, 0u);
    start_at(0u);
    pthread_t consumer;
    assert(pthread_create(&consumer, NULL, reader, &chunk) == 0);
    unsigned frame = 0;
    float audio[TYMP_MAX_CHUNK * 2u];
    while (frame < TEST_FRAMES) {
        if (tymp_audio_free_frames() < chunk) { sched_yield(); continue; }
        if ((frame / chunk) % 3u == 1u) tymp_audio_clear();
        for (unsigned i = 0; i < chunk; ++i) {
            audio[2u * i] = (float)(++frame) / (2.0f * TEST_FRAMES);
            audio[2u * i + 1u] = -audio[2u * i];
        }
        assert(tymp_audio_write(audio, chunk * 2u) == chunk);
        assert(tymp_audio_queued_frames() <= TYMP_RING_FRAMES);
    }
    atomic_store_explicit(&done, 1u, memory_order_release);
    assert(pthread_join(consumer, NULL) == 0);
    assert(tymp_audio_queued_frames() == 0u);
}

int main(void) {
    seek_order(TYMP_ALSA_CHUNK);
    stress(TYMP_ALSA_CHUNK);
    seek_order(TYMP_PA_CHUNK);
    stress(TYMP_PA_CHUNK);
    atomic_store(&g_running, 0u);
    puts("Verified seek boundaries, wrap, backpressure and 1048576 concurrent stereo frames per backend.");
    return 0;
}
