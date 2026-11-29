"""Trusted entry point inside the empty chroot. No user imports before confinement."""
import ctypes
import errno
import os
import resource
import runpy
import sys

def confine(install):
    if os.getuid() != 65534 or os.getgid() != 65534 or os.getgroups() not in ([], [65534]):
        raise RuntimeError("Unexpected worker identity")
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint, ctypes.c_void_p]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x00050000 | errno.EPERM)
    if not ctx:
        raise RuntimeError("Resource isolation unavailable")
    permitted = """
        read write readv writev pread64 close close_range lseek fstat newfstatat statx stat lstat access faccessat
        faccessat2 readlink readlinkat open openat getdents64 getcwd chdir mmap mprotect munmap brk mremap madvise
        rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack ioctl fcntl dup dup2 dup3 getpid gettid getppid
        getuid geteuid getgid getegid getgroups getrandom futex sched_yield sched_getaffinity getcpu
        clock_gettime gettimeofday time nanosleep clock_nanosleep getrusage getrlimit prlimit64 uname sysinfo
        exit exit_group restart_syscall mkdir mkdirat unlink unlinkat rename renameat renameat2 ftruncate
        fsync fdatasync flock chmod fchmod umask utimensat getpriority poll ppoll select pselect6
    """.split()
    if install:
        permitted += "connect getsockname getpeername setsockopt getsockopt recvfrom recvmsg sendto sendmsg shutdown socket rmdir fchmodat link linkat symlink symlinkat sendfile copy_file_range utimes futimesat".split()
    for name in permitted:
        number = lib.seccomp_syscall_resolve_name(name.encode())
        if number >= 0 and lib.seccomp_rule_add_array(ctx, 0x7fff0000, number, 0, None):
            raise RuntimeError("Could not configure worker boundary")
    if ctypes.CDLL(None).prctl(38, 1, 0, 0, 0) or lib.seccomp_load(ctx):
        raise RuntimeError("Could not apply worker boundary")
    lib.seccomp_release(ctx)
    for key, value in ((resource.RLIMIT_NPROC, 1), (resource.RLIMIT_CORE, 0), (resource.RLIMIT_NOFILE, 96),
                       (resource.RLIMIT_AS, 3 * 1024**3), (resource.RLIMIT_FSIZE, 700 * 1024**2)):
        resource.setrlimit(key, (value, value))


if __name__ == "__main__":
    install = sys.argv[1] == "install"
    confine(install)
    if install:
        sys.argv = ["pip", "--isolated", "--disable-pip-version-check", "install", "--no-input", "--no-cache-dir",
                    "--progress-bar", "off", "--no-compile", "--only-binary", ":all:", "--index-url", "https://pypi.org/simple",
                    "--target", "/work/packages", "--report", "/work/report.json", *sys.argv[2:]]
        sys.path.append("/python/lib/python3.12/site-packages")
        runpy.run_module("pip", run_name="__main__")
    else:
        sys.path.insert(0, "/work/packages")
        os.chdir("/tmp")
        runpy.run_path("/example.py", run_name="__main__")
