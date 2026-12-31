/* Single-owner UI service. The audio callback never touches this descriptor.
 * Use the Linux ALSA Sequencer ABI directly, without libasound development files. */
#define _POSIX_C_SOURCE 200809L
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <unistd.h>
#include <sound/asequencer.h>

static int midi_fd = -1;
static int midi_client = -1;

static int midi_create_port(int fd) {
    /* Reject clock, SysEx and other unrelated traffic before it fills the FIFO.
     * Every accepted event fits in one fixed-size read. */
    struct snd_seq_client_info client = {
        .type = USER_CLIENT,
        .name = "Tympanic Studio",
        .filter = SNDRV_SEQ_FILTER_USE_EVENT,
    };
    static const unsigned char types[] = {
        SNDRV_SEQ_EVENT_NOTEON, SNDRV_SEQ_EVENT_NOTEOFF, SNDRV_SEQ_EVENT_CONTROLLER,
        SNDRV_SEQ_EVENT_CHANPRESS, SNDRV_SEQ_EVENT_PITCHBEND, SNDRV_SEQ_EVENT_PORT_UNSUBSCRIBED,
    };
    for (unsigned i = 0; i < sizeof(types); ++i) {
        client.event_filter[types[i] / 8] |= 1u << (types[i] % 8);
    }
    if (ioctl(fd, SNDRV_SEQ_IOCTL_CLIENT_ID, &client.client) < 0 ||
        ioctl(fd, SNDRV_SEQ_IOCTL_SET_CLIENT_INFO, &client) < 0) return -errno;
    struct snd_seq_port_info port = {
        .addr = { .client = client.client, .port = 0 },
        .name = "MIDI In",
        .capability = SNDRV_SEQ_PORT_CAP_WRITE | SNDRV_SEQ_PORT_CAP_SUBS_WRITE,
        .type = SNDRV_SEQ_PORT_TYPE_MIDI_GENERIC | SNDRV_SEQ_PORT_TYPE_APPLICATION,
        .midi_channels = 16,
        .flags = SNDRV_SEQ_PORT_FLG_GIVEN_PORT,
    };
    if (ioctl(fd, SNDRV_SEQ_IOCTL_CREATE_PORT, &port) < 0) return -errno;
    return client.client;
}

int32_t tymp_audio_midi_open(void) {
    if (midi_fd >= 0) return midi_client;
    int fd = open("/dev/snd/seq", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -errno;
    int client = midi_create_port(fd);
    if (client < 0) {
        close(fd);
        return client;
    }
    midi_fd = fd;
    midi_client = client;
    return client;
}

void tymp_audio_midi_close(void) {
    if (midi_fd >= 0) close(midi_fd); /* the kernel also removes our port and subscriptions */
    midi_fd = -1;
    midi_client = -1;
}

static int32_t midi_pack(int status, unsigned channel, unsigned a, unsigned b) {
    if (channel > 15 || a > 127 || b > 127) return -EPROTO;
    return status | channel | (a << 8) | (b << 16);
}

static int32_t midi_decode(const struct snd_seq_event *ev) {
    const struct snd_seq_ev_note *note = &ev->data.note;
    const struct snd_seq_ev_ctrl *ctrl = &ev->data.control;
    switch (ev->type) {
    case SNDRV_SEQ_EVENT_NOTEON:
    case SNDRV_SEQ_EVENT_NOTEOFF:
        return midi_pack(ev->type == SNDRV_SEQ_EVENT_NOTEON && note->velocity ? 0x90 : 0x80,
                         note->channel, note->note, note->velocity);
    case SNDRV_SEQ_EVENT_CONTROLLER:
        return midi_pack(0xb0, ctrl->channel, ctrl->param, ctrl->value);
    case SNDRV_SEQ_EVENT_CHANPRESS:
        return midi_pack(0xd0, ctrl->channel, ctrl->value, 0);
    case SNDRV_SEQ_EVENT_PITCHBEND: {
        if (ctrl->value < -8192 || ctrl->value > 8191) return -EPROTO;
        unsigned bend = ctrl->value + 8192;
        return midi_pack(0xe0, ctrl->channel, bend & 127, bend >> 7);
    }
    case SNDRV_SEQ_EVENT_PORT_UNSUBSCRIBED:
        return -ENOTCONN; /* a note-off may never arrive */
    default:
        return 0;
    }
}

int32_t tymp_audio_midi_read_event(void) {
    if (midi_fd < 0) return -ENODEV;
    struct snd_seq_event ev;
    ssize_t n = read(midi_fd, &ev, sizeof(ev));
    if (n < 0) {
        if (errno == EAGAIN || errno == EINTR) return 0;
        return -errno; /* includes ENOSPC on FIFO overrun */
    }
    if (n != sizeof(ev)) return -EIO;
    return midi_decode(&ev);
}
