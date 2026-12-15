//! Deterministic vertical-ascent twin: the first vehicle-dynamics increment
//! of the launch digital twin (docs/launch-twin.md).
//!
//! The twin couples the shared RK4 kernel (`strip.dynamics.rigid_body`), the
//! layered US76 atmosphere, and bounded inverse-square gravity. Vertical
//! translation is the only live channel: no steering, no moments, constant
//! throttle. Rotational state stays at identity and the inertia magnitude is
//! a placeholder that cannot influence the trajectory because applied moments
//! are zero.
//!
//! Above the US76 ceiling (86 km geometric) the atmosphere is treated as a
//! vacuum and the run is flagged; above the 100 km gravity ceiling the run
//! stops with `left_envelope` rather than extrapolating.
//!
//! Not validated against flight data. This is a physics-consistency-checked
//! model, not a calibrated Falcon 9 reproduction.

const std = @import("std");
const rigid_body = @import("../dynamics/rigid_body.zig");
const math = @import("../dynamics/math.zig");
const mass_properties = @import("../vehicle/mass_properties.zig");
const gravity = @import("../environment/gravity.zig");
const weather = @import("../weather/root.zig");
const evidence = @import("../evidence.zig");
const vehicle = @import("vehicle.zig");
const propulsion = @import("propulsion.zig");
const telemetry = @import("telemetry.zig");

pub const manifest = evidence.ModelManifest{
    .id = "strip.launch.vertical-ascent",
    .version = "0.1.0",
    .proof_level = .unit_tested,
    .source = "Point-mass vertical ascent on strip.dynamics RK4 + US76 + inverse-square gravity",
    .assumptions = &.{
        "vertical translation only; steering, moments, and wind are out of scope",
        "mass and inertia are constant within each RK4 step and updated between steps",
        "thrust interpolated linearly in ambient pressure between published ratings",
        "above 86 km geometric the atmosphere is approximated as vacuum",
        "constant throttle over the burn; propellant flow from vacuum Isp",
        "not validated against flight data",
    },
    .valid_min = 0.0,
    .valid_max = 600.0,
    .valid_unit = "s_mission_elapsed",
};

pub const Error = error{
    NonFiniteConfig,
    InvalidMass,
    InvalidThrottle,
    InvalidGeometry,
    InvalidStep,
    MissingVacuumRating,
    MissingSeaLevelRating,
    MissingSpecificImpulse,
    ThrottleOutOfRange,
    TelemetryBufferFull,
    NonFiniteInput,
    NonFiniteState,
    InvalidOrientation,
    NonFiniteLoads,
    NonFiniteDerivative,
    NonFiniteTime,
};

pub const Termination = enum {
    burnout,
    max_time,
    left_envelope,
    insufficient_thrust,
};

pub const Event = struct {
    time_s: f64,
    altitude_m: f64,
    velocity_mps: f64,
};

pub const Result = struct {
    termination: Termination,
    final_time_s: f64,
    final_altitude_m: f64,
    final_velocity_mps: f64,
    final_mass_kg: f64,
    propellant_burned_kg: f64,
    burnout: ?Event,
    max_q: ?Event,
    max_q_pa: f64,
    used_exosphere_approximation: bool,
    steps: u64,
    /// Hash of the final integrated state bits; equal across identical runs.
    fingerprint: u64,
};

pub const Config = struct {
    engine: vehicle.EngineSpec,
    /// Liftoff mass of the modeled stack. Mission configuration input; the
    /// PUG does not publish Falcon masses.
    initial_mass_kg: f64,
    propellant_mass_kg: f64,
    /// Vacuum specific impulse for propellant bookkeeping. Mission
    /// configuration input; not published in the PUG.
    isp_vac_s: f64,
    drag_coefficient: f64,
    reference_area_m2: f64,
    /// Constant throttle for the burn, within the engine's published range.
    throttle: f64 = 1.0,
    step_s: f64 = 0.05,
    max_time_s: f64 = 600.0,
    /// Required when the engine publishes no vacuum rating (the M1D case):
    /// the twin refuses to invent one.
    thrust_vac_n_override: ?f64 = null,

    pub fn validate(self: Config) Error!void {
        const values = [_]f64{
            self.initial_mass_kg, self.propellant_mass_kg, self.isp_vac_s,
            self.drag_coefficient,  self.reference_area_m2,  self.throttle,
            self.step_s,            self.max_time_s,
        };
        for (values) |v| {
            if (!std.math.isFinite(v)) return error.NonFiniteConfig;
        }
        if (!(self.initial_mass_kg > 0.0)) return error.InvalidMass;
        if (self.propellant_mass_kg < 0.0) return error.InvalidMass;
        if (self.propellant_mass_kg >= self.initial_mass_kg) return error.InvalidMass;
        if (!(self.isp_vac_s > 0.0)) return error.MissingSpecificImpulse;
        if (self.drag_coefficient < 0.0) return error.NonFiniteConfig;
        if (!(self.reference_area_m2 > 0.0)) return error.InvalidGeometry;
        if (!(self.step_s > 0.0) or self.step_s > self.max_time_s) return error.InvalidStep;
        if (self.throttle < self.engine.throttle.min or self.throttle > self.engine.throttle.max)
            return error.InvalidThrottle;
        if (self.thrust_vac_n_override) |t| {
            if (!std.math.isFinite(t) or !(t > 0.0)) return error.NonFiniteConfig;
        }
        self.engine.validate() catch return error.NonFiniteConfig;
    }

    /// Engine spec with any mission-supplied vacuum rating applied.
    fn effectiveEngine(self: Config) Error!vehicle.EngineSpec {
        var engine = self.engine;
        if (engine.thrust_vac_n == null) {
            engine.thrust_vac_n = self.thrust_vac_n_override orelse
                return error.MissingVacuumRating;
        }
        return engine;
    }
};

const LoadContext = struct {
    thrust_n: f64,
    drag_coefficient: f64,
    reference_area_m2: f64,
    left_gravity_envelope: bool = false,
    used_exosphere_approximation: bool = false,
};

fn densityPressureAt(ctx: *LoadContext, altitude_m: f64) struct { rho: f64, p: f64 } {
    if (altitude_m > weather.atmosphere.max_geometric_altitude_m) {
        ctx.used_exosphere_approximation = true;
        return .{ .rho = 0.0, .p = 0.0 };
    }
    const clamped = @max(altitude_m, 0.0);
    const state = weather.atmosphere.evaluateGeometric(clamped) catch {
        ctx.used_exosphere_approximation = true;
        return .{ .rho = 0.0, .p = 0.0 };
    };
    return .{ .rho = state.density_kg_m3, .p = state.pressure_pa };
}

fn evaluateLoads(context: ?*anyopaque, _: f64, state: rigid_body.State) rigid_body.Loads {
    const ctx: *LoadContext = @ptrCast(@alignCast(context.?));
    var force = math.Vec3{ .x = 0.0, .y = 0.0, .z = ctx.thrust_n };
    const velocity = state.velocity_world_mps;
    const speed_squared = velocity.normSquared();
    if (speed_squared > 0.0 and ctx.drag_coefficient > 0.0) {
        const atmosphere = densityPressureAt(ctx, state.position_world_m.z);
        const speed = @sqrt(speed_squared);
        const drag_n = 0.5 * atmosphere.rho * speed_squared *
            ctx.drag_coefficient * ctx.reference_area_m2;
        force = force.sub(velocity.scale(drag_n / speed));
    }
    const g = switch (gravity.inverseSquareZUp(state.position_world_m.z)) {
        .valid => |v| v,
        .outside_envelope => blk: {
            ctx.left_gravity_envelope = true;
            break :blk math.Vec3.zero;
        },
    };
    return .{ .wrench = .{ .force_world_n = force }, .gravity_world_mps2 = g };
}

fn fingerprintState(state: rigid_body.State, mass_kg: f64, steps: u64) u64 {
    // Hash explicit field bits only; struct padding bytes are indeterminate.
    const fields = [_]u64{
        @bitCast(state.position_world_m.x),     @bitCast(state.position_world_m.y),
        @bitCast(state.position_world_m.z),     @bitCast(state.velocity_world_mps.x),
        @bitCast(state.velocity_world_mps.y),   @bitCast(state.velocity_world_mps.z),
        @bitCast(state.body_to_world.w),        @bitCast(state.body_to_world.x),
        @bitCast(state.body_to_world.y),        @bitCast(state.body_to_world.z),
        @bitCast(state.angular_velocity_body_radps.x),
        @bitCast(state.angular_velocity_body_radps.y),
        @bitCast(state.angular_velocity_body_radps.z),
        @bitCast(mass_kg),                      steps,
    };
    return std.hash.Wyhash.hash(0, std.mem.sliceAsBytes(&fields));
}

pub fn run(config: Config) Error!Result {
    return runInternal(config, null);
}

/// Run with a telemetry recorder attached; one truth frame per
/// `recorder.every_steps` steps. A full recorder buffer stops the run with
/// `error.TelemetryBufferFull` rather than dropping samples.
pub fn runRecorded(config: Config, recorder: *telemetry.Recorder) Error!Result {
    return runInternal(config, recorder);
}

fn runInternal(config: Config, recorder: ?*telemetry.Recorder) Error!Result {
    try config.validate();
    const engine = try config.effectiveEngine();

    var state = rigid_body.State{
        .position_world_m = math.Vec3.zero,
        .velocity_world_mps = math.Vec3.zero,
        .body_to_world = math.Quaternion.identity,
        .angular_velocity_body_radps = math.Vec3.zero,
    };
    var ctx = LoadContext{
        .thrust_n = 0.0,
        .drag_coefficient = config.drag_coefficient,
        .reference_area_m2 = config.reference_area_m2,
    };

    var mass_kg = config.initial_mass_kg;
    var propellant_kg = config.propellant_mass_kg;
    const pad = densityPressureAt(&ctx, 0.0);

    // Liftoff check: cluster thrust at pad conditions must exceed weight.
    const liftoff_thrust_n = try propulsion.clusterThrustN(engine, pad.p, config.throttle);
    if (liftoff_thrust_n <= mass_kg * gravity.standard_gravity_mps2) {
        return .{
            .termination = .insufficient_thrust,
            .final_time_s = 0.0,
            .final_altitude_m = 0.0,
            .final_velocity_mps = 0.0,
            .final_mass_kg = mass_kg,
            .propellant_burned_kg = 0.0,
            .burnout = null,
            .max_q = null,
            .max_q_pa = 0.0,
            .used_exosphere_approximation = false,
            .steps = 0,
            .fingerprint = fingerprintState(state, mass_kg, 0),
        };
    }

    // Integer step count: accumulated float time would drift across the
    // loop bound and silently add or drop a step.
    const total_steps: u64 = @intFromFloat(@ceil(config.max_time_s / config.step_s));
    var time_s: f64 = 0.0;
    var steps: u64 = 0;
    var burnout: ?Event = null;
    var max_q_pa: f64 = 0.0;
    var max_q_event: ?Event = null;
    var termination: Termination = .max_time;

    while (steps < total_steps) {
        const atmosphere = densityPressureAt(&ctx, state.position_world_m.z);
        const burning = propellant_kg > 0.0;
        ctx.thrust_n = if (burning)
            try propulsion.clusterThrustN(engine, atmosphere.p, config.throttle)
        else
            0.0;

        const properties = mass_properties.MassProperties.init(
            mass_kg,
            math.Vec3.zero,
            .{ .xx = mass_kg, .yy = mass_kg, .zz = mass_kg },
        ) catch return error.InvalidMass;
        state = rigid_body.rk4StepCoupled(state, properties, .{
            .context = &ctx,
            .evaluate = evaluateLoads,
        }, time_s, config.step_s) catch |err| switch (err) {
            error.InvalidStep => return error.InvalidStep,
            error.NonFiniteTime => return error.NonFiniteTime,
            error.NonFiniteState => return error.NonFiniteState,
            error.InvalidOrientation => return error.InvalidOrientation,
            error.NonFiniteLoads => return error.NonFiniteLoads,
            error.NonFiniteDerivative => return error.NonFiniteDerivative,
        };
        steps += 1;
        time_s = @as(f64, @floatFromInt(steps)) * config.step_s;

        if (ctx.left_gravity_envelope) {
            termination = .left_envelope;
            break;
        }

        if (burning) {
            const vacuum_thrust_n = (engine.thrust_vac_n.? * config.throttle) *
                @as(f64, @floatFromInt(engine.count));
            const mdot = try propulsion.massFlowKgS(vacuum_thrust_n, config.isp_vac_s);
            const burned = @min(mdot * config.step_s, propellant_kg);
            propellant_kg -= burned;
            mass_kg -= burned;
            if (propellant_kg == 0.0 and burnout == null) {
                // mdot is constant within the step, so the burnout instant
                // inside the step is exact, not step-snapped.
                const step_start_s = time_s - config.step_s;
                burnout = .{
                    .time_s = step_start_s + burned / mdot,
                    .altitude_m = state.position_world_m.z,
                    .velocity_mps = state.velocity_world_mps.z,
                };
            }
        }

        const speed_squared = state.velocity_world_mps.normSquared();
        const q_pa = 0.5 * atmosphere.rho * speed_squared;

        if (recorder) |rec| {
            if (steps % rec.every_steps == 0) {
                const post = densityPressureAt(&ctx, state.position_world_m.z);
                const drag_n = 0.5 * post.rho * speed_squared *
                    config.drag_coefficient * config.reference_area_m2;
                try rec.record(.{
                    .time_s = time_s,
                    .altitude_m = state.position_world_m.z,
                    .velocity_mps = @sqrt(speed_squared),
                    .mass_kg = mass_kg,
                    .thrust_n = ctx.thrust_n,
                    .drag_n = drag_n,
                    .dynamic_pressure_pa = 0.5 * post.rho * speed_squared,
                    .atmosphere = if (state.position_world_m.z >
                        weather.atmosphere.max_geometric_altitude_m)
                        .exosphere_approximation
                    else
                        .us76_layered,
                });
            }
        }

        if (q_pa > max_q_pa) {
            max_q_pa = q_pa;
            max_q_event = .{
                .time_s = time_s,
                .altitude_m = state.position_world_m.z,
                .velocity_mps = @sqrt(speed_squared),
            };
        }
    }
    return .{
        .termination = termination,
        .final_time_s = time_s,
        .final_altitude_m = state.position_world_m.z,
        .final_velocity_mps = state.velocity_world_mps.z,
        .final_mass_kg = mass_kg,
        .propellant_burned_kg = config.propellant_mass_kg - propellant_kg,
        .burnout = burnout,
        .max_q = max_q_event,
        .max_q_pa = max_q_pa,
        .used_exosphere_approximation = ctx.used_exosphere_approximation,
        .steps = steps,
        .fingerprint = fingerprintState(state, mass_kg, steps),
    };
}

const test_engine = vehicle.EngineSpec{
    .designation = "synthetic-flat-rating",
    .count = 1,
    // Identical sea-level and vacuum ratings: thrust independent of ambient
    // pressure, so the trajectory admits a closed-form check.
    .thrust_sl_n = 20_000.0,
    .thrust_vac_n = 20_000.0,
    .throttle = .{ .min = 0.5, .max = 1.0 },
    .source_id = "synthetic-test-fixture",
};

fn analyticConfig() Config {
    return .{
        .engine = test_engine,
        .initial_mass_kg = 1_000.0,
        .propellant_mass_kg = 100.0,
        // Huge Isp keeps propellant flow negligible for the closed-form check.
        .isp_vac_s = 1.0e8,
        .drag_coefficient = 0.0,
        .reference_area_m2 = 1.0,
        .step_s = 0.01,
        .max_time_s = 5.0,
    };
}

test "constant-thrust vertical flight matches the closed-form solution" {
    const config = analyticConfig();
    const result = try run(config);
    const acceleration = 20_000.0 / 1_000.0 - gravity.standard_gravity_mps2;
    const expected_altitude = 0.5 * acceleration * 5.0 * 5.0;
    const expected_velocity = acceleration * 5.0;
    try std.testing.expectApproxEqRel(expected_altitude, result.final_altitude_m, 1e-3);
    try std.testing.expectApproxEqRel(expected_velocity, result.final_velocity_mps, 1e-3);
    try std.testing.expectEqual(Termination.max_time, result.termination);
}

test "propellant bookkeeping matches mdot and burnout fires once" {
    var config = analyticConfig();
    config.isp_vac_s = 300.0;
    config.propellant_mass_kg = 10.0;
    // End shortly after burnout, while the twin still coasts upward (there
    // is no ground model; a long run falls back through the pad).
    config.max_time_s = 2.5;
    const result = try run(config);
    const mdot = 20_000.0 / (300.0 * gravity.standard_gravity_mps2);
    const expected_burn_time = 10.0 / mdot;
    try std.testing.expect(result.burnout != null);
    try std.testing.expectApproxEqRel(expected_burn_time, result.burnout.?.time_s, 1e-3);
    try std.testing.expectApproxEqAbs(10.0, result.propellant_burned_kg, 1e-9);
    try std.testing.expectApproxEqAbs(
        config.initial_mass_kg - 10.0,
        result.final_mass_kg,
        1e-9,
    );
    // After burnout the twin coasts: altitude keeps growing while thrust is
    // zero and gravity decelerates it.
    try std.testing.expect(result.final_altitude_m > result.burnout.?.altitude_m);
    try std.testing.expect(result.final_velocity_mps < result.burnout.?.velocity_mps);
    try std.testing.expect(result.final_velocity_mps > 0.0);
}

test "identical configs produce identical fingerprints" {
    const config = analyticConfig();
    const first = try run(config);
    const second = try run(config);
    try std.testing.expectEqual(first.fingerprint, second.fingerprint);
    try std.testing.expectEqual(first.final_altitude_m, second.final_altitude_m);
}

test "insufficient liftoff thrust is a typed termination, not a crash" {
    var config = analyticConfig();
    config.initial_mass_kg = 100_000.0;
    const result = try run(config);
    try std.testing.expectEqual(Termination.insufficient_thrust, result.termination);
    try std.testing.expectEqual(@as(f64, 0.0), result.final_altitude_m);
}

test "invalid configs are rejected before integration" {
    var config = analyticConfig();
    config.initial_mass_kg = std.math.nan(f64);
    try std.testing.expectError(error.NonFiniteConfig, run(config));
    config = analyticConfig();
    config.throttle = 0.1;
    try std.testing.expectError(error.InvalidThrottle, run(config));
    config = analyticConfig();
    config.engine.thrust_vac_n = null;
    try std.testing.expectError(error.MissingVacuumRating, run(config));
}

test "the exosphere approximation is flagged, not silent" {
    var config = analyticConfig();
    config.initial_mass_kg = 500.0;
    config.propellant_mass_kg = 200.0;
    config.isp_vac_s = 300.0;
    config.max_time_s = 120.0;
    const result = try run(config);
    try std.testing.expect(result.used_exosphere_approximation);
    try std.testing.expect(result.final_altitude_m >
        weather.atmosphere.max_geometric_altitude_m);
}

test "falcon9 first stage flies only with a mission-supplied vacuum rating" {
    const s1 = vehicle.falcon9_block5.stages[0].engine;
    var config = Config{
        .engine = s1,
        .initial_mass_kg = 100_000.0,
        .propellant_mass_kg = 10_000.0,
        .isp_vac_s = 300.0,
        .drag_coefficient = 0.3,
        .reference_area_m2 = vehicle.falcon9_block5.referenceAreaM2(),
        .max_time_s = 10.0,
    };
    try std.testing.expectError(error.MissingVacuumRating, run(config));
    config.thrust_vac_n_override = 900_000.0; // mission-supplied, unverified
    const result = try run(config);
    try std.testing.expect(result.final_altitude_m > 0.0);
    try std.testing.expect(result.max_q != null);
}

test "recorded telemetry matches the unrecorded run and is replay-pinned" {
    var config = analyticConfig();
    config.isp_vac_s = 300.0;
    var buffer: [64]telemetry.Frame = undefined;
    var recorder = try telemetry.Recorder.init(&buffer, 10);
    const recorded = try runRecorded(config, &recorder);
    const plain = try run(config);
    // Same trajectory with and without the recorder attached.
    try std.testing.expectEqual(plain.fingerprint, recorded.fingerprint);
    try std.testing.expectEqual(@as(usize, 50), recorder.frames().len);
    const last = recorder.frames()[recorder.frames().len - 1];
    try std.testing.expectEqual(recorded.final_altitude_m, last.altitude_m);
    try std.testing.expectEqual(recorded.final_mass_kg, last.mass_kg);
    for (recorder.frames()) |frame| {
        try std.testing.expect(frame.isFinite());
        try std.testing.expect(frame.mass_kg > 0.0);
    }
    // Stream fingerprint is deterministic across identical recorded runs.
    var buffer2: [64]telemetry.Frame = undefined;
    var recorder2 = try telemetry.Recorder.init(&buffer2, 10);
    _ = try runRecorded(config, &recorder2);
    try std.testing.expectEqual(
        telemetry.fingerprint(recorder.frames()),
        telemetry.fingerprint(recorder2.frames()),
    );
}

test "a full telemetry buffer stops the run with a typed error" {
    const config = analyticConfig();
    var buffer: [2]telemetry.Frame = undefined;
    var recorder = try telemetry.Recorder.init(&buffer, 1);
    try std.testing.expectError(error.TelemetryBufferFull, runRecorded(config, &recorder));
}
