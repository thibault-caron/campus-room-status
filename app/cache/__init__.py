"""Mandatory in-memory cache (`04-cache-strategy.md`): requests never wait on Google when data
is cached, and stale data is served when Google is down."""

from app.cache.campus_data import CampusData, Directory, EventsWindow, SourceHealth
from app.cache.refreshing import KeyedRefreshingCache, RefreshingValue

__all__ = [
    "CampusData",
    "Directory",
    "EventsWindow",
    "KeyedRefreshingCache",
    "RefreshingValue",
    "SourceHealth",
]
