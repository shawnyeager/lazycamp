#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L

#include "lazycamp_host.h"

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/tcp.h>
#include <poll.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

#include <mbedtls/ctr_drbg.h>
#include <mbedtls/entropy.h>
#include <mbedtls/error.h>
#include <mbedtls/net_sockets.h>
#include <mbedtls/ssl.h>
#include <mbedtls/x509_crt.h>
#include <psa/crypto.h>

#define BC_HTTP_MAX    (32u * 1024u * 1024u)
#define BC_TOO_LARGE   "file is over the 32 MB limit"
#define BC_HDR_MAX     64
#define BC_URL_MAX     4096
#define BC_PATH_MAX    4096
#define BC_CACHE_SLOTS 8
#define BC_POOL_MAX    8
#define BC_POOL_TTL_MS 30000
#define BC_DNS_MAX     8
#define BC_DNS_TTL_MS  60000

typedef struct {
    char *method, *url, *body;
    size_t body_len;
    int timeout_ms, hdr_n;
    bool follow_redirects, insecure;
    char *hdr_k[BC_HDR_MAX], *hdr_v[BC_HDR_MAX];
} bc_req;

typedef struct { char *data; size_t len, cap; } bc_buf;
typedef struct { int status; char *hdrs, *body, *err; size_t hlen, blen, elen; } bc_resp;
typedef struct { bool https; char host[256], port[16], path[BC_URL_MAX], origin[320]; int port_num; } bc_url;
typedef struct { uint8_t *data; size_t len; uint64_t hash; bool valid; } bc_slot;
typedef struct { int status; bool chunked, reuse; long long content_len; size_t body_off; } bc_head;

typedef enum { BC_BODY_SIZE, BC_BODY_DATA, BC_BODY_DATA_END, BC_BODY_TRAILER } bc_body_state;
typedef struct {
    int fd;
    int64_t bytes, left;
    bool chunked, to_close, done;
    bc_body_state state;
    char line[32];
    size_t line_len;
} bc_sink;

typedef struct {
    bool https, insecure;
    char host[256];
    int port_num, fd;
    mbedtls_ssl_context ssl;
    mbedtls_ssl_config conf;
    int64_t idle_since_ms;
} bc_conn;

typedef struct {
    char host[256], port[16];
    struct sockaddr_storage addr;
    socklen_t addrlen;
    int family, socktype, protocol;
    int64_t expires_ms;
    bool valid;
} bc_dns_entry;

static pthread_mutex_t g_tls_mu = PTHREAD_MUTEX_INITIALIZER;
static bool g_psa_ready, g_tls_ready, g_ca_loaded;
static mbedtls_entropy_context g_entropy;
static mbedtls_ctr_drbg_context g_ctr_drbg;
static mbedtls_x509_crt g_ca;

static pthread_mutex_t g_pool_mu = PTHREAD_MUTEX_INITIALIZER;
static bc_conn *g_pool[BC_POOL_MAX];

static pthread_mutex_t g_dns_mu = PTHREAD_MUTEX_INITIALIZER;
static bc_dns_entry g_dns[BC_DNS_MAX];
static int g_dns_next;

static pthread_mutex_t g_part_mu = PTHREAD_MUTEX_INITIALIZER;
static char g_part[BC_PATH_MAX];
static _Atomic int64_t g_download_bytes;

static pthread_mutex_t g_cache_mu = PTHREAD_MUTEX_INITIALIZER;
static bc_slot g_slots[BC_CACHE_SLOTS];
static int g_slot_next;

static uint64_t bc_hash(const uint8_t *p, size_t n) {
    uint64_t h = 14695981039346656037ull;
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 1099511628211ull; }
    return h;
}

static char *bc_dup(const void *s, size_t n) {
    char *o = (char *)malloc(n + 1);
    if (!o) return NULL;
    if (n) memcpy(o, s, n);
    o[n] = '\0';
    return o;
}

static int bc_buf_add(bc_buf *b, const void *p, size_t n) {
    if (!n) return 0;
    size_t need = b->len + n + 1;
    if (need > b->cap) {
        size_t nc = b->cap ? b->cap : 4096;
        while (nc < need) nc = (nc > BC_HTTP_MAX / 2) ? need : nc * 2;
        if (nc > BC_HTTP_MAX + 65536) return -1;
        char *nd = (char *)realloc(b->data, nc);
        if (!nd) return -1;
        b->data = nd; b->cap = nc;
    }
    memcpy(b->data + b->len, p, n);
    b->len += n; b->data[b->len] = '\0';
    return 0;
}
static int bc_buf_str(bc_buf *b, const char *s) { return bc_buf_add(b, s, strlen(s)); }
static void bc_buf_free(bc_buf *b) { free(b->data); *b = (bc_buf){0}; }

static void bc_req_free(bc_req *r) {
    free(r->method); free(r->url); free(r->body);
    for (int i = 0; i < r->hdr_n; i++) { free(r->hdr_k[i]); free(r->hdr_v[i]); }
    *r = (bc_req){0};
}
static void bc_resp_free(bc_resp *r) { free(r->hdrs); free(r->body); free(r->err); *r = (bc_resp){0}; }

static int bc_set_err(bc_resp *r, const char *msg) {
    bc_resp_free(r);
    r->err = bc_dup(msg, strlen(msg)); r->elen = r->err ? strlen(r->err) : 0;
    r->hdrs = bc_dup("{}", 2); r->hlen = 2;
    return 0;
}

static void bc_lower(char *s) { for (; *s; s++) if (*s >= 'A' && *s <= 'Z') *s += 'a' - 'A'; }

static bool bc_memcasestr(const char *hay, size_t hlen, const char *needle) {
    size_t nlen = strlen(needle);
    if (!nlen || nlen > hlen) return false;
    for (size_t i = 0; i + nlen <= hlen; i++) {
        if (strncasecmp(hay + i, needle, nlen) == 0) return true;
    }
    return false;
}

// Binary request decoder: [u32 timeout][u8 flags][u32 mlen][m][u32 ulen][u][u32 nh][k,v...][u32 blen][body]
static bool bc_rd_u32(const uint8_t **p, const uint8_t *end, uint32_t *out) {
    if ((size_t)(end - *p) < 4) return false;
    const uint8_t *q = *p;
    *out = (uint32_t)q[0] | ((uint32_t)q[1] << 8) | ((uint32_t)q[2] << 16) | ((uint32_t)q[3] << 24);
    *p += 4;
    return true;
}
static char *bc_rd_str(const uint8_t **p, const uint8_t *end, size_t *len_out) {
    uint32_t n = 0;
    if (!bc_rd_u32(p, end, &n) || (size_t)(end - *p) < n) return NULL;
    char *s = bc_dup(*p, n);
    *p += n;
    if (len_out) *len_out = n;
    return s;
}
static int bc_parse_req(const uint8_t *buf, size_t len, bc_req *r) {
    *r = (bc_req){0};
    const uint8_t *p = buf, *end = buf + len;
    uint32_t tms = 15000, nh = 0;
    if (!bc_rd_u32(&p, end, &tms) || p >= end) return -1;
    uint8_t flags = *p++;
    r->timeout_ms = (int)(tms ? tms : 15000);
    r->follow_redirects = (flags & 1u) != 0;
    r->insecure = (flags & 2u) != 0;
    r->method = bc_rd_str(&p, end, NULL);
    r->url = bc_rd_str(&p, end, NULL);
    if (!r->method || !r->url || !bc_rd_u32(&p, end, &nh) || nh > BC_HDR_MAX) goto fail;
    for (uint32_t i = 0; i < nh; i++) {
        r->hdr_k[i] = bc_rd_str(&p, end, NULL);
        r->hdr_v[i] = bc_rd_str(&p, end, NULL);
        if (!r->hdr_k[i] || !r->hdr_v[i]) { r->hdr_n = (int)i + 1; goto fail; }
        r->hdr_n = (int)i + 1;
    }
    r->body = bc_rd_str(&p, end, &r->body_len);
    if (!r->body) goto fail;
    return 0;
fail:
    bc_req_free(r);
    return -1;
}

static int bc_parse_url(const char *url, bc_url *u) {
    *u = (bc_url){0};
    const char *p = url;
    if (strncmp(p, "https://", 8) == 0) { u->https = true; p += 8; u->port_num = 443; strcpy(u->port, "443"); }
    else if (strncmp(p, "http://", 7) == 0) { p += 7; u->port_num = 80; strcpy(u->port, "80"); }
    else return -1;

    const char *hs = p;
    if (*p == '[') {
        const char *rb = strchr(++p, ']');
        if (!rb || (size_t)(rb - p) == 0 || (size_t)(rb - p) >= sizeof u->host) return -1;
        memcpy(u->host, p, (size_t)(rb - p));
        p = rb + 1;
    } else {
        while (*p && *p != ':' && *p != '/' && *p != '?' && *p != '#') p++;
        if (p == hs || (size_t)(p - hs) >= sizeof u->host) return -1;
        memcpy(u->host, hs, (size_t)(p - hs));
    }
    if (*p == ':') {
        const char *ps = ++p;
        while (*p >= '0' && *p <= '9') p++;
        if (p == ps || (size_t)(p - ps) >= sizeof u->port) return -1;
        memcpy(u->port, ps, (size_t)(p - ps)); u->port[p - ps] = '\0';
        u->port_num = atoi(u->port);
        if (u->port_num <= 0 || u->port_num > 65535) return -1;
    }
    if (*p == '\0' || *p == '#') strcpy(u->path, "/");
    else if (*p == '/' || *p == '?') {
        snprintf(u->path, sizeof u->path, *p == '/' ? "%s" : "/%s", p);
        char *hash = strchr(u->path, '#'); if (hash) *hash = '\0';
    } else return -1;
    snprintf(u->origin, sizeof u->origin, "%s://%s:%d", u->https ? "https" : "http", u->host, u->port_num);
    return 0;
}

static void bc_cat(char *dst, size_t cap, const char *s) {
    size_t cur = strlen(dst), n = strlen(s);
    if (cur + 1 >= cap) return;
    if (n > cap - 1 - cur) n = cap - 1 - cur;
    memcpy(dst + cur, s, n); dst[cur + n] = '\0';
}

static void bc_resolve_redirect(const bc_url *base, const char *loc, char *out, size_t cap) {
    if (!cap) return;
    out[0] = '\0';
    if (strncmp(loc, "http://", 7) == 0 || strncmp(loc, "https://", 8) == 0) { bc_cat(out, cap, loc); return; }
    if (loc[0] == '/' && loc[1] == '/') { bc_cat(out, cap, base->https ? "https:" : "http:"); bc_cat(out, cap, loc); return; }
    bc_cat(out, cap, base->origin);
    if (loc[0] == '/') { bc_cat(out, cap, loc); return; }
    char dir[BC_URL_MAX]; snprintf(dir, sizeof dir, "%s", base->path);
    char *q = strchr(dir, '?'); if (q) *q = '\0';
    char *sl = strrchr(dir, '/'); if (sl) sl[1] = '\0'; else strcpy(dir, "/");
    bc_cat(out, cap, dir); bc_cat(out, cap, loc);
}

static void bc_set_sock_timeouts(int fd, int timeout_ms) {
    struct timeval tv = {.tv_sec = timeout_ms / 1000, .tv_usec = (timeout_ms % 1000) * 1000};
    setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
    setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
}

static int bc_connect_addr(const struct sockaddr *sa, socklen_t salen, int family, int socktype, int protocol, int timeout_ms) {
    int fd = (int)socket(family, socktype, protocol);
    if (fd < 0) return -1;
    int fl = fcntl(fd, F_GETFL, 0);
    if (fl >= 0) fcntl(fd, F_SETFL, fl | O_NONBLOCK);
    int rc = connect(fd, sa, salen);
    if (rc != 0) {
        int err = 0; socklen_t elen = sizeof err;
        struct pollfd pfd = {.fd = fd, .events = POLLOUT};
        if (errno != EINPROGRESS || poll(&pfd, 1, timeout_ms) <= 0 ||
            getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &elen) != 0 || err != 0) {
            close(fd);
            return -1;
        }
    }
    if (fl >= 0) fcntl(fd, F_SETFL, fl & ~O_NONBLOCK);
    int one = 1;
    setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    bc_set_sock_timeouts(fd, timeout_ms);
    return fd;
}

static int bc_connect_timeout(const char *host, const char *port, int timeout_ms) {
    int64_t now = bc_host_mono_ms();
    bc_dns_entry hit = {0};
    pthread_mutex_lock(&g_dns_mu);
    for (int i = 0; i < BC_DNS_MAX; i++) {
        if (g_dns[i].valid && now < g_dns[i].expires_ms &&
            strcmp(g_dns[i].host, host) == 0 && strcmp(g_dns[i].port, port) == 0) {
            hit = g_dns[i];
            break;
        }
    }
    pthread_mutex_unlock(&g_dns_mu);

    if (hit.valid) {
        int fd = bc_connect_addr((const struct sockaddr *)&hit.addr, hit.addrlen, hit.family, hit.socktype, hit.protocol, timeout_ms);
        if (fd >= 0) return fd;
        pthread_mutex_lock(&g_dns_mu);
        for (int i = 0; i < BC_DNS_MAX; i++) {
            if (g_dns[i].valid && strcmp(g_dns[i].host, host) == 0 && strcmp(g_dns[i].port, port) == 0) g_dns[i].valid = false;
        }
        pthread_mutex_unlock(&g_dns_mu);
    }

    struct addrinfo hints = {.ai_socktype = SOCK_STREAM, .ai_family = AF_UNSPEC}, *res = NULL;
    if (getaddrinfo(host, port, &hints, &res) != 0) return -1;
    int fd = -1;
    for (struct addrinfo *ai = res; ai; ai = ai->ai_next) {
        fd = bc_connect_addr(ai->ai_addr, ai->ai_addrlen, ai->ai_family, ai->ai_socktype, ai->ai_protocol, timeout_ms);
        if (fd >= 0) {
            if (ai->ai_addrlen <= sizeof(struct sockaddr_storage)) {
                pthread_mutex_lock(&g_dns_mu);
                int slot = -1;
                for (int i = 0; i < BC_DNS_MAX; i++) {
                    if (g_dns[i].valid && strcmp(g_dns[i].host, host) == 0 && strcmp(g_dns[i].port, port) == 0) { slot = i; break; }
                    if (!g_dns[i].valid && slot < 0) slot = i;
                }
                if (slot < 0) { slot = g_dns_next; g_dns_next = (g_dns_next + 1) % BC_DNS_MAX; }
                snprintf(g_dns[slot].host, sizeof g_dns[slot].host, "%s", host);
                snprintf(g_dns[slot].port, sizeof g_dns[slot].port, "%s", port);
                memcpy(&g_dns[slot].addr, ai->ai_addr, ai->ai_addrlen);
                g_dns[slot].addrlen = ai->ai_addrlen;
                g_dns[slot].family = ai->ai_family;
                g_dns[slot].socktype = ai->ai_socktype;
                g_dns[slot].protocol = ai->ai_protocol;
                g_dns[slot].expires_ms = bc_host_mono_ms() + BC_DNS_TTL_MS;
                g_dns[slot].valid = true;
                pthread_mutex_unlock(&g_dns_mu);
            }
            break;
        }
    }
    freeaddrinfo(res);
    return fd;
}

// Caller must hold g_tls_mu.
static int bc_tls_init_locked(void) {
    if (g_tls_ready) return 0;
    if (!g_psa_ready) { if (psa_crypto_init() != PSA_SUCCESS) return -1; g_psa_ready = true; }
    mbedtls_entropy_init(&g_entropy);
    mbedtls_ctr_drbg_init(&g_ctr_drbg);
    mbedtls_x509_crt_init(&g_ca);
    const char *pers = "lazycamp-host";
    if (mbedtls_ctr_drbg_seed(&g_ctr_drbg, mbedtls_entropy_func, &g_entropy,
                              (const unsigned char *)pers, strlen(pers)) != 0) return -1;
    const char *paths[] = {
        "/zip/cacert.pem", "/etc/ssl/certs/ca-certificates.crt",
        "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/cert.pem", ".toolchain/cacert.pem", NULL
    };
    for (int i = 0; paths[i]; i++)
        if (mbedtls_x509_crt_parse_file(&g_ca, paths[i]) == 0) { g_ca_loaded = true; break; }
    g_tls_ready = true;
    return 0;
}

static int bc_ssl_send(void *ctx, const unsigned char *buf, size_t len) {
    ssize_t w = send(*(int *)ctx, buf, len, 0);
    if (w < 0) return (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK) ? MBEDTLS_ERR_SSL_WANT_WRITE : MBEDTLS_ERR_NET_SEND_FAILED;
    return (int)w;
}
static int bc_ssl_recv(void *ctx, unsigned char *buf, size_t len) {
    ssize_t r = recv(*(int *)ctx, buf, len, 0);
    if (r < 0) return (errno == EINTR || errno == EAGAIN || errno == EWOULDBLOCK) ? MBEDTLS_ERR_SSL_WANT_READ : MBEDTLS_ERR_NET_RECV_FAILED;
    return (int)r;
}
// Release g_tls_mu across poll() so concurrent HTTPS workers overlap RTT without racing PSA.
static int bc_ssl_recv_timeout(void *ctx, unsigned char *buf, size_t len, uint32_t timeout) {
    struct pollfd pfd = {.fd = *(int *)ctx, .events = POLLIN};
    pthread_mutex_unlock(&g_tls_mu);
    int pr = poll(&pfd, 1, timeout == 0 ? -1 : (int)timeout);
    int err = errno;
    pthread_mutex_lock(&g_tls_mu);
    if (pr == 0) return MBEDTLS_ERR_SSL_TIMEOUT;
    if (pr < 0) return (err == EINTR) ? MBEDTLS_ERR_SSL_WANT_READ : MBEDTLS_ERR_NET_RECV_FAILED;
    return bc_ssl_recv(ctx, buf, len);
}

static int bc_io_write(bc_conn *c, const void *data, size_t len) {
    const unsigned char *p = (const unsigned char *)data;
    size_t off = 0;
    if (!c->https) {
        while (off < len) {
            ssize_t w = send(c->fd, p + off, len - off, 0);
            if (w < 0 && errno == EINTR) continue;
            if (w <= 0) return -1;
            off += (size_t)w;
        }
        return 0;
    }
    pthread_mutex_lock(&g_tls_mu);
    while (off < len) {
        int w = mbedtls_ssl_write(&c->ssl, p + off, len - off);
        if (w == MBEDTLS_ERR_SSL_WANT_READ || w == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
        if (w <= 0) { pthread_mutex_unlock(&g_tls_mu); return -1; }
        off += (size_t)w;
    }
    pthread_mutex_unlock(&g_tls_mu);
    return 0;
}

static int bc_io_read(bc_conn *c, void *data, size_t len) {
    if (!c->https) {
        for (;;) { ssize_t r = recv(c->fd, data, len, 0); if (r < 0 && errno == EINTR) continue; return (int)r; }
    }
    pthread_mutex_lock(&g_tls_mu);
    for (;;) {
        int r = mbedtls_ssl_read(&c->ssl, (unsigned char *)data, len);
        if (r == MBEDTLS_ERR_SSL_WANT_READ || r == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
        pthread_mutex_unlock(&g_tls_mu);
        return (r == MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY) ? 0 : r;
    }
}

static void bc_conn_destroy(bc_conn *c, bool notify) {
    if (!c) return;
    if (c->https) {
        pthread_mutex_lock(&g_tls_mu);
        if (notify) mbedtls_ssl_close_notify(&c->ssl);
        mbedtls_ssl_free(&c->ssl);
        mbedtls_ssl_config_free(&c->conf);
        pthread_mutex_unlock(&g_tls_mu);
    }
    if (c->fd >= 0) close(c->fd);
    free(c);
}

static bool bc_conn_alive(int fd, bool https) {
    struct pollfd pfd = {.fd = fd, .events = POLLIN};
    int pr = poll(&pfd, 1, 0);
    if (pr < 0) return false;
    if (pr == 0) return true;
    if (pfd.revents & (POLLERR | POLLHUP | POLLNVAL)) return false;
    if (pfd.revents & POLLIN) {
        char b;
        ssize_t n = recv(fd, &b, 1, MSG_PEEK | MSG_DONTWAIT);
        if (n <= 0) return false;
        // On TLS 1.3, post-handshake NewSessionTicket records may wait unread; plain HTTP should be quiet.
        return https;
    }
    return true;
}

static bc_conn *bc_pool_take(const bc_url *url, bool insecure, int timeout_ms) {
    int64_t now = bc_host_mono_ms();
    bc_conn *dead[BC_POOL_MAX] = {0};
    int ndead = 0;
    bc_conn *found = NULL;

    pthread_mutex_lock(&g_pool_mu);
    for (int i = 0; i < BC_POOL_MAX; i++) {
        bc_conn *c = g_pool[i];
        if (!c) continue;
        if (now - c->idle_since_ms > BC_POOL_TTL_MS) {
            dead[ndead++] = c;
            g_pool[i] = NULL;
            continue;
        }
        if (!found && c->https == url->https && c->insecure == insecure &&
            c->port_num == url->port_num && strcmp(c->host, url->host) == 0) {
            g_pool[i] = NULL;
            if (bc_conn_alive(c->fd, c->https)) found = c;
            else dead[ndead++] = c;
        }
    }
    pthread_mutex_unlock(&g_pool_mu);

    for (int i = 0; i < ndead; i++) bc_conn_destroy(dead[i], false);
    if (found) {
        bc_set_sock_timeouts(found->fd, timeout_ms);
        if (found->https) {
            pthread_mutex_lock(&g_tls_mu);
            mbedtls_ssl_conf_read_timeout(&found->conf, (uint32_t)timeout_ms);
            pthread_mutex_unlock(&g_tls_mu);
        }
    }
    return found;
}

static void bc_pool_put(bc_conn *c) {
    if (!c) return;
    c->idle_since_ms = bc_host_mono_ms();
    bc_conn *evicted = NULL;

    pthread_mutex_lock(&g_pool_mu);
    int slot = -1, oldest = 0;
    for (int i = 0; i < BC_POOL_MAX; i++) {
        if (!g_pool[i]) { slot = i; break; }
        if (g_pool[i]->idle_since_ms < g_pool[oldest]->idle_since_ms) oldest = i;
    }
    if (slot < 0) { slot = oldest; evicted = g_pool[slot]; }
    g_pool[slot] = c;
    pthread_mutex_unlock(&g_pool_mu);

    if (evicted) bc_conn_destroy(evicted, true);
}

static bc_conn *bc_conn_open(const bc_url *url, bool insecure, int timeout_ms, char *err_buf, size_t err_cap) {
    int fd = bc_connect_timeout(url->host, url->port, timeout_ms);
    if (fd < 0) { snprintf(err_buf, err_cap, "connect failed"); return NULL; }
    bc_conn *c = (bc_conn *)calloc(1, sizeof *c);
    if (!c) { close(fd); snprintf(err_buf, err_cap, "out of memory"); return NULL; }
    c->https = url->https;
    c->insecure = insecure;
    c->port_num = url->port_num;
    c->fd = fd;
    snprintf(c->host, sizeof c->host, "%s", url->host);

    if (url->https) {
        const char *err = NULL;
        char tls_msg[128] = {0};
        pthread_mutex_lock(&g_tls_mu);
        mbedtls_ssl_init(&c->ssl);
        mbedtls_ssl_config_init(&c->conf);
        if (bc_tls_init_locked() != 0) err = "tls init failed";
        else if (mbedtls_ssl_config_defaults(&c->conf, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM, MBEDTLS_SSL_PRESET_DEFAULT) != 0) err = "tls config failed";
        else if (!insecure && !g_ca_loaded) err = "ca certs not found";
        else {
            mbedtls_ssl_conf_rng(&c->conf, mbedtls_ctr_drbg_random, &g_ctr_drbg);
            mbedtls_ssl_conf_read_timeout(&c->conf, (uint32_t)timeout_ms);
            mbedtls_ssl_conf_authmode(&c->conf, insecure ? MBEDTLS_SSL_VERIFY_NONE : MBEDTLS_SSL_VERIFY_REQUIRED);
            if (!insecure) mbedtls_ssl_conf_ca_chain(&c->conf, &g_ca, NULL);
            if (mbedtls_ssl_setup(&c->ssl, &c->conf) != 0 || mbedtls_ssl_set_hostname(&c->ssl, url->host) != 0) err = "tls setup failed";
            else {
                mbedtls_ssl_set_bio(&c->ssl, &c->fd, bc_ssl_send, bc_ssl_recv, bc_ssl_recv_timeout);
                int hs;
                while ((hs = mbedtls_ssl_handshake(&c->ssl)) != 0) {
                    if (hs == MBEDTLS_ERR_SSL_WANT_READ || hs == MBEDTLS_ERR_SSL_WANT_WRITE) continue;
                    mbedtls_strerror(hs, tls_msg, sizeof tls_msg);
                    err = tls_msg[0] ? tls_msg : "tls handshake failed";
                    break;
                }
            }
        }
        if (err) { mbedtls_ssl_free(&c->ssl); mbedtls_ssl_config_free(&c->conf); }
        pthread_mutex_unlock(&g_tls_mu);
        if (err) {
            snprintf(err_buf, err_cap, "%s", err);
            close(c->fd);
            free(c);
            return NULL;
        }
    }
    return c;
}

static int bc_json_esc(bc_buf *b, const char *s, size_t n) {
    if (bc_buf_add(b, "\"", 1) != 0) return -1;
    for (size_t i = 0; i < n; i++) {
        unsigned char c = (unsigned char)s[i];
        char tmp[8];
        if (c == '"' || c == '\\') { tmp[0] = '\\'; tmp[1] = (char)c; if (bc_buf_add(b, tmp, 2) != 0) return -1; }
        else if (c == '\n') { if (bc_buf_add(b, "\\n", 2) != 0) return -1; }
        else if (c == '\r') { if (bc_buf_add(b, "\\r", 2) != 0) return -1; }
        else if (c == '\t') { if (bc_buf_add(b, "\\t", 2) != 0) return -1; }
        else if (c < 0x20) { snprintf(tmp, sizeof tmp, "\\u%04x", c); if (bc_buf_add(b, tmp, 6) != 0) return -1; }
        else { if (bc_buf_add(b, &c, 1) != 0) return -1; }
    }
    return bc_buf_add(b, "\"", 1);
}

static bool bc_chunked_complete(const char *p, size_t n) {
    size_t i = 0;
    for (;;) {
        size_t s = i;
        while (i < n && p[i] != '\r' && p[i] != ';') i++;
        if (i >= n || i == s || i - s >= 32) return false;
        char hex[32]; memcpy(hex, p + s, i - s); hex[i - s] = '\0';
        char *ep = NULL; unsigned long chunk = strtoul(hex, &ep, 16);
        if (ep == hex) return false;
        while (i < n && p[i] != '\n') i++;
        if (i >= n) return false;
        i++;
        if (chunk == 0) {
            for (;;) {
                if (i >= n) return false;
                if (p[i] == '\n') return true;
                if (i + 1 < n && p[i] == '\r' && p[i + 1] == '\n') return true;
                while (i < n && p[i] != '\n') i++;
                if (i >= n) return false;
                i++;
            }
        }
        if (chunk > n - i) return false;
        i += (size_t)chunk;
        if (i + 1 < n && p[i] == '\r' && p[i + 1] == '\n') i += 2;
        else if (i < n && p[i] == '\n') i++;
        else return false;
    }
}

static int bc_decode_chunked(const char *in, size_t in_len, bc_buf *out) {
    for (size_t i = 0; i < in_len;) {
        size_t s = i;
        while (i < in_len && in[i] != '\r' && in[i] != ';') i++;
        if (i >= in_len || i == s || i - s >= 32) return -1;
        char hex[32]; memcpy(hex, in + s, i - s); hex[i - s] = '\0';
        char *ep = NULL; unsigned long chunk = strtoul(hex, &ep, 16);
        if (ep == hex) return -1;
        while (i < in_len && in[i] != '\n') i++;
        if (i >= in_len) return -1;
        if (chunk == 0) return 0;
        i++;
        if (chunk > in_len - i || bc_buf_add(out, in + i, (size_t)chunk) != 0) return -1;
        i += (size_t)chunk;
        if (i + 1 < in_len && in[i] == '\r' && in[i + 1] == '\n') i += 2;
        else if (i < in_len && in[i] == '\n') i++;
        else return -1;
    }
    return -1;
}

static void bc_wr_u32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

static int64_t bc_pack_and_return(const uint8_t *req, size_t req_len, const bc_resp *r,
                                  uint8_t *out, size_t cap) {
    size_t total = 16 + r->hlen + r->blen + r->elen;
    uint8_t *frame = (uint8_t *)malloc(total);
    if (!frame) return -1;
    bc_wr_u32(frame, (uint32_t)r->status);
    bc_wr_u32(frame + 4, (uint32_t)r->hlen);
    bc_wr_u32(frame + 8, (uint32_t)r->blen);
    bc_wr_u32(frame + 12, (uint32_t)r->elen);
    size_t off = 16;
    if (r->hlen) { memcpy(frame + off, r->hdrs, r->hlen); off += r->hlen; }
    if (r->blen) { memcpy(frame + off, r->body, r->blen); off += r->blen; }
    if (r->elen) { memcpy(frame + off, r->err, r->elen); }
    if (total <= cap) {
        if (!out) { free(frame); return -1; }
        memcpy(out, frame, total); free(frame);
        return (int64_t)total;
    }
    uint64_t h = bc_hash(req, req_len);
    pthread_mutex_lock(&g_cache_mu);
    int idx = -1;
    for (int i = 0; i < BC_CACHE_SLOTS; i++) {
        if (g_slots[i].valid && g_slots[i].hash == h) { idx = i; break; }
        if (!g_slots[i].valid && idx < 0) idx = i;
    }
    if (idx < 0) { idx = g_slot_next; g_slot_next = (g_slot_next + 1) % BC_CACHE_SLOTS; }
    free(g_slots[idx].data);
    g_slots[idx] = (bc_slot){.data = frame, .len = total, .hash = h, .valid = true};
    pthread_mutex_unlock(&g_cache_mu);
    return -(int64_t)total;
}

static bool bc_parse_head(const bc_buf *raw, bc_head *h) {
    *h = (bc_head){.content_len = -1};
    char *hend = raw->data ? strstr(raw->data, "\r\n\r\n") : NULL;
    if (!hend) return false;
    char *lend = strstr(raw->data, "\r\n");
    if (!lend || lend > hend) return false;

    (void)sscanf(raw->data, "HTTP/%*s %d", &h->status);
    bool is_h11 = strncmp(raw->data, "HTTP/1.1", 8) == 0;
    bool conn_close = false, conn_ka = false;

    for (char *s = lend + 2; s < hend;) {
        char *nl = strstr(s, "\r\n"); if (!nl || nl > hend) break;
        size_t llen = (size_t)(nl - s);
        if (llen >= 18 && strncasecmp(s, "Transfer-Encoding:", 18) == 0 && bc_memcasestr(s + 18, llen - 18, "chunked")) h->chunked = true;
        else if (llen >= 15 && strncasecmp(s, "Content-Length:", 15) == 0) h->content_len = strtoll(s + 15, NULL, 10);
        else if (llen >= 11 && strncasecmp(s, "Connection:", 11) == 0) {
            if (bc_memcasestr(s + 11, llen - 11, "close")) conn_close = true;
            if (bc_memcasestr(s + 11, llen - 11, "keep-alive")) conn_ka = true;
        }
        s = nl + 2;
    }
    h->reuse = is_h11 ? !conn_close : conn_ka;
    h->body_off = (size_t)(hend + 4 - raw->data);
    return true;
}

static bool bc_body_complete(const bc_buf *raw, const char *method, bool *can_reuse_out) {
    bc_head h;
    if (!bc_parse_head(raw, &h)) return false;
    size_t bavail = raw->len - h.body_off;

    if (strcmp(method, "HEAD") == 0 || h.status == 204 || h.status == 304 || (h.status >= 100 && h.status < 200)) {
        *can_reuse_out = h.reuse && bavail == 0;
        return true;
    }
    if (h.chunked) {
        if (!bc_chunked_complete(raw->data + h.body_off, bavail)) return false;
        *can_reuse_out = h.reuse;
        return true;
    }
    if (h.content_len >= 0) {
        if (bavail < (size_t)h.content_len) return false;
        *can_reuse_out = h.reuse && bavail == (size_t)h.content_len;
        return true;
    }
    *can_reuse_out = false;
    return false;
}

static const char *bc_sink_write(bc_sink *k, const char *p, size_t n) {
    if (k->bytes + (int64_t)n > (int64_t)BC_HTTP_MAX) return BC_TOO_LARGE;
    for (size_t off = 0; off < n;) {
        ssize_t w = write(k->fd, p + off, n - off);
        if (w < 0 && errno == EINTR) continue;
        if (w <= 0) return strerror(errno);
        off += (size_t)w;
    }
    k->bytes += (int64_t)n;
    atomic_store(&g_download_bytes, k->bytes);
    return NULL;
}

// Consume body bytes from *p, decoding chunk framing across reads. Leaves bytes past the body in *n.
static const char *bc_sink_feed(bc_sink *k, const char **p, size_t *n) {
    while (*n > 0 && !k->done) {
        if (k->state == BC_BODY_DATA) {
            size_t take = (uint64_t)k->left < *n ? (size_t)k->left : *n;
            const char *err = bc_sink_write(k, *p, take);
            if (err) return err;
            *p += take; *n -= take; k->left -= (int64_t)take;
            if (k->left > 0) continue;
            if (k->chunked) k->state = BC_BODY_DATA_END; else k->done = true;
            continue;
        }
        char ch = *(*p)++; (*n)--;
        if (ch != '\n') {
            if (ch != '\r' && k->line_len + 1 < sizeof k->line) k->line[k->line_len++] = ch;
            continue;
        }
        k->line[k->line_len] = '\0';
        bool blank = k->line_len == 0;
        k->line_len = 0;
        if (k->state == BC_BODY_TRAILER) { k->done = blank; continue; }
        if (k->state == BC_BODY_DATA_END) {
            if (!blank) return "malformed response";
            k->state = BC_BODY_SIZE;
            continue;
        }
        char *end = NULL;
        unsigned long long size = strtoull(k->line, &end, 16);
        if (end == k->line || (*end && *end != ';' && *end != ' ')) return "malformed response";
        if (size > BC_HTTP_MAX) return BC_TOO_LARGE;
        k->left = (int64_t)size;
        k->state = size ? BC_BODY_DATA : BC_BODY_TRAILER;
    }
    return NULL;
}

// Write a 200 body to the sink as it arrives. A short, malformed, or oversized body is an error.
static const char *bc_sink_body(bc_conn *c, bc_buf *raw, const bc_head *h, bc_sink *k, bool *can_reuse) {
    if (h->content_len > (long long)BC_HTTP_MAX) return BC_TOO_LARGE;
    k->chunked = h->chunked;
    k->to_close = !h->chunked && h->content_len < 0;
    k->state = h->chunked ? BC_BODY_SIZE : BC_BODY_DATA;
    k->left = k->to_close ? INT64_MAX : h->content_len;
    k->done = !h->chunked && h->content_len == 0;

    char tmp[16384];
    const char *p = raw->data + h->body_off;
    size_t n = raw->len - h->body_off;
    for (;;) {
        const char *err = bc_sink_feed(k, &p, &n);
        if (err) return err;
        if (k->done) break;
        int r = bc_io_read(c, tmp, sizeof tmp);
        if (r == 0 && k->to_close) break;
        if (r <= 0) return "connection closed before the file finished";
        p = tmp; n = (size_t)r;
    }
    *can_reuse = h->reuse && !k->to_close && n == 0;
    raw->len = h->body_off; raw->data[raw->len] = '\0';
    return NULL;
}

static int bc_http_once(bc_req *req, bc_url *url, bc_resp *resp, bool strip_auth, bc_sink *sink) {
    *resp = (bc_resp){0};
    bc_buf wire = {0}, raw = {0};

    bc_buf_str(&wire, req->method); bc_buf_str(&wire, " "); bc_buf_str(&wire, url->path);
    bc_buf_str(&wire, " HTTP/1.1\r\nHost: "); bc_buf_str(&wire, url->host);
    if ((!url->https && url->port_num != 80) || (url->https && url->port_num != 443)) { bc_buf_str(&wire, ":"); bc_buf_str(&wire, url->port); }
    bc_buf_str(&wire, "\r\nConnection: keep-alive\r\nAccept-Encoding: identity\r\n");
    bool have_cl = false;
    for (int i = 0; i < req->hdr_n; i++) {
        char lk[128]; snprintf(lk, sizeof lk, "%s", req->hdr_k[i]); bc_lower(lk);
        if ((strip_auth && strcmp(lk, "authorization") == 0) || strcmp(lk, "host") == 0 ||
            strcmp(lk, "connection") == 0 || strcmp(lk, "accept-encoding") == 0) continue;
        if (strcmp(lk, "content-length") == 0) have_cl = true;
        bc_buf_str(&wire, req->hdr_k[i]); bc_buf_str(&wire, ": "); bc_buf_str(&wire, req->hdr_v[i]); bc_buf_str(&wire, "\r\n");
    }
    if (req->body_len && !have_cl) { char cl[64]; snprintf(cl, sizeof cl, "Content-Length: %zu\r\n", req->body_len); bc_buf_str(&wire, cl); }
    bc_buf_str(&wire, "\r\n");
    if (req->body_len) bc_buf_add(&wire, req->body, req->body_len);

    char open_err[160] = {0};
    const char *err = NULL;
    bool cut_short = false;
    // A pooled connection can die after the server acted on the request, so only requests that are safe to resend use one.
    bool resendable = strcmp(req->method, "GET") == 0 || strcmp(req->method, "HEAD") == 0;

    for (int attempt = 0; attempt < 2; attempt++) {
        bc_buf_free(&raw);
        err = NULL;
        bool reused = false;
        bc_conn *c = (attempt == 0 && resendable) ? bc_pool_take(url, req->insecure, req->timeout_ms) : NULL;
        if (c) reused = true;
        else c = bc_conn_open(url, req->insecure, req->timeout_ms, open_err, sizeof open_err);
        if (!c) { err = open_err[0] ? open_err : "connect failed"; break; }

        if (bc_io_write(c, wire.data, wire.len) != 0) {
            bc_conn_destroy(c, false);
            if (reused) continue;
            err = "write failed";
            break;
        }

        bool can_reuse = false;
        bool retry_stale = false;
        char tmp[16384];
        for (;;) {
            int r = bc_io_read(c, tmp, sizeof tmp);
            bc_head head;
            if (r <= 0) {
                can_reuse = false;
                if (reused && raw.len == 0) retry_stale = true;
                else if (bc_parse_head(&raw, &head) && (head.chunked || head.content_len >= 0)) cut_short = true;
                else if (r < 0) err = "read failed";
                break;
            }
            if (bc_buf_add(&raw, tmp, (size_t)r) != 0) { err = "response too large"; can_reuse = false; break; }
            if (sink && bc_parse_head(&raw, &head) && head.status == 200) { err = bc_sink_body(c, &raw, &head, sink, &can_reuse); break; }
            if (bc_body_complete(&raw, req->method, &can_reuse)) break;
            if (raw.len > BC_HTTP_MAX) { err = "response too large"; break; }
        }

        if (retry_stale) { bc_conn_destroy(c, false); continue; }
        if (!err && can_reuse && raw.len <= BC_HTTP_MAX) bc_pool_put(c);
        else bc_conn_destroy(c, err == NULL);
        break;
    }

    bc_buf_free(&wire);
    if (err) { bc_buf_free(&raw); return bc_set_err(resp, err); }

    char *hend = (raw.data && raw.len >= 12) ? strstr(raw.data, "\r\n\r\n") : NULL;
    char *lend = hend ? strstr(raw.data, "\r\n") : NULL;
    int status = 0;
    if (!hend || !lend || sscanf(raw.data, "HTTP/%*s %d", &status) != 1) { bc_buf_free(&raw); return bc_set_err(resp, "malformed response"); }

    char reason[128] = {0};
    char *sp = strchr(raw.data, ' ');
    if (sp && (sp = strchr(sp + 1, ' ')) != NULL) {
        size_t rn = (size_t)(lend - (sp + 1)); if (rn >= sizeof reason) rn = sizeof reason - 1;
        memcpy(reason, sp + 1, rn);
    }

    struct { char k[128]; char *v; size_t vl; } hdrs[BC_HDR_MAX] = {0};
    int nh = 0, chunked = 0; long content_len = -1;
    for (char *s = lend + 2; s < hend;) {
        char *nl = strstr(s, "\r\n"); if (!nl || nl > hend) break;
        char *col = memchr(s, ':', (size_t)(nl - s));
        if (col) {
            size_t kl = (size_t)(col - s); if (kl >= sizeof hdrs[0].k) kl = sizeof hdrs[0].k - 1;
            char k[128]; memcpy(k, s, kl); k[kl] = '\0'; bc_lower(k);
            const char *v = col + 1; while (v < nl && (*v == ' ' || *v == '\t')) v++;
            size_t vl = (size_t)(nl - v);
            int fi = -1;
            for (int i = 0; i < nh; i++) if (strcmp(hdrs[i].k, k) == 0) { fi = i; break; }
            if (fi >= 0) {
                char *nv = (char *)realloc(hdrs[fi].v, hdrs[fi].vl + 2 + vl + 1);
                if (nv) { nv[hdrs[fi].vl] = ','; nv[hdrs[fi].vl + 1] = ' '; memcpy(nv + hdrs[fi].vl + 2, v, vl); hdrs[fi].vl += 2 + vl; nv[hdrs[fi].vl] = '\0'; hdrs[fi].v = nv; }
            } else if (nh < BC_HDR_MAX) {
                snprintf(hdrs[nh].k, sizeof hdrs[nh].k, "%s", k);
                hdrs[nh].v = bc_dup(v, vl); hdrs[nh].vl = vl; nh++;
            }
            if (strcmp(k, "transfer-encoding") == 0 && bc_memcasestr(v, vl, "chunked")) chunked = 1;
            if (strcmp(k, "content-length") == 0) content_len = strtol(v, NULL, 10);
        }
        s = nl + 2;
    }

    bc_buf body = {0}, hj = {0};
    const char *bsrc = hend + 4;
    size_t bavail = raw.len - (size_t)(bsrc - raw.data);
    if (chunked) { if (bc_decode_chunked(bsrc, bavail, &body) != 0) bc_buf_add(&body, bsrc, bavail); }
    else bc_buf_add(&body, bsrc, (content_len >= 0 && (size_t)content_len < bavail) ? (size_t)content_len : bavail);

    bc_buf_str(&hj, "{");
    int first = 1;
    if (reason[0]) { bc_buf_str(&hj, "\"reason\":"); bc_json_esc(&hj, reason, strlen(reason)); first = 0; }
    for (int i = 0; i < nh; i++) {
        if (!first) bc_buf_str(&hj, ",");
        first = 0;
        bc_json_esc(&hj, hdrs[i].k, strlen(hdrs[i].k)); bc_buf_str(&hj, ":");
        bc_json_esc(&hj, hdrs[i].v ? hdrs[i].v : "", hdrs[i].vl);
        free(hdrs[i].v);
    }
    bc_buf_str(&hj, "}");

    resp->status = status;
    resp->hdrs = hj.data ? hj.data : bc_dup("{}", 2); resp->hlen = hj.data ? hj.len : 2;
    resp->body = body.data; resp->blen = body.len;
    // The status stays readable next to this error: a write answered 201 did land, even if its body never arrived.
    const char *cut = cut_short ? "the response was cut short" : "";
    resp->err = bc_dup(cut, strlen(cut)); resp->elen = resp->err ? strlen(resp->err) : 0;
    bc_buf_free(&raw);
    return 0;
}

static bool bc_hdr_lookup(const char *hj, const char *key, char *out, size_t cap) {
    char pat[160]; snprintf(pat, sizeof pat, "\"%s\":\"", key);
    const char *p = strstr(hj, pat); if (!p) return false;
    p += strlen(pat);
    size_t n = 0;
    while (*p && *p != '"' && n + 1 < cap) { if (*p == '\\' && p[1]) p++; out[n++] = *p++; }
    out[n] = '\0';
    return true;
}

// Follow up to 5 redirects. Authorization is dropped for good at the first change of origin.
static int bc_http_follow(bc_req *req, bc_resp *resp, bc_sink *sink) {
    char cur_url[BC_URL_MAX]; snprintf(cur_url, sizeof cur_url, "%s", req->url);
    bool strip_auth = false;

    for (int hop = 0; hop < 6; hop++) {
        bc_url url, next_url;
        if (bc_parse_url(cur_url, &url) != 0) return -1;
        bc_resp_free(resp);
        bc_http_once(req, &url, resp, strip_auth, sink);
        int redir = resp->status == 301 || resp->status == 302 || resp->status == 303 || resp->status == 307 || resp->status == 308;
        char loc[BC_URL_MAX], next[BC_URL_MAX];
        if (!req->follow_redirects || !redir || hop == 5 || !bc_hdr_lookup(resp->hdrs, "location", loc, sizeof loc)) break;
        bc_resolve_redirect(&url, loc, next, sizeof next);
        if (bc_parse_url(next, &next_url) != 0) break;
        if (strcmp(url.origin, next_url.origin) != 0) strip_auth = true;
        if (resp->status == 303 || ((resp->status == 301 || resp->status == 302) && strcmp(req->method, "GET") != 0 && strcmp(req->method, "HEAD") != 0)) {
            free(req->method); req->method = bc_dup("GET", 3);
            free(req->body); req->body = NULL; req->body_len = 0;
        }
        snprintf(cur_url, sizeof cur_url, "%s", next);
    }
    return 0;
}

int64_t bc_http_request(const uint8_t *req_bin, size_t req_len, uint8_t *resp_out, size_t resp_cap) {
    if (!req_bin || !req_len) return -1;
    uint64_t h = bc_hash(req_bin, req_len);
    pthread_mutex_lock(&g_cache_mu);
    for (int i = 0; i < BC_CACHE_SLOTS; i++) {
        if (g_slots[i].valid && g_slots[i].data && g_slots[i].hash == h) {
            if (g_slots[i].len > resp_cap) { int64_t need = -(int64_t)g_slots[i].len; pthread_mutex_unlock(&g_cache_mu); return need; }
            if (!resp_out) { pthread_mutex_unlock(&g_cache_mu); return -1; }
            memcpy(resp_out, g_slots[i].data, g_slots[i].len);
            int64_t n = (int64_t)g_slots[i].len;
            free(g_slots[i].data); g_slots[i] = (bc_slot){0};
            pthread_mutex_unlock(&g_cache_mu);
            return n;
        }
    }
    pthread_mutex_unlock(&g_cache_mu);

    bc_req req;
    if (bc_parse_req(req_bin, req_len, &req) != 0) return -1;
    bc_resp resp = {0};
    if (bc_http_follow(&req, &resp, NULL) != 0) { bc_req_free(&req); bc_resp_free(&resp); return -1; }
    int64_t rc = bc_pack_and_return(req_bin, req_len, &resp, resp_out, resp_cap);
    bc_req_free(&req); bc_resp_free(&resp);
    return rc;
}

// Call once, right before the process exits. Keeps the lock so the worker cannot create or publish a file afterwards.
void bc_http_download_abort(void) {
    pthread_mutex_lock(&g_part_mu);
    if (g_part[0]) unlink(g_part);
}

static void bc_mkdirs(char *dir) {
    for (char *s = dir + 1; *s; s++) if (*s == '/') { *s = '\0'; mkdir(dir, 0755); *s = '/'; }
    mkdir(dir, 0755);
}

static bool bc_safe_name(const char *nm) {
    if (!nm || !nm[0] || nm[0] == '.') return false;
    for (const unsigned char *p = (const unsigned char *)nm; *p; p++) {
        if (*p < 0x20 || *p == 0x7f || *p == '/' || *p == '\\') return false;
    }
    return strstr(nm, "..") == NULL;
}

static int bc_part_open(const char *dir) {
    static int seq;
    int fd = -1;
    pthread_mutex_lock(&g_part_mu);
    do {
        int n = snprintf(g_part, sizeof g_part, "%s/.lazycamp-%d-%d.part", dir, (int)getpid(), seq++);
        if (n >= (int)sizeof g_part) { errno = ENAMETOOLONG; break; }
        fd = open(g_part, O_WRONLY | O_CREAT | O_EXCL, 0666);
    } while (fd < 0 && errno == EEXIST);
    if (fd < 0) g_part[0] = '\0';
    pthread_mutex_unlock(&g_part_mu);
    return fd;
}

// Move the finished part to dir/name, or dir/"stem (n).ext" when taken. O_EXCL claims the name, so no file is ever replaced.
static int bc_part_publish(const char *dir, const char *name, char *out, size_t cap) {
    const char *dot = strrchr(name, '.');
    if (!dot || dot == name) dot = name + strlen(name);
    int rc = -1;
    pthread_mutex_lock(&g_part_mu);
    for (int i = 0; i < 10000; i++) {
        int n = i == 0 ? snprintf(out, cap, "%s/%s", dir, name)
                       : snprintf(out, cap, "%s/%.*s (%d)%s", dir, (int)(dot - name), name, i, dot);
        if (n >= (int)cap) { errno = ENAMETOOLONG; break; }
        int fd = open(out, O_WRONLY | O_CREAT | O_EXCL, 0666);
        if (fd < 0 && errno == EEXIST) continue;
        if (fd < 0) break;
        close(fd);
        rc = rename(g_part, out);
        if (rc != 0) { int e = errno; unlink(out); errno = e; }
        break;
    }
    if (rc != 0) { int e = errno; unlink(g_part); errno = e; }
    g_part[0] = '\0';
    pthread_mutex_unlock(&g_part_mu);
    return rc;
}

static void bc_part_drop(void) {
    pthread_mutex_lock(&g_part_mu);
    unlink(g_part); g_part[0] = '\0';
    pthread_mutex_unlock(&g_part_mu);
}

int64_t bc_http_download_bytes(void) { return atomic_load(&g_download_bytes); }

int64_t bc_http_download_file(const uint8_t *req_bin, size_t req_len, const uint8_t *dir, size_t dir_len,
                              const uint8_t *name, size_t name_len, uint8_t *out, size_t out_cap) {
    bc_req req;
    if (!req_bin || !out || bc_parse_req(req_bin, req_len, &req) != 0) return -1;
    char *d = bc_dup(dir, dir_len), *nm = bc_dup(name, name_len);
    char path[BC_PATH_MAX] = {0}, err[256] = {0};
    bc_resp resp = {0};
    bc_sink sink = {.fd = -1};

    atomic_store(&g_download_bytes, 0);
    if (!bc_safe_name(nm)) snprintf(err, sizeof err, "unsafe download name");
    else if (d && nm) { bc_mkdirs(d); sink.fd = bc_part_open(d); }
    if (!err[0] && sink.fd < 0) snprintf(err, sizeof err, "cannot write to %.180s: %s", d ? d : "", strerror(errno));
    if (!err[0]) {
        if (bc_http_follow(&req, &resp, &sink) != 0) snprintf(err, sizeof err, "invalid download URL");
        else if (resp.elen) snprintf(err, sizeof err, "%s", resp.err);
        else if (resp.status == 200 && fsync(sink.fd) != 0) snprintf(err, sizeof err, "%s", strerror(errno));
        if (close(sink.fd) != 0 && !err[0]) snprintf(err, sizeof err, "%s", strerror(errno));
        if (resp.status != 200 || err[0]) bc_part_drop();
        else if (bc_part_publish(d, nm, path, sizeof path) != 0) { snprintf(err, sizeof err, "%s", strerror(errno)); path[0] = '\0'; }
    }

    size_t plen = strlen(path), elen = strlen(err), total = 16 + plen + elen;
    int64_t rc = -1;
    if (total <= out_cap) {
        bc_wr_u32(out, (uint32_t)resp.status);
        bc_wr_u32(out + 4, (uint32_t)sink.bytes);
        bc_wr_u32(out + 8, (uint32_t)plen);
        bc_wr_u32(out + 12, (uint32_t)elen);
        memcpy(out + 16, path, plen); memcpy(out + 16 + plen, err, elen);
        rc = (int64_t)total;
    }
    free(d); free(nm); bc_req_free(&req); bc_resp_free(&resp);
    return rc;
}
