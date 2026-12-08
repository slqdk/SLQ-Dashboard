"""Bilregnskab's API, under /api/s/cars. The log is everyone's; the cars are each person's own."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from . import model, sources, store

router = APIRouter(prefix="/api/s/cars", tags=["cars"])


@router.get("/log")
def log(request: Request):
    return store.log(request.state.user["id"])


@router.put("/profile")
def save_profile(body: dict, request: Request):
    try:
        store.save_profile(request.state.user["id"], body)
    except model.Invalid as exc:
        raise HTTPException(400, str(exc))
    return store.log(request.state.user["id"])


@router.delete("/profile")
def reset_profile(request: Request):
    """Back to the typical cars."""
    store.clear_profile(request.state.user["id"])
    return store.log(request.state.user["id"])


@router.get("/evs")
def evs():
    """Open EV Data's electric cars: brand, model, year, usable battery and consumption."""
    return store.catalogue()


@router.get("/tariffs")
def tariffs():
    """The grid companies' household tariffs, for Admin to choose from."""
    return {"tariffs": sources.tariff_list()}
