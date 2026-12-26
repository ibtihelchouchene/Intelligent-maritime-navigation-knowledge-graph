"""Cached read access for pages. Cache keys ignore the driver (leading underscore)."""
import streamlit as st

from kg import queries as q


def _cache(fn):
    return st.cache_data(ttl=300, show_spinner="Reading the charts...")(fn)


@_cache
def counts(_d): return q.overview_counts(_d)
@_cache
def ships(_d): return q.ships(_d)
@_cache
def ship_equipment(_d, ship_id): return q.ship_equipment(_d, ship_id)
@_cache
def ports(_d): return q.ports(_d)
@_cache
def legs(_d): return q.legs(_d)
@_cache
def zones(_d): return q.weather_zones(_d)
@_cache
def regulations(_d, ship_id=None): return q.regulations(_d, ship_id)
@_cache
def results(_d): return q.optimization_results(_d)
@_cache
def engine(_d, ship_id): return q.engine_inputs(_d, ship_id)
