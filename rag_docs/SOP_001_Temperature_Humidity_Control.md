# Standard Operating Procedure: Temperature & Humidity Control in Solid Dosage Manufacturing

**Document No:** SOP-QA-001
**Version:** 3.2
**Effective Date:** 2025-01-15
**Department:** Manufacturing / Quality Assurance

## 1. Purpose
This SOP defines the validated environmental and process control limits for temperature
and humidity during the granulation, mixing, and encapsulation stages of solid oral
dosage manufacturing, and the corrective actions required when a deviation occurs.

## 2. Scope
Applies to all manufacturing suites producing tablets and capsules under GMP conditions.

## 3. Validated Process Ranges
| Parameter | Lower Limit | Upper Limit | Critical? |
|---|---|---|---|
| Process Temperature | 70 C | 80 C | Yes |
| Relative Humidity | 20% | 35% | Yes |

Deviations outside these ranges are classified as **Critical Process Deviations** and
require the batch to be quarantined pending Quality Assurance disposition.

## 4. Root Causes of Temperature Deviation
- **Cooling system failure**: compressor or chiller malfunction causing chamber
  temperature to rise above 80 C. Typically develops gradually and is detected by
  a slow upward drift on the temperature trend chart.
- **Power outage / interruption**: sudden loss of heating or mixing drive power causes
  temperature to fall below 70 C and is almost always accompanied by an increase in
  mixing time as the process restarts and re-stabilizes.
- **HVAC failure**: affects ambient humidity more than product temperature, but
  prolonged HVAC downtime can indirectly affect jacket temperature control.

## 5. Root Causes of Humidity Deviation
- **HVAC dehumidification failure**: ambient humidity rises above 35%, increasing the
  risk of powder agglomeration, capsule shell softening, and microbial contamination.
- **HVAC over-drying**: humidity falls below 20%, which can cause tablet capping,
  lamination, and inadequate granule binding.

## 6. Corrective Actions
1. Immediately halt the affected process step and log the deviation in the batch
   manufacturing record.
2. Notify the shift Quality Assurance officer within 30 minutes.
3. Quarantine the batch; it may not proceed to packaging until disposition is issued.
4. Perform root cause investigation using equipment logs, HVAC trend data, and
   maintenance records.
5. If the deviation exceeded 10% of either limit for more than 15 minutes, the batch
   is automatically recommended for rejection pending stability data review.

## 7. Preventive Measures
- Install redundant HVAC units with automatic failover.
- Increase sensor calibration frequency from quarterly to monthly for suites with a
  history of repeat deviations.
- Install backup (UPS/generator) power for climate control systems to prevent
  outage-driven temperature excursions.

## 8. Related Documents
- SOP-QA-002: Pressure & Mixing Time Control
- SOP-QA-005: Batch Rejection and Disposition Procedure
- SOP-EQ-014: HVAC Preventive Maintenance Schedule
