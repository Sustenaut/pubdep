//! The sample's core.

/// Twice `x`, by the fleet's rule.
pub fn double(x: u32) -> u32 {
    fleet_crate::add(x, x)
}
