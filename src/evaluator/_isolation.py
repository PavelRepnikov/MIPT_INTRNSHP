"""Linux limits installed by the trusted bootstrap before reading candidate bytes."""

import ctypes as ct
import errno
import os
import resource
import socket

CPU_SECONDS = 10
ADDRESS_BYTES = 512 * 1024 * 1024
MAX_FILES = 16


def _check(result):
    if result < 0:
        raise OSError(-result, "Cannot install worker restrictions")


def _filter():
    # libseccomp resolves native syscall numbers and rejects other architectures.
    lib = ct.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ct.c_uint32]
    lib.seccomp_init.restype = ct.c_void_p
    lib.seccomp_attr_set.argtypes = [ct.c_void_p, ct.c_int, ct.c_uint32]
    lib.seccomp_load.argtypes = [ct.c_void_p]
    lib.seccomp_release.argtypes = [ct.c_void_p]
    lib.seccomp_release.restype = None
    lib.seccomp_syscall_resolve_name.argtypes = [ct.c_char_p]
    lib.seccomp_rule_add.argtypes = [ct.c_void_p, ct.c_uint32, ct.c_int, ct.c_uint]
    allow = 0x7FFF0000  # SCMP_ACT_ALLOW
    ctx = lib.seccomp_init(0x00050000 | errno.EPERM)  # SCMP_ACT_ERRNO
    if not ctx:
        raise RuntimeError("Cannot initialize seccomp")
    try:
        _check(lib.seccomp_attr_set(ctx, 4, 1))  # SCMP_FLTATR_CTL_TSYNC
        # All modules and shared libraries are loaded already. No new files,
        # processes, sockets, namespace changes or signal delivery are needed.
        names = (
            "read write close exit exit_group brk mmap munmap mremap madvise "
            "futex clock_gettime gettimeofday clock_nanosleep nanosleep getrandom "
            "getpid gettid rt_sigreturn sigaltstack sched_yield"
        )
        for name in names.split():
            syscall = lib.seccomp_syscall_resolve_name(name.encode("ascii"))
            _check(syscall)
            _check(lib.seccomp_rule_add(ctx, allow, syscall, 0))
        _check(lib.seccomp_load(ctx))
    finally:
        lib.seccomp_release(ctx)


def restrict():
    # Discard any runtime descriptors opened while importing trusted modules.
    os.closerange(3, os.sysconf("SC_OPEN_MAX"))
    for kind, limit in (
        (resource.RLIMIT_AS, ADDRESS_BYTES),
        (resource.RLIMIT_CPU, CPU_SECONDS),
        (resource.RLIMIT_NOFILE, MAX_FILES),
        (resource.RLIMIT_FSIZE, 0),
        (resource.RLIMIT_CORE, 0),
        (resource.RLIMIT_NPROC, 0),
    ):
        resource.setrlimit(kind, (limit, limit))
    # PR_SET_DUMPABLE also disables piped core dumps.
    _check(ct.CDLL(None).prctl(4, 0, 0, 0, 0))
    _filter()
    # Fail closed even if a platform reports success but ignores the filter.
    for probe in (lambda: os.open("/", os.O_RDONLY), socket.socket):
        try:
            probe()
        except PermissionError as exc:
            if exc.errno == errno.EPERM:
                continue
            raise
        raise RuntimeError("Worker isolation probe failed")
