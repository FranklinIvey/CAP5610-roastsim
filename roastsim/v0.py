"""v0: one-temperature bean (spec Block 2, v0), with a lagged probe.

State vector, all per representative bean:
    T     true bean temperature, °C
    X     moisture, kg/kg dry basis
    H_e   reaction progress, kJ per kg dry matter (at full strength; see blocks.reaction_rate)
    BT    probe bean temperature, °C
    I_j   color clock per activation energy
    E_in, E_evap, E_rxn, E_crack   cumulative heat in, to evaporation, from reactions, to crack, J
"""

from __future__ import annotations

import numpy as np

from . import blocks
from .io import Bean, Method, Physics
from .properties import geometry, specific_heat

ENERGY_TERMS = ("surface_in", "evaporation", "reaction", "crack")


class V0:
    n_shells = 1

    def __init__(self, bean: Bean, physics: Physics, method: Method, gas_flow: float):
        self.bean, self.physics, self.gas_flow = bean, physics, gas_flow
        self.geom = geometry(bean)
        if physics.heat_model == "batch":
            self.et_range = (-np.inf, np.inf)
            self.u_batch = blocks.batch_heat_coeff(gas_flow, bean.moisture, physics)  # W/(kg dm·K)
        else:
            self.et_range = (blocks.ET_MIN, blocks.ET_MAX)  # the h table is never extrapolated
        self.activation_energies = blocks.color_activation_energies(physics.color)
        nc = len(self.activation_energies)
        self.i_clock = slice(4, 4 + nc)
        self.i_energy = slice(4 + nc, 4 + nc + len(ENERGY_TERMS))
        self.n_states = 4 + nc + len(ENERGY_TERMS)
        self.shell_masses = np.array([self.geom.dry_mass])
        if physics.crack_heat > 0 and (physics.first_crack_L is None or physics.color_k_ref is None):
            raise ValueError("crack_heat needs first_crack_L and a calibrated color_k_ref")
        self.k_color = None if physics.color_k_ref is None else physics.color_k_ref * physics.color_scale

    def initial_state(self, probe_temp: float, bean_temp: float) -> np.ndarray:
        y = np.zeros(self.n_states)
        y[0], y[1], y[3] = bean_temp, self.bean.moisture, probe_temp
        return y

    def rhs(self, t: float, y: np.ndarray, T_a: float) -> np.ndarray:
        p, g = self.physics, self.geom
        T, X, H_e, BT = y[0], y[1], y[2], y[3]

        if p.heat_model == "batch":
            q_in = g.dry_mass * self.u_batch * (T_a - T)  # W
        else:
            # Single bean hanging in the drum, at the experiments' air speed.
            h = blocks.heat_transfer_coeff(T_a, blocks.BASELINE_AIR_SPEED, 2 * g.radius, p)
            h = blocks.lumped_h(h, g.char_length, p.conductivity, p.eta_A)
            q_in = g.area * h * (T_a - T)  # W
        dry = p.drying_scale * blocks.drying_rate(T, X, g.d_p)  # -dX/dt
        q_evap = g.dry_mass * p.latent_heat * 1e3 * dry  # W
        q_rxn_full, dH = blocks.reaction_rate(T, H_e)
        q_rxn = g.dry_mass * p.reaction_scale * q_rxn_full  # W
        q_crack = 0.0
        if p.crack_heat > 0:
            dF = blocks.crack_rate(T, y[self.i_clock.start], self.bean.initial_L, self.k_color, p.color,
                                   p.first_crack_L)
            q_crack = g.dry_mass * p.crack_heat * 1e3 * dF  # W

        dy = np.empty_like(y)
        dy[0] = (q_in - q_evap + q_rxn - q_crack) / (g.dry_mass * specific_heat(T, X))
        dy[1] = -dry
        dy[2] = dH
        dy[3] = p.probe_K * (T - BT)  # surface = bean temperature in v0
        dy[self.i_clock] = [blocks.arrhenius_factor(T, Ea) for Ea in self.activation_energies]
        dy[self.i_energy] = (q_in, q_evap, q_rxn, q_crack)
        return dy

    # Views used by the simulator. Y may be one state (n_states,) or a history (n_states, n_t).
    def probe(self, Y):
        return Y[3]

    def temp_mean(self, Y):
        return Y[0]

    def temp_surface(self, Y):
        return Y[0]

    def temp_center(self, Y):
        return Y[0]

    def temp_max(self, Y):
        return Y[0]

    def moisture(self, Y):
        """(n_t, n_shells)"""
        return np.atleast_2d(Y[1]).T

    def clocks(self, Y):
        """(n_t, n_shells, n_clocks)"""
        return np.atleast_2d(Y[self.i_clock]).T[:, None, :]

    def energy(self, Y) -> dict[str, np.ndarray]:
        return dict(zip(ENERGY_TERMS, np.atleast_2d(Y[self.i_energy])))
