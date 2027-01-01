#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L

#include "lazycamp_host.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#ifdef __COSMOPOLITAN__
#include <cosmo.h>
extern int __argc;
extern char **__argv;
#endif
extern char **environ;

#ifndef PATH_MAX
#define PATH_MAX 4096
#endif
#define BC_IO_MAX (32u * 1024u * 1024u)

static int g_argc;
static char **g_argv;
static char *g_cmdline;
static char **g_cmd_argv;

static int64_t bc_fill(const void *src, size_t n, uint8_t *out, size_t cap) {
    if (n > (size_t)INT64_MAX) return -1;
    if (n > cap) return -(int64_t)n;
    if (n > 0) { if (!out) return -1; memcpy(out, src, n); }
    return (int64_t)n;
}

static char *bc_dup_slice(const uint8_t *p, size_t n) {
    if (n > PATH_MAX || (n > 0 && !p)) return NULL;
    char *s = (char *)malloc(n + 1);
    if (!s) return NULL;
    if (n) memcpy(s, p, n);
    s[n] = '\0';
    return s;
}

static const char *bc_os_name(void) {
#ifdef __COSMOPOLITAN__
    if (IsLinux()) return "linux";
    if (IsXnu()) return "macos";
    if (IsWindows()) return "windows";
    if (IsFreebsd()) return "freebsd";
    if (IsOpenbsd()) return "openbsd";
    if (IsNetbsd()) return "netbsd";
    return "linux";
#elif defined(__APPLE__)
    return "macos";
#elif defined(_WIN32)
    return "windows";
#elif defined(__FreeBSD__)
    return "freebsd";
#else
    return "linux";
#endif
}

static const char *bc_arch_name(void) {
#if defined(__aarch64__) || defined(_M_ARM64)
    return "aarch64";
#else
    return "x86_64";
#endif
}

static bool bc_on_linux(void) {
#ifdef __COSMOPOLITAN__
    return IsLinux();
#elif defined(__linux__)
    return true;
#else
    return false;
#endif
}
static bool bc_on_macos(void) {
#ifdef __COSMOPOLITAN__
    return IsXnu();
#elif defined(__APPLE__)
    return true;
#else
    return false;
#endif
}
static bool bc_on_windows(void) {
#ifdef __COSMOPOLITAN__
    return IsWindows();
#elif defined(_WIN32)
    return true;
#else
    return false;
#endif
}

static const char *bc_home(void) {
    const char *h = getenv("HOME");
    if (h && h[0]) return h;
    h = getenv("USERPROFILE");
    return (h && h[0]) ? h : "/tmp";
}

static size_t bc_read_fd_cap(int fd, char *buf, size_t cap) {
    size_t n = 0;
    while (n + 1 < cap) {
        ssize_t r = read(fd, buf + n, cap - 1 - n);
        if (r < 0) { if (errno == EINTR) continue; break; }
        if (r == 0) break;
        n += (size_t)r;
    }
    buf[n] = '\0';
    return n;
}

static void bc_os_rel_val(const char *text, const char *key, char *out, size_t cap) {
    out[0] = '\0';
    size_t kl = strlen(key);
    for (const char *p = text; *p;) {
        const char *nl = strchr(p, '\n');
        size_t ll = nl ? (size_t)(nl - p) : strlen(p);
        if (ll > kl && strncmp(p, key, kl) == 0 && p[kl] == '=') {
            const char *v = p + kl + 1; size_t vl = ll - kl - 1;
            if (vl >= 2 && v[0] == '"' && v[vl - 1] == '"') { v++; vl -= 2; }
            if (vl >= cap) vl = cap - 1;
            memcpy(out, v, vl); out[vl] = '\0';
            return;
        }
        if (!nl) break;
        p = nl + 1;
    }
}

static bool bc_detect_omarchy(char *distro, size_t cap) {
    bool om = false; distro[0] = '\0';
    int fd = open("/etc/os-release", O_RDONLY);
    if (fd >= 0) {
        char rel[4096], id[128], name[128], pretty[256];
        if (bc_read_fd_cap(fd, rel, sizeof rel) > 0) {
            bc_os_rel_val(rel, "ID", id, sizeof id);
            bc_os_rel_val(rel, "NAME", name, sizeof name);
            bc_os_rel_val(rel, "PRETTY_NAME", pretty, sizeof pretty);
            if (strcmp(id, "omarchy") == 0 || strcmp(name, "Omarchy") == 0) om = true;
            const char *d = pretty[0] ? pretty : (name[0] ? name : id);
            if (d[0]) snprintf(distro, cap, "%s", d);
        }
        close(fd);
    }
    const char *st = getenv("XDG_STATE_HOME"), *home = getenv("HOME");
    char p[PATH_MAX];
    if (!om && st && st[0]) { snprintf(p, sizeof p, "%s/omarchy/current/theme/colors.toml", st); om = access(p, R_OK) == 0; }
    if (!om && home && home[0]) { snprintf(p, sizeof p, "%s/.local/state/omarchy/current/theme/colors.toml", home); om = access(p, R_OK) == 0; }
    if (!distro[0]) snprintf(distro, cap, "%s", bc_os_name());
    return om;
}

static void bc_append(char **dst, size_t *len, size_t *cap, const char *s, bool esc) {
    if (!s) s = "";
    for (const unsigned char *p = (const unsigned char *)s; *p; p++) {
        char tmp[8]; size_t n = 1; unsigned char c = *p;
        if (!esc) { tmp[0] = (char)c; }
        else if (c == '"' || c == '\\') { tmp[0] = '\\'; tmp[1] = (char)c; n = 2; }
        else if (c == '\n') { tmp[0] = '\\'; tmp[1] = 'n'; n = 2; }
        else if (c == '\r') { tmp[0] = '\\'; tmp[1] = 'r'; n = 2; }
        else if (c == '\t') { tmp[0] = '\\'; tmp[1] = 't'; n = 2; }
        else if (c < 0x20) { snprintf(tmp, sizeof tmp, "\\u%04x", c); n = 6; }
        else { tmp[0] = (char)c; }
        if (*len + n + 1 > *cap) {
            size_t nc = *cap ? *cap * 2 : 512;
            while (*len + n + 1 > nc) nc *= 2;
            char *nd = (char *)realloc(*dst, nc);
            if (!nd) return;
            *dst = nd; *cap = nc;
        }
        memcpy(*dst + *len, tmp, n);
        *len += n; (*dst)[*len] = '\0';
    }
}

__attribute__((constructor))
static void bc_capture_args(int argc, char **argv) { if (argc > 0 && argv) { g_argc = argc; g_argv = argv; } }

static void bc_ensure_args(void) {
    if (g_argv && g_argc > 0) return;
#ifdef __COSMOPOLITAN__
    if (__argv && __argc > 0) { g_argc = __argc; g_argv = __argv; return; }
#endif
    if (!bc_on_linux() || g_cmd_argv) return;
    int fd = open("/proc/self/cmdline", O_RDONLY);
    if (fd < 0) return;
    size_t cap = 4096, n = 0; char *buf = (char *)malloc(cap);
    if (!buf) { close(fd); return; }
    for (;;) {
        if (n + 1 >= cap) { char *nb = (char *)realloc(buf, cap *= 2); if (!nb) { free(buf); close(fd); return; } buf = nb; }
        ssize_t r = read(fd, buf + n, cap - 1 - n);
        if (r < 0) { if (errno == EINTR) continue; free(buf); close(fd); return; }
        if (r == 0) break;
        n += (size_t)r;
    }
    close(fd);
    if (!n) { free(buf); return; }
    buf[n] = '\0';
    int ac = 0;
    for (size_t i = 0; i < n; i++) if (buf[i] == '\0') ac++;
    if (buf[n - 1] != '\0') { ac++; n++; }
    char **av = (char **)calloc((size_t)ac + 1, sizeof(char *));
    if (!av) { free(buf); return; }
    int ai = 0; size_t st = 0;
    for (size_t i = 0; i < n && ai < ac; i++) if (buf[i] == '\0') { av[ai++] = buf + st; st = i + 1; }
    g_cmdline = buf; g_cmd_argv = av; g_argc = ai; g_argv = av;
}

int64_t bc_host_platform_info(uint8_t *out, size_t out_cap) {
    char distro[256], cfg[PATH_MAX], cache[PATH_MAX];
    bool om = bc_detect_omarchy(distro, sizeof distro);
    const char *home = bc_home(), *xc = getenv("XDG_CONFIG_HOME"), *xk = getenv("XDG_CACHE_HOME");
    snprintf(cfg, sizeof cfg, xc && xc[0] ? "%s/lazycamp" : "%s/.config/lazycamp", xc && xc[0] ? xc : home);
    snprintf(cache, sizeof cache, xk && xk[0] ? "%s/lazycamp" : "%s/.cache/lazycamp", xk && xk[0] ? xk : home);
#ifdef __COSMOPOLITAN__
    const char *cosmo_s = "true";
#else
    const char *cosmo_s = "false";
#endif
    char *j = NULL; size_t len = 0, cap = 0;
    bc_append(&j, &len, &cap, "{\"os\":\"", false); bc_append(&j, &len, &cap, bc_os_name(), true);
    bc_append(&j, &len, &cap, "\",\"arch\":\"", false); bc_append(&j, &len, &cap, bc_arch_name(), true);
    bc_append(&j, &len, &cap, "\",\"cosmopolitan\":", false); bc_append(&j, &len, &cap, cosmo_s, false);
    bc_append(&j, &len, &cap, ",\"omarchy\":", false); bc_append(&j, &len, &cap, om ? "true" : "false", false);
    bc_append(&j, &len, &cap, ",\"distro\":\"", false); bc_append(&j, &len, &cap, distro, true);
    bc_append(&j, &len, &cap, "\",\"home\":\"", false); bc_append(&j, &len, &cap, home, true);
    bc_append(&j, &len, &cap, "\",\"config_dir\":\"", false); bc_append(&j, &len, &cap, cfg, true);
    bc_append(&j, &len, &cap, "\",\"cache_dir\":\"", false); bc_append(&j, &len, &cap, cache, true);
    bc_append(&j, &len, &cap, "\",\"zip_assets\":", false); bc_append(&j, &len, &cap, access("/zip/cacert.pem", R_OK) == 0 ? "true}" : "false}", false);
    if (!j) return -1;
    int64_t rc = bc_fill(j, len, out, out_cap);
    free(j);
    return rc;
}

int64_t bc_host_get_env(const uint8_t *name, size_t len, uint8_t *out, size_t cap) {
    char *k = bc_dup_slice(name, len); if (!k) return -1;
    const char *v = getenv(k); free(k);
    return v ? bc_fill(v, strlen(v), out, cap) : -1;
}

int64_t bc_host_get_args(uint8_t *out, size_t cap) {
    bc_ensure_args();
    size_t need = 0;
    for (int i = 1; i < g_argc; i++) need += strlen(g_argv[i] ? g_argv[i] : "") + 1;
    if (need > cap) return -(int64_t)need;
    if (!need) return 0;
    if (!out) return -1;
    size_t off = 0;
    for (int i = 1; i < g_argc; i++) {
        const char *a = g_argv[i] ? g_argv[i] : "";
        size_t n = strlen(a); memcpy(out + off, a, n); off += n; out[off++] = 0;
    }
    return (int64_t)off;
}

int64_t bc_host_wall_ms(void) {
    struct timespec ts;
    return clock_gettime(CLOCK_REALTIME, &ts) == 0 ? (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000 : -1;
}
int64_t bc_host_mono_ms(void) {
    struct timespec ts;
    return clock_gettime(CLOCK_MONOTONIC, &ts) == 0 ? (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000 : -1;
}
int64_t bc_host_utc_offset_s(int64_t epoch_s) {
    static bool loaded; if (!loaded) { tzset(); loaded = true; }
    time_t at = (time_t)epoch_s; struct tm local;
    return localtime_r(&at, &local) ? (int64_t)local.tm_gmtoff : 0;
}
void bc_host_sleep_ms(int64_t ms) {
    if (ms <= 0) return;
    struct timespec ts = {.tv_sec = (time_t)(ms / 1000), .tv_nsec = (long)((ms % 1000) * 1000000)};
    while (nanosleep(&ts, &ts) != 0 && errno == EINTR) {}
}

void bc_host_log(const uint8_t *msg, size_t len) {
    const char *path = getenv("LAZYCAMP_LOG");
    if (!path || !path[0] || !msg || len == 0) return;
    int fd = open(path, O_WRONLY | O_CREAT | O_APPEND, 0600);
    if (fd < 0) return;
    char hdr[48];
    int hn = snprintf(hdr, sizeof hdr, "[%lld] ", (long long)bc_host_wall_ms());
    if (hn > 0) { ssize_t _w1 = write(fd, hdr, (size_t)hn); (void)_w1; }
    ssize_t _w2 = write(fd, msg, len); (void)_w2;
    if (msg[len - 1] != '\n') { ssize_t _w3 = write(fd, "\n", 1); (void)_w3; }
    close(fd);
}

int64_t bc_fs_read_file(const uint8_t *path, size_t len, uint8_t *out, size_t cap) {
    char *p = bc_dup_slice(path, len); if (!p) return -1;
    int fd = open(p, O_RDONLY);
#ifndef __COSMOPOLITAN__
    if (fd < 0 && strncmp(p, "/zip/", 5) == 0) {
        char alt[PATH_MAX];
        snprintf(alt, sizeof alt, ".toolchain/%s", p + 5); fd = open(alt, O_RDONLY);
        if (fd < 0) { snprintf(alt, sizeof alt, "./%s", p + 5); fd = open(alt, O_RDONLY); }
    }
#endif
    free(p);
    if (fd < 0) return -1;
    size_t bcap = 4096, n = 0; uint8_t *buf = (uint8_t *)malloc(bcap);
    if (!buf) { close(fd); return -1; }
    for (;;) {
        if (n == bcap) {
            if (bcap >= BC_IO_MAX) { free(buf); close(fd); return -1; }
            bcap = bcap * 2 > BC_IO_MAX ? BC_IO_MAX : bcap * 2;
            uint8_t *nb = (uint8_t *)realloc(buf, bcap);
            if (!nb) { free(buf); close(fd); return -1; }
            buf = nb;
        }
        ssize_t r = read(fd, buf + n, bcap - n);
        if (r < 0) { if (errno == EINTR) continue; free(buf); close(fd); return -1; }
        if (r == 0) break;
        n += (size_t)r;
    }
    close(fd);
    int64_t rc = bc_fill(buf, n, out, cap);
    free(buf);
    return rc;
}

int32_t bc_fs_write_file(const uint8_t *path, size_t len, const uint8_t *data, size_t dlen, int32_t mode) {
    char *p = bc_dup_slice(path, len); if (!p) return -1;
    mode_t fm = (mode_t)(mode & 0777); if (!fm) fm = 0644;
    mode_t dm = (fm & 0077) == 0 ? 0700 : 0755;
    for (char *s = p + 1; *s; s++) if (*s == '/') { *s = '\0'; mkdir(p, dm); *s = '/'; }
    char tmp[PATH_MAX + 32]; snprintf(tmp, sizeof tmp, "%s.tmp.%d", p, (int)getpid());
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, fm);
    if (fd < 0) { free(p); return -1; }
    size_t off = 0; int rc = 0;
    while (off < dlen) {
        ssize_t w = write(fd, data + off, dlen - off);
        if (w < 0) { if (errno == EINTR) continue; rc = -1; break; }
        off += (size_t)w;
    }
    if (rc == 0 && fsync(fd) != 0) rc = -1;
    if (close(fd) != 0) rc = -1;
    if (rc == 0 && rename(tmp, p) != 0) rc = -1;
    if (rc == 0) (void)chmod(p, fm); else unlink(tmp);
    free(p);
    return rc;
}

int32_t bc_fs_delete_file(const uint8_t *path, size_t len) {
    char *p = bc_dup_slice(path, len); if (!p) return -1;
    int rc = unlink(p); free(p);
    return rc == 0 ? 0 : -1;
}

int64_t bc_fs_file_mtime(const uint8_t *path, size_t len) {
    char *p = bc_dup_slice(path, len); if (!p) return -1;
    struct stat st; int rc = stat(p, &st); free(p);
    return rc == 0 ? (int64_t)st.st_mtime : -1;
}

static bool bc_has_scheme(const char *u, const char *p) {
    for (; *p; u++, p++) {
        char c = (*u >= 'A' && *u <= 'Z') ? (char)(*u + 32) : *u;
        if (c != *p) return false;
    }
    return true;
}

static pid_t g_open_pids[8];

static int bc_try_open(char *const av[]) {
    for (int i = 0; i < 8; i++)
        if (g_open_pids[i] > 0 && waitpid(g_open_pids[i], NULL, WNOHANG) != 0) g_open_pids[i] = 0;
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 1, "/dev/null", O_WRONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    posix_spawnattr_t attr; posix_spawnattr_init(&attr);
#ifdef POSIX_SPAWN_SETSID
    posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETSID);
#endif
    pid_t pid = 0; int rc = posix_spawnp(&pid, av[0], &fa, &attr, av, environ);
    posix_spawnattr_destroy(&attr); posix_spawn_file_actions_destroy(&fa);
    if (rc != 0 || pid <= 0) return -1;
    for (int i = 0; i < 25; i++) {
        int st = 0; pid_t w = waitpid(pid, &st, WNOHANG);
        if (w == pid) return (WIFEXITED(st) && WEXITSTATUS(st) == 0) ? 0 : -1;
        if (w < 0 && errno != EINTR) return -1;
        bc_host_sleep_ms(10);
    }
    for (int i = 0; i < 8; i++) if (g_open_pids[i] <= 0) { g_open_pids[i] = pid; break; }
    return 0;
}

int32_t bc_os_open_url(const uint8_t *url, size_t len) {
    char *u = bc_dup_slice(url, len); if (!u) return -1;
    bool web = bc_has_scheme(u, "http://") || bc_has_scheme(u, "https://");
    if (!web && !bc_has_scheme(u, "mailto:")) { free(u); return -1; }
    int rc = -1;
    if (bc_on_macos()) {
        char *av[] = {"open", u, NULL}; rc = bc_try_open(av);
    } else if (bc_on_windows()) {
        // No shell. A space or quote could still split into extra browser arguments, and a valid URL has neither.
        char *av[] = {"rundll32.exe", "url.dll,FileProtocolHandler", u, NULL};
        if (!strpbrk(u, " \"\t\r\n")) rc = bc_try_open(av);
    } else {
        char *av[] = {"xdg-open", u, NULL}; rc = bc_try_open(av);
        if (rc != 0 && web) {
            char *av2[] = {"omarchy-launch-browser", u, NULL}; rc = bc_try_open(av2);
        }
    }
    free(u);
    return rc;
}

int32_t bc_os_run_editor(const uint8_t *path, size_t len) {
    char *p = bc_dup_slice(path, len); if (!p) return -1;
    const char *ed = getenv("VISUAL");
    if (!ed || !ed[0]) ed = getenv("EDITOR");
    while (ed && (*ed == ' ' || *ed == '\t')) ed++;
    if (!ed || !ed[0]) ed = bc_on_windows() ? "notepad.exe" : "vi";

    struct stat st_before = {0};
    bool have_before = false;
    struct timespec now_ts = {0};
    if (clock_gettime(CLOCK_REALTIME, &now_ts) == 0 && now_ts.tv_sec > 2) {
        struct timespec back[2] = {
            {.tv_sec = now_ts.tv_sec - 2, .tv_nsec = 0},
            {.tv_sec = now_ts.tv_sec - 2, .tv_nsec = 0},
        };
        (void)utimensat(AT_FDCWD, p, back, 0);
    }
    if (stat(p, &st_before) == 0) have_before = true;

    struct sigaction ign = {0}, old_int = {0}, old_quit = {0};
    ign.sa_handler = SIG_IGN; sigemptyset(&ign.sa_mask);
    sigaction(SIGINT, &ign, &old_int);
    sigaction(SIGQUIT, &ign, &old_quit);

    posix_spawnattr_t attr; posix_spawnattr_init(&attr);
#ifdef POSIX_SPAWN_SETSIGDEF
    sigset_t defset; sigemptyset(&defset);
    sigaddset(&defset, SIGINT); sigaddset(&defset, SIGQUIT);
    sigaddset(&defset, SIGTERM); sigaddset(&defset, SIGHUP);
    posix_spawnattr_setsigdefault(&attr, &defset);
    posix_spawnattr_setflags(&attr, POSIX_SPAWN_SETSIGDEF);
#endif

    pid_t pid = -1; int rc = -1;
    if (bc_on_windows()) {
        size_t clen = strlen(ed) + strlen(p) + 16;
        char *cmd = (char *)malloc(clen);
        if (cmd) {
            snprintf(cmd, clen, "%s \"%s\"", ed, p);
            char *av[] = {"cmd.exe", "/c", cmd, NULL};
            rc = posix_spawnp(&pid, av[0], NULL, &attr, av, environ);
            free(cmd);
        }
    } else {
        size_t clen = strlen(ed) + 16;
        char *cmd = (char *)malloc(clen);
        if (cmd) {
            snprintf(cmd, clen, "%s \"$1\"", ed);
            char *av[] = {"/bin/sh", "-c", cmd, "lazycamp-editor", p, NULL};
            rc = posix_spawn(&pid, av[0], NULL, &attr, av, environ);
            if (rc != 0) rc = posix_spawnp(&pid, "sh", NULL, &attr, av, environ);
            free(cmd);
        }
    }
    posix_spawnattr_destroy(&attr);

    int ret = -1;
    if (rc == 0 && pid > 0) {
        int st = 0;
        while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
        if (WIFEXITED(st)) {
            int code = WEXITSTATUS(st);
            if (code == 0 && have_before) {
                struct stat st_after = {0};
#if defined(__APPLE__) && !defined(__COSMOPOLITAN__)
                bool same_mtime = stat(p, &st_after) == 0 &&
                    st_after.st_mtimespec.tv_sec == st_before.st_mtimespec.tv_sec &&
                    st_after.st_mtimespec.tv_nsec == st_before.st_mtimespec.tv_nsec;
#else
                bool same_mtime = stat(p, &st_after) == 0 &&
                    st_after.st_mtim.tv_sec == st_before.st_mtim.tv_sec &&
                    st_after.st_mtim.tv_nsec == st_before.st_mtim.tv_nsec;
#endif
                ret = same_mtime ? 256 : 0;
            } else {
                ret = code;
            }
        } else {
            ret = -1;
        }
    }

    sigaction(SIGINT, &old_int, NULL);
    sigaction(SIGQUIT, &old_quit, NULL);
    free(p);
    return ret;
}

static bool bc_spawn_stdout(const char *prog, char *const argv[], bool use_path, char *out, size_t cap) {
    int pfd[2]; if (pipe(pfd) != 0) return false;
    posix_spawn_file_actions_t fa; posix_spawn_file_actions_init(&fa);
    posix_spawn_file_actions_addclose(&fa, pfd[0]);
    posix_spawn_file_actions_adddup2(&fa, pfd[1], 1);
    posix_spawn_file_actions_addclose(&fa, pfd[1]);
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    posix_spawn_file_actions_addopen(&fa, 2, "/dev/null", O_WRONLY, 0);
    pid_t pid = -1;
    int rc = use_path ? posix_spawnp(&pid, prog, &fa, NULL, argv, environ)
                      : posix_spawn(&pid, prog, &fa, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&fa); close(pfd[1]);
    if (rc != 0 || pid <= 0) { close(pfd[0]); return false; }
    size_t n = 0; int64_t end = bc_host_mono_ms() + 5000;
    while (n + 1 < cap) {
        int64_t rem = end - bc_host_mono_ms();
        if (rem <= 0) { kill(pid, SIGKILL); break; }
        struct pollfd p = {.fd = pfd[0], .events = POLLIN};
        int pr = poll(&p, 1, (int)(rem > 500 ? 500 : rem));
        if (pr == 0) continue;
        if (pr < 0) { if (errno == EINTR) continue; break; }
        ssize_t r = read(pfd[0], out + n, cap - 1 - n);
        if (r < 0 && errno == EINTR) continue;
        if (r <= 0) break;
        n += (size_t)r;
    }
    close(pfd[0]);
    int st = 0; while (waitpid(pid, &st, 0) < 0 && errno == EINTR) {}
    if (!WIFEXITED(st) || WEXITSTATUS(st) != 0) return false;
    while (n > 0 && (out[n - 1] == '\n' || out[n - 1] == '\r' || out[n - 1] == ' ' || out[n - 1] == '\t')) n--;
    out[n] = '\0';
    return n > 0;
}

static bool bc_extract_token(const char *json, char *out, size_t cap) {
    const char *p = strstr(json, "\"access_token\"");
    if (!p) return false;
    p = strchr(p + 14, ':'); if (!p) return false;
    while (*++p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') {}
    if (*p != '"') return false;
    size_t n = 0;
    for (p++; *p && *p != '"' && n + 1 < cap; p++) { if (*p == '\\' && p[1]) p++; out[n++] = *p; }
    out[n] = '\0';
    return n > 0;
}

int64_t bc_os_basecamp_cli_token(uint8_t *out, size_t cap) {
    const char *env = getenv("BASECAMP_TOKEN");
    if (env && env[0]) return bc_fill(env, strlen(env), out, cap);
    const char *home = bc_home();
    char path[PATH_MAX], buf[8192], tok[4096];
    char *av[] = {"basecamp", "auth", "token", NULL};
    if (bc_spawn_stdout("basecamp", av, true, tok, sizeof tok)) return bc_fill(tok, strlen(tok), out, cap);
    const char *cands[] = {
        "%s/.local/share/mise/shims/basecamp",
        "%s/.local/share/mise/installs/basecamp/latest/basecamp",
        "%s/.local/bin/basecamp",
        "/opt/homebrew/bin/basecamp",
        "/usr/local/bin/basecamp",
        NULL
    };
    for (int i = 0; cands[i]; i++) {
        char exe[PATH_MAX];
        if (cands[i][0] == '/') snprintf(exe, sizeof exe, "%s", cands[i]);
        else snprintf(exe, sizeof exe, cands[i], home);
        if (access(exe, X_OK) == 0) {
            char *av2[] = {exe, "auth", "token", NULL};
            if (bc_spawn_stdout(exe, av2, false, tok, sizeof tok)) return bc_fill(tok, strlen(tok), out, cap);
        }
    }
    // Only the CLI can refresh an expired token, so its file is the last resort.
    snprintf(path, sizeof path, "%s/.config/basecamp/credentials.json", home);
    int fd = open(path, O_RDONLY);
    if (fd >= 0) {
        size_t n = bc_read_fd_cap(fd, buf, sizeof buf); close(fd);
        if (n > 0 && bc_extract_token(buf, tok, sizeof tok)) return bc_fill(tok, strlen(tok), out, cap);
    }
    return -1;
}
