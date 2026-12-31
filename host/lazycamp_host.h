// Lazycamp C23 Cross-Platform Host ABI Contract (native Omarchy Linux & Cosmopolitan APE).
// Strings/buffers cross FFI as (ptr, len); buffer-fillers return >=0 bytes, -needed, or -1.
#ifndef LAZYCAMP_HOST_H
#define LAZYCAMP_HOST_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Platform, env, args, clocks
int64_t bc_host_platform_info(uint8_t *out, size_t out_cap);
int64_t bc_host_get_env(const uint8_t *name, size_t name_len, uint8_t *out, size_t out_cap);
int64_t bc_host_get_args(uint8_t *out, size_t out_cap);
int64_t bc_host_wall_ms(void);
int64_t bc_host_mono_ms(void);
int64_t bc_host_utc_offset_s(int64_t epoch_s);
void    bc_host_sleep_ms(int64_t ms);
void    bc_host_log(const uint8_t *msg, size_t len);

// Terminal & stdio
int32_t bc_term_is_tty(void);
int32_t bc_term_enter_raw(void);
void    bc_term_leave_raw(void);
int64_t bc_term_size(void);
int32_t bc_term_was_resized(void);
int64_t bc_term_read_input(uint8_t *out, size_t out_cap, int32_t timeout_ms);
int64_t bc_term_write_out(const uint8_t *data, size_t data_len);
int64_t bc_term_write_err(const uint8_t *data, size_t data_len);

// Filesystem & /zip assets
int64_t bc_fs_read_file(const uint8_t *path, size_t path_len, uint8_t *out, size_t out_cap);
int32_t bc_fs_write_file(const uint8_t *path, size_t path_len, const uint8_t *data, size_t data_len, int32_t mode);
int32_t bc_fs_delete_file(const uint8_t *path, size_t path_len);
int64_t bc_fs_file_mtime(const uint8_t *path, size_t path_len);

// Thread-safe HTTPS / HTTP 1.1 client (Mbed TLS 3.6 LTS)
// Binary req: [u32 timeout_ms][u8 flags][u32 mlen][m][u32 ulen][u][u32 nh][k,v...][u32 blen][body]
// Binary resp: [i32 status][u32 hlen][u32 blen][u32 elen][headers_json][body][err]
int64_t bc_http_request(const uint8_t *req_bin, size_t req_len, uint8_t *resp_out, size_t resp_cap);
// Stream a GET to a new file in dir (created if missing); name must be one sanitized path component.
// Never replaces a file and leaves nothing behind on failure. resp needs 4608 bytes; never returns -needed.
// Binary resp: [i32 status][u32 bytes][u32 plen][u32 elen][path][err]
int64_t bc_http_download_file(const uint8_t *req_bin, size_t req_len, const uint8_t *dir, size_t dir_len,
                              const uint8_t *name, size_t name_len, uint8_t *out, size_t out_cap);
int64_t bc_http_download_bytes(void);
void    bc_http_download_abort(void);

// Desktop / Basecamp CLI auth / external editor helpers
int32_t bc_os_open_url(const uint8_t *url, size_t url_len);
int32_t bc_os_run_editor(const uint8_t *path, size_t path_len);
int64_t bc_os_basecamp_cli_token(uint8_t *out, size_t out_cap);

#ifdef __cplusplus
}
#endif

#endif // LAZYCAMP_HOST_H
