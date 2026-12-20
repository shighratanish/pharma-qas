# Standard Operating Procedure: Visual Inspection & Product Defect Classification

**Document No:** SOP-QA-003
**Version:** 1.8
**Effective Date:** 2024-11-10
**Department:** Quality Control - Visual Inspection

## 1. Purpose
Establishes the defect taxonomy and severity classification used during final visual
inspection of tablets, capsules, and packaged product.

## 2. Defect Categories
| Defect Type | Description | Default Severity |
|---|---|---|
| Broken Tablet | Physical fracture or chipping of the tablet body | High |
| Cracked Capsule | Shell fracture exposing fill material | High |
| Wrong Color | Color outside the approved Pantone reference range | Medium |
| Deformed Shape | Capping, lamination, or mold deformation | Medium |
| Packaging Damage | Torn blister, broken seal, or crushed carton | High |
| Contamination Indicator | Foreign particulate or visible discoloration cluster | High |

## 3. Severity Definitions
- **High**: product is not fit for release; batch-level investigation required.
- **Medium**: unit-level rejection; batch may proceed if defect rate is below the
  Acceptable Quality Limit (AQL) of 0.65% for major defects.
- **Low**: cosmetic only; logged but does not trigger rejection.

## 4. Correlation with Process Parameters
Visual defects frequently correlate with upstream process deviations recorded in the
manufacturing log:
- **Wrong Color** findings often correlate with formulation or environmental
  deviations (e.g., humidity excursions affecting coating uniformity) and should be
  cross-checked against HVAC and humidity logs for the same batch.
- **Deformed Shape / Capping** findings correlate strongly with compression pressure
  deviations; cross-check against pressure valve failure entries.
- **Broken Tablet / Cracked Capsule** findings correlate with excessive mixing time
  or mechanical mixer faults that alter granule hardness.

## 5. Disposition
Any batch with one or more High severity image findings AND a corresponding
Critical Process Deviation in the CSV/log record must be automatically routed to
Batch Rejection, regardless of individual parameter margins.

## 6. Related Documents
- SOP-QA-001: Temperature & Humidity Control
- SOP-QA-002: Pressure & Mixing Time Control
- SOP-QA-005: Batch Rejection and Disposition Procedure
