"""Windows 独立预测进程的内存、进程树和生命周期上限。"""

import ctypes as c
from ctypes import wintypes as w

LIMIT = 2 * 1024**3


class Basic(c.Structure):
    _fields_ = [
        ("process_time", c.c_longlong),
        ("job_time", c.c_longlong),
        ("flags", w.DWORD),
        ("min_ws", c.c_size_t),
        ("max_ws", c.c_size_t),
        ("active", w.DWORD),
        ("affinity", c.c_size_t),
        ("priority", w.DWORD),
        ("scheduling", w.DWORD),
    ]


class Extended(c.Structure):
    _fields_ = [
        ("basic", Basic),
        ("io", c.c_ulonglong * 6),
        ("process_memory", c.c_size_t),
        ("job_memory", c.c_size_t),
        ("peak_process", c.c_size_t),
        ("peak_job", c.c_size_t),
    ]


class Budget:
    def __init__(self, process_handle: int):
        self.kernel = k = c.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = w.HANDLE
        self.handle = w.HANDLE(k.CreateJobObjectW(None, None))
        if not self.handle:
            raise c.WinError(c.get_last_error())
        try:
            info = Extended()
            info.basic.flags = 0x8 | 0x100 | 0x2000
            info.basic.active = 1
            info.process_memory = LIMIT
            process = w.HANDLE(process_handle)
            included = w.BOOL()
            if (
                not k.SetInformationJobObject(
                    self.handle, 9, c.byref(info), c.sizeof(info)
                )
                or not k.AssignProcessToJobObject(self.handle, process)
                or not k.IsProcessInJob(process, self.handle, c.byref(included))
                or not included.value
            ):
                raise c.WinError(c.get_last_error())
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None
