// Blood 0.0.28 reserves CAP_FILE_DROP but exposes neither drops nor the
// underlying surface. Observe the Studio UI thread's public XCB / Wayland
// dispatch calls until the toolkit delivers file events. No private UI ABI.
// Only a completed, bounded text/uri-list crosses into Blood. Never move files.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xcb/xcb.h>

#define URI_LIST "text/uri-list"

static _Thread_local int (*next_listener)(struct wl_proxy *, void (**)(void), void *);
static _Thread_local xcb_generic_event_t *(*next_event)(xcb_connection_t *);

static _Thread_local struct {
    bool active;
    char data[16384];
    size_t size;
    bool ready;
    int fd;
    time_t deadline;
} drop = { .fd = -1 };

static void end_read(bool valid) {
    if (drop.fd >= 0) close(drop.fd);
    drop.fd = -1;
    drop.ready = true;
    if (!valid) drop.size = 0;
}

// The UI's v2 wl_data_device already manages offer lifetimes and clipboard
// selection. Keep its handlers, accepting only advertised URI offers on enter.
// Wayland sends data_offer, the mime offers, then enter or selection in order.
static _Thread_local struct {
    const struct wl_data_device_listener *device;
    const struct wl_data_offer_listener *offer;
    struct wl_data_device_listener events;
    struct wl_data_offer_listener types;
    struct wl_data_offer *incoming, *drag;
    uint32_t uri_id;
    struct wl_data_device *leaving;
    void *context;
} wl;

static void advertised(void *data, struct wl_data_offer *offer, const char *mime) {
    if (strcmp(mime, URI_LIST) == 0) wl.uri_id = wl_proxy_get_id((struct wl_proxy *)offer);
    wl.offer->offer(data, offer, mime);
}

static void offered(void *data, struct wl_data_device *dev, struct wl_data_offer *offer) {
    wl.uri_id = 0;
    wl.incoming = offer;
    wl.device->data_offer(data, dev, offer);
    wl.incoming = NULL;
}

static void enter(void *data, struct wl_data_device *dev, uint32_t serial,
                  struct wl_surface *surface, wl_fixed_t x, wl_fixed_t y,
                  struct wl_data_offer *offer) {
    // A new enter releases any previous offer in the host.
    wl.drag = NULL;
    wl.leaving = NULL;
    wl.context = NULL;
    bool accept = offer && wl_proxy_get_id((struct wl_proxy *)offer) == wl.uri_id;
    wl.uri_id = 0;
    wl.device->enter(data, dev, serial, surface, x, y, offer);
    if (accept && drop.fd < 0 && !drop.ready) wl.drag = offer;
    if (wl.drag) wl_data_offer_accept(offer, serial, URI_LIST);
}

static void leave(void *data, struct wl_data_device *dev) {
    wl.drag = NULL;
    // On v2 destroying the offer signals completion. GTK may still be
    // preparing the pipe write when drop and leave arrive in one dispatch.
    if (drop.fd >= 0) {
        wl.leaving = dev;
        wl.context = data;
    } else wl.device->leave(data, dev);
}

static void receive(void *data, struct wl_data_device *dev) {
    struct wl_data_offer *offer = wl.drag;
    wl.drag = NULL;
    if (offer) {
        int p[2];
        if (pipe2(p, O_CLOEXEC) == 0) {
            if (fcntl(p[0], F_SETFL, O_NONBLOCK) == 0) {
                drop.fd = p[0];
                drop.size = 0;
                drop.deadline = time(NULL) + 5;
                wl_data_offer_receive(offer, URI_LIST, p[1]);
            } else {
                close(p[0]);
            }
            close(p[1]);
        }
        if (drop.fd < 0) end_read(false);
    }
    wl.device->drop(data, dev);
}

// Bind only the first data device on this thread during Studio window creation.
// All other libraries and all unrelated objects keep their exact listener.
int wl_proxy_add_listener(struct wl_proxy *proxy, void (**impl)(void), void *data) {
    if (!next_listener) next_listener = dlsym(RTLD_NEXT, "wl_proxy_add_listener");
    if (!next_listener) return -1;
    if (drop.active && !wl.device && strcmp(wl_proxy_get_class(proxy), "wl_data_device") == 0 &&
        wl_proxy_get_version(proxy) <= 2) {
        wl.device = (const struct wl_data_device_listener *)impl;
        wl.events = *wl.device;
        wl.events.data_offer = offered;
        wl.events.enter = enter;
        wl.events.leave = leave;
        wl.events.drop = receive;
        impl = (void (**)(void))&wl.events;
    } else if (wl.incoming && (void *)wl.incoming == (void *)proxy) {
        wl.offer = (const struct wl_data_offer_listener *)impl;
        wl.types = *wl.offer;
        wl.types.offer = advertised;
        impl = (void (**)(void))&wl.types;
    }
    return next_listener(proxy, impl, data);
}

// Xdnd v5 target. Keep the selection separate from CLIPBOARD and only
// request its contents after a drop from the source that entered our window.
enum { AWARE, ENTER, LEAVE, POSITION, STATUS, DROP, FINISHED, SELECTION, TYPES, COPY, URI, PROPERTY, COUNT };
static _Thread_local struct {
    xcb_connection_t *connection;
    xcb_window_t window, source;
    xcb_atom_t atom[COUNT];
    bool accept, pending;
} xd;

static void advertise(xcb_connection_t *c, xcb_window_t window) {
    const char *names[COUNT] = { "XdndAware", "XdndEnter", "XdndLeave", "XdndPosition",
        "XdndStatus", "XdndDrop", "XdndFinished", "XdndSelection", "XdndTypeList",
        "XdndActionCopy", URI_LIST, "TYMPANIC_DROP" };
    xcb_intern_atom_cookie_t cookies[COUNT];
    for (int i = 0; i < COUNT; ++i) cookies[i] = xcb_intern_atom(c, 0, strlen(names[i]), names[i]);
    for (int i = 0; i < COUNT; ++i) {
        xcb_intern_atom_reply_t *reply = xcb_intern_atom_reply(c, cookies[i], NULL);
        if (!reply) return;
        xd.atom[i] = reply->atom;
        free(reply);
    }
    xd.connection = c;
    xd.window = window;
    uint32_t version = 5;
    xcb_change_property(c, XCB_PROP_MODE_REPLACE, window, xd.atom[AWARE], XCB_ATOM_ATOM, 32, 1, &version);
    xcb_flush(c);
}

static void answer(int kind, bool ok) {
    xcb_client_message_event_t msg = {
        .response_type = XCB_CLIENT_MESSAGE, .format = 32, .type = xd.atom[kind], .window = xd.source
    };
    msg.data.data32[0] = xd.window;
    msg.data.data32[1] = (ok ? 1u : 0u) | (kind == STATUS ? 2u : 0u);
    msg.data.data32[kind == STATUS ? 4 : 2] = ok ? xd.atom[COPY] : XCB_NONE;
    xcb_send_event(xd.connection, false, xd.source, XCB_EVENT_MASK_NO_EVENT, (const char *)&msg);
    xcb_flush(xd.connection);
    if (kind == FINISHED) { xd.source = 0; xd.pending = false; }
}

static bool has_uri(const uint32_t *fields) {
    if (!(fields[1] & 1))
        return fields[2] == xd.atom[URI] || fields[3] == xd.atom[URI] || fields[4] == xd.atom[URI];
    xcb_connection_t *c = xd.connection;
    xcb_get_property_reply_t *r = xcb_get_property_reply(c,
        xcb_get_property(c, false, xd.source, xd.atom[TYPES], XCB_ATOM_ATOM, 0, 128), NULL);
    if (!r) return false;
    bool found = false;
    if (r->type == XCB_ATOM_ATOM && r->format == 32) {
        xcb_atom_t *list = xcb_get_property_value(r);
        for (uint32_t i = 0; i < r->value_len; ++i) if (list[i] == xd.atom[URI]) found = true;
    }
    free(r);
    return found;
}

static void message(const xcb_client_message_event_t *msg) {
    if (msg->window != xd.window || msg->format != 32) return;
    const uint32_t *fields = msg->data.data32;
    if (msg->type == xd.atom[ENTER]) {
        xd.source = fields[0];
        xd.pending = false;
        xd.accept = !drop.ready && has_uri(fields);
    } else if (xd.source != 0 && xd.source == fields[0]) {
        if (msg->type == xd.atom[LEAVE]) { xd.source = 0; xd.pending = false; }
        else if (msg->type == xd.atom[POSITION]) answer(STATUS, xd.accept);
        else if (msg->type == xd.atom[DROP] && !xd.pending) {
            if (!xd.accept) { answer(FINISHED, false); return; }
            xd.pending = true;
            xcb_convert_selection(xd.connection, xd.window, xd.atom[SELECTION],
                                  xd.atom[URI], xd.atom[PROPERTY], fields[2]);
            xcb_flush(xd.connection);
        }
    }
}

static void selection(const xcb_selection_notify_event_t *event) {
    if (!xd.pending || event->requestor != xd.window || event->selection != xd.atom[SELECTION]) return;
    if (event->property != xd.atom[PROPERTY] || event->target != xd.atom[URI]) {
        end_read(false);
        answer(FINISHED, false);
        return;
    }
    xcb_connection_t *c = xd.connection;
    xcb_get_property_reply_t *r = xcb_get_property_reply(c,
        xcb_get_property(c, true, xd.window, xd.atom[PROPERTY], xd.atom[URI], 0, sizeof(drop.data) / 4), NULL);
    bool ok = r && r->type == xd.atom[URI] && r->format == 8 && !r->bytes_after && r->value_len <= sizeof(drop.data);
    if (ok) {
        drop.size = r->value_len;
        memcpy(drop.data, xcb_get_property_value(r), drop.size);
    }
    free(r);
    end_read(ok);
    answer(FINISHED, ok);
}

xcb_generic_event_t *xcb_poll_for_event(xcb_connection_t *c) {
    if (!next_event) next_event = dlsym(RTLD_NEXT, "xcb_poll_for_event");
    xcb_generic_event_t *event = next_event ? next_event(c) : NULL;
    if (!event || !drop.active || wl.device) return event;
    int type = event->response_type & 127;
    if (!xd.window && type == XCB_MAP_NOTIFY && !(event->response_type & 128))
        advertise(c, ((xcb_map_notify_event_t *)event)->window);
    if (xd.connection == c) {
        if (type == XCB_CLIENT_MESSAGE) message((xcb_client_message_event_t *)event);
        if (type == XCB_SELECTION_NOTIFY) selection((xcb_selection_notify_event_t *)event);
    }
    return event;
}

int32_t tymp_drop_start(void) {
    // Both libraries are linked by the Linux host. Check forwarding before
    // creating a window so a broken installation cannot silently lose input.
    next_listener = dlsym(RTLD_NEXT, "wl_proxy_add_listener");
    next_event = dlsym(RTLD_NEXT, "xcb_poll_for_event");
    drop.active = next_listener && next_event;
    return drop.active;
}

int32_t tymp_drop_poll(uint8_t *out, uint64_t capacity) {
    if (drop.fd >= 0) {
        ssize_t n = read(drop.fd, drop.data + drop.size, sizeof(drop.data) - drop.size);
        if (n > 0) drop.size += n;
        if (n == 0 || drop.size == sizeof(drop.data) || time(NULL) > drop.deadline ||
            (n < 0 && errno != EAGAIN && errno != EINTR)) end_read(n == 0);
    }
    if (!drop.ready) return 0;
    if (wl.leaving) {
        struct wl_data_device *dev = wl.leaving;
        void *context = wl.context;
        wl.leaving = NULL;
        wl.context = NULL;
        wl.device->leave(context, dev);
    }
    drop.ready = false;
    if (!drop.size || drop.size > capacity) return -1;
    memcpy(out, drop.data, drop.size);
    return (int32_t)drop.size;
}

void tymp_drop_stop(void) {
    if (drop.fd >= 0) close(drop.fd);
    memset(&drop, 0, sizeof(drop));
    drop.fd = -1;
    memset(&wl, 0, sizeof(wl));
    memset(&xd, 0, sizeof(xd));
}
