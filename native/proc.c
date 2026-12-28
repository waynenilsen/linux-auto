// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// Child-process slots for the virtual display, encoder, and audio capture.
// argv and env are NUL-separated byte strings. An empty env inherits the parent.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

#define PROC_SLOTS 32

typedef struct {
    pid_t pid;
    int out_fd;
    int in_fd;
    int used;
} ProcSlot;

static ProcSlot slots[PROC_SLOTS];

static int split_list(const uint8_t *data, size_t len, char **out, int cap) {
    int n = 0;
    size_t i = 0;
    while (i < len && n + 1 < cap) {
        size_t start = i;
        while (i < len && data[i] != 0) i++;
        size_t sl = i - start;
        char *s = malloc(sl + 1);
        if (!s) return -1;
        memcpy(s, data + start, sl);
        s[sl] = 0;
        out[n++] = s;
        if (i < len && data[i] == 0) i++;
        if (sl == 0 && i >= len) break;
    }
    out[n] = NULL;
    return n;
}

static void free_list(char **list, int n) {
    for (int i = 0; i < n; i++) free(list[i]);
}

static int set_nonblock(int fd) {
    int flags = fcntl(fd, F_GETFL, 0);
    if (flags < 0) return -1;
    return fcntl(fd, F_SETFL, flags | O_NONBLOCK);
}

// capture: 0 none, 1 stdout pipe, 2 stdin+stdout pipes (filters such as ffmpeg AAC).
// Returns slot id, or -1.
int proc_spawn(const uint8_t *argv, size_t argv_len, const uint8_t *env, size_t env_len, int capture) {
    int slot = -1;
    for (int i = 0; i < PROC_SLOTS; i++) {
        if (!slots[i].used) { slot = i; break; }
    }
    if (slot < 0 || argv_len == 0) return -1;

    char *args[64];
    char *envs[128];
    int argc = split_list(argv, argv_len, args, 64);
    if (argc <= 0) return -1;
    int envc = 0;
    if (env_len > 0) {
        envc = split_list(env, env_len, envs, 128);
        if (envc < 0) {
            free_list(args, argc);
            return -1;
        }
    }

    int outpipe[2] = {-1, -1};
    int inpipe[2] = {-1, -1};
    if (capture) {
        if (pipe(outpipe) != 0) {
            free_list(args, argc);
            if (env_len > 0) free_list(envs, envc);
            return -1;
        }
    }
    if (capture == 2) {
        if (pipe(inpipe) != 0) {
            close(outpipe[0]);
            close(outpipe[1]);
            free_list(args, argc);
            if (env_len > 0) free_list(envs, envc);
            return -1;
        }
    }

    pid_t pid = fork();
    if (pid < 0) {
        if (capture) { close(outpipe[0]); close(outpipe[1]); }
        if (capture == 2) { close(inpipe[0]); close(inpipe[1]); }
        free_list(args, argc);
        if (env_len > 0) free_list(envs, envc);
        return -1;
    }
    if (pid == 0) {
        setsid();
        if (capture) {
            close(outpipe[0]);
            dup2(outpipe[1], STDOUT_FILENO);
            close(outpipe[1]);
        }
        if (capture == 2) {
            close(inpipe[1]);
            dup2(inpipe[0], STDIN_FILENO);
            close(inpipe[0]);
        }
        int nullfd = open("/dev/null", O_RDWR);
        if (nullfd >= 0) {
            if (capture != 2) dup2(nullfd, STDIN_FILENO);
            if (!capture) dup2(nullfd, STDOUT_FILENO);
            dup2(nullfd, STDERR_FILENO);
            if (nullfd > 2) close(nullfd);
        }
        if (env_len > 0) execve(args[0], args, envs);
        else execvp(args[0], args);
        _exit(127);
    }

    free_list(args, argc);
    if (env_len > 0) free_list(envs, envc);
    if (capture) {
        close(outpipe[1]);
        set_nonblock(outpipe[0]);
    }
    if (capture == 2) {
        close(inpipe[0]);
        set_nonblock(inpipe[1]);
    }
    slots[slot].pid = pid;
    slots[slot].out_fd = capture ? outpipe[0] : -1;
    slots[slot].in_fd = capture == 2 ? inpipe[1] : -1;
    slots[slot].used = 1;
    return slot;
}

// Bytes written, 0 on empty, -1 error, -2 would-block / no stdin.
int proc_write(int slot, const uint8_t *buf, size_t cap) {
    if (slot < 0 || slot >= PROC_SLOTS || !slots[slot].used) return -1;
    if (slots[slot].in_fd < 0 || cap == 0 || !buf) return -2;
    ssize_t n = write(slots[slot].in_fd, buf, cap);
    if (n > 0) return (int)n;
    if (n == 0) return 0;
    if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return -2;
    return -1;
}

// Bytes read, 0 on EOF, -1 error, -2 would-block / no stdout.
int proc_read(int slot, uint8_t *buf, size_t cap) {
    if (slot < 0 || slot >= PROC_SLOTS || !slots[slot].used) return -1;
    if (slots[slot].out_fd < 0 || cap == 0) return -2;
    ssize_t n = read(slots[slot].out_fd, buf, cap);
    if (n > 0) return (int)n;
    if (n == 0) return 0;
    if (errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR) return -2;
    return -1;
}

int proc_alive(int slot) {
    if (slot < 0 || slot >= PROC_SLOTS || !slots[slot].used) return 0;
    int status = 0;
    pid_t r = waitpid(slots[slot].pid, &status, WNOHANG);
    if (r == 0) return 1;
    return 0;
}

void proc_stop(int slot) {
    if (slot < 0 || slot >= PROC_SLOTS || !slots[slot].used) return;
    pid_t pid = slots[slot].pid;
    if (pid > 0) {
        kill(-pid, SIGTERM);
        kill(pid, SIGTERM);
        for (int i = 0; i < 20; i++) {
            int status = 0;
            pid_t r = waitpid(pid, &status, WNOHANG);
            if (r == pid || (r < 0 && errno == ECHILD)) break;
            usleep(50000);
        }
        kill(-pid, SIGKILL);
        kill(pid, SIGKILL);
        waitpid(pid, NULL, WNOHANG);
    }
    if (slots[slot].out_fd >= 0) close(slots[slot].out_fd);
    if (slots[slot].in_fd >= 0) close(slots[slot].in_fd);
    slots[slot].pid = -1;
    slots[slot].out_fd = -1;
    slots[slot].in_fd = -1;
    slots[slot].used = 0;
}

int proc_running(void) {
    int n = 0;
    for (int i = 0; i < PROC_SLOTS; i++) {
        if (slots[i].used) n++;
    }
    return n;
}

// Newest first: clients before the compositor they are connected to.
void proc_stop_all(void) {
    for (int i = PROC_SLOTS - 1; i >= 0; i--) proc_stop(i);
}

static volatile sig_atomic_t stop_requested = 0;

static void kill_all_and_exit(int sig) {
    for (int i = PROC_SLOTS - 1; i >= 0; i--) {
        if (slots[i].used && slots[i].pid > 0) kill(-slots[i].pid, SIGKILL);
    }
    _exit(128 + sig);
}

static void on_stop_signal(int sig) {
    if (stop_requested || sig == SIGALRM) kill_all_and_exit(sig == SIGALRM ? SIGTERM : sig);
    if (proc_running() == 0) {
        signal(sig, SIG_DFL);
        raise(sig);
        return;
    }
    stop_requested = 1;
    // The session loop normally finishes well before this.
    alarm(8);
}

// SIGTERM and SIGINT set a flag for the session loop while children run, and
// end the process at once when none do. A second signal does not wait.
void proc_watch_signals(void) {
    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_stop_signal;
    sigemptyset(&sa.sa_mask);
    sa.sa_flags = SA_RESTART;
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);
    sigaction(SIGALRM, &sa, NULL);
}

int proc_stop_requested(void) {
    return stop_requested;
}

// Local stream pair for wired-style loopback when no USB gadget is present.
static int pair_fd[2] = {-1, -1};

int linux_socketpair(void) {
    if (pair_fd[0] >= 0) close(pair_fd[0]);
    if (pair_fd[1] >= 0) close(pair_fd[1]);
    pair_fd[0] = pair_fd[1] = -1;
    int sv[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, sv) != 0) return -1;
    set_nonblock(sv[0]);
    set_nonblock(sv[1]);
    pair_fd[0] = sv[0];
    pair_fd[1] = sv[1];
    return 0;
}

int linux_socketpair_end(int which) {
    if (which == 0) return pair_fd[0];
    if (which == 1) return pair_fd[1];
    return -1;
}
