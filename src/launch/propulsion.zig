//! Pressure-interpolated liquid-engine thrust and propellant flow.
//!
//! Thrust between the sea-level and vacuum ratings is interpolated linearly
//! in ambient pressure ratio (the standard first-order approximation; stated
//! in the manifest assumptions, not presented as measured engine data).

const std = @import("std");
const vehicle = @import("vehicle.zig");
const gravity = @import("../environment/gravity.zig");

pub const standard_sea_level_pressure_pa = 101_325.0;

pub const Error = error{
    ThrottleOutOfRange,
    MissingSeaLevelRating,
    MissingVacuumRating,
    MissingSpecificImpulse,
    NonFiniteInput,
};

pub const manifest = @import("../evidence.zig").ModelManifest{
    .id = "strip.launch.propulsion-pressure-interp",
    .version = "0.1.0",
    .proof_level = .unit_tested,
    .source = "First-order pressure interpolation between published sea-level and vacuum ratings",
    .assumptions = &.{
        "thrust varies linearly with ambient pressure between the two published ratings",
        "vacuum-specific-impulse mass flow uses standard gravity 9.80665 m/s^2",
        "no throttle transients, mixture-ratio shift, or engine-out modeling",
    },
    .valid_min = 0.0,
    .valid_max = standard_sea_level_pressure_pa,
    .valid_unit = "Pa_ambient",
};

/// Rated thrust of one engine at the given ambient pressure. Requires both
/// ratings; an engine with only a sea-level rating is clamped to it above the
/// ceiling and refused in vacuum, because no vacuum claim exists for it.
pub fn thrustPerEngineN(
    spec: vehicle.EngineSpec,
    ambient_pressure_pa: f64,
) Error!f64 {
    if (!std.math.isFinite(ambient_pressure_pa) or ambient_pressure_pa < 0.0)
        return error.NonFiniteInput;
    const sl = spec.thrust_sl_n orelse {
        // Vacuum-rated engine asked outside vacuum: refuse rather than guess.
        if (ambient_pressure_pa == 0.0) return spec.thrust_vac_n.?;
        return error.MissingSeaLevelRating;
    };
    const vac = spec.thrust_vac_n orelse {
        if (ambient_pressure_pa >= standard_sea_level_pressure_pa) return sl;
        return error.MissingVacuumRating;
    };
    const clamped = @min(ambient_pressure_pa, standard_sea_level_pressure_pa);
    const ratio = clamped / standard_sea_level_pressure_pa;
    return vac + (sl - vac) * ratio;
}

/// Cluster thrust at a commanded throttle fraction. Throttle outside the
/// published range is a typed error, never a silent clamp.
pub fn clusterThrustN(
    spec: vehicle.EngineSpec,
    ambient_pressure_pa: f64,
    throttle: f64,
) Error!f64 {
    if (!std.math.isFinite(throttle)) return error.NonFiniteInput;
    if (throttle < spec.throttle.min or throttle > spec.throttle.max)
        return error.ThrottleOutOfRange;
    const per_engine = try thrustPerEngineN(spec, ambient_pressure_pa);
    return per_engine * throttle * @as(f64, @floatFromInt(spec.count));
}

/// Propellant mass flow from vacuum thrust and vacuum specific impulse.
pub fn massFlowKgS(thrust_n: f64, isp_vac_s: f64) Error!f64 {
    if (!std.math.isFinite(thrust_n) or thrust_n < 0.0) return error.NonFiniteInput;
    if (!std.math.isFinite(isp_vac_s) or !(isp_vac_s > 0.0))
        return error.MissingSpecificImpulse;
    return thrust_n / (isp_vac_s * gravity.standard_gravity_mps2);
}

test "sea-level rating holds at sea level and vacuum rating at zero pressure" {
    const spec = vehicle.EngineSpec{
        .designation = "test",
        .count = 1,
        .thrust_sl_n = 100_000.0,
        .thrust_vac_n = 110_000.0,
        .throttle = .{ .min = 0.5, .max = 1.0 },
        .source_id = "test",
    };
    try std.testing.expectApproxEqAbs(100_000.0, try thrustPerEngineN(spec, 101_325.0), 1e-9);
    try std.testing.expectApproxEqAbs(110_000.0, try thrustPerEngineN(spec, 0.0), 1e-9);
    const mid = try thrustPerEngineN(spec, 50_662.5);
    try std.testing.expect(mid > 100_000.0 and mid < 110_000.0);
}

test "engine without a vacuum rating refuses low-pressure queries" {
    const spec = vehicle.EngineSpec{
        .designation = "sl-only",
        .count = 1,
        .thrust_sl_n = 845_000.0,
        .thrust_vac_n = null,
        .throttle = .{ .min = 0.57, .max = 1.0 },
        .source_id = "test",
    };
    try std.testing.expectError(error.MissingVacuumRating, thrustPerEngineN(spec, 0.0));
    try std.testing.expectApproxEqAbs(845_000.0, try thrustPerEngineN(spec, 101_325.0), 1e-9);
}

test "throttle below the published minimum is rejected, not clamped" {
    const spec = vehicle.falcon9_block5.stages[0].engine;
    try std.testing.expectError(error.ThrottleOutOfRange, clusterThrustN(spec, 101_325.0, 0.5));
    try std.testing.expectError(error.ThrottleOutOfRange, clusterThrustN(spec, 101_325.0, 1.01));
    const rated = try clusterThrustN(spec, 101_325.0, 1.0);
    try std.testing.expectApproxEqAbs(7_605_000.0, rated, 1.0);
    const min_throttle = try clusterThrustN(spec, 101_325.0, spec.throttle.min);
    try std.testing.expectApproxEqAbs(rated * spec.throttle.min, min_throttle, 1e-6);
}

test "mass flow satisfies F = mdot * Isp * g0 exactly" {
    const mdot = try massFlowKgS(981_000.0, 300.0);
    try std.testing.expectApproxEqAbs(981_000.0, mdot * 300.0 * gravity.standard_gravity_mps2, 1e-6);
    try std.testing.expectError(error.MissingSpecificImpulse, massFlowKgS(981_000.0, 0.0));
}
