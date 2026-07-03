"""2D rigid body simulation of the hop demonstrator rocket.

Conventions:
    x, y    position of the center of mass [m]; x + right (0 = pad center),
            y = height of the COM above the ground
    theta   tilt from vertical [rad], positive = leaning right (clockwise on screen)
    wind    signed wind speed [m/s], positive = blowing toward +x (from the left)

Spec behaviours implemented:
    * engines gimbal together; nozzles deflected right (+) => clockwise torque
    * wind acts on the center of pressure (above the COM) => wind from the
      right pushes the rocket left and rotates it counterclockwise
    * mass decreases as propellant burns; thrust/weight changes accordingly
"""

import math
import random


class Wind:
    """Random per-round wind with slow gusting."""

    def __init__(self, max_speed, rng=None):
        rng = rng or random
        base = rng.uniform(0.15, 1.0) * max_speed
        self.base = base * rng.choice((-1.0, 1.0))
        self.max_speed = max_speed
        self.time = 0.0
        self._gust_phase = rng.uniform(0.0, 6.28)

    def update(self, dt):
        self.time += dt

    @property
    def speed(self):
        gust = 0.15 * self.max_speed * math.sin(self.time * 0.35 + self._gust_phase)
        value = self.base + gust
        return max(-self.max_speed, min(self.max_speed, value))


class RocketSim:
    def __init__(self, cfg, wind):
        r = cfg.rocket
        env = cfg.environment
        self.cfg = cfg
        self.wind = wind
        self.g = env.gravity_m_s2

        self.dry_mass = r.total_mass_kg - r.fuel_mass_kg - r.oxidizer_mass_kg
        self.fuel = r.fuel_mass_kg
        self.oxidizer = r.oxidizer_mass_kg
        self.fuel0 = r.fuel_mass_kg
        self.oxidizer0 = r.oxidizer_mass_kg
        self.inertia = r.moment_of_inertia_kgm2
        self.height = r.height_m
        self.com_from_base = r.center_of_mass_fraction_from_bottom * r.height_m
        self.cop_from_base = r.center_of_pressure_fraction_from_bottom * r.height_m

        self.n_engines = r.num_engines
        self.min_thrust = r.min_thrust_per_engine_n
        self.max_thrust = r.max_thrust_per_engine_n
        self.tvc_max = math.radians(r.tvc_max_deflection_deg)
        self.tvc_rate = math.radians(r.tvc_max_rate_deg_s)
        self.throttle_rate = 1.0 / r.throttle_full_range_time_s

        # propellant flow: linear in throttle between the two spec points.
        # A config multiplier allows play-tuning without changing the original
        # documented burn-time numbers.
        prop_total = self.fuel0 + self.oxidizer0
        flow_mult = getattr(r, "propellant_flow_multiplier", 1.0)
        self.flow_at_min = prop_total / r.burn_time_at_min_thrust_s * flow_mult
        self.flow_at_max = prop_total / r.burn_time_at_max_thrust_s * flow_mult

        self.wind_coeff = env.wind_force_coeff_n_per_mps2

        # dynamic state (COM anchored)
        self.x = 0.0
        self.y = self.com_from_base
        self.vx = 0.0
        self.vy = 0.0
        self.theta = 0.0
        self.omega = 0.0
        self.gimbal = 0.0          # engine deflection [rad], + = nozzles right
        self.throttle = 1.0        # 0..1 between min and max thrust
        self.engines_on = False
        self.on_ground = True
        self.flight_time = 0.0
        self.launched = False
        self.touchdown_vx = 0.0
        self.touchdown_vy = 0.0
        self.touchdown_theta = 0.0

    # -- derived quantities -------------------------------------------------
    @property
    def mass(self):
        return self.dry_mass + self.fuel + self.oxidizer

    @property
    def propellant_fraction(self):
        return (self.fuel + self.oxidizer) / (self.fuel0 + self.oxidizer0)

    @property
    def base_pos(self):
        """World position of the rocket base center (bottom of the body)."""
        bx = self.x - math.sin(self.theta) * self.com_from_base
        by = self.y - math.cos(self.theta) * self.com_from_base
        return bx, by

    @property
    def altitude(self):
        """Altitude of the rocket base above the ground [m]."""
        return max(0.0, self.base_pos[1])

    def thrust_per_engine(self):
        if not self.engines_on:
            return 0.0
        return self.min_thrust + (self.max_thrust - self.min_thrust) * self.throttle

    def total_thrust(self):
        return self.thrust_per_engine() * self.n_engines

    @property
    def speed(self):
        return math.hypot(self.vx, self.vy)

    @property
    def out_of_fuel(self):
        return self.fuel <= 0.0 or self.oxidizer <= 0.0

    # -- control ------------------------------------------------------------
    def ignite(self):
        if self.out_of_fuel:
            return False
        self.engines_on = True
        if not self.launched:
            self.throttle = 1.0        # spec: first ignition at full throttle
            self.launched = True
            self.flight_time = 0.0
        return True

    def shutdown(self):
        self.engines_on = False

    def steer(self, gimbal_dir, throttle_dir, dt):
        """gimbal_dir / throttle_dir in {-1, 0, +1} from held buttons."""
        if gimbal_dir:
            self.gimbal += gimbal_dir * self.tvc_rate * dt
            self.gimbal = max(-self.tvc_max, min(self.tvc_max, self.gimbal))
        elif self.gimbal:
            # Released left/right arrows command the TVC back to neutral at the
            # same angular rate as pilot-commanded motion.
            step = self.tvc_rate * dt
            if abs(self.gimbal) <= step:
                self.gimbal = 0.0
            else:
                self.gimbal -= math.copysign(step, self.gimbal)
        if throttle_dir:
            self.throttle += throttle_dir * self.throttle_rate * dt
            self.throttle = max(0.0, min(1.0, self.throttle))

    # -- simulation step ------------------------------------------------------
    def step(self, dt):
        if self.launched:
            self.flight_time += dt

        # propellant consumption (only while burning)
        if self.engines_on:
            flow = self.flow_at_min + (self.flow_at_max - self.flow_at_min) * self.throttle
            burn = flow * dt
            ratio_fuel = self.fuel0 / (self.fuel0 + self.oxidizer0)
            self.fuel = max(0.0, self.fuel - burn * ratio_fuel)
            self.oxidizer = max(0.0, self.oxidizer - burn * (1.0 - ratio_fuel))
            if self.out_of_fuel:
                self.engines_on = False

        m = self.mass
        thrust = self.total_thrust()

        # thrust vector: nozzles deflected by `gimbal` relative to the body.
        # Thrust force direction angle from vertical = theta - gimbal.
        ang = self.theta - self.gimbal
        fx = thrust * math.sin(ang)
        fy = thrust * math.cos(ang)

        # wind: quadratic force on relative air speed, applied at the COP
        rel = self.wind.speed - self.vx
        f_wind = self.wind_coeff * rel * abs(rel)
        fx += f_wind

        # gravity
        fy -= m * self.g

        # torques (clockwise positive, matching screen-space theta)
        torque = thrust * math.sin(self.gimbal) * self.com_from_base
        torque += f_wind * (self.cop_from_base - self.com_from_base)

        if self.on_ground:
            if fy > 0.0:
                self.on_ground = False
            else:
                self.vx = self.vy = self.omega = 0.0
                self.y = self.com_from_base
                return

        # integrate
        self.vx += (fx / m) * dt
        self.vy += (fy / m) * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.omega += (torque / self.inertia) * dt
        self.theta += self.omega * dt

        # ground contact: record impact state for the landing evaluation
        base_y = self.y - math.cos(self.theta) * self.com_from_base
        if base_y <= 0.0:
            self.touchdown_vx = self.vx
            self.touchdown_vy = self.vy
            self.touchdown_theta = self.theta
            self.y = math.cos(self.theta) * self.com_from_base
            self.on_ground = True
