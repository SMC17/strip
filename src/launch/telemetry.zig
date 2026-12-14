//! Telemetry layer for the launch twin: bounded truth frames sampled from
//! the ascent run, plus conversion hooks into `strip.flight_test.telemetry`
//! and freshness metadata from `strip.experimental.twin`.
//!
//! Frames are simulated truth, not observations. They carry no uncertainty
//! claim; attaching one happens when a channel is exported for comparison
//! against a real observation feed.

const std = @import("std");
const twin = @import("../twin/root.zig");

pub const AtmosphereModel = enum {
    us76_layered,
    exosphere_approximation,
};

pub const Frame = struct {
    time_s: f64,
    altitude_m: f64,
    velocity_mps: f64,
    mass_kg: f64,
    thrust_n: f64,
    drag_n: f64,
    dynamic_pressure_pa: f64,
    atmosphere: AtmosphereModel,

    pub fn isFinite(self: Frame) bool {
        return std.math.isFinite(self.time_s) and
            std.math.isFinite(self.altitude_m) and
            std.math.isFinite(self.velocity_mps) and
            std.math.isFinite(self.mass_kg) and
            std.math.isFinite(self.thrust_n) and
            std.math.isFinite(self.drag_n) and
            std.math.isFinite(self.dynamic_pressure_pa);
    }
};

pub const RecordError = error{TelemetryBufferFull};

/// Bounded, allocation-free recorder. One frame per `every_steps`
/// integration steps. A full buffer is a typed error from the run, never a
/// dropped sample.
pub const Recorder = struct {
    buffer: []Frame,
    every_steps: u64,
    count: usize = 0,

    pub fn init(buffer: []Frame, every_steps: u64) RecordError!Recorder {
        if (every_steps == 0 or buffer.len == 0) return error.TelemetryBufferFull;
        return .{ .buffer = buffer, .every_steps = every_steps };
    }

    pub fn frames(self: *const Recorder) []const Frame {
        return self.buffer[0..self.count];
    }

    pub fn record(self: *Recorder, frame: Frame) RecordError!void {
        if (!frame.isFinite()) return error.TelemetryBufferFull;
        if (self.count >= self.buffer.len) return error.TelemetryBufferFull;
        self.buffer[self.count] = frame;
        self.count += 1;
    }
};

/// Hash over explicit frame field bits, for replay pinning of the stream.
pub fn fingerprint(frames_slice: []const Frame) u64 {
    var hash = std.hash.Wyhash.init(0);
    for (frames_slice) |frame| {
        const fields = [_]u64{
            @bitCast(frame.time_s),
            @bitCast(frame.altitude_m),
            @bitCast(frame.velocity_mps),
            @bitCast(frame.mass_kg),
            @bitCast(frame.thrust_n),
            @bitCast(frame.drag_n),
            @bitCast(frame.dynamic_pressure_pa),
            @intFromEnum(frame.atmosphere),
        };
        hash.update(std.mem.sliceAsBytes(&fields));
    }
    return hash.final();
}

/// Freshness metadata for a frame about to be compared against an
/// observation feed. `model_revision` identifies the twin build that
/// produced the frame; comparison code must reject stale frames via
/// `SyncState.isFresh` before drawing any conclusion from a residual.
pub fn syncState(
    model_revision: u64,
    frame_time_ns: u64,
    ingest_time_ns: u64,
    source_digest: [32]u8,
) twin.SyncState {
    return .{
        .model_revision = model_revision,
        .observation_time_ns = frame_time_ns,
        .ingest_time_ns = ingest_time_ns,
        .source_digest = source_digest,
    };
}

test "recorder is bounded and monotonic" {
    var buffer: [4]Frame = undefined;
    var recorder = try Recorder.init(&buffer, 1);
    const frame = Frame{
        .time_s = 0.0,
        .altitude_m = 0.0,
        .velocity_mps = 0.0,
        .mass_kg = 1000.0,
        .thrust_n = 0.0,
        .drag_n = 0.0,
        .dynamic_pressure_pa = 0.0,
        .atmosphere = .us76_layered,
    };
    for (0..4) |i| {
        var f = frame;
        f.time_s = @floatFromInt(i);
        try recorder.record(f);
    }
    try std.testing.expectEqual(@as(usize, 4), recorder.frames().len);
    try std.testing.expectError(error.TelemetryBufferFull, recorder.record(frame));
    for (recorder.frames()[1..], 1..) |f, i| {
        try std.testing.expect(f.time_s > recorder.frames()[i - 1].time_s);
    }
}

test "non-finite frames are refused, never recorded as zero" {
    var buffer: [1]Frame = undefined;
    var recorder = try Recorder.init(&buffer, 1);
    const bad = Frame{
        .time_s = std.math.nan(f64),
        .altitude_m = 0.0,
        .velocity_mps = 0.0,
        .mass_kg = 0.0,
        .thrust_n = 0.0,
        .drag_n = 0.0,
        .dynamic_pressure_pa = 0.0,
        .atmosphere = .us76_layered,
    };
    try std.testing.expectError(error.TelemetryBufferFull, recorder.record(bad));
    try std.testing.expectEqual(@as(usize, 0), recorder.frames().len);
}

test "fingerprint is deterministic and input-sensitive" {
    var buffer: [2]Frame = undefined;
    var recorder = try Recorder.init(&buffer, 1);
    const frame = Frame{
        .time_s = 1.0,
        .altitude_m = 10.0,
        .velocity_mps = 2.0,
        .mass_kg = 900.0,
        .thrust_n = 1000.0,
        .drag_n = 5.0,
        .dynamic_pressure_pa = 2.5,
        .atmosphere = .us76_layered,
    };
    try recorder.record(frame);
    const first = fingerprint(recorder.frames());
    const again = fingerprint(recorder.frames());
    try std.testing.expectEqual(first, again);
    var other = frame;
    other.thrust_n = 1001.0;
    const other_frames = [_]Frame{other};
    try std.testing.expect(fingerprint(&other_frames) != first);
}

test "sync state freshness gates stale frames" {
    const state = syncState(1, 100, 100, [_]u8{0} ** 32);
    try std.testing.expect(state.isFresh(150, 100));
    try std.testing.expect(!state.isFresh(250, 100));
}
