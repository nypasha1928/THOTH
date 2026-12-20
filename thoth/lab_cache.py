"""Bounded public-data cache; expired data is never served after refresh failure."""
from collections import OrderedDict
from dataclasses import dataclass,field
from threading import RLock,Event
from time import monotonic

@dataclass
class _Flight:
    done:Event=field(default_factory=Event)
    value:object=None
    error:Exception|None=None

class PublicCache:
    def __init__(self,max_entries,max_units,ttl,weight=lambda value:1,clock=monotonic):
        self.max_entries=max_entries;self.max_units=max_units;self.ttl=ttl
        self.weight=weight;self.clock=clock;self.entries=OrderedDict();self.units=0
        self.lock=RLock();self.flights={}

    def _remove(self,key):
        _,_,units=self.entries.pop(key);self.units-=units

    def get(self,key,load):
        with self.lock:
            now=self.clock()
            for expired in [k for k,(_,expires,_) in self.entries.items() if expires<=now]:self._remove(expired)
            if key in self.entries:
                self.entries.move_to_end(key);return self.entries[key][0]
            flight=self.flights.get(key);owner=flight is None
            if owner:flight=self.flights[key]=_Flight()
        if not owner:
            flight.done.wait()
            if flight.error is not None:raise flight.error
            return flight.value
        try:
            value=load();units=self.weight(value)
            with self.lock:
                if units<=self.max_units:
                    while self.entries and (len(self.entries)>=self.max_entries or self.units+units>self.max_units):
                        self._remove(next(iter(self.entries)))
                    self.entries[key]=(value,self.clock()+self.ttl,units);self.units+=units
                flight.value=value
            return value
        except Exception as error:
            flight.error=error;raise
        finally:
            with self.lock:
                self.flights.pop(key,None);flight.done.set()

    def clear(self):
        with self.lock:self.entries.clear();self.units=0

    def info(self):
        with self.lock:return dict(entries=len(self.entries),units=self.units,max_entries=self.max_entries,max_units=self.max_units,inflight=len(self.flights))
