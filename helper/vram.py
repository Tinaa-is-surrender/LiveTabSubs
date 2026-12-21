import ctypes
import functools

GB = 1 << 30

# In priority order: enabled from the front, dropped from the back.
FEATURES = [
    ("mt", 1.9 * GB),
    ("separation", 0.75 * GB),
    ("classifier_gpu", 0.4 * GB),
]
COST = dict(FEATURES)

RESERVE = 0.2 * GB  # must stay above LOW_WATER, or features switch on and off repeatedly
LOW_WATER = 0.1 * GB
RESTORE_AFTER_S = 10
RESTORE_MAX_S = 120  # the wait doubles up to this when a restored feature is soon dropped again


class _Memory(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ("total", "free", "used")]


@functools.cache
def _nvml():
    lib = ctypes.CDLL("nvml.dll")
    dev = ctypes.c_void_p()
    # shortcut: first NVIDIA GPU only, match the CUDA device by UUID to support several
    if lib.nvmlInit_v2() or lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev)):
        raise RuntimeError("NVML init failed")
    return lib, dev


# On Windows torch.cuda.mem_get_info ignores memory used by other programs. NVML does not.
def gpu_free():
    lib, dev = _nvml()
    m = _Memory()
    if lib.nvmlDeviceGetMemoryInfo(dev, ctypes.byref(m)):
        raise RuntimeError("NVML memory query failed")
    return m.free


# kept: features already loaded. Add their cost to free; they need no reserve.
def plan(free, budget, wanted=COST, kept=()):
    on = []
    for name, cost in COST.items():
        if name not in wanted:
            continue
        if cost > budget or cost + (0 if name in kept else RESERVE) > free:
            break  # keep the priority: enable nothing below a feature that does not fit
        on.append(name)
        free -= cost
        budget -= cost
    return on


class Governor:
    def __init__(self, enabled, budget, wanted=COST):
        self.enabled = list(enabled)
        self.wanted = wanted
        self.budget = budget
        self.calm_since = None
        self.wait = RESTORE_AFTER_S
        self.restored_at = None

    def failed(self, name):
        self.enabled.remove(name)
        self.calm_since, self.restored_at, self.wait = None, None, RESTORE_MAX_S

    def used(self):
        return sum(COST[n] for n in self.enabled)

    def tick(self, free, now):
        if free < LOW_WATER and self.enabled:
            self.calm_since = None
            if self.restored_at is not None:
                again = now - self.restored_at < RESTORE_MAX_S
                self.wait = min(self.wait * 2, RESTORE_MAX_S) if again else RESTORE_AFTER_S
                self.restored_at = None
            return ("shed", self.enabled.pop())
        nxt = next((n for n in COST if n in self.wanted and n not in self.enabled), None)
        if nxt is None:
            return None
        cost = COST[nxt]
        if free - cost >= RESERVE and self.used() + cost <= self.budget:
            if self.calm_since is None:
                self.calm_since = now
            elif now - self.calm_since >= self.wait:
                self.calm_since, self.restored_at = None, now
                self.enabled = [n for n in COST if n in self.enabled or n == nxt]  # keep priority order: pop() drops the last one
                return ("restore", nxt)
        else:
            self.calm_since = None
        return None
