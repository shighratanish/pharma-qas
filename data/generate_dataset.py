"""
Synthetic Pharmaceutical Manufacturing Dataset Generator
----------------------------------------------------------
Generates realistic, internally-consistent batch manufacturing data:
  1. batches.csv        - 50 batches, 31 Pass / 19 Fail
  2. manufacturing_logs.pdf - narrative log entries, one per batch,
                              consistent with the CSV deviation for that batch
  3. image_labels.csv   - labeled defect categories for the image module

Validated ranges:
  Temperature   : 70-80 C
  Humidity      : 20-35 %
  Pressure      : 2.5-4.0 bar
  Mixing Time   : 85-105 min
"""

import random
import csv
import os

random.seed(42)

TEMP_RANGE = (70, 80)
HUM_RANGE = (20, 35)
PRESS_RANGE = (2.5, 4.0)
MIX_RANGE = (85, 105)

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Failure scenario definitions: each maps to a specific parameter deviation
# AND a specific narrative root cause, so CSV and logs stay consistent.
# ---------------------------------------------------------------------------
FAILURE_SCENARIOS = [
    # (count, generator_fn, category, log_template)
    ("temperature_high", 3),
    ("temperature_low", 2),
    ("humidity_high", 2),
    ("humidity_low", 2),
    ("pressure_low", 2),
    ("pressure_high", 1),
    ("mixing_time_high", 2),
    ("mixing_time_low", 1),
    ("power_outage", 2),
    ("mixer_malfunction", 2),
]
# total = 3+2+2+2+2+1+2+1+2+2 = 19 fail batches


def normal_value(lo, hi, decimals=1):
    return round(random.uniform(lo + (hi - lo) * 0.15, hi - (hi - lo) * 0.15), decimals)


def make_pass_batch(batch_id):
    temp = normal_value(*TEMP_RANGE)
    hum = round(random.uniform(HUM_RANGE[0] + 2, HUM_RANGE[1] - 2), 0)
    press = normal_value(*PRESS_RANGE, decimals=2)
    mix = round(random.uniform(MIX_RANGE[0] + 3, MIX_RANGE[1] - 3), 0)
    row = {
        "Batch No": batch_id,
        "Temperature (C)": temp,
        "Humidity (%)": int(hum),
        "Pressure (bar)": press,
        "Mixing Time (min)": int(mix),
        "Result": "Pass",
    }
    log = (
        f"Batch {batch_id} completed successfully. All manufacturing parameters "
        f"(temperature {temp}C, humidity {int(hum)}%, pressure {press} bar, "
        f"mixing time {int(mix)} min) remained within validated limits throughout "
        f"the production cycle. No process deviations, equipment faults, or "
        f"environmental anomalies were recorded. Final quality inspection passed "
        f"and the batch was released for packaging."
    )
    return row, log, "None"


def make_fail_batch(batch_id, scenario):
    temp = normal_value(*TEMP_RANGE)
    hum = int(round(random.uniform(HUM_RANGE[0] + 2, HUM_RANGE[1] - 2)))
    press = normal_value(*PRESS_RANGE, decimals=2)
    mix = int(round(random.uniform(MIX_RANGE[0] + 3, MIX_RANGE[1] - 3)))
    category = "Environmental Deviation"

    if scenario == "temperature_high":
        temp = round(random.uniform(80.5, 87), 1)
        mix += random.randint(3, 10)
        category = "Cooling System Failure"
        log = (f"Batch {batch_id} experienced a cooling system malfunction during the "
               f"mixing phase. Chamber temperature rose to {temp}C, exceeding the "
               f"validated upper limit of 80C. Mixing time was extended to {mix} "
               f"minutes in an attempt to stabilize the process. The batch failed "
               f"final quality inspection due to sustained temperature deviation.")

    elif scenario == "temperature_low":
        temp = round(random.uniform(60, 69.4), 1)
        mix += random.randint(5, 12)
        category = "Power Outage"
        log = (f"Batch {batch_id} experienced a brief power interruption during "
               f"processing. Chamber temperature dropped to {temp}C, below the "
               f"validated lower limit of 70C, and mixing duration increased to "
               f"{mix} minutes while the system recovered. The batch was rejected "
               f"during final quality inspection due to process deviation.")

    elif scenario == "humidity_high":
        hum = random.randint(36, 46)
        category = "HVAC Failure"
        log = (f"Batch {batch_id} was affected by an HVAC system malfunction in the "
               f"manufacturing suite. Ambient humidity rose to {hum}%, exceeding the "
               f"validated ceiling of 35%. Elevated moisture levels were flagged as a "
               f"contamination and stability risk, and the batch failed quality review.")

    elif scenario == "humidity_low":
        hum = random.randint(10, 19)
        category = "HVAC Failure"
        log = (f"Batch {batch_id} was processed under abnormally dry conditions "
               f"following an HVAC dehumidification fault. Humidity fell to {hum}%, "
               f"below the validated minimum of 20%, raising concerns about tablet "
               f"binding integrity. The batch did not clear final inspection.")

    elif scenario == "pressure_low":
        press = round(random.uniform(1.6, 2.4), 2)
        category = "Pressure Valve Failure"
        log = (f"Batch {batch_id} recorded a pressure valve malfunction during "
               f"compression. Chamber pressure fell to {press} bar, below the "
               f"validated minimum of 2.5 bar, resulting in inconsistent tablet "
               f"density. The batch was rejected during quality inspection.")

    elif scenario == "pressure_high":
        press = round(random.uniform(4.1, 4.9), 2)
        category = "Pressure Valve Failure"
        log = (f"Batch {batch_id} exceeded validated pressure limits due to a "
               f"faulty relief valve. Chamber pressure peaked at {press} bar "
               f"against an upper limit of 4.0 bar, raising the risk of capsule "
               f"deformation. The batch failed final inspection.")

    elif scenario == "mixing_time_high":
        mix = random.randint(106, 122)
        category = "Mixer Malfunction"
        log = (f"Batch {batch_id} required extended processing after the primary "
               f"mixer motor exhibited intermittent speed faults. Mixing time "
               f"reached {mix} minutes, exceeding the validated maximum of 105 "
               f"minutes. Extended mixing raised concerns of ingredient degradation "
               f"and the batch was rejected.")

    elif scenario == "mixing_time_low":
        mix = random.randint(60, 84)
        category = "Sensor Calibration Error"
        log = (f"Batch {batch_id} was halted prematurely after a mixing-time "
               f"sensor miscalibration caused the process to terminate at {mix} "
               f"minutes, short of the validated minimum of 85 minutes. Insufficient "
               f"mixing was confirmed on visual inspection and the batch failed QC.")

    elif scenario == "power_outage":
        temp = round(random.uniform(63, 68.5), 1)
        mix = random.randint(107, 118)
        category = "Power Outage"
        log = (f"Batch {batch_id} experienced a power outage during the mixing "
               f"process. Temperature dropped to {temp}C, below the acceptable "
               f"range, and mixing duration increased by {mix - 95} minutes to "
               f"{mix} minutes as the system restarted. The batch failed final "
               f"quality inspection due to the combined process deviation.")

    elif scenario == "mixer_malfunction":
        press = round(random.uniform(2.0, 2.4), 2)
        mix = random.randint(108, 120)
        category = "Mixer Malfunction"
        log = (f"Batch {batch_id} was affected by a mechanical fault in the mixer "
               f"drive assembly. Chamber pressure dropped to {press} bar and mixing "
               f"time extended to {mix} minutes as maintenance staff attempted an "
               f"in-process correction. The batch was rejected following final "
               f"quality inspection.")

    else:
        log = f"Batch {batch_id} failed quality inspection due to an unspecified process deviation."

    row = {
        "Batch No": batch_id,
        "Temperature (C)": temp,
        "Humidity (%)": hum,
        "Pressure (bar)": press,
        "Mixing Time (min)": mix,
        "Result": "Fail",
    }
    return row, log, category


def generate():
    batch_rows = []
    logs = {}
    categories = {}

    # Build the ordered list of 50 batch outcomes, then shuffle batch numbers
    # so failures aren't clustered at the end (more realistic).
    scenario_queue = []
    for name, count in FAILURE_SCENARIOS:
        scenario_queue += [name] * count
    assert len(scenario_queue) == 19, f"expected 19 fail scenarios, got {len(scenario_queue)}"

    outcomes = ["pass"] * 31 + scenario_queue
    random.shuffle(outcomes)

    for i, outcome in enumerate(outcomes, start=1):
        batch_id = f"B{i:03d}"
        if outcome == "pass":
            row, log, cat = make_pass_batch(batch_id)
        else:
            row, log, cat = make_fail_batch(batch_id, outcome)
        batch_rows.append(row)
        logs[batch_id] = log
        categories[batch_id] = cat

    # Write CSV
    csv_path = os.path.join(OUT_DIR, "batches.csv")
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(batch_rows[0].keys()))
        writer.writeheader()
        writer.writerows(batch_rows)

    return batch_rows, logs, categories, csv_path


IMAGE_LABELS = [
    ("capsule_001.jpg", "Cracked Capsule", "High", "Blister Pack"),
    ("capsule_002.jpg", "Normal", "None", "Blister Pack"),
    ("capsule_003.jpg", "Wrong Color", "Medium", "Blister Pack"),
    ("tablet_001.jpg", "Broken Tablet", "High", "Bottle"),
    ("tablet_002.jpg", "Normal", "None", "Bottle"),
    ("tablet_003.jpg", "Deformed Shape", "Medium", "Bottle"),
    ("blister_001.jpg", "Packaging Damage", "High", "Blister Pack"),
    ("blister_002.jpg", "Normal", "None", "Blister Pack"),
    ("bottle_001.jpg", "Contamination Indicator", "High", "Bottle"),
    ("bottle_002.jpg", "Normal", "None", "Bottle"),
]


def generate_image_labels():
    path = os.path.join(OUT_DIR, "image_labels.csv")
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Image File", "Defect Type", "Severity", "Packaging Type"])
        writer.writerows(IMAGE_LABELS)
    return path


if __name__ == "__main__":
    rows, logs, categories, csv_path = generate()
    img_path = generate_image_labels()
    print(f"Wrote {len(rows)} batches -> {csv_path}")
    print(f"Wrote image labels -> {img_path}")
    passed = sum(1 for r in rows if r["Result"] == "Pass")
    failed = sum(1 for r in rows if r["Result"] == "Fail")
    print(f"Pass: {passed}, Fail: {failed}")
