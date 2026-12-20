# Standard Operating Procedure: Batch Rejection and Disposition Procedure

**Document No:** SOP-QA-005
**Version:** 4.0
**Effective Date:** 2025-03-20
**Department:** Quality Assurance

## 1. Purpose
Defines the decision framework Quality Assurance uses to issue a final Pass/Fail/
Reject disposition for a manufacturing batch, incorporating CSV process data,
manufacturing log narratives, and visual inspection findings.

## 2. Disposition Inputs
A complete disposition review requires three data sources:
1. **CSV batch data** - quantitative process parameters vs. validated ranges.
2. **Manufacturing log** - narrative root cause, equipment/environmental context.
3. **Visual inspection images** - physical/cosmetic defect findings.

## 3. Decision Rules
- If all CSV parameters are within range AND no High severity image defects are
  found: **Pass**.
- If any single CSV parameter is out of range: **Fail**, and the log must be
  reviewed to confirm and document root cause.
- If a CSV deviation is corroborated by both a log entry describing an equipment or
  environmental fault AND a visual defect finding, the batch receives a
  **Confirmed Reject** disposition with High confidence, since three independent
  data sources agree.
- If only one data source indicates a problem (e.g., a visual defect with no
  corresponding CSV or log deviation), the batch is flagged for **Manual Review**
  rather than automatic rejection, since isolated findings may reflect an
  inspection artifact rather than a true process failure.

## 4. Root Cause Category Reference
For consistency across investigations, root causes are classified into one of the
following standard categories:
- Power Outage
- Cooling System Failure
- HVAC Failure
- Pressure Valve Failure
- Sensor Calibration Error
- Mixer Malfunction
- Human/Operator Error
- Environmental Deviation

## 5. Recommended Preventive Actions by Category
| Root Cause Category | Preventive Action |
|---|---|
| Power Outage | Install backup UPS/generator power for critical process equipment |
| Cooling System Failure | Increase preventive maintenance frequency on chillers |
| HVAC Failure | Redundant HVAC units with automatic failover |
| Pressure Valve Failure | Redundant relief valves; monthly valve inspection |
| Sensor Calibration Error | Increase calibration frequency; NIST-traceable checks |
| Mixer Malfunction | Preventive maintenance on drive assemblies every 500 hours |
| Human/Operator Error | Refresher GMP training; revised SOP checklists |
| Environmental Deviation | Enhanced environmental monitoring and alarms |

## 6. Reporting
All Confirmed Reject dispositions must be logged in the Quality Management System
within 24 hours and trigger a Corrective and Preventive Action (CAPA) record.

## 7. Related Documents
- SOP-QA-001: Temperature & Humidity Control
- SOP-QA-002: Pressure & Mixing Time Control
- SOP-QA-003: Visual Inspection & Defect Classification
