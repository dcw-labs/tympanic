#!/usr/bin/env python3
"""Check the native MIDI input shim, optionally with an isolated Linux ALSA port pair."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


# Use the same kernel event definitions as the driver, without a second ctypes ABI.
CHECK = r"""
#include "midi_input.c"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static struct snd_seq_event events[] = {
    { .type = SNDRV_SEQ_EVENT_NOTEON, .data.note = { .channel = 15, .note = 60, .velocity = 100 } },
    { .type = SNDRV_SEQ_EVENT_NOTEON, .data.note = { .channel = 15, .note = 60 } },
    { .type = SNDRV_SEQ_EVENT_NOTEOFF, .data.note = { .channel = 4, .note = 67, .velocity = 45 } },
    { .type = SNDRV_SEQ_EVENT_CONTROLLER, .data.control = { .channel = 3, .param = 64, .value = 127 } },
    { .type = SNDRV_SEQ_EVENT_CHANPRESS, .data.control = { .channel = 2, .value = 98 } },
    { .type = SNDRV_SEQ_EVENT_PITCHBEND, .data.control = { .value = -8192 } },
    { .type = SNDRV_SEQ_EVENT_PITCHBEND, .data.control = { .channel = 1, .value = 0 } },
    { .type = SNDRV_SEQ_EVENT_PITCHBEND, .data.control = { .channel = 7, .value = 130 } },
    { .type = SNDRV_SEQ_EVENT_PITCHBEND, .data.control = { .channel = 8, .value = 8191 } },
};
static const int32_t expected[] = {
    0x643c9f, 0x003c8f, 0x2d4384, 0x7f40b3, 0x0062d2, 0x0000e0, 0x4000e1, 0x4102e7, 0x7f7fe8,
};
#define COUNT(a) (sizeof(a) / sizeof((a)[0]))
_Static_assert(COUNT(events) == COUNT(expected), "missing expected MIDI bytes");

static void unit_tests(void) {
    assert(tymp_audio_midi_read_event() == -ENODEV);
    for (unsigned i = 0; i < COUNT(events); ++i) assert(midi_decode(&events[i]) == expected[i]);
    struct snd_seq_event bad = { .type = SNDRV_SEQ_EVENT_CLOCK };
    assert(midi_decode(&bad) == 0);
    bad.type = SNDRV_SEQ_EVENT_NOTEON;
    bad.data.note.channel = 16;
    assert(midi_decode(&bad) < 0);
    bad.data.note.channel = 0;
    bad.data.note.note = 128;
    assert(midi_decode(&bad) < 0);
    bad.type = SNDRV_SEQ_EVENT_CONTROLLER;
    bad.data.control.value = -1;
    assert(midi_decode(&bad) < 0);
    bad.type = SNDRV_SEQ_EVENT_PITCHBEND;
    bad.data.control.value = INT32_MAX;
    assert(midi_decode(&bad) < 0);
    bad.data.control.value = INT32_MIN;
    assert(midi_decode(&bad) < 0);
    puts("PASS: MIDI packing, validation and closed input");
}

static void loopback(void) {
    int dest = tymp_audio_midi_open();
    if (dest < 0) {
        fprintf(stderr, "MIDI input open failed: %s\n", strerror(-dest));
        exit(1);
    }
    int receiver;
    assert(ioctl(midi_fd, SNDRV_SEQ_IOCTL_CLIENT_ID, &receiver) == 0 && receiver == dest);
    assert(dest == tymp_audio_midi_open() && dest < SNDRV_SEQ_ADDRESS_UNKNOWN);
    assert((fcntl(midi_fd, F_GETFL) & (O_ACCMODE | O_NONBLOCK)) == (O_RDONLY | O_NONBLOCK));
    assert(fcntl(midi_fd, F_GETFD) & FD_CLOEXEC);
    assert(tymp_audio_midi_read_event() == 0);
    struct snd_seq_port_info input = { .addr.client = dest };
    assert(ioctl(midi_fd, SNDRV_SEQ_IOCTL_GET_PORT_INFO, &input) == 0);
    assert(input.addr.client == dest && input.addr.port == 0);
    assert(input.capability == (SNDRV_SEQ_PORT_CAP_WRITE | SNDRV_SEQ_PORT_CAP_SUBS_WRITE));

    int fd = open("/dev/snd/seq", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    assert(fd >= 0);
    int src;
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_CLIENT_ID, &src) == 0 && src != dest);
    struct snd_seq_port_info output = {
        .addr.client = src, .name = "Tympanic private test source",
        .capability = SNDRV_SEQ_PORT_CAP_READ | SNDRV_SEQ_PORT_CAP_SUBS_READ | SNDRV_SEQ_PORT_CAP_NO_EXPORT,
        .type = SNDRV_SEQ_PORT_TYPE_APPLICATION,
    };
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_CREATE_PORT, &output) == 0);
    assert(output.addr.client == src);
    struct snd_seq_port_subscribe sub = { .sender = output.addr, .dest = input.addr };
    assert(ioctl(fd, SNDRV_SEQ_IOCTL_SUBSCRIBE_PORT, &sub) == 0);

    /* Always address just our own live input, never a subscriber list or a broadcast. */
    struct snd_seq_event clock = {
        .type = SNDRV_SEQ_EVENT_CLOCK, .queue = SNDRV_SEQ_QUEUE_DIRECT,
        .source = output.addr, .dest = input.addr,
    };
    /* A filtered direct send can fail at the sender. It must never queue ahead of note-on. */
    (void)write(fd, &clock, sizeof(clock));
    for (unsigned i = 0; i < COUNT(events); ++i) {
        events[i].source = output.addr;
        events[i].dest = input.addr;
        events[i].queue = SNDRV_SEQ_QUEUE_DIRECT;
        assert(write(fd, &events[i], sizeof(events[i])) == sizeof(events[i]));
    }
    for (unsigned i = 0; i < COUNT(events); ++i) assert(tymp_audio_midi_read_event() == expected[i]);
    assert(tymp_audio_midi_read_event() == 0);

    /* Shrink only this client's input FIFO and force one overrun. */
    struct snd_seq_client_pool pool = { .client = dest };
    assert(ioctl(midi_fd, SNDRV_SEQ_IOCTL_GET_CLIENT_POOL, &pool) == 0);
    pool.input_pool = 8;
    assert(ioctl(midi_fd, SNDRV_SEQ_IOCTL_SET_CLIENT_POOL, &pool) == 0);
    assert(pool.input_pool == 8);
    for (int i = 0; i < pool.input_pool; ++i) {
        assert(write(fd, &events[0], sizeof(events[0])) == sizeof(events[0]));
    }
    ssize_t n = write(fd, &events[0], sizeof(events[0]));
    assert(n == sizeof(events[0]) || (n == -1 && (errno == EAGAIN || errno == ENOSPC)));
    assert(tymp_audio_midi_read_event() == -ENOSPC);
    assert(tymp_audio_midi_read_event() == 0);
    assert(write(fd, &events[1], sizeof(events[1])) == sizeof(events[1]));
    assert(tymp_audio_midi_read_event() == expected[1]);
    assert(close(fd) == 0);
    assert(tymp_audio_midi_read_event() == -ENOTCONN);
    assert(tymp_audio_midi_read_event() == 0);
    tymp_audio_midi_close();
    tymp_audio_midi_close();
    assert(tymp_audio_midi_read_event() == -ENODEV);
    puts("PASS: private ALSA pair, ordered input, overrun, disconnect and shutdown");
}

int main(int argc, char **argv) {
    (void)argv;
    unit_tests();
    if (argc > 1) loopback();
    return 0;
}
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--loopback", action="store_true",
                        help="also exercise a temporary source and receiver on /dev/snd/seq")
    args = parser.parse_args()
    native = Path(__file__).resolve().parents[1] / "native"
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "test-midi"
        subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-I", native, "-x", "c", "-", "-o", binary], input=CHECK, text=True,
                       check=True)
        subprocess.run([binary] + (["--loopback"] if args.loopback else []),
                       cwd=directory, timeout=5, check=True)


if __name__ == "__main__":
    main()
