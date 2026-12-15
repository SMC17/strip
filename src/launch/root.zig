//! Launch-vehicle digital-twin layer (experimental).
//!
//! Vehicle dynamics first: PUG-grounded vehicle data, pressure-interpolated
//! propulsion, and a deterministic vertical-ascent twin built on the coupled
//! RK4 kernel (`strip.dynamics`), the layered US76 atmosphere, and bounded
//! inverse-square gravity. Telemetry and test-harness layers land on top of
//! this core; see docs/launch-twin.md.
//!
//! Not validated against flight data. Nothing here is flight evidence.

pub const vehicle = @import("vehicle.zig");
pub const propulsion = @import("propulsion.zig");
pub const ascent = @import("ascent.zig");
pub const telemetry = @import("telemetry.zig");

test {
    _ = vehicle;
    _ = propulsion;
    _ = ascent;
    _ = telemetry;
}
