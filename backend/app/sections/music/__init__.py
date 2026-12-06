"""Musik: the house radio, Y2KMusicServer, from the dashboard.

What plays, play and pause with a fade, the next song, the volume, a playlist to
hear now and the cast speakers to hear it on. The server does the fading itself.
No login on the server: the dashboard is its gate, see client.py.
"""
from __future__ import annotations

from ...core.sections import Section
from . import client
from .routes import router

SECTION = Section(
    id="music",
    title="Musik",
    router=router,
    overview=client.overview,
    jobs=[(15.0, client.job)],
    setup=client.setup_status,
    reset=client.reset,
)
