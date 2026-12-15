//! Typed launch-vehicle descriptions with per-value provenance.
//!
//! The `falcon9_block5` dataset carries only values published in the SpaceX
//! Falcon Payload User's Guide (source id below). Values the guide does not
//! publish (masses, specific impulse, drag coefficients) are `null` here and
//! must come from a mission configuration that names its own source. No
//! unsourced numbers are silently filled in.

const std = @import("std");

pub const sources = struct {
    pub const falcon_pug = .{
        .id = "spacex-falcon-pug-v8-2025-03",
        .title = "Falcon Payload User's Guide, Version 8 (March 2025)",
        .url = "https://www.spacex.com/assets/media/falcon-users-guide-2025-05-09.pdf",
        .publisher = "Space Exploration Technologies Corp.",
    };
};

pub const ValidationError = error{
    NonFiniteValue,
    InvalidEngineCount,
    InvalidThrust,
    InvalidThrottleRange,
    InvalidGeometry,
};

/// Throttle authority as a fraction of rated thrust, open-interval (0, 1].
pub const ThrottleRange = struct {
    min: f64,
    max: f64,

    pub fn validate(self: ThrottleRange) ValidationError!void {
        if (!std.math.isFinite(self.min) or !std.math.isFinite(self.max))
            return error.NonFiniteValue;
        if (!(self.min > 0.0) or !(self.max <= 1.0) or self.min > self.max)
            return error.InvalidThrottleRange;
    }
};

pub const EngineSpec = struct {
    designation: []const u8,
    count: u8,
    /// Rated thrust of one engine at sea level. Null when the source
    /// publishes vacuum thrust only.
    thrust_sl_n: ?f64,
    /// Rated thrust of one engine in vacuum. Null when unpublished.
    thrust_vac_n: ?f64,
    throttle: ThrottleRange,
    /// Specific impulse is not in the Falcon PUG; null until a sourced
    /// value is supplied by mission configuration.
    isp_sl_s: ?f64 = null,
    isp_vac_s: ?f64 = null,
    source_id: []const u8,

    pub fn validate(self: EngineSpec) ValidationError!void {
        if (self.count == 0) return error.InvalidEngineCount;
        if (self.thrust_sl_n == null and self.thrust_vac_n == null)
            return error.InvalidThrust;
        if (self.thrust_sl_n) |t| {
            if (!std.math.isFinite(t) or !(t > 0.0)) return error.InvalidThrust;
        }
        if (self.thrust_vac_n) |t| {
            if (!std.math.isFinite(t) or !(t > 0.0)) return error.InvalidThrust;
        }
        if (self.isp_sl_s) |s| {
            if (!std.math.isFinite(s) or !(s > 0.0)) return error.NonFiniteValue;
        }
        if (self.isp_vac_s) |s| {
            if (!std.math.isFinite(s) or !(s > 0.0)) return error.NonFiniteValue;
        }
        try self.throttle.validate();
    }

    /// Rated sea-level thrust of the whole cluster.
    pub fn clusterThrustSlN(self: EngineSpec) ?f64 {
        const per_engine = self.thrust_sl_n orelse return null;
        return per_engine * @as(f64, @floatFromInt(self.count));
    }
};

pub const StageSpec = struct {
    name: []const u8,
    engine: EngineSpec,
    /// Unpublished for Falcon stages; supplied per mission configuration.
    dry_mass_kg: ?f64 = null,
    propellant_mass_kg: ?f64 = null,

    pub fn validate(self: StageSpec) ValidationError!void {
        try self.engine.validate();
        if (self.dry_mass_kg) |m| {
            if (!std.math.isFinite(m) or !(m > 0.0)) return error.NonFiniteValue;
        }
        if (self.propellant_mass_kg) |m| {
            if (!std.math.isFinite(m) or !(m >= 0.0)) return error.NonFiniteValue;
        }
    }
};

pub const VehicleSpec = struct {
    name: []const u8,
    stages: []const StageSpec,
    diameter_m: f64,
    height_m: f64,
    source_ids: []const []const u8,

    pub fn validate(self: VehicleSpec) ValidationError!void {
        if (!std.math.isFinite(self.diameter_m) or !(self.diameter_m > 0.0))
            return error.InvalidGeometry;
        if (!std.math.isFinite(self.height_m) or !(self.height_m > 0.0))
            return error.InvalidGeometry;
        for (self.stages) |stage| try stage.validate();
    }

    pub fn referenceAreaM2(self: VehicleSpec) f64 {
        const r = 0.5 * self.diameter_m;
        return std.math.pi * r * r;
    }
};

const m1d_throttle_min = 108_300.0 / 190_000.0; // PUG Table 2-1, lbf SL range.
const mvac_throttle_min = 140_679.0 / 220_500.0; // PUG Table 2-1, lbf vac range.

const falcon9_s1 = StageSpec{
    .name = "falcon9-block5-s1",
    .engine = .{
        .designation = "M1D",
        .count = 9,
        // PUG section 2.3: "up to 845 kN (190,000 lbf) thrust per engine at
        // sea level". Table 2-1 prints a 7,686 kN stage total while the text
        // totals 7,605 kN; the per-engine figure is used and the discrepancy
        // is recorded, not resolved by us.
        .thrust_sl_n = 845_000.0,
        .thrust_vac_n = null, // not published in the PUG
        .throttle = .{ .min = m1d_throttle_min, .max = 1.0 },
        .source_id = sources.falcon_pug.id,
    },
};

const falcon9_s2 = StageSpec{
    .name = "falcon9-block5-s2",
    .engine = .{
        .designation = "MVac",
        .count = 1,
        .thrust_sl_n = null, // second stage is rated in vacuum
        .thrust_vac_n = 981_000.0, // PUG Table 2-1: 981 kN (220,500 lbf)
        .throttle = .{ .min = mvac_throttle_min, .max = 1.0 },
        .source_id = sources.falcon_pug.id,
    },
};

const falcon9_stages = [_]StageSpec{ falcon9_s1, falcon9_s2 };
const falcon9_source_ids = [_][]const u8{sources.falcon_pug.id};

/// Falcon 9 Block 5 as published in the Falcon Payload User's Guide.
/// Masses and specific impulse are deliberately absent: the PUG does not
/// publish them, and this dataset makes no unsourced claim.
pub const falcon9_block5 = VehicleSpec{
    .name = "falcon9-block5-pug",
    .stages = &falcon9_stages,
    .diameter_m = 3.66, // PUG Table 2-1
    .height_m = 70.0, // PUG Table 2-1, standard fairing
    .source_ids = &falcon9_source_ids,
};

test "falcon9 dataset validates and matches PUG Table 2-1" {
    try falcon9_block5.validate();
    const s1 = falcon9_block5.stages[0].engine;
    try std.testing.expectEqual(@as(u8, 9), s1.count);
    try std.testing.expectApproxEqAbs(7_605_000.0, s1.clusterThrustSlN().?, 1.0);
    try std.testing.expectApproxEqAbs(0.57, s1.throttle.min, 1e-3);
    const s2 = falcon9_block5.stages[1].engine;
    try std.testing.expect(s2.thrust_sl_n == null);
    try std.testing.expectApproxEqAbs(981_000.0, s2.thrust_vac_n.?, 1.0);
    try std.testing.expect(falcon9_block5.stages[0].dry_mass_kg == null);
    try std.testing.expectApproxEqAbs(10.520, falcon9_block5.referenceAreaM2(), 1e-3);
}

test "engine validation rejects missing thrust and bad throttle" {
    const no_thrust = EngineSpec{
        .designation = "none",
        .count = 1,
        .thrust_sl_n = null,
        .thrust_vac_n = null,
        .throttle = .{ .min = 0.5, .max = 1.0 },
        .source_id = "test",
    };
    try std.testing.expectError(error.InvalidThrust, no_thrust.validate());
    const bad_throttle = EngineSpec{
        .designation = "x",
        .count = 1,
        .thrust_sl_n = 1000.0,
        .thrust_vac_n = null,
        .throttle = .{ .min = 0.0, .max = 1.0 },
        .source_id = "test",
    };
    try std.testing.expectError(error.InvalidThrottleRange, bad_throttle.validate());
    const zero_engines = EngineSpec{
        .designation = "x",
        .count = 0,
        .thrust_sl_n = 1000.0,
        .thrust_vac_n = null,
        .throttle = .{ .min = 0.5, .max = 1.0 },
        .source_id = "test",
    };
    try std.testing.expectError(error.InvalidEngineCount, zero_engines.validate());
}
