"""Windows GPU Engine counters for integrated and discrete GPUs."""
import ctypes as ct
import os
import time
from functools import lru_cache
from threading import Lock

_lock=Lock()
_last=(0,None)


def busiest(rows):
    totals={}
    for name,value in rows:
        if "_luid_" in name and value>=0:
            engine=name.split("_luid_",1)[1].split("_engtype_",1)[0]
            totals[engine]=totals.get(engine,0)+value
    return round(min(100,max(totals.values())),1) if totals else None


def sample():
    class Value(ct.Structure):
        _fields_=[("status",ct.c_uint32),("value",ct.c_double)]
    class Item(ct.Structure):
        _fields_=[("name",ct.c_wchar_p),("data",Value)]
    pdh=ct.windll.pdh
    query,counter=ct.c_void_p(),ct.c_void_p()
    if pdh.PdhOpenQueryW(None,0,ct.byref(query)):return None
    try:
        if pdh.PdhAddEnglishCounterW(query,r"\GPU Engine(*)\Utilization Percentage",0,ct.byref(counter)):return None
        if pdh.PdhCollectQueryData(query):return None
        time.sleep(.28)
        if pdh.PdhCollectQueryData(query):return None
        size,count=ct.c_uint32(),ct.c_uint32()
        args=counter,0x200,ct.byref(size),ct.byref(count)
        pdh.PdhGetFormattedCounterArrayW(*args,None)
        if not 0<size.value<16_000_000:return None
        buf=ct.create_string_buffer(size.value)
        if pdh.PdhGetFormattedCounterArrayW(*args,buf):return None
        entries=(Item*count.value).from_buffer(buf)
        return busiest((e.name,e.data.value) for e in entries if e.name and e.data.status in (0,1))
    finally:
        pdh.PdhCloseQuery(query)


def usage():
    global _last
    if os.name!="nt":return None
    with _lock:
        if time.monotonic()-_last[0]>5:
            try:value=sample()
            except (OSError,ValueError,AttributeError):value=None
            _last=time.monotonic(),value
        return _last[1]
