"""Keep local Windows inference children tied to the lifetime of this process."""
import ctypes as ct
from ctypes import wintypes as wt
from functools import lru_cache
import threading

kernel = ct.WinDLL('kernel32', use_last_error=True)
_lock = threading.Lock()


class Limits(ct.Structure):
    _fields_ = [('process_time', ct.c_int64), ('job_time', ct.c_int64),
                ('flags', wt.DWORD), ('min_set', ct.c_size_t), ('max_set', ct.c_size_t),
                ('active', wt.DWORD), ('affinity', ct.c_size_t),
                ('priority', wt.DWORD), ('scheduling', wt.DWORD)]


class ExtendedLimits(ct.Structure):
    _fields_ = [('basic', Limits), ('io_counters', ct.c_uint64 * 6),
                ('memory_limits_and_peaks', ct.c_size_t * 4)]


def _api(name, result, *args):
    fn = getattr(kernel, name)
    fn.argtypes, fn.restype = args, result
    return fn


_create = _api('CreateJobObjectW', wt.HANDLE, wt.LPVOID, wt.LPCWSTR)
_set = _api('SetInformationJobObject', wt.BOOL, wt.HANDLE, ct.c_int, wt.LPVOID, wt.DWORD)
_assign = _api('AssignProcessToJobObject', wt.BOOL, wt.HANDLE, wt.HANDLE)
_open = _api('OpenProcess', wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
_close = _api('CloseHandle', wt.BOOL, wt.HANDLE)


@lru_cache(maxsize=1)
def _job():
    # This unnamed, non-inheritable handle is closed by Windows even on forced exit.
    job = _create(None, None)
    if not job:
        raise ct.WinError(ct.get_last_error())
    limits = ExtendedLimits()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not _set(job, 9, ct.byref(limits), ct.sizeof(limits)):
        error = ct.get_last_error()
        _close(job)
        raise ct.WinError(error)
    return job


def attach(child):
    with _lock:
        job = _job()
        handle = _open(0x100 | 0x1, False, child.pid)  # SET_QUOTA | TERMINATE
        if not handle:
            raise ct.WinError(ct.get_last_error())
        try:
            if not _assign(job, handle):
                raise ct.WinError(ct.get_last_error())
        finally:
            _close(handle)
