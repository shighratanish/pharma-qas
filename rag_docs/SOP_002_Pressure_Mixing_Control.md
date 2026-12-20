# Standard Operating Procedure: Pressure & Mixing Time Control

**Document No:** SOP-QA-002
**Version:** 2.4
**Effective Date:** 2025-02-01
**Department:** Manufacturing / Quality Assurance

## 1. Purpose
Defines validated compression pressure and mixing time ranges for tablet and capsule
production, and the equipment fault categories most commonly responsible for
deviations in each.

## 2. Validated Process Ranges
| Parameter | Lower Limit | Upper Limit |
|---|---|---|
| Chamber Pressure | 2.5 bar | 4.0 bar |
| Mixing Time | 85 min | 105 min |

## 3. Pressure Deviation Root Causes
- **Pressure valve failure (low)**: a leaking or stuck-open relief valve causes
  chamber pressure to fall below 2.5 bar, producing under-compressed tablets with
  inconsistent density and higher friability.
- **Pressure valve failure (high)**: a stuck-closed or miscalibrated relief valve
  allows pressure to build above 4.0 bar, risking capsule deformation and increased
  compression force on tooling.
- Pressure deviations are typically isolated (do not usually co-occur with
  temperature deviations) unless a common upstream power or control-system fault
  is present.

## 4. Mixing Time Deviation Root Causes
- **Mixer malfunction**: intermittent drive motor faults require operators to extend
  the mixing cycle beyond 105 minutes to achieve target blend uniformity, or force an
  early termination below 85 minutes if the mixer stalls.
- **Sensor calibration error**: a miscalibrated mixing-time sensor can cause the
  process to terminate prematurely (before 85 minutes), yielding insufficient blend
  homogeneity.
- **Cascading deviation**: mixing time commonly increases as a *secondary* effect of
  a temperature or power deviation, since operators extend mixing to compensate for
  lost process stability. When mixing time and temperature deviate together, the
  investigation should treat temperature/power as the likely root cause.

## 5. Disposition Criteria
- Mixing time deviations under 5 minutes from the limit, with all other parameters
  in range, may be dispositioned via reduced-testing release at QA discretion.
- Mixing time deviations of more than 10 minutes, or any pressure deviation,
  require full batch rejection and root cause investigation.

## 6. Preventive Measures
- Preventive maintenance on mixer drive assemblies every 500 operating hours.
- Redundant pressure relief valves on all compression equipment.
- Monthly sensor calibration verification against NIST-traceable references.

## 7. Related Documents
- SOP-QA-001: Temperature & Humidity Control
- SOP-EQ-009: Mixer Preventive Maintenance Program
- SOP-QA-005: Batch Rejection and Disposition Procedure
