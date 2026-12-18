"""The simulator (P3, item D): a small house, a boiler, VT's central-boiler decision and the
plugin's core, stepped in time, to judge the plugin's values. Not shipped.

``model`` the physics, ``regulators`` the zones' own regulators, ``houses`` the generic houses,
``vt`` and ``fgd`` the two deciders, ``variants`` what is compared, ``metrics`` and ``criteria`` the
judgement, ``run`` the runner (``python -m sim.run``). Standard library only; deterministic: a
seed and the house fix every number (common random numbers across variants).
"""

from __future__ import annotations
