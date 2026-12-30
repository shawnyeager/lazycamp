#ifdef __COSMOPOLITAN__

#include <cosmo.h>
#include <errno.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <time.h>
#include <unistd.h>

long __real_syscall(long number, ...);

enum {
    BC_FUTEX_BUCKETS = 64,
    BC_LINUX_FUTEX_WAIT = 0,
    BC_LINUX_FUTEX_WAKE = 1,
    BC_LINUX_FUTEX_PRIVATE = 128
};

struct bc_waiter {
    uintptr_t addr;
    int woken;
    struct bc_waiter *next;
};

struct bc_bucket {
    pthread_mutex_t mu;
    pthread_cond_t cv;
    struct bc_waiter *waiters;
};

static struct bc_bucket g_buckets[BC_FUTEX_BUCKETS];
static pthread_once_t g_buckets_once = PTHREAD_ONCE_INIT;

static void bc_buckets_init(void) {
    for (int i = 0; i < BC_FUTEX_BUCKETS; i++) {
        pthread_mutex_init(&g_buckets[i].mu, NULL);
        pthread_cond_init(&g_buckets[i].cv, NULL);
        g_buckets[i].waiters = NULL;
    }
}

static struct bc_bucket *bc_bucket_for(uintptr_t addr) {
    pthread_once(&g_buckets_once, bc_buckets_init);
    return &g_buckets[(addr >> 2) % BC_FUTEX_BUCKETS];
}

static int bc_linux_futex_nr(void) {
#if defined(__x86_64__)
    return 202;
#elif defined(__aarch64__)
    return 98;
#else
    return -1;
#endif
}

static int bc_linux_gettid_nr(void) {
#if defined(__x86_64__)
    return 186;
#elif defined(__aarch64__)
    return 178;
#else
    return -1;
#endif
}

static int bc_linux_getrandom_nr(void) {
#if defined(__x86_64__)
    return 318;
#elif defined(__aarch64__)
    return 278;
#else
    return -1;
#endif
}

static long bc_getrandom_emu(void *buf, size_t buflen) {
    if (buf == NULL && buflen > 0) {
        errno = EFAULT;
        return -1;
    }
    unsigned char *p = (unsigned char *)buf;
    size_t off = 0;
    while (off < buflen) {
        size_t chunk = buflen - off;
        if (chunk > 256) {
            chunk = 256;
        }
        if (getentropy(p + off, chunk) != 0) {
            return -1;
        }
        off += chunk;
    }
    return (long)buflen;
}

static long bc_futex_emu(int32_t *uaddr, int op, int val, const struct timespec *timeout) {
    if (uaddr == NULL) {
        errno = EFAULT;
        return -1;
    }
    int cmd = op & ~BC_LINUX_FUTEX_PRIVATE;
    struct bc_bucket *b = bc_bucket_for((uintptr_t)uaddr);

    if (cmd == BC_LINUX_FUTEX_WAKE) {
        if (val < 0) {
            errno = EINVAL;
            return -1;
        }
        int woken = 0;
        pthread_mutex_lock(&b->mu);
        for (struct bc_waiter *w = b->waiters; w != NULL && woken < val; w = w->next) {
            if (w->addr == (uintptr_t)uaddr && !w->woken) {
                w->woken = 1;
                woken++;
            }
        }
        if (woken > 0) {
            pthread_cond_broadcast(&b->cv);
        }
        pthread_mutex_unlock(&b->mu);
        return woken;
    }

    if (cmd != BC_LINUX_FUTEX_WAIT) {
        errno = ENOSYS;
        return -1;
    }

    struct bc_waiter self;
    self.addr = (uintptr_t)uaddr;
    self.woken = 0;
    self.next = NULL;

    pthread_mutex_lock(&b->mu);
    int32_t cur = __atomic_load_n(uaddr, __ATOMIC_SEQ_CST);
    if (cur != val) {
        pthread_mutex_unlock(&b->mu);
        errno = EAGAIN;
        return -1;
    }
    self.next = b->waiters;
    b->waiters = &self;

    int rc = 0;
    if (timeout == NULL) {
        while (!self.woken) {
            pthread_cond_wait(&b->cv, &b->mu);
        }
    } else {
        struct timespec abs;
        clock_gettime(CLOCK_REALTIME, &abs);
        abs.tv_sec += timeout->tv_sec;
        abs.tv_nsec += timeout->tv_nsec;
        if (abs.tv_nsec >= 1000000000L) {
            abs.tv_sec += 1;
            abs.tv_nsec -= 1000000000L;
        }
        while (!self.woken) {
            int wr = pthread_cond_timedwait(&b->cv, &b->mu, &abs);
            if (wr == ETIMEDOUT) {
                rc = -1;
                errno = ETIMEDOUT;
                break;
            }
        }
    }

    struct bc_waiter **pp = &b->waiters;
    while (*pp != NULL) {
        if (*pp == &self) {
            *pp = self.next;
            break;
        }
        pp = &(*pp)->next;
    }
    pthread_mutex_unlock(&b->mu);
    return rc;
}

long __wrap_syscall(long number, ...) {
    va_list ap;
    va_start(ap, number);
    long a1 = va_arg(ap, long);
    long a2 = va_arg(ap, long);
    long a3 = va_arg(ap, long);
    long a4 = va_arg(ap, long);
    long a5 = va_arg(ap, long);
    long a6 = va_arg(ap, long);
    va_end(ap);

    /* Blood's std.rt calls libc syscall() with Linux numbers. Cosmopolitan
       libc uses its own small SYS_* numbers, which must still reach
       __real_syscall. Intercept only the Linux nrs Blood needs so the same
       APE runs on every Cosmopolitan OS. */
    if (number == bc_linux_gettid_nr()) {
        return (long)gettid();
    }
    if (number == bc_linux_getrandom_nr()) {
        return bc_getrandom_emu((void *)(uintptr_t)a1, (size_t)a2);
    }
    if (number == bc_linux_futex_nr()) {
        if (IsLinux()) {
            long rc = __real_syscall(number, a1, a2, a3, a4, a5, a6);
            if (rc != -1 || errno != ENOSYS) {
                return rc;
            }
        }
        return bc_futex_emu((int32_t *)(uintptr_t)a1, (int)a2, (int)a3,
                            (const struct timespec *)(uintptr_t)a4);
    }

    return __real_syscall(number, a1, a2, a3, a4, a5, a6);
}

/* Blood std.rt / std.sys symbols absent from Cosmopolitan's libc. */
int pthread_getcpuclockid(pthread_t thread, clockid_t *clock_id) {
    (void)thread;
    if (clock_id != NULL) {
        *clock_id = CLOCK_MONOTONIC;
    }
    return ENOSYS;
}

int eventfd(unsigned int initval, int flags) {
    if (IsLinux()) {
#if defined(__x86_64__)
        return (int)__real_syscall(290 /* SYS_eventfd2 */, (long)initval, (long)flags);
#elif defined(__aarch64__)
        return (int)__real_syscall(19 /* SYS_eventfd2 */, (long)initval, (long)flags);
#endif
    }
    errno = ENOSYS;
    return -1;
}

int epoll_ctl(int epfd, int op, int fd, void *event) {
    if (IsLinux()) {
#if defined(__x86_64__)
        return (int)__real_syscall(233 /* SYS_epoll_ctl */, (long)epfd, (long)op, (long)fd, (long)(uintptr_t)event);
#elif defined(__aarch64__)
        return (int)__real_syscall(21 /* SYS_epoll_ctl */, (long)epfd, (long)op, (long)fd, (long)(uintptr_t)event);
#endif
    }
    (void)epfd;
    (void)op;
    (void)fd;
    (void)event;
    errno = ENOSYS;
    return -1;
}

#else

typedef int bc_cosmo_compat_unused;

#endif
