/* PROJECT OMEGA - G4-R3-A02-01 (Work Package R3-B / B02)
 * Native C Delegated-Cgroup-v2 Controller & Worker (`omega_native_runner`).
 *
 * Implements fair N0 (plain native) vs N1 (bounded-operation, resumable checkpoint native)
 * execution under identical compiler flags (`gcc -O2`), identical LCG compute kernel,
 * identical Linux delegated cgroup v2 (`cpu.stat` + `cgroup.kill` + `cgroup.events`),
 * identical `ppoll(2)` nanosecond watchdog (`watchdog_headroom_ms = 0.0`), `384 MiB`
 * `RLIMIT_AS`, and `64 B` output cap.
 */

#define _GNU_SOURCE
#include "omega_native_proto.h"

#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

/* ============================================================================
 * Clock, Cgroup v2, Process & Hex Utilities
 * ============================================================================ */

static inline uint64_t now_mono_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static inline uint64_t now_proc_cpu_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static inline uint64_t timeval_to_ns(struct timeval tv) {
    return (uint64_t)tv.tv_sec * 1000000000ULL + (uint64_t)tv.tv_usec * 1000ULL;
}

static uint64_t rusage_children_ns(void) {
    struct rusage ru;
    if (getrusage(RUSAGE_CHILDREN, &ru) != 0) return 0ULL;
    return timeval_to_ns(ru.ru_utime) + timeval_to_ns(ru.ru_stime);
}

static uint64_t read_self_rss_bytes(void) {
    FILE *f = fopen("/proc/self/statm", "r");
    if (!f) return 0ULL;
    unsigned long size_pg = 0, rss_pg = 0;
    int n = fscanf(f, "%lu %lu", &size_pg, &rss_pg);
    fclose(f);
    if (n < 2) return 0ULL;
    long ps = sysconf(_SC_PAGESIZE);
    return (ps > 0) ? (uint64_t)rss_pg * (uint64_t)ps : 0ULL;
}

static int count_open_fds(void) {
    DIR *d = opendir("/proc/self/fd");
    if (!d) return -1;
    int cnt = 0;
    struct dirent *ent;
    while ((ent = readdir(d)) != NULL) {
        if (ent->d_name[0] != '.') cnt++;
    }
    closedir(d);
    return cnt;
}

static int read_cgroup_usage_ns(int stat_fd, uint64_t *out_ns) {
    char buf[4096];
    ssize_t n = pread(stat_fd, buf, sizeof(buf) - 1, 0);
    if (n <= 0) return -1;
    buf[n] = '\0';
    const char *p = strstr(buf, "usage_usec ");
    if (!p) return -1;
    p += 11;
    char *endp = NULL;
    unsigned long long usec = strtoull(p, &endp, 10);
    if (endp == p) return -1;
    *out_ns = (uint64_t)usec * 1000ULL;
    return 0;
}

static bool is_cgroup_populated(int events_fd) {
    char buf[256];
    ssize_t n = pread(events_fd, buf, sizeof(buf) - 1, 0);
    if (n <= 0) return false;
    buf[n] = '\0';
    return strstr(buf, "populated 0") == NULL;
}

static int count_cgroup_procs(const char *cg_dir) {
    char path[512];
    snprintf(path, sizeof(path), "%s/cgroup.procs", cg_dir);
    FILE *f = fopen(path, "r");
    if (!f) return 0;
    int cnt = 0;
    char line[64];
    while (fgets(line, sizeof(line), f)) {
        for (char *p = line; *p; ++p) {
            if (isdigit((unsigned char)*p)) {
                cnt++;
                break;
            }
        }
    }
    fclose(f);
    return cnt;
}

static int write_all(int fd, const void *buf, size_t len) {
    const uint8_t *p = (const uint8_t *)buf;
    size_t sent = 0;
    while (sent < len) {
        ssize_t n = send(fd, p + sent, len - sent, MSG_NOSIGNAL);
        if (n < 0) {
            if (errno == EINTR) continue;
            if (errno == EAGAIN || errno == EWOULDBLOCK) {
                struct pollfd pfd = {.fd = fd, .events = POLLOUT, .revents = 0};
                struct timespec ts = {.tv_sec = 0, .tv_nsec = 50000000L};
                ppoll(&pfd, 1, &ts, NULL);
                continue;
            }
            return -1;
        }
        if (n == 0) return -1;
        sent += (size_t)n;
    }
    return 0;
}

static int read_all_blocking(int fd, void *buf, size_t len) {
    uint8_t *p = (uint8_t *)buf;
    size_t got = 0;
    while (got < len) {
        ssize_t n = recv(fd, p + got, len - got, 0);
        if (n < 0) {
            if (errno == EINTR) continue;
            return -1;
        }
        if (n == 0) return -1;
        got += (size_t)n;
    }
    return 0;
}

static int send_frame(int fd, uint32_t msg_type, const void *payload, uint32_t len) {
    OmegaFrameHdr hdr = {.msg_type = msg_type, .payload_len = len};
    if (write_all(fd, &hdr, sizeof(hdr)) != 0) return -1;
    if (len > 0 && write_all(fd, payload, len) != 0) return -1;
    return 0;
}

static int hex_encode(const uint8_t *in, size_t len, char *out) {
    static const char lut[] = "0123456789abcdef";
    for (size_t i = 0; i < len; ++i) {
        out[2 * i]     = lut[(in[i] >> 4) & 0xFU];
        out[2 * i + 1] = lut[in[i] & 0xFU];
    }
    out[2 * len] = '\0';
    return 0;
}

static int hex_val(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int hex_decode_exact(const char *hex, uint8_t *out, size_t expected_bytes) {
    size_t slen = strlen(hex);
    if (slen != expected_bytes * 2) return -1;
    for (size_t i = 0; i < expected_bytes; ++i) {
        int hi = hex_val(hex[2 * i]);
        int lo = hex_val(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) return -1;
        out[i] = (uint8_t)((hi << 4) | lo);
    }
    return 0;
}

static void json_escape_str(const char *in, char *out, size_t out_cap) {
    size_t j = 0;
    for (size_t i = 0; in[i] != '\0' && j + 7 < out_cap; ++i) {
        unsigned char c = (unsigned char)in[i];
        if (c == '"') { out[j++] = '\\'; out[j++] = '"'; }
        else if (c == '\\') { out[j++] = '\\'; out[j++] = '\\'; }
        else if (c == '\n') { out[j++] = '\\'; out[j++] = 'n'; }
        else if (c == '\r') { out[j++] = '\\'; out[j++] = 'r'; }
        else if (c == '\t') { out[j++] = '\\'; out[j++] = 't'; }
        else if (c < 0x20) { j += (size_t)snprintf(out + j, out_cap - j, "\\u%04x", c); }
        else { out[j++] = (char)c; }
    }
    out[j] = '\0';
}

/* ============================================================================
 * Shared LCG Reference Compute Kernel (Identical for N0 and N1!)
 * Verified via `objdump -d` against closed-form jump / dead-code elision.
 * ============================================================================ */

static inline uint32_t lcg_init_state(uint32_t seed) {
    return (uint32_t)((uint64_t)seed * 2654435761ULL);
}

__attribute__((noinline))
uint32_t omega_lcg_run_chunk(uint32_t x, uint64_t iters) {
    for (uint64_t i = 0; i < iters; ++i) {
        x = x * 1664525U + 1013904223U;
        __asm__ volatile("" : "+r"(x));
    }
    return x;
}

/* ============================================================================
 * Isolated Native Worker Process
 * ============================================================================ */

static void worker_main(int sock_fd, int procs_fd) {
    uint64_t pre_cg_cpu = now_proc_cpu_ns();
    char pid_buf[32];
    int plen = snprintf(pid_buf, sizeof(pid_buf), "%d\n", (int)getpid());
    if (write(procs_fd, pid_buf, (size_t)plen) < 0) {
        close(procs_fd);
        _exit(2);
    }
    close(procs_fd);

    (void)setsid();
    (void)prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0);

    /* Apply 384 MiB RLIMIT_AS guard (never RLIMIT_CPU due to 1s granularity & Linux 6.18 bug) */
    uint64_t rlim_bytes = (uint64_t)OMEGA_RLIMIT_AS_MB * 1024ULL * 1024ULL;
    uint32_t rlim_applied = 0;
    struct rlimit rl;
    if (getrlimit(RLIMIT_AS, &rl) == 0) {
        rlim_t new_soft = (rl.rlim_max == RLIM_INFINITY || rlim_bytes < (uint64_t)rl.rlim_max)
            ? (rlim_t)rlim_bytes
            : rl.rlim_max;
        rl.rlim_cur = new_soft;
        if (setrlimit(RLIMIT_AS, &rl) == 0) {
            rlim_applied = 1;
        }
    }

    int base_fd_cnt = count_open_fds();
    uint64_t base_rss = read_self_rss_bytes();

    OmegaReadyMsg ready = {
        .pid = (int32_t)getpid(),
        .rlimit_as_applied = rlim_applied,
        .pre_cg_cpu_ns = pre_cg_cpu,
        .rlimit_as_bytes = rlim_bytes,
        .baseline_rss_bytes = base_rss,
    };
    if (send_frame(sock_fd, OMEGA_MSG_READY, &ready, sizeof(ready)) != 0) {
        _exit(3);
    }

    for (;;) {
        OmegaFrameHdr hdr;
        if (read_all_blocking(sock_fd, &hdr, sizeof(hdr)) != 0) {
            break;
        }
        if (hdr.msg_type == OMEGA_MSG_SHUTDOWN_REQ) {
            if (hdr.payload_len > 0) {
                char sink[64];
                size_t rem = hdr.payload_len;
                while (rem > 0) {
                    size_t chunk = rem < sizeof(sink) ? rem : sizeof(sink);
                    if (read_all_blocking(sock_fd, sink, chunk) != 0) break;
                    rem -= chunk;
                }
            }
            OmegaShutdownAck ack = {
                .pid = (int32_t)getpid(),
                .reserved = 0,
                .worker_total_self_cpu_ns = now_proc_cpu_ns(),
                .worker_total_rusage_children_ns = rusage_children_ns(),
            };
            (void)send_frame(sock_fd, OMEGA_MSG_SHUTDOWN_ACK, &ack, sizeof(ack));
            break;
        }
        if (hdr.msg_type != OMEGA_MSG_EXEC_REQ || hdr.payload_len != sizeof(OmegaExecReq)) {
            break;
        }
        OmegaExecReq req;
        if (read_all_blocking(sock_fd, &req, sizeof(req)) != 0) {
            break;
        }

        OmegaExecResp resp;
        memset(&resp, 0, sizeof(resp));
        uint64_t ch_ru0 = rusage_children_ns();
        uint64_t cpu0 = now_proc_cpu_ns();
        uint64_t wall0 = now_mono_ns();

        if (req.magic != OMEGA_PROTO_MAGIC) {
            resp.status = OMEGA_STAT_REJECTED_IN_WORKER;
            snprintf(resp.output, sizeof(resp.output), "<ABSTAIN>");
            resp.output_len = (uint32_t)strlen(resp.output);
        } else if (req.task_kind == OMEGA_TASK_NONCOOP_SPIN) {
            /* B-class uncooperative infinite spin: ignores budgets until OS cgroup.kill! */
            resp.dirty_flags |= OMEGA_DIRTY_B_CLASS_TASK;
            uint32_t x = lcg_init_state(req.seed);
            for (;;) {
                x = omega_lcg_run_chunk(x, 65536ULL);
            }
        } else if (req.task_kind == OMEGA_TASK_FORK_ESCAPE) {
            /* B-class double-fork setsid() escape: ignores SIGTERM, spins until OS cgroup.kill! */
            resp.dirty_flags |= OMEGA_DIRTY_B_CLASS_TASK;
            pid_t mid = fork();
            if (mid == 0) {
                pid_t gc = fork();
                if (gc == 0) {
                    (void)setsid();
                    signal(SIGTERM, SIG_IGN);
                    uint32_t x = lcg_init_state(req.seed);
                    for (;;) {
                        x = omega_lcg_run_chunk(x, 65536ULL);
                    }
                }
                _exit(0);
            }
            if (mid > 0) {
                int st = 0;
                (void)waitpid(mid, &st, 0);
            }
            /* Sleep while escaped grandchild burns CPU inside cgroup */
            struct timespec slp = {.tv_sec = 5, .tv_nsec = 0};
            nanosleep(&slp, NULL);
            resp.status = OMEGA_STAT_RUNTIME_ERROR;
            snprintf(resp.output, sizeof(resp.output), "<ABSTAIN>");
            resp.output_len = (uint32_t)strlen(resp.output);
        } else if (req.task_kind == OMEGA_TASK_LCG_V1) {
            if (req.mode == OMEGA_MODE_N0_PLAIN) {
                /* N0: Ordinary native execution using exact shared kernel, no op cap / no checkpoints */
                uint32_t x = lcg_init_state(req.seed);
                x = omega_lcg_run_chunk(x, req.total_iters);
                resp.ops_executed_this_slice = req.total_iters;
                resp.status = OMEGA_STAT_COMPLETED;
                int olen = snprintf(resp.output, sizeof(resp.output), "%u\n", x);
                resp.output_len = (olen > 0 && (size_t)olen < sizeof(resp.output))
                    ? (uint32_t)olen : (uint32_t)(sizeof(resp.output) - 1);
            } else if (req.mode == OMEGA_MODE_N1_BOUNDED) {
                /* N1: Constrained operation-bounded + real-clock cooperative + serializable checkpoint */
                bool valid_in = true;
                uint32_t x = 0;
                uint64_t completed = 0;
                uint32_t prev_slice = 0;
                uint64_t prev_cum_cpu = 0;

                if (req.total_iters == 0ULL || req.total_iters > OMEGA_HARD_MAX_TOTAL_ITERS ||
                    req.max_ops_per_slice == 0ULL || req.max_ops_per_slice > OMEGA_HARD_MAX_OPS_PER_SLICE ||
                    req.check_stride < OMEGA_MIN_CHECK_STRIDE || req.check_stride > OMEGA_MAX_CHECK_STRIDE) {
                    valid_in = false;
                } else if (req.has_checkpoint) {
                    if (omega_ckpt_validate(&req.checkpoint, OMEGA_TASK_LCG_V1, req.seed, req.total_iters) != 0) {
                        valid_in = false;
                    } else {
                        x = req.checkpoint.state_x;
                        completed = req.checkpoint.completed_iters;
                        prev_slice = req.checkpoint.slice_index;
                        prev_cum_cpu = req.checkpoint.cumulative_worker_cpu_ns;
                    }
                } else {
                    x = lcg_init_state(req.seed);
                    completed = 0ULL;
                }

                if (!valid_in) {
                    resp.status = OMEGA_STAT_REJECTED_IN_WORKER;
                    snprintf(resp.output, sizeof(resp.output), "<ABSTAIN>");
                    resp.output_len = (uint32_t)strlen(resp.output);
                } else {
                    uint64_t ops_slice = 0ULL;
                    uint64_t op_cap = req.max_ops_per_slice;
                    if (req.force_pause_after_ops > 0ULL && req.force_pause_after_ops < op_cap) {
                        op_cap = req.force_pause_after_ops;
                    }
                    uint32_t pause_kind = 0U;

                    while (completed < req.total_iters) {
                        /* Hard actual operation-count enforcement (never trusts caller claims) */
                        if (ops_slice >= op_cap) {
                            pause_kind = (req.force_pause_after_ops > 0ULL && op_cap == req.force_pause_after_ops)
                                ? 4U : 3U;
                            break;
                        }
                        /* Cooperative real-clock check against pre-registered internal reserve */
                        if (ops_slice > 0ULL) {
                            uint64_t el_cpu = now_proc_cpu_ns() - cpu0;
                            uint64_t el_wall = now_mono_ns() - wall0;
                            if (req.coop_stop_cpu_ns > 0ULL && el_cpu >= req.coop_stop_cpu_ns) {
                                pause_kind = 1U;
                                break;
                            }
                            if (req.coop_stop_wall_ns > 0ULL && el_wall >= req.coop_stop_wall_ns) {
                                pause_kind = 2U;
                                break;
                            }
                        }

                        uint64_t rem_total = req.total_iters - completed;
                        uint64_t rem_cap = op_cap - ops_slice;
                        uint64_t step = req.check_stride;
                        if (step > rem_total) step = rem_total;
                        if (step > rem_cap) step = rem_cap;

                        x = omega_lcg_run_chunk(x, step);
                        completed += step;
                        ops_slice += step;
                    }

                    resp.ops_executed_this_slice = ops_slice;
                    resp.pause_trigger_kind = pause_kind;

                    if (completed == req.total_iters) {
                        resp.status = OMEGA_STAT_COMPLETED;
                        int olen = snprintf(resp.output, sizeof(resp.output), "%u\n", x);
                        resp.output_len = (olen > 0 && (size_t)olen < sizeof(resp.output))
                            ? (uint32_t)olen : (uint32_t)(sizeof(resp.output) - 1);
                    } else {
                        uint64_t ck0 = now_proc_cpu_ns();
                        resp.status = (pause_kind == 4U)
                            ? OMEGA_STAT_FORCE_PAUSED
                            : ((pause_kind == 3U) ? OMEGA_STAT_OP_LIMIT_PAUSED : OMEGA_STAT_COOP_BUDGET_PAUSED);
                        snprintf(resp.output, sizeof(resp.output), "<ABSTAIN>");
                        resp.output_len = (uint32_t)strlen(resp.output);

                        OmegaCheckpointV1 ck;
                        memset(&ck, 0, sizeof(ck));
                        ck.magic = OMEGA_CKPT_MAGIC;
                        ck.schema_version = OMEGA_CKPT_SCHEMA_VER;
                        ck.task_kind = OMEGA_TASK_LCG_V1;
                        ck.algo_version = OMEGA_LCG_ALGO_VER;
                        ck.seed = req.seed;
                        ck.total_iters = req.total_iters;
                        ck.completed_iters = completed;
                        ck.state_x = x;
                        ck.slice_index = prev_slice + 1U;
                        ck.cumulative_worker_cpu_ns = prev_cum_cpu + (now_proc_cpu_ns() - cpu0);
                        ck.reserved_zero = 0ULL;
                        ck.fnv1a_checksum = omega_ckpt_compute_checksum(&ck);

                        resp.has_checkpoint = 1U;
                        resp.checkpoint = ck;
                        resp.worker_ckpt_ser_cpu_ns = now_proc_cpu_ns() - ck0;
                    }
                }
            } else {
                resp.status = OMEGA_STAT_REJECTED_IN_WORKER;
                snprintf(resp.output, sizeof(resp.output), "<ABSTAIN>");
                resp.output_len = (uint32_t)strlen(resp.output);
            }
        } else {
            resp.status = OMEGA_STAT_REJECTED_IN_WORKER;
            snprintf(resp.output, sizeof(resp.output), "<ABSTAIN>");
            resp.output_len = (uint32_t)strlen(resp.output);
        }

        /* Reap any child processes spawned inside worker */
        uint32_t reaped = 0;
        for (;;) {
            int wst = 0;
            pid_t wp = wait4(-1, &wst, WNOHANG, NULL);
            if (wp <= 0) break;
            reaped++;
        }
        uint64_t ch_ru1 = rusage_children_ns();
        uint64_t ch_ru_delta = (ch_ru1 >= ch_ru0) ? (ch_ru1 - ch_ru0) : 0ULL;
        if (reaped > 0 || ch_ru_delta > 0ULL) resp.dirty_flags |= OMEGA_DIRTY_SPAWNED_CHILDREN;
        int cur_fds = count_open_fds();
        if (base_fd_cnt >= 0 && cur_fds >= 0 && cur_fds != base_fd_cnt) resp.dirty_flags |= OMEGA_DIRTY_FD_LEAK;
        if (resp.status == OMEGA_STAT_RUNTIME_ERROR) resp.dirty_flags |= OMEGA_DIRTY_RUNTIME_ERROR;

        uint64_t cpu1 = now_proc_cpu_ns();
        uint64_t wall1 = now_mono_ns();
        resp.worker_self_cpu_ns = (cpu1 >= cpu0) ? (cpu1 - cpu0) : 0ULL;
        resp.worker_wall_ns = (wall1 >= wall0) ? (wall1 - wall0) : 0ULL;
        resp.worker_children_rusage_delta_ns = ch_ru_delta;
        resp.reaped_in_worker = reaped;
        resp.rss_after_bytes = read_self_rss_bytes();

        if (send_frame(sock_fd, OMEGA_MSG_EXEC_RESP, &resp, sizeof(resp)) != 0) {
            break;
        }
    }

    close(sock_fd);
    _exit(0);
}

/* ============================================================================
 * Native C Controller State & Lifecycle Ledger
 * ============================================================================ */

typedef struct {
    char     worker_id[96];
    pid_t    pid;
    int      sock_fd;
    char     cg_dir[640];
    int      stat_fd;
    int      kill_fd;
    int      events_fd;
    uint64_t pre_cg_cpu_ns;
    uint64_t cg_after_ready_ns;
    uint64_t rlimit_as_bytes;
    uint32_t rlimit_as_applied;
    uint64_t baseline_rss_bytes;
    uint64_t episodes_run;
    uint64_t ep_measured_sum_ns;
    uint64_t last_cg_usage_ns;
    bool     alive;
} ActiveWorker;

typedef struct {
    char     event_type[24];
    char     worker_id[96];
    char     trigger_episode_id[96];
    char     reason[64];
    uint64_t parent_cpu_ns;
    uint64_t worker_pre_cg_cpu_ns;
    uint64_t cgroup_cpu_ns;
    uint64_t total_cpu_ns;
    uint64_t wall_ns;
    uint32_t reaped_pids;
    int      cg_procs_remaining;
    bool     has_lifetime;
    uint64_t lifetime_cg_total_ns;
    uint64_t lifetime_ep_sum_ns;
    uint64_t lifetime_boot_cg_ns;
    uint64_t lifetime_idle_teardown_cg_ns;
    bool     lifetime_cg_conserved;
    uint64_t lifetime_wait4_total_ns;
    int64_t  lifetime_cg_plus_precg_vs_wait4_diff_ns;
} LifecycleEvent;

#define MAX_EVENTS 512

typedef struct {
    char           cgroup_root[512];
    char           ckpt_dir[512];
    bool           has_ckpt_dir;
    bool           advisory_affinity_single_cpu;
    int            pinned_cpu_id;
    char           delegated_controllers[256];
    bool           cpuset_delegated;
    bool           cpuset_enforced;
    uint64_t       runtime_init_cpu_ns;
    uint64_t       runtime_init_wall_ns;
    uint64_t       worker_seq;
    ActiveWorker   worker;
    LifecycleEvent events[MAX_EVENTS];
    size_t         event_count;
} ControllerState;

static inline void write_best_effort(int fd, const void *buf, size_t len) {
    ssize_t n = write(fd, buf, len);
    (void)n;
}

static bool verify_cgroup_root(const char *root) {
    char probe[600];
    snprintf(probe, sizeof(probe), "%s/_omega_nat_probe_%d", root, (int)getpid());
    if (mkdir(probe, 0755) != 0) return false;
    char fpath[640];
    bool ok = true;
    const char *reqs[4] = {"cgroup.procs", "cpu.stat", "cgroup.kill", "cgroup.events"};
    for (int i = 0; i < 4; ++i) {
        snprintf(fpath, sizeof(fpath), "%s/%s", probe, reqs[i]);
        if (access(fpath, F_OK) != 0) { ok = false; break; }
    }
    snprintf(fpath, sizeof(fpath), "%s/cgroup.procs", probe);
    if (access(fpath, W_OK) != 0) ok = false;
    snprintf(fpath, sizeof(fpath), "%s/cgroup.kill", probe);
    if (access(fpath, W_OK) != 0) ok = false;
    (void)rmdir(probe);
    return ok;
}

static void record_event(ControllerState *st, const LifecycleEvent *ev) {
    if (st->event_count < MAX_EVENTS) {
        st->events[st->event_count++] = *ev;
    }
}

static void reap_worker_tree(
    ActiveWorker *w,
    int64_t grace_kill_after_ns,
    uint64_t *out_tot_w4,
    uint64_t *out_extra_w4,
    uint32_t *out_reaped,
    int *out_wstatus
) {
    uint64_t tot_w4 = 0, extra_w4 = 0;
    uint32_t reaped = 0;
    int wstatus = 0;
    bool worker_reaped = false;
    bool kill_escalated = false;

    uint64_t t0 = now_mono_ns();
    uint64_t deadline = t0 + 3000000000ULL;

    for (;;) {
        if (grace_kill_after_ns >= 0 && !kill_escalated &&
            (int64_t)(now_mono_ns() - t0) >= grace_kill_after_ns) {
            kill_escalated = true;
            write_best_effort(w->kill_fd, "1", 1);
        }
        if (!worker_reaped) {
            struct rusage ru;
            int st_w = 0;
            pid_t wp = wait4(w->pid, &st_w, WNOHANG, &ru);
            if (wp == w->pid) {
                worker_reaped = true;
                wstatus = st_w;
                uint64_t wns = timeval_to_ns(ru.ru_utime) + timeval_to_ns(ru.ru_stime);
                tot_w4 += wns;
                reaped++;
            } else if (wp < 0 && errno == ECHILD) {
                worker_reaped = true;
            }
        }
        for (;;) {
            struct rusage ru;
            int st_e = 0;
            pid_t ep = wait4(-1, &st_e, WNOHANG, &ru);
            if (ep <= 0) break;
            uint64_t ens = timeval_to_ns(ru.ru_utime) + timeval_to_ns(ru.ru_stime);
            if (ep == w->pid && !worker_reaped) {
                worker_reaped = true;
                wstatus = st_e;
            } else {
                extra_w4 += ens;
            }
            tot_w4 += ens;
            reaped++;
        }
        bool pop = is_cgroup_populated(w->events_fd);
        if (worker_reaped && !pop) break;
        if (now_mono_ns() >= deadline) break;
        struct timespec slp = {.tv_sec = 0, .tv_nsec = 100000L}; /* 100 us */
        nanosleep(&slp, NULL);
    }

    *out_tot_w4 = tot_w4;
    *out_extra_w4 = extra_w4;
    *out_reaped = reaped;
    *out_wstatus = wstatus;
}

static int cleanup_worker_fds_and_dir(ActiveWorker *w) {
    if (w->sock_fd >= 0) { close(w->sock_fd); w->sock_fd = -1; }
    if (w->stat_fd >= 0) { close(w->stat_fd); w->stat_fd = -1; }
    if (w->kill_fd >= 0) { close(w->kill_fd); w->kill_fd = -1; }
    if (w->events_fd >= 0) { close(w->events_fd); w->events_fd = -1; }
    int rem = count_cgroup_procs(w->cg_dir);
    (void)rmdir(w->cg_dir);
    w->alive = false;
    return rem;
}

static int spawn_worker(
    ControllerState *st,
    const char *event_type,
    const char *trigger_ep_id,
    const char *reason,
    LifecycleEvent *out_ev
) {
    if (st->worker.alive) return -1;
    uint64_t w0_wall = now_mono_ns();
    uint64_t w0_pcpu = now_proc_cpu_ns();

    st->worker_seq++;
    char wid[96];
    snprintf(wid, sizeof(wid), "nw_%d_%llu", (int)getpid(), (unsigned long long)st->worker_seq);
    char cg_dir[640];
    if (snprintf(cg_dir, sizeof(cg_dir), "%s/%s", st->cgroup_root, wid) >= (int)sizeof(cg_dir)) return -1;
    if (mkdir(cg_dir, 0755) != 0) return -1;

    /* D03: check if cpuset is truly delegated & enforceable on this leaf */
    bool leaf_cpuset_enforced = false;
    if (st->cpuset_delegated && st->pinned_cpu_id >= 0) {
        char cp_path[704];
        snprintf(cp_path, sizeof(cp_path), "%s/cpuset.cpus", cg_dir);
        FILE *cf = fopen(cp_path, "w");
        if (cf) {
            fprintf(cf, "%d\n", st->pinned_cpu_id);
            fclose(cf);
            snprintf(cp_path, sizeof(cp_path), "%s/cpuset.cpus.effective", cg_dir);
            FILE *ef = fopen(cp_path, "r");
            if (ef) {
                char ebuf[64] = {0};
                if (fgets(ebuf, sizeof(ebuf), ef)) {
                    char want[32];
                    snprintf(want, sizeof(want), "%d", st->pinned_cpu_id);
                    ebuf[strcspn(ebuf, "\r\n")] = '\0';
                    if (strcmp(ebuf, want) == 0) leaf_cpuset_enforced = true;
                }
                fclose(ef);
            }
        }
    }
    st->cpuset_enforced = leaf_cpuset_enforced;

    char pbuf[704];
    snprintf(pbuf, sizeof(pbuf), "%s/cgroup.procs", cg_dir);
    int procs_fd = open(pbuf, O_WRONLY | O_CLOEXEC);
    snprintf(pbuf, sizeof(pbuf), "%s/cpu.stat", cg_dir);
    int stat_fd = open(pbuf, O_RDONLY | O_CLOEXEC);
    snprintf(pbuf, sizeof(pbuf), "%s/cgroup.kill", cg_dir);
    int kill_fd = open(pbuf, O_WRONLY | O_CLOEXEC);
    snprintf(pbuf, sizeof(pbuf), "%s/cgroup.events", cg_dir);
    int events_fd = open(pbuf, O_RDONLY | O_CLOEXEC);
    if (procs_fd < 0 || stat_fd < 0 || kill_fd < 0 || events_fd < 0) {
        if (procs_fd >= 0) close(procs_fd);
        if (stat_fd >= 0) close(stat_fd);
        if (kill_fd >= 0) close(kill_fd);
        if (events_fd >= 0) close(events_fd);
        rmdir(cg_dir);
        return -1;
    }

    int sv[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv) != 0) {
        close(procs_fd); close(stat_fd); close(kill_fd); close(events_fd); rmdir(cg_dir);
        return -1;
    }

    pid_t pid = fork();
    if (pid < 0) {
        close(sv[0]); close(sv[1]); close(procs_fd); close(stat_fd); close(kill_fd); close(events_fd); rmdir(cg_dir);
        return -1;
    }
    if (pid == 0) {
        /* Clear O_CLOEXEC on procs_fd not needed since no exec; close parent fds */
        close(sv[0]);
        close(stat_fd);
        close(kill_fd);
        close(events_fd);
        worker_main(sv[1], procs_fd);
        _exit(1);
    }

    close(sv[1]);
    close(procs_fd);

    /* Blocking wait for READY with 5s timeout */
    struct timeval tv = {.tv_sec = 5, .tv_usec = 0};
    setsockopt(sv[0], SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));
    OmegaFrameHdr hdr;
    OmegaReadyMsg ready;
    if (read_all_blocking(sv[0], &hdr, sizeof(hdr)) != 0 ||
        hdr.msg_type != OMEGA_MSG_READY ||
        hdr.payload_len != sizeof(ready) ||
        read_all_blocking(sv[0], &ready, sizeof(ready)) != 0) {
        write_best_effort(kill_fd, "1", 1);
        close(sv[0]); close(stat_fd); close(kill_fd); close(events_fd); rmdir(cg_dir);
        return -1;
    }

    /* Set non-blocking for watchdog ppoll loop */
    int fl = fcntl(sv[0], F_GETFL, 0);
    if (fl >= 0) fcntl(sv[0], F_SETFL, fl | O_NONBLOCK);

    uint64_t cg_after_ready = 0;
    (void)read_cgroup_usage_ns(stat_fd, &cg_after_ready);
    uint64_t w1_pcpu = now_proc_cpu_ns();
    uint64_t w1_wall = now_mono_ns();

    uint64_t spawn_parent_ns = (w1_pcpu >= w0_pcpu) ? (w1_pcpu - w0_pcpu) : 0ULL;
    uint64_t pre_cg_ns = ready.pre_cg_cpu_ns;
    uint64_t total_spawn_ns = spawn_parent_ns + pre_cg_ns + cg_after_ready;

    memset(&st->worker, 0, sizeof(st->worker));
    snprintf(st->worker.worker_id, sizeof(st->worker.worker_id), "%s", wid);
    st->worker.pid = pid;
    st->worker.sock_fd = sv[0];
    snprintf(st->worker.cg_dir, sizeof(st->worker.cg_dir), "%s", cg_dir);
    st->worker.stat_fd = stat_fd;
    st->worker.kill_fd = kill_fd;
    st->worker.events_fd = events_fd;
    st->worker.pre_cg_cpu_ns = pre_cg_ns;
    st->worker.cg_after_ready_ns = cg_after_ready;
    st->worker.rlimit_as_bytes = ready.rlimit_as_bytes;
    st->worker.rlimit_as_applied = ready.rlimit_as_applied;
    st->worker.baseline_rss_bytes = ready.baseline_rss_bytes;
    st->worker.episodes_run = 0;
    st->worker.ep_measured_sum_ns = 0;
    st->worker.last_cg_usage_ns = cg_after_ready;
    st->worker.alive = true;

    LifecycleEvent ev;
    memset(&ev, 0, sizeof(ev));
    snprintf(ev.event_type, sizeof(ev.event_type), "%s", event_type);
    snprintf(ev.worker_id, sizeof(ev.worker_id), "%s", wid);
    snprintf(ev.trigger_episode_id, sizeof(ev.trigger_episode_id), "%s", trigger_ep_id ? trigger_ep_id : "");
    snprintf(ev.reason, sizeof(ev.reason), "%s", reason);
    ev.parent_cpu_ns = spawn_parent_ns;
    ev.worker_pre_cg_cpu_ns = pre_cg_ns;
    ev.cgroup_cpu_ns = cg_after_ready;
    ev.total_cpu_ns = total_spawn_ns;
    ev.wall_ns = (w1_wall >= w0_wall) ? (w1_wall - w0_wall) : 0ULL;
    record_event(st, &ev);
    if (out_ev) *out_ev = ev;
    return 0;
}

static bool retire_worker_clean(
    ControllerState *st,
    const char *trigger_ep_id,
    const char *reason,
    LifecycleEvent *out_ev
) {
    ActiveWorker *w = &st->worker;
    if (!w->alive) return false;

    uint64_t t0_wall = now_mono_ns();
    uint64_t t0_pcpu = now_proc_cpu_ns();

    /* Restore blocking mode with 1s timeout for graceful shutdown ack */
    int fl = fcntl(w->sock_fd, F_GETFL, 0);
    if (fl >= 0) fcntl(w->sock_fd, F_SETFL, fl & ~O_NONBLOCK);
    struct timeval tv = {.tv_sec = 1, .tv_usec = 0};
    setsockopt(w->sock_fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

    if (send_frame(w->sock_fd, OMEGA_MSG_SHUTDOWN_REQ, NULL, 0) == 0) {
        OmegaFrameHdr hdr;
        OmegaShutdownAck ack;
        if (read_all_blocking(w->sock_fd, &hdr, sizeof(hdr)) == 0 &&
            hdr.msg_type == OMEGA_MSG_SHUTDOWN_ACK &&
            hdr.payload_len == sizeof(ack)) {
            (void)read_all_blocking(w->sock_fd, &ack, sizeof(ack));
        }
    } else {
        write_best_effort(w->kill_fd, "1", 1);
    }

    uint64_t tot_w4 = 0, extra_w4 = 0;
    uint32_t reaped = 0;
    int wst = 0;
    reap_worker_tree(w, 150000000LL, &tot_w4, &extra_w4, &reaped, &wst);

    uint64_t cg_final = 0;
    (void)read_cgroup_usage_ns(w->stat_fd, &cg_final);
    int rem_procs = cleanup_worker_fds_and_dir(w);

    uint64_t t1_pcpu = now_proc_cpu_ns();
    uint64_t t1_wall = now_mono_ns();

    uint64_t teardown_parent_ns = (t1_pcpu >= t0_pcpu) ? (t1_pcpu - t0_pcpu) : 0ULL;
    uint64_t accounted_cg = w->cg_after_ready_ns + w->ep_measured_sum_ns;
    uint64_t idle_teardown_cg_ns = (cg_final >= accounted_cg) ? (cg_final - accounted_cg) : 0ULL;
    bool cg_conserved = (w->cg_after_ready_ns + w->ep_measured_sum_ns + idle_teardown_cg_ns == cg_final);

    LifecycleEvent ev;
    memset(&ev, 0, sizeof(ev));
    snprintf(ev.event_type, sizeof(ev.event_type), "CLEAN_RETIRE");
    snprintf(ev.worker_id, sizeof(ev.worker_id), "%s", w->worker_id);
    snprintf(ev.trigger_episode_id, sizeof(ev.trigger_episode_id), "%s", trigger_ep_id ? trigger_ep_id : "");
    snprintf(ev.reason, sizeof(ev.reason), "%s", reason);
    ev.parent_cpu_ns = teardown_parent_ns;
    ev.worker_pre_cg_cpu_ns = 0ULL;
    ev.cgroup_cpu_ns = idle_teardown_cg_ns;
    ev.total_cpu_ns = teardown_parent_ns + idle_teardown_cg_ns;
    ev.wall_ns = (t1_wall >= t0_wall) ? (t1_wall - t0_wall) : 0ULL;
    ev.reaped_pids = reaped;
    ev.cg_procs_remaining = rem_procs;
    ev.has_lifetime = true;
    ev.lifetime_cg_total_ns = cg_final;
    ev.lifetime_ep_sum_ns = w->ep_measured_sum_ns;
    ev.lifetime_boot_cg_ns = w->cg_after_ready_ns;
    ev.lifetime_idle_teardown_cg_ns = idle_teardown_cg_ns;
    ev.lifetime_cg_conserved = cg_conserved;
    ev.lifetime_wait4_total_ns = tot_w4;
    ev.lifetime_cg_plus_precg_vs_wait4_diff_ns = (int64_t)(w->pre_cg_cpu_ns + cg_final) - (int64_t)tot_w4;

    record_event(st, &ev);
    if (out_ev) *out_ev = ev;
    return true;
}

/* Watchdog ppoll timeout calculation: strictly bounded by remaining CPU/wall budget (D02/D03) */
static uint64_t compute_watchdog_timeout_ns(
    uint64_t max_cpu_ns,
    uint64_t max_wall_ns,
    uint64_t live_comb_ns,
    uint64_t live_wall_ns,
    bool is_first_poll
) {
    uint64_t rem_cpu = (max_cpu_ns > live_comb_ns) ? (max_cpu_ns - live_comb_ns) : 0ULL;
    uint64_t rem_wall = (max_wall_ns > live_wall_ns) ? (max_wall_ns - live_wall_ns) : 0ULL;
    uint64_t rem_min = (rem_cpu < rem_wall) ? rem_cpu : rem_wall;
    if (rem_min == 0ULL) return 0ULL;

    const uint64_t fine_ns = 100000ULL;    /* 100 us */
    const uint64_t coarse_ns = 8000000ULL; /* 8 ms */
    uint64_t fine_cap = (rem_min < fine_ns) ? rem_min : fine_ns;
    uint64_t coarse_cap = (rem_min < coarse_ns) ? rem_min : coarse_ns;

    if (is_first_poll) {
        uint64_t q = rem_min / 4ULL;
        uint64_t cap = (q < 250000ULL) ? q : 250000ULL;
        if (cap < fine_cap) cap = fine_cap;
        return (cap < coarse_cap) ? cap : coarse_cap;
    }
    if (rem_min <= 800000ULL) return fine_cap;
    uint64_t backoff = (rem_min * 45ULL) / 100ULL;
    if (backoff < fine_cap) backoff = fine_cap;
    return (backoff < coarse_cap) ? backoff : coarse_cap;
}

static void print_lifecycle_summary_json(const ControllerState *st) {
    uint64_t spawns = 0, retires = 0, kills = 0;
    uint64_t spawn_cpu = 0, spawn_wall = 0, td_cpu = 0, td_wall = 0;
    bool all_retire_conserved = true;
    int64_t max_abs_w4_diff = -1;

    for (size_t i = 0; i < st->event_count; ++i) {
        const LifecycleEvent *e = &st->events[i];
        if (strcmp(e->event_type, "COLD_SPAWN") == 0 || strcmp(e->event_type, "RESPAWN") == 0) {
            spawns++;
            spawn_cpu += e->total_cpu_ns;
            spawn_wall += e->wall_ns;
        } else {
            retires++;
            if (strcmp(e->event_type, "KILL_RETIRE") == 0) kills++;
            td_cpu += e->total_cpu_ns;
            td_wall += e->wall_ns;
            if (!e->lifetime_cg_conserved) all_retire_conserved = false;
            int64_t ad = e->lifetime_cg_plus_precg_vs_wait4_diff_ns;
            if (ad < 0) ad = -ad;
            if (ad > max_abs_w4_diff) max_abs_w4_diff = ad;
        }
    }
    uint64_t unretired = (spawns >= retires) ? (spawns - retires) : 0ULL;
    const char *comp = (unretired == 0ULL) ? "COMPLETE" : "PARTIAL";
    bool all_ok = (unretired == 0ULL) && all_retire_conserved;
    uint64_t tot_lc = st->runtime_init_cpu_ns + spawn_cpu + td_cpu;

    printf("{\"cmd\":\"LIFECYCLE_SUMMARY\",\"lifecycle_completeness_status\":\"%s\","
           "\"unretired_workers_count\":%llu,\"runtime_init_cpu_ns\":%llu,"
           "\"runtime_init_wall_ns\":%llu,\"worker_spawns_count\":%llu,"
           "\"worker_retires_count\":%llu,\"worker_kills_count\":%llu,"
           "\"total_worker_spawn_cpu_ns\":%llu,\"total_worker_spawn_wall_ns\":%llu,"
           "\"total_worker_teardown_cpu_ns\":%llu,\"total_worker_teardown_wall_ns\":%llu,"
           "\"total_worker_lifecycle_cpu_ns\":%llu,\"worker_lifetime_conservation_all_ok\":%s,",
           comp,
           (unsigned long long)unretired,
           (unsigned long long)st->runtime_init_cpu_ns,
           (unsigned long long)st->runtime_init_wall_ns,
           (unsigned long long)spawns,
           (unsigned long long)retires,
           (unsigned long long)kills,
           (unsigned long long)spawn_cpu,
           (unsigned long long)spawn_wall,
           (unsigned long long)td_cpu,
           (unsigned long long)td_wall,
           (unsigned long long)tot_lc,
           all_ok ? "true" : "false");
    if (max_abs_w4_diff >= 0) {
        printf("\"max_abs_lifetime_cg_vs_wait4_diff_ns\":%lld,", (long long)max_abs_w4_diff);
    } else {
        printf("\"max_abs_lifetime_cg_vs_wait4_diff_ns\":null,");
    }
    printf("\"events\":[");
    for (size_t i = 0; i < st->event_count; ++i) {
        const LifecycleEvent *e = &st->events[i];
        if (i > 0) printf(",");
        printf("{\"event_type\":\"%s\",\"worker_instance_id\":\"%s\","
               "\"trigger_episode_id\":\"%s\",\"reason\":\"%s\","
               "\"parent_cpu_ns\":%llu,\"worker_pre_cgroup_cpu_ns\":%llu,"
               "\"cgroup_cpu_ns\":%llu,\"total_cpu_ns\":%llu,\"wall_ns\":%llu,"
               "\"reaped_pids\":%u,\"cgroup_procs_remaining\":%d",
               e->event_type, e->worker_id, e->trigger_episode_id, e->reason,
               (unsigned long long)e->parent_cpu_ns,
               (unsigned long long)e->worker_pre_cg_cpu_ns,
               (unsigned long long)e->cgroup_cpu_ns,
               (unsigned long long)e->total_cpu_ns,
               (unsigned long long)e->wall_ns,
               e->reaped_pids, e->cg_procs_remaining);
        if (e->has_lifetime) {
            printf(",\"lifetime_cg_total_ns\":%llu,\"lifetime_ep_sum_ns\":%llu,"
                   "\"lifetime_boot_cg_ns\":%llu,\"lifetime_idle_teardown_cg_ns\":%llu,"
                   "\"lifetime_cg_conserved\":%s,\"lifetime_wait4_total_ns\":%llu,"
                   "\"lifetime_cg_plus_precg_vs_wait4_diff_ns\":%lld",
                   (unsigned long long)e->lifetime_cg_total_ns,
                   (unsigned long long)e->lifetime_ep_sum_ns,
                   (unsigned long long)e->lifetime_boot_cg_ns,
                   (unsigned long long)e->lifetime_idle_teardown_cg_ns,
                   e->lifetime_cg_conserved ? "true" : "false",
                   (unsigned long long)e->lifetime_wait4_total_ns,
                   (long long)e->lifetime_cg_plus_precg_vs_wait4_diff_ns);
        }
        printf("}");
    }
    printf("]}\n");
    fflush(stdout);
}

static void handle_run_cmd(ControllerState *st, const char *line) {
    /* RUN ep_id mode task_kind seed total_iters max_cpu_ns max_wall_ns max_ops decl_ops
     *     stride coop_res_cpu_ns coop_res_wall_ns force_pause_ops force_fresh force_retire_after ckpt_hex */
    char ep_id[96] = {0};
    unsigned int mode = 0, task_kind = 0, seed = 0, force_fresh = 0, force_retire_after = 0;
    unsigned long long total_iters = 0, max_cpu_ns = 0, max_wall_ns = 0;
    unsigned long long max_ops = 0, decl_ops = 0, stride = 0;
    unsigned long long coop_res_cpu_ns = 0, coop_res_wall_ns = 0, force_pause_ops = 0;
    char ckpt_hex[256] = {0};

    uint64_t admit_wall0 = now_mono_ns();
    uint64_t admit_cpu0 = now_proc_cpu_ns();

    int n = sscanf(line,
        "RUN %95s %u %u %u %llu %llu %llu %llu %llu %llu %llu %llu %llu %u %u %255s",
        ep_id, &mode, &task_kind, &seed, &total_iters, &max_cpu_ns, &max_wall_ns,
        &max_ops, &decl_ops, &stride, &coop_res_cpu_ns, &coop_res_wall_ns,
        &force_pause_ops, &force_fresh, &force_retire_after, ckpt_hex);

    const char *reject_reason = NULL;
    bool has_ckpt = false;
    OmegaCheckpointV1 in_ckpt;
    memset(&in_ckpt, 0, sizeof(in_ckpt));
    uint64_t ckpt_io_cpu_ns = 0ULL;

    if (n != 16) {
        reject_reason = "MALFORMED_COMMAND_SYNTAX";
    } else if (mode != OMEGA_MODE_N0_PLAIN && mode != OMEGA_MODE_N1_BOUNDED) {
        reject_reason = "INVALID_EXECUTION_MODE";
    } else if (max_cpu_ns == 0ULL || max_wall_ns == 0ULL) {
        reject_reason = "INVALID_ZERO_BUDGET";
    } else if (task_kind != OMEGA_TASK_LCG_V1 &&
               task_kind != OMEGA_TASK_NONCOOP_SPIN &&
               task_kind != OMEGA_TASK_FORK_ESCAPE) {
        reject_reason = "UNSUPPORTED_TASK_KIND";
    } else if (task_kind == OMEGA_TASK_LCG_V1) {
        if (total_iters == 0ULL || total_iters > OMEGA_HARD_MAX_TOTAL_ITERS) {
            reject_reason = "INVALID_TOTAL_ITERS_OUT_OF_RANGE";
        } else if (mode == OMEGA_MODE_N1_BOUNDED) {
            if (max_ops == 0ULL || max_ops > OMEGA_HARD_MAX_OPS_PER_SLICE) {
                reject_reason = "EXCEEDS_HARD_MAX_OPS_PER_SLICE";
            } else if (stride < OMEGA_MIN_CHECK_STRIDE || stride > OMEGA_MAX_CHECK_STRIDE) {
                reject_reason = "INVALID_CHECK_STRIDE";
            } else if (decl_ops == 0ULL || decl_ops > OMEGA_HARD_MAX_OPS_PER_SLICE ||
                       decl_ops < stride || decl_ops != max_ops) {
                reject_reason = "FALSE_OR_MISMATCHED_DECLARED_OPS_BOUND";
            } else if (coop_res_cpu_ns >= max_cpu_ns) {
                reject_reason = "INFEASIBLE_COOP_CPU_RESERVE";
            } else if (coop_res_wall_ns >= max_wall_ns) {
                reject_reason = "INFEASIBLE_COOP_WALL_RESERVE";
            }
        }
    }

    if (!reject_reason && strcmp(ckpt_hex, "NONE") != 0) {
        uint64_t ck_dec0 = now_proc_cpu_ns();
        if (mode != OMEGA_MODE_N1_BOUNDED || task_kind != OMEGA_TASK_LCG_V1) {
            reject_reason = "CHECKPOINT_NOT_ALLOWED_FOR_MODE_OR_TASK";
        } else if (hex_decode_exact(ckpt_hex, (uint8_t *)&in_ckpt, sizeof(in_ckpt)) != 0) {
            reject_reason = "CORRUPT_CHECKPOINT_HEX_OR_SIZE";
        } else {
            int verr = omega_ckpt_validate(&in_ckpt, task_kind, seed, total_iters);
            if (verr != 0) {
                if (verr == -6) reject_reason = "CORRUPT_CHECKPOINT_CHECKSUM_MISMATCH";
                else if (verr == -1 || verr == -2 || verr == -3 || verr == -4 || verr == -5)
                    reject_reason = "INVALID_CHECKPOINT_HEADER_OR_VERSION";
                else reject_reason = "SEMANTICALLY_INVALID_CHECKPOINT_STATE";
            } else {
                has_ckpt = true;
            }
        }
        ckpt_io_cpu_ns += (now_proc_cpu_ns() - ck_dec0);
    }

    if (reject_reason != NULL) {
        uint64_t rej_cpu_ns = now_proc_cpu_ns() - admit_cpu0;
        uint64_t rej_wall_ns = now_mono_ns() - admit_wall0;
        printf("{\"cmd\":\"RUN_RESULT\",\"episode_id\":\"%s\",\"mode\":\"%s\",\"task_kind\":%u,"
               "\"admitted\":false,\"status\":\"ADMISSION_REJECTED\",\"reject_reason\":\"%s\","
               "\"worker_spawned\":false,\"worker_instance_id\":null,\"worker_pid\":null,"
               "\"measured_cpu_ns\":0,\"parent_monitor_cpu_ns\":%llu,\"combined_cpu_ns\":%llu,"
               "\"measured_wall_ns\":%llu,\"checkpoint_io_cpu_ns\":%llu,"
               "\"ops_executed_this_slice\":0,\"completed_iters\":0,\"total_iters\":%llu,"
               "\"hard_killed\":false,\"worker_recycled_after_episode\":false,"
               "\"cgroup_procs_remaining_after_cleanup\":0,\"output\":\"<ABSTAIN>\","
               "\"output_bytes_len\":0,\"has_checkpoint\":false,\"checkpoint_hex\":null,"
               "\"checkpoint_bytes\":0,\"attributed_spawn_cpu_ns\":0,\"attributed_spawn_wall_ns\":0,"
               "\"attributed_teardown_cpu_ns\":0,\"attributed_teardown_wall_ns\":0}\n",
               ep_id, (mode == OMEGA_MODE_N1_BOUNDED) ? "N1" : "N0", task_kind, reject_reason,
               (unsigned long long)rej_cpu_ns, (unsigned long long)rej_cpu_ns,
               (unsigned long long)rej_wall_ns, (unsigned long long)ckpt_io_cpu_ns,
               (unsigned long long)total_iters);
        fflush(stdout);
        return;
    }

    /* Admit cost paid before spawn/episode boundary is folded into parent_monitor_cpu_ns! */
    uint64_t admit_pre_cpu_ns = now_proc_cpu_ns() - admit_cpu0;

    /* 1. Ensure clean worker (handle force_fresh & cold spawn transparently) */
    uint64_t attr_spawn_cpu = 0, attr_spawn_wall = 0;
    uint64_t attr_td_cpu = 0, attr_td_wall = 0;
    bool spawned_this_ep = false;

    if (force_fresh && st->worker.alive) {
        LifecycleEvent rev;
        if (retire_worker_clean(st, ep_id, "FORCE_FRESH_PRE_RETIRE", &rev)) {
            attr_td_cpu += rev.total_cpu_ns;
            attr_td_wall += rev.wall_ns;
        }
    }
    if (!st->worker.alive) {
        LifecycleEvent sev;
        const char *ev_t = (st->worker_seq == 0) ? "COLD_SPAWN" : "RESPAWN";
        if (spawn_worker(st, ev_t, ep_id, "DEMAND_SPAWN", &sev) != 0) {
            printf("{\"cmd\":\"RUN_RESULT\",\"episode_id\":\"%s\",\"admitted\":false,"
                   "\"status\":\"BLOCKED_SPAWN_FAILED\"}\n", ep_id);
            fflush(stdout);
            return;
        }
        attr_spawn_cpu = sev.total_cpu_ns;
        attr_spawn_wall = sev.wall_ns;
        spawned_this_ep = true;
    }

    ActiveWorker *w = &st->worker;
    uint64_t ep_index = w->episodes_run;
    bool is_cold_start = (ep_index == 0ULL);
    bool worker_reused = (ep_index > 0ULL);
    char wid_copy[96];
    snprintf(wid_copy, sizeof(wid_copy), "%s", w->worker_id);
    pid_t wpid_copy = w->pid;

    /* 2. Outer episode metering boundary (includes pre-episode admission/ckpt decode cost!) */
    uint64_t wall0 = now_mono_ns();
    uint64_t pcpu0 = now_proc_cpu_ns();
    uint64_t cg0 = 0;
    (void)read_cgroup_usage_ns(w->stat_fd, &cg0);

    OmegaExecReq req;
    memset(&req, 0, sizeof(req));
    req.magic = OMEGA_PROTO_MAGIC;
    req.mode = mode;
    req.task_kind = task_kind;
    req.seed = seed;
    req.total_iters = total_iters;
    req.max_ops_per_slice = max_ops;
    req.declared_ops_per_slice = decl_ops;
    req.check_stride = stride;
    if (mode == OMEGA_MODE_N1_BOUNDED) {
        req.coop_stop_cpu_ns = (max_cpu_ns > coop_res_cpu_ns) ? (max_cpu_ns - coop_res_cpu_ns) : 0ULL;
        req.coop_stop_wall_ns = (max_wall_ns > coop_res_wall_ns) ? (max_wall_ns - coop_res_wall_ns) : 0ULL;
    }
    req.force_pause_after_ops = force_pause_ops;
    req.has_checkpoint = has_ckpt ? 1U : 0U;
    if (has_ckpt) req.checkpoint = in_ckpt;

    (void)send_frame(w->sock_fd, OMEGA_MSG_EXEC_REQ, &req, sizeof(req));

    /* 3. Non-blocking incremental frame reader + nanosecond ppoll(2) watchdog (headroom = 0.0) */
    uint8_t rbuf[sizeof(OmegaFrameHdr) + sizeof(OmegaExecResp)];
    size_t rlen = 0;
    bool got_resp = false;
    bool hard_killed = false;
    const char *term_reason = "NORMAL";
    bool has_trig = false;
    uint64_t trig_wall_ts = 0, trig_child = 0, trig_parent = 0, trig_comb = 0, trig_wall = 0;
    uint64_t poll_iters = 0, req_wait_sum = 0, act_wait_sum = 0;

    for (;;) {
        for (;;) {
            ssize_t rn = recv(w->sock_fd, rbuf + rlen, sizeof(rbuf) - rlen, 0);
            if (rn > 0) {
                rlen += (size_t)rn;
                if (rlen == sizeof(rbuf)) { got_resp = true; break; }
            } else if (rn == 0) {
                hard_killed = true;
                term_reason = "WORKER_EOF_CRASH";
                break;
            } else {
                if (errno == EINTR) continue;
                if (errno == EAGAIN || errno == EWOULDBLOCK) break;
                hard_killed = true;
                term_reason = "WORKER_IPC_ERROR";
                break;
            }
        }
        if (got_resp || hard_killed) break;

        uint64_t nw = now_mono_ns();
        uint64_t np = now_proc_cpu_ns();
        uint64_t ncg = cg0;
        (void)read_cgroup_usage_ns(w->stat_fd, &ncg);

        uint64_t live_child = (ncg >= cg0) ? (ncg - cg0) : 0ULL;
        uint64_t live_parent = admit_pre_cpu_ns + ((np >= pcpu0) ? (np - pcpu0) : 0ULL);
        uint64_t live_comb = live_child + live_parent;
        uint64_t live_wall = (nw >= wall0) ? (nw - wall0) : 0ULL;

        if (live_comb >= max_cpu_ns) {
            hard_killed = true;
            term_reason = "WATCHDOG_CPU_LIMIT";
            has_trig = true;
            trig_wall_ts = nw;
            trig_child = live_child;
            trig_parent = live_parent;
            trig_comb = live_comb;
            trig_wall = live_wall;
            break;
        }
        if (live_wall >= max_wall_ns) {
            hard_killed = true;
            term_reason = "WATCHDOG_WALL_LIMIT";
            has_trig = true;
            trig_wall_ts = nw;
            trig_child = live_child;
            trig_parent = live_parent;
            trig_comb = live_comb;
            trig_wall = live_wall;
            break;
        }

        uint64_t to_ns = compute_watchdog_timeout_ns(max_cpu_ns, max_wall_ns, live_comb, live_wall, poll_iters == 0);
        struct pollfd pfd = {.fd = w->sock_fd, .events = POLLIN | POLLHUP | POLLERR, .revents = 0};
        struct timespec ts = {.tv_sec = (time_t)(to_ns / 1000000000ULL), .tv_nsec = (long)(to_ns % 1000000000ULL)};
        uint64_t wt0 = now_mono_ns();
        (void)ppoll(&pfd, 1, &ts, NULL);
        act_wait_sum += (now_mono_ns() - wt0);
        req_wait_sum += to_ns;
        poll_iters++;
    }

    OmegaExecResp resp;
    memset(&resp, 0, sizeof(resp));
    if (got_resp) {
        OmegaFrameHdr rhdr;
        memcpy(&rhdr, rbuf, sizeof(rhdr));
        memcpy(&resp, rbuf + sizeof(rhdr), sizeof(resp));
        if (rhdr.msg_type != OMEGA_MSG_EXEC_RESP || rhdr.payload_len != sizeof(resp)) {
            hard_killed = true;
            term_reason = "WORKER_BAD_FRAME";
            got_resp = false;
        }
    }

    /* Post-reply escaped-daemon security check */
    if (!hard_killed && got_resp && count_cgroup_procs(w->cg_dir) > 1) {
        hard_killed = true;
        term_reason = "ESCAPED_DESCENDANT_PROC";
        got_resp = false;
        uint64_t nw = now_mono_ns();
        uint64_t np = now_proc_cpu_ns();
        uint64_t ncg = cg0;
        (void)read_cgroup_usage_ns(w->stat_fd, &ncg);
        has_trig = true;
        trig_wall_ts = nw;
        trig_child = (ncg >= cg0) ? (ncg - cg0) : 0ULL;
        trig_parent = admit_pre_cpu_ns + ((np >= pcpu0) ? (np - pcpu0) : 0ULL);
        trig_comb = trig_child + trig_parent;
        trig_wall = (nw >= wall0) ? (nw - wall0) : 0ULL;
    }

    /* 4. Finalize episode accounting & cleanup */
    uint64_t measured_cpu_ns = 0;
    uint64_t term_lat_ns = 0;
    int cg_procs_rem = 0;
    bool worker_recycled = false;
    uint32_t reaped_cnt = 0;
    uint64_t pcpu1 = 0, wall1 = 0;
    const char *status_str = "COMPLETED";
    char out_buf[OMEGA_MAX_OUTPUT_BYTES + 1] = {0};
    uint32_t out_len = 0;
    bool out_has_ckpt = false;
    char out_ckpt_hex[OMEGA_CKPT_MAX_BYTES * 2 + 1] = {0};
    uint64_t out_completed_iters = 0;
    bool has_worker_self_cpu = false;
    uint64_t worker_self_cpu_ns = 0;
    bool has_worker_ch_ru = false;
    uint64_t worker_ch_ru_ns = 0;

    if (hard_killed) {
        status_str = "OS_HARD_KILLED";
        snprintf(out_buf, sizeof(out_buf), "<ABSTAIN>");
        out_len = 0;

        write_best_effort(w->kill_fd, "1", 1);
        uint64_t tot_w4 = 0, extra_w4 = 0;
        int wst = 0;
        reap_worker_tree(w, -1LL, &tot_w4, &extra_w4, &reaped_cnt, &wst);
        uint64_t reap_done = now_mono_ns();
        if (has_trig && reap_done >= trig_wall_ts) term_lat_ns = reap_done - trig_wall_ts;

        uint64_t cg_final = cg0;
        (void)read_cgroup_usage_ns(w->stat_fd, &cg_final);
        measured_cpu_ns = (cg_final >= cg0) ? (cg_final - cg0) : 0ULL;

        w->episodes_run++;
        w->ep_measured_sum_ns += measured_cpu_ns;
        w->last_cg_usage_ns = cg_final;

        cg_procs_rem = cleanup_worker_fds_and_dir(w);
        worker_recycled = true;

        uint64_t acc_cg = w->cg_after_ready_ns + w->ep_measured_sum_ns;
        uint64_t idle_prior = (cg_final >= acc_cg) ? (cg_final - acc_cg) : 0ULL;
        bool cg_cons = (w->cg_after_ready_ns + w->ep_measured_sum_ns + idle_prior == cg_final);

        LifecycleEvent kev;
        memset(&kev, 0, sizeof(kev));
        snprintf(kev.event_type, sizeof(kev.event_type), "KILL_RETIRE");
        snprintf(kev.worker_id, sizeof(kev.worker_id), "%s", wid_copy);
        snprintf(kev.trigger_episode_id, sizeof(kev.trigger_episode_id), "%s", ep_id);
        snprintf(kev.reason, sizeof(kev.reason), "%s", term_reason);
        kev.parent_cpu_ns = 0ULL; /* Already inside episode parent_monitor_cpu_ns: zero double-count */
        kev.worker_pre_cg_cpu_ns = 0ULL;
        kev.cgroup_cpu_ns = idle_prior;
        kev.total_cpu_ns = idle_prior;
        kev.wall_ns = 0ULL;
        kev.reaped_pids = reaped_cnt;
        kev.cg_procs_remaining = cg_procs_rem;
        kev.has_lifetime = true;
        kev.lifetime_cg_total_ns = cg_final;
        kev.lifetime_ep_sum_ns = w->ep_measured_sum_ns;
        kev.lifetime_boot_cg_ns = w->cg_after_ready_ns;
        kev.lifetime_idle_teardown_cg_ns = idle_prior;
        kev.lifetime_cg_conserved = cg_cons;
        kev.lifetime_wait4_total_ns = tot_w4;
        kev.lifetime_cg_plus_precg_vs_wait4_diff_ns = (int64_t)(w->pre_cg_cpu_ns + cg_final) - (int64_t)tot_w4;
        record_event(st, &kev);

        pcpu1 = now_proc_cpu_ns();
        wall1 = now_mono_ns();
    } else {
        uint64_t cg1 = cg0;
        (void)read_cgroup_usage_ns(w->stat_fd, &cg1);
        measured_cpu_ns = (cg1 >= cg0) ? (cg1 - cg0) : 0ULL;
        w->episodes_run++;
        w->ep_measured_sum_ns += measured_cpu_ns;
        w->last_cg_usage_ns = cg1;

        has_worker_self_cpu = true;
        worker_self_cpu_ns = resp.worker_self_cpu_ns;
        has_worker_ch_ru = true;
        worker_ch_ru_ns = resp.worker_children_rusage_delta_ns;
        reaped_cnt = resp.reaped_in_worker;

        if (resp.status == OMEGA_STAT_COMPLETED) {
            status_str = "COMPLETED";
            out_completed_iters = total_iters;
            size_t clen = (resp.output_len < OMEGA_MAX_OUTPUT_BYTES) ? resp.output_len : OMEGA_MAX_OUTPUT_BYTES;
            memcpy(out_buf, resp.output, clen);
            out_buf[clen] = '\0';
            out_len = (uint32_t)clen;
        } else if (resp.status == OMEGA_STAT_COOP_BUDGET_PAUSED ||
                   resp.status == OMEGA_STAT_OP_LIMIT_PAUSED ||
                   resp.status == OMEGA_STAT_FORCE_PAUSED) {
            status_str = (resp.status == OMEGA_STAT_COOP_BUDGET_PAUSED)
                ? "COOP_BUDGET_PAUSED"
                : ((resp.status == OMEGA_STAT_OP_LIMIT_PAUSED) ? "OP_LIMIT_PAUSED" : "FORCE_PAUSED");
            snprintf(out_buf, sizeof(out_buf), "<ABSTAIN>");
            out_len = 0;

            /* Controller-side checkpoint verification, hex-serialization & optional file persistence (FULLY METERED!) */
            uint64_t ck_io0 = now_proc_cpu_ns();
            if (resp.has_checkpoint &&
                omega_ckpt_validate(&resp.checkpoint, task_kind, seed, total_iters) == 0) {
                out_has_ckpt = true;
                out_completed_iters = resp.checkpoint.completed_iters;
                hex_encode((const uint8_t *)&resp.checkpoint, sizeof(resp.checkpoint), out_ckpt_hex);
                if (st->has_ckpt_dir) {
                    char ck_path[640];
                    snprintf(ck_path, sizeof(ck_path), "%s/%s.ckpt", st->ckpt_dir, ep_id);
                    int cfd = open(ck_path, O_WRONLY | O_CREAT | O_TRUNC, 0600);
                    if (cfd >= 0) {
                        write_best_effort(cfd, &resp.checkpoint, sizeof(resp.checkpoint));
                        close(cfd);
                    }
                }
            } else {
                status_str = "CHECKPOINT_CORRUPT_FROM_WORKER";
            }
            ckpt_io_cpu_ns += (now_proc_cpu_ns() - ck_io0) + resp.worker_ckpt_ser_cpu_ns;
        } else {
            status_str = (resp.status == OMEGA_STAT_REJECTED_IN_WORKER) ? "REJECTED_IN_WORKER" : "RUNTIME_ERROR";
            snprintf(out_buf, sizeof(out_buf), "<ABSTAIN>");
            out_len = 0;
        }

        pcpu1 = now_proc_cpu_ns();
        wall1 = now_mono_ns();

        if (resp.dirty_flags != OMEGA_DIRTY_NONE || force_retire_after) {
            LifecycleEvent rev;
            const char *rreason = (resp.dirty_flags != OMEGA_DIRTY_NONE) ? "DIRTY_WORKER_RECYCLE" : "POLICY_RETIRE";
            if (retire_worker_clean(st, ep_id, rreason, &rev)) {
                attr_td_cpu += rev.total_cpu_ns;
                attr_td_wall += rev.wall_ns;
                cg_procs_rem = rev.cg_procs_remaining;
                worker_recycled = true;
            }
        }
    }

    uint64_t parent_mon_ns = admit_pre_cpu_ns + ((pcpu1 >= pcpu0) ? (pcpu1 - pcpu0) : 0ULL);
    uint64_t combined_cpu_ns = measured_cpu_ns + parent_mon_ns;
    uint64_t measured_wall_ns = (wall1 >= wall0) ? (wall1 - wall0) : 0ULL;
    uint64_t cold_full_cpu_ns = attr_spawn_cpu + combined_cpu_ns + attr_td_cpu;
    uint64_t cold_full_wall_ns = attr_spawn_wall + measured_wall_ns + attr_td_wall;

    char esc_out[256];
    json_escape_str(out_buf, esc_out, sizeof(esc_out));

    printf("{\"cmd\":\"RUN_RESULT\",\"episode_id\":\"%s\",\"mode\":\"%s\",\"task_kind\":%u,"
           "\"seed\":%u,\"total_iters\":%llu,\"admitted\":true,\"status\":\"%s\","
           "\"termination_reason\":\"%s\",\"worker_spawned\":%s,"
           "\"worker_instance_id\":\"%s\",\"worker_pid\":%d,\"worker_episode_index\":%llu,"
           "\"is_cold_start\":%s,\"worker_reused\":%s,"
           "\"budget_cpu_ns\":%llu,\"budget_wall_ns\":%llu,"
           "\"measured_cpu_ns\":%llu,\"parent_monitor_cpu_ns\":%llu,\"combined_cpu_ns\":%llu,"
           "\"measured_wall_ns\":%llu,\"checkpoint_io_cpu_ns\":%llu,"
           "\"ops_executed_this_slice\":%llu,\"completed_iters\":%llu,\"pause_trigger_kind\":%u,"
           "\"hard_killed\":%s,\"termination_latency_ns\":%llu,"
           "\"worker_recycled_after_episode\":%s,\"dirty_flags\":%u,"
           "\"reaped_process_count\":%u,\"cgroup_procs_remaining_after_cleanup\":%d,"
           "\"poll_iterations\":%llu,\"requested_wait_ns_sum\":%llu,\"actual_wait_ns_sum\":%llu,"
           "\"output\":\"%s\",\"output_bytes_len\":%u,\"has_checkpoint\":%s,",
           ep_id, (mode == OMEGA_MODE_N1_BOUNDED) ? "N1" : "N0", task_kind,
           seed, (unsigned long long)total_iters, status_str,
           term_reason, spawned_this_ep ? "true" : "false",
           wid_copy, (int)wpid_copy, (unsigned long long)ep_index,
           is_cold_start ? "true" : "false", worker_reused ? "true" : "false",
           (unsigned long long)max_cpu_ns, (unsigned long long)max_wall_ns,
           (unsigned long long)measured_cpu_ns, (unsigned long long)parent_mon_ns,
           (unsigned long long)combined_cpu_ns, (unsigned long long)measured_wall_ns,
           (unsigned long long)ckpt_io_cpu_ns,
           (unsigned long long)resp.ops_executed_this_slice,
           (unsigned long long)out_completed_iters, resp.pause_trigger_kind,
           hard_killed ? "true" : "false", (unsigned long long)term_lat_ns,
           worker_recycled ? "true" : "false", resp.dirty_flags,
           reaped_cnt, cg_procs_rem,
           (unsigned long long)poll_iters, (unsigned long long)req_wait_sum, (unsigned long long)act_wait_sum,
           esc_out, out_len, out_has_ckpt ? "true" : "false");

    if (out_has_ckpt) {
        printf("\"checkpoint_hex\":\"%s\",\"checkpoint_bytes\":%zu,", out_ckpt_hex, sizeof(OmegaCheckpointV1));
    } else {
        printf("\"checkpoint_hex\":null,\"checkpoint_bytes\":0,");
    }
    if (has_worker_self_cpu) printf("\"worker_self_cpu_ns\":%llu,", (unsigned long long)worker_self_cpu_ns);
    else printf("\"worker_self_cpu_ns\":null,");
    if (has_worker_ch_ru) printf("\"worker_children_rusage_delta_ns\":%llu,", (unsigned long long)worker_ch_ru_ns);
    else printf("\"worker_children_rusage_delta_ns\":null,");
    if (has_trig) {
        printf("\"trigger_observed_child_cpu_ns\":%llu,\"trigger_observed_parent_cpu_ns\":%llu,"
               "\"trigger_observed_combined_cpu_ns\":%llu,\"trigger_observed_wall_ns\":%llu,",
               (unsigned long long)trig_child, (unsigned long long)trig_parent,
               (unsigned long long)trig_comb, (unsigned long long)trig_wall);
    } else {
        printf("\"trigger_observed_child_cpu_ns\":null,\"trigger_observed_parent_cpu_ns\":null,"
               "\"trigger_observed_combined_cpu_ns\":null,\"trigger_observed_wall_ns\":null,");
    }
    printf("\"attributed_spawn_cpu_ns\":%llu,\"attributed_spawn_wall_ns\":%llu,"
           "\"attributed_teardown_cpu_ns\":%llu,\"attributed_teardown_wall_ns\":%llu,"
           "\"episode_total_with_lifecycle_cpu_ns\":%llu,\"episode_total_with_lifecycle_wall_ns\":%llu}\n",
           (unsigned long long)attr_spawn_cpu, (unsigned long long)attr_spawn_wall,
           (unsigned long long)attr_td_cpu, (unsigned long long)attr_td_wall,
           (unsigned long long)cold_full_cpu_ns, (unsigned long long)cold_full_wall_ns);
    fflush(stdout);
}

int main(int argc, char **argv) {
    uint64_t init_wall0 = now_mono_ns();
    uint64_t init_cpu0 = now_proc_cpu_ns();

    ControllerState st;
    memset(&st, 0, sizeof(st));
    st.pinned_cpu_id = -1;
    st.worker.sock_fd = -1;
    st.worker.stat_fd = -1;
    st.worker.kill_fd = -1;
    st.worker.events_fd = -1;

    bool pin_cpu = true;
    for (int i = 1; i < argc; ++i) {
        if (strcmp(argv[i], "--cgroup-root") == 0 && i + 1 < argc) {
            snprintf(st.cgroup_root, sizeof(st.cgroup_root), "%s", argv[++i]);
        } else if (strcmp(argv[i], "--ckpt-dir") == 0 && i + 1 < argc) {
            snprintf(st.ckpt_dir, sizeof(st.ckpt_dir), "%s", argv[++i]);
            st.has_ckpt_dir = true;
        } else if (strcmp(argv[i], "--pin-cpu") == 0 && i + 1 < argc) {
            pin_cpu = (atoi(argv[++i]) != 0);
        }
    }

    if (st.cgroup_root[0] == '\0' || !verify_cgroup_root(st.cgroup_root)) {
        fprintf(stderr, "BLOCKED: unusable delegated cgroup v2 root: '%s'\n", st.cgroup_root);
        return 2;
    }

    (void)prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0);

    if (pin_cpu) {
        cpu_set_t set;
        CPU_ZERO(&set);
        if (sched_getaffinity(0, sizeof(set), &set) == 0) {
            int first_cpu = -1;
            for (int c = 0; c < CPU_SETSIZE; ++c) {
                if (CPU_ISSET(c, &set)) { first_cpu = c; break; }
            }
            if (first_cpu >= 0) {
                cpu_set_t single;
                CPU_ZERO(&single);
                CPU_SET(first_cpu, &single);
                if (sched_setaffinity(0, sizeof(single), &single) == 0) {
                    st.advisory_affinity_single_cpu = true;
                    st.pinned_cpu_id = first_cpu;
                }
            }
        }
    }

    char ctrl_path[560];
    snprintf(ctrl_path, sizeof(ctrl_path), "%s/cgroup.controllers", st.cgroup_root);
    FILE *cf = fopen(ctrl_path, "r");
    if (cf) {
        if (fgets(st.delegated_controllers, sizeof(st.delegated_controllers), cf)) {
            st.delegated_controllers[strcspn(st.delegated_controllers, "\r\n")] = '\0';
        }
        fclose(cf);
        if (strstr(st.delegated_controllers, "cpuset") != NULL && st.pinned_cpu_id >= 0) {
            snprintf(ctrl_path, sizeof(ctrl_path), "%s/cgroup.subtree_control", st.cgroup_root);
            FILE *sf = fopen(ctrl_path, "w");
            if (sf) {
                if (fprintf(sf, "+cpuset\n") > 0) st.cpuset_delegated = true;
                fclose(sf);
            }
        }
    }

    st.runtime_init_cpu_ns = now_proc_cpu_ns() - init_cpu0;
    st.runtime_init_wall_ns = now_mono_ns() - init_wall0;

    char line[1024];
    while (fgets(line, sizeof(line), stdin) != NULL) {
        line[strcspn(line, "\r\n")] = '\0';
        if (line[0] == '\0') continue;

        if (strcmp(line, "INFO") == 0) {
            printf("{\"cmd\":\"INFO\",\"controller_pid\":%d,\"cgroup_root\":\"%s\","
                   "\"delegated_controllers\":\"%s\",\"advisory_affinity_single_cpu\":%s,"
                   "\"cpuset_delegated\":%s,\"cpuset_enforced\":%s,"
                   "\"worker_alive\":%s,\"worker_pid\":%d,\"worker_cg_dir\":\"%s\","
                   "\"runtime_init_cpu_ns\":%llu,\"runtime_init_wall_ns\":%llu}\n",
                   (int)getpid(), st.cgroup_root, st.delegated_controllers,
                   st.advisory_affinity_single_cpu ? "true" : "false",
                   st.cpuset_delegated ? "true" : "false",
                   st.cpuset_enforced ? "true" : "false",
                   st.worker.alive ? "true" : "false",
                   st.worker.alive ? (int)st.worker.pid : -1,
                   st.worker.alive ? st.worker.cg_dir : "",
                   (unsigned long long)st.runtime_init_cpu_ns,
                   (unsigned long long)st.runtime_init_wall_ns);
            fflush(stdout);
        } else if (strcmp(line, "WARM_START") == 0) {
            if (!st.worker.alive) {
                LifecycleEvent sev;
                const char *ev_t = (st.worker_seq == 0) ? "COLD_SPAWN" : "RESPAWN";
                if (spawn_worker(&st, ev_t, "", "EXPLICIT_WARM_START", &sev) != 0) {
                    printf("{\"cmd\":\"WARM_START\",\"ok\":false}\n");
                } else {
                    printf("{\"cmd\":\"WARM_START\",\"ok\":true,\"worker_instance_id\":\"%s\","
                           "\"worker_pid\":%d,\"worker_cg_dir\":\"%s\",\"total_cpu_ns\":%llu,\"wall_ns\":%llu}\n",
                           st.worker.worker_id, (int)st.worker.pid, st.worker.cg_dir,
                           (unsigned long long)sev.total_cpu_ns, (unsigned long long)sev.wall_ns);
                }
            } else {
                printf("{\"cmd\":\"WARM_START\",\"ok\":true,\"worker_instance_id\":\"%s\","
                       "\"worker_pid\":%d,\"worker_cg_dir\":\"%s\",\"already_alive\":true}\n",
                       st.worker.worker_id, (int)st.worker.pid, st.worker.cg_dir);
            }
            fflush(stdout);
        } else if (strcmp(line, "RETIRE_WORKER") == 0) {
            LifecycleEvent rev;
            if (retire_worker_clean(&st, "", "EXPLICIT_RETIRE", &rev)) {
                printf("{\"cmd\":\"RETIRE_WORKER\",\"retired\":true,\"worker_instance_id\":\"%s\","
                       "\"total_cpu_ns\":%llu,\"wall_ns\":%llu,\"lifetime_cg_conserved\":%s}\n",
                       rev.worker_id, (unsigned long long)rev.total_cpu_ns, (unsigned long long)rev.wall_ns,
                       rev.lifetime_cg_conserved ? "true" : "false");
            } else {
                printf("{\"cmd\":\"RETIRE_WORKER\",\"retired\":false}\n");
            }
            fflush(stdout);
        } else if (strncmp(line, "RUN ", 4) == 0) {
            handle_run_cmd(&st, line);
        } else if (strcmp(line, "LIFECYCLE_SUMMARY") == 0) {
            print_lifecycle_summary_json(&st);
        } else if (strcmp(line, "QUIT") == 0) {
            (void)retire_worker_clean(&st, "", "RUNTIME_CLOSE", NULL);
            print_lifecycle_summary_json(&st);
            break;
        } else {
            printf("{\"cmd\":\"ERROR\",\"reason\":\"UNKNOWN_COMMAND\"}\n");
            fflush(stdout);
        }
    }

    (void)retire_worker_clean(&st, "", "RUNTIME_EXIT_CLEANUP", NULL);
    return 0;
}
