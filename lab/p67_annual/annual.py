"""Annual climate-based daylight of a plan, by daylight coefficients (Radiance).

One daylight-coefficient matrix per plan geometry (``rfluxmtx``, Reinhart MF:1, 145 sky
patches and the ground), then one sky matrix per climate and azimuth (``gendaymtx`` on a
TMY3 file, sky rotated about the zenith), multiplied by ``dctimestep``. The plan's scene
and sensors are the ones of :mod:`archlux.light.radiance` (closed boxes, opaque
partitions, windows of the glazing), so the instant reference of B11 and this annual one
share their geometry.

Indicators, per room (rectangles of one room are pooled), over occupied hours 8 h–18 h
local standard time:

- ``sda``: share of the work-plane sensors lit to 300 lx or more during at least half of
  the occupied hours (the sDA_300/50% of IES LM-83, without blinds);
- ``udi``: mean share of occupied hours with 100 to 2000 lx (useful daylight);
- ``mean_lux``: mean work-plane illuminance over the occupied hours.

ASE is not computed: with 145 sky patches the sun is smeared over a patch, which is
enough for illuminance statistics, not for a direct-sun exposure count.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from archlux.light.protocol import Glazing
from archlux.light.radiance import RadianceSettings, scene_description, sensor_grid
from archlux.types import Orientation

RADIANCE = Path(os.environ.get("RADIANCE_HOME", "/opt/radiance"))
WEATHER = Path(os.environ.get("EPW_DIR", "/home/user/nrel/energyplus/weather"))
CLIMATES = {
    "Phoenix": "USA_AZ_Phoenix-Sky.Harbor.Intl.AP.722780_TMY3.epw",
    "Miami": "USA_FL_Miami.Intl.AP.722020_TMY3.epw",
    "Chicago": "USA_IL_Chicago-OHare.Intl.AP.725300_TMY3.epw",
    "San Francisco": "USA_CA_San.Francisco.Intl.AP.724940_TMY3.epw",
}
"""Four TMY3 climates: hot desert, hot humid, cold continental, mild marine."""

SKY = """#@rfluxmtx h=u u=Y
void glow groundglow 0 0 4 1 1 1 0
groundglow source ground 0 0 4 0 0 -1 180
#@rfluxmtx h=r1 u=Y
void glow skyglow 0 0 4 1 1 1 0
skyglow source skydome 0 0 4 0 0 1 180
"""
SETTINGS = RadianceSettings(grid_m=0.6)
DC_OPTIONS = ("-ab", "4", "-ad", "4096", "-lw", "2e-4", "-n", "4")
OCCUPIED = (8.0, 18.0)


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env["PATH"] = f"{RADIANCE / 'bin'}:{env.get('PATH', '')}"
    env["RAYPATH"] = f".:{RADIANCE / 'lib'}"
    return env


def _run(args: list[str], cwd: Path, stdin: bytes | None = None) -> bytes:
    done = subprocess.run(args, cwd=cwd, input=stdin, capture_output=True, env=_env())
    if done.returncode != 0:
        raise RuntimeError(f"{args[0]} failed: {done.stderr.decode()[-400:]}")
    return done.stdout


def _matrix(raw: bytes) -> np.ndarray:
    """Read a Radiance binary float matrix (``-ff``) into rows x columns x channels."""
    head, _, body = raw.partition(b"\n\n")
    info = dict(line.split("=", 1) for line in head.decode().splitlines() if "=" in line)
    rows, cols, comp = int(info["NROWS"]), int(info["NCOLS"]), int(info["NCOMP"])
    return np.frombuffer(body, dtype=np.float32).reshape(rows, cols, comp)


def daylight_coefficients(x: np.ndarray, glazing: Glazing) -> tuple[np.ndarray, np.ndarray]:
    """Daylight-coefficient matrix of the plan at azimuth 0, and the sensor owners.

    Returns
    -------
    tuple of numpy.ndarray
        ``(dc, owner)``: ``dc`` of shape ``(sensors, 146, 3)``, ``owner`` the index of
        the rectangle of each sensor.
    """
    scene, panes = scene_description(x, Orientation(0.0), glazing, SETTINGS)
    if panes == 0:
        raise ValueError("no window matched a room edge")
    points, owner = sensor_grid(x, Orientation(0.0), SETTINGS)
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        (cwd / "scene.rad").write_text(scene)
        (cwd / "sky.rad").write_text(SKY)
        sensors = "".join(" ".join(f"{v:.4f}" for v in row) + "\n" for row in points)
        raw = _run(
            [
                "rfluxmtx",
                "-I+",
                *DC_OPTIONS,
                "-faf",
                "-y",
                str(len(points)),
                "-",
                "sky.rad",
                "scene.rad",
            ],
            cwd,
            sensors.encode(),
        )
    return _matrix(raw), owner


def sky_matrix(climate: str, rotation_deg: float) -> np.ndarray:
    """Sky matrix ``(146, 8760, 3)`` of a TMY3 climate, sky rotated by ``rotation_deg``.

    A plan turned counterclockwise by ``phi`` sees the sky turned by ``-phi``.
    """
    epw = WEATHER / CLIMATES[climate]
    with tempfile.TemporaryDirectory() as tmp:
        cwd = Path(tmp)
        _run(["epw2wea", str(epw), "site.wea"], cwd)
        raw = _run(
            ["gendaymtx", "-m", "1", "-O0", "-of", "-r", f"{rotation_deg:.3f}", "site.wea"], cwd
        )
    return _matrix(raw)


def occupied_hours() -> np.ndarray:
    """Mask of the 8760 hourly steps between 8 h and 18 h (step centred on the half hour)."""
    hour = (np.arange(8760) % 24) + 0.5
    return (hour >= OCCUPIED[0]) & (hour < OCCUPIED[1])


def illuminance(dc: np.ndarray, sky: np.ndarray) -> np.ndarray:
    """Hourly work-plane illuminance, lux, of shape ``(sensors, occupied hours)``."""
    mask = occupied_hours()
    weights = np.array([47.4, 119.9, 11.6])  # 179 lm/W x (0.265, 0.670, 0.065)
    out = np.zeros((dc.shape[0], int(mask.sum())))
    for c in range(3):
        out += weights[c] * (dc[:, :, c] @ sky[:, mask, c])
    return out


@dataclass(frozen=True)
class RoomDaylight:
    """Annual indicators of one room."""

    room: str
    area: float
    sda: float
    udi: float
    mean_lux: float


def per_room(lux: np.ndarray, owner: np.ndarray, rooms: list[str], areas: list[float]):
    """Pool the sensors of each room (all its rectangles) into its indicators."""
    names = sorted(set(rooms))
    out = []
    for name in names:
        rects = [i for i, r in enumerate(rooms) if r == name]
        sel = np.isin(owner, rects)
        e = lux[sel]
        sda = float(np.mean((e >= 300.0).mean(axis=1) >= 0.5))
        udi = float(((e >= 100.0) & (e <= 2000.0)).mean())
        area = float(sum(areas[i] for i in rects))
        out.append(RoomDaylight(name, area, sda, udi, float(e.mean())))
    return out
