# -*- coding: utf-8 -*-
from __future__ import annotations

import os
import signal

EST_WINDOWS = os.name == "nt"
DRAPEAUX_DE_CREATION = (0x00000004 | 0x08000000) if EST_WINDOWS else 0

if EST_WINDOWS:
    import ctypes

    _K = ctypes.WinDLL("kernel32", use_last_error=True)
    _N = ctypes.WinDLL("ntdll")

    class _Limites(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", ctypes.c_uint32), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", ctypes.c_uint32),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", ctypes.c_uint32), ("SchedulingClass", ctypes.c_uint32)]

    class _LimitesEtendues(ctypes.Structure):
        _fields_ = [("Basic", _Limites), ("Io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    class _ListeDePids(ctypes.Structure):
        _fields_ = [("assignes", ctypes.c_uint32), ("dans_la_liste", ctypes.c_uint32), ("pids", ctypes.c_size_t * 64)]

    for _nom, _res, _args in (
        ("CreateJobObjectW", ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_wchar_p]),
        ("SetInformationJobObject", ctypes.c_int, [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]),
        ("QueryInformationJobObject", ctypes.c_int, [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]),
        ("AssignProcessToJobObject", ctypes.c_int, [ctypes.c_void_p, ctypes.c_void_p]),
        ("TerminateJobObject", ctypes.c_int, [ctypes.c_void_p, ctypes.c_uint32]),
        ("OpenProcess", ctypes.c_void_p, [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]),
        ("CloseHandle", ctypes.c_int, [ctypes.c_void_p]),
    ):
        getattr(_K, _nom).restype, getattr(_K, _nom).argtypes = _res, _args
    _N.NtResumeProcess.restype, _N.NtResumeProcess.argtypes = ctypes.c_long, [ctypes.c_void_p]

    _TUER_A_LA_FERMETURE = 0x2000
    _ACCES_AU_PROCESSUS = 0x1F0FFF


class GroupeRefuse(RuntimeError):
    pass


class Groupe:
    def __init__(self) -> None:
        self._job = None
        self._pgid: int | None = None

    def rattacher(self, pid: int) -> None:
        if not EST_WINDOWS:
            self._pgid = pid
            return
        job = _K.CreateJobObjectW(None, None)
        if not job:
            raise GroupeRefuse("job")
        limites = _LimitesEtendues()
        limites.Basic.LimitFlags = _TUER_A_LA_FERMETURE
        poignee = _K.OpenProcess(_ACCES_AU_PROCESSUS, 0, pid)
        bon = bool(poignee) and _K.SetInformationJobObject(job, 9, ctypes.byref(limites), ctypes.sizeof(limites)) \
            and _K.AssignProcessToJobObject(job, poignee)
        if poignee:
            _K.CloseHandle(poignee)
        if not bon:
            _K.CloseHandle(job)
            raise GroupeRefuse("rattachement")
        self._job = job

    def reprendre(self, pid: int) -> None:
        if not EST_WINDOWS:
            return
        poignee = _K.OpenProcess(_ACCES_AU_PROCESSUS, 0, pid)
        if not poignee:
            raise GroupeRefuse("reprise")
        try:
            if _N.NtResumeProcess(poignee) != 0:
                raise GroupeRefuse("reprise")
        finally:
            _K.CloseHandle(poignee)

    def pids(self) -> list[int]:
        if not EST_WINDOWS or not self._job:
            return []
        liste = _ListeDePids()
        if not _K.QueryInformationJobObject(self._job, 3, ctypes.byref(liste), ctypes.sizeof(liste), None):
            return []
        return [int(liste.pids[i]) for i in range(min(liste.dans_la_liste, 64))]

    def tuer(self) -> None:
        if EST_WINDOWS:
            if self._job:
                _K.TerminateJobObject(self._job, 1)
        elif self._pgid is not None:
            try:
                os.killpg(self._pgid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    def fermer(self) -> None:
        self.tuer()
        if EST_WINDOWS and self._job:
            _K.CloseHandle(self._job)
            self._job = None
