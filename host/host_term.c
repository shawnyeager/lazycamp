#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L

#include "lazycamp_host.h"

#include <errno.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

static struct termios g_orig_termios;
static bool g_raw_active, g_atexit_registered;
static volatile sig_atomic_t g_resized, g_got_winch;

static int64_t bc_write_all(int fd, const uint8_t *data, size_t n) {
    if (!n) return 0;
    if (!data) return -1;
    for (size_t off = 0; off < n;) {
        ssize_t w = write(fd, data + off, n - off);
        if (w < 0) { if (errno == EINTR) continue; return -1; }
        if (w == 0) return -1;
        off += (size_t)w;
    }
    return (int64_t)n;
}

static void bc_on_winch(int sig) { (void)sig; g_resized = 1; g_got_winch = 1; }
static void bc_on_fatal_signal(int sig) { bc_term_leave_raw(); _exit(128 + sig); }

int32_t bc_term_is_tty(void) { return (isatty(STDIN_FILENO) && isatty(STDOUT_FILENO)) ? 1 : 0; }

int32_t bc_term_enter_raw(void) {
    if (g_raw_active) return 0;
    if (!isatty(STDIN_FILENO) || tcgetattr(STDIN_FILENO, &g_orig_termios) != 0) return -1;
    struct termios raw = g_orig_termios;
#ifdef cfmakeraw
    cfmakeraw(&raw);
#else
    raw.c_iflag &= (tcflag_t)~(IGNBRK | BRKINT | PARMRK | ISTRIP | INLCR | IGNCR | ICRNL | IXON);
    raw.c_oflag &= (tcflag_t)~OPOST;
    raw.c_lflag &= (tcflag_t)~(ECHO | ECHONL | ICANON | ISIG | IEXTEN);
    raw.c_cflag = (raw.c_cflag & (tcflag_t)~(CSIZE | PARENB)) | CS8;
#endif
    raw.c_iflag &= (tcflag_t)~(IXON | ICRNL);
    raw.c_cc[VMIN] = 0; raw.c_cc[VTIME] = 0;
    if (tcsetattr(STDIN_FILENO, TCSAFLUSH, &raw) != 0) return -1;
    g_raw_active = true;
    if (!g_atexit_registered) { atexit(bc_term_leave_raw); g_atexit_registered = true; }
    struct sigaction sa = {0};
    sa.sa_handler = bc_on_winch; sigemptyset(&sa.sa_mask); sigaction(SIGWINCH, &sa, NULL);
    sa.sa_handler = bc_on_fatal_signal;
    sigaction(SIGTERM, &sa, NULL); sigaction(SIGINT, &sa, NULL); sigaction(SIGHUP, &sa, NULL);
    static const char seq[] = "\x1b[?1049h\x1b[?25l\x1b[?1000h\x1b[?1002h\x1b[?1006h\x1b[?2004h";
    (void)bc_write_all(STDOUT_FILENO, (const uint8_t *)seq, sizeof(seq) - 1);
    return 0;
}

void bc_term_leave_raw(void) {
    if (!g_raw_active) return;
    static const char seq[] = "\x1b[?2004l\x1b[?1006l\x1b[?1002l\x1b[?1000l\x1b[?25h\x1b[?1049l\x1b[0m";
    (void)bc_write_all(STDOUT_FILENO, (const uint8_t *)seq, sizeof(seq) - 1);
    tcsetattr(STDIN_FILENO, TCSAFLUSH, &g_orig_termios);
    g_raw_active = false;
}

int64_t bc_term_size(void) {
    struct winsize ws = {0};
    unsigned cols = 0, rows = 0;
    if ((ioctl(STDOUT_FILENO, TIOCGWINSZ, &ws) == 0 || ioctl(STDIN_FILENO, TIOCGWINSZ, &ws) == 0) && ws.ws_col > 0 && ws.ws_row > 0) {
        cols = ws.ws_col; rows = ws.ws_row;
    } else {
        const char *c = getenv("COLUMNS"), *l = getenv("LINES");
        if (c && *c) cols = (unsigned)strtoul(c, NULL, 10);
        if (l && *l) rows = (unsigned)strtoul(l, NULL, 10);
    }
    return (int64_t)(((uint64_t)(cols ? cols : 120u) << 32) | (uint64_t)(rows ? rows : 36u));
}

int32_t bc_term_was_resized(void) { sig_atomic_t v = g_resized; g_resized = 0; return v ? 1 : 0; }

int64_t bc_term_read_input(uint8_t *out, size_t cap, int32_t timeout_ms) {
    if (g_got_winch) { g_got_winch = 0; return -2; }
    if (!cap) return 0;
    if (!out) return -1;
    struct pollfd pfd = {.fd = STDIN_FILENO, .events = POLLIN};
    int pr = poll(&pfd, 1, timeout_ms < 0 ? -1 : timeout_ms);
    if (pr < 0) { if (errno == EINTR || g_got_winch || g_resized) { g_got_winch = 0; return -2; } return -1; }
    if (g_got_winch || g_resized) { g_got_winch = 0; return -2; }
    if (pr == 0) return 0;
    if (pfd.revents & (POLLERR | POLLNVAL)) return -1;
    ssize_t r = read(STDIN_FILENO, out, cap);
    if (r < 0) {
        if (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK) {
            if (g_got_winch || g_resized) { g_got_winch = 0; return -2; }
            return 0;
        }
        return -1;
    }
    return r == 0 ? -1 : (int64_t)r;
}

int64_t bc_term_write_out(const uint8_t *data, size_t n) { return bc_write_all(STDOUT_FILENO, data, n); }
int64_t bc_term_write_err(const uint8_t *data, size_t n) { return bc_write_all(STDERR_FILENO, data, n); }
