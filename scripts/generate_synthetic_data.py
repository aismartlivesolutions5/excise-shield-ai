"""
Generate synthetic FIR records and vehicle seizure data seeded by real AP district/retailer data.
Outputs: data/processed/fir_records.csv, data/processed/seizure_records.csv
Run: python scripts/generate_synthetic_data.py
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd
from datetime import datetime, timedelta

random.seed(42)
np.random.seed(42)

PROC = ROOT / "data" / "processed"
PROC.mkdir(parents=True, exist_ok=True)

DISTRICTS = [
    "Visakhapatnam", "Vizianagaram", "Srikakulam", "East Godavari", "West Godavari",
    "Krishna", "Guntur", "Prakasam", "Sri Potti Sri Ramulu Nellore", "Chittoor",
    "YSR", "Kurnool", "Anantapuramu", "Tirupati", "NTR",
    "Bapatla", "Palnadu", "Eluru", "Kakinada", "Anakapalli",
    "Alluri Sitharama Raju", "Parvathipuram Manyam", "Nandyal",
    "Dr. B.R. Ambedkar Konaseema",
]

BORDER_DISTRICTS = [
    "Vizianagaram", "Srikakulam", "Kurnool", "Anantapuramu", "Chittoor",
    "YSR", "Tirupati", "Alluri Sitharama Raju", "Parvathipuram Manyam",
]

FIRST_NAMES = [
    "Ravi", "Suresh", "Venkata", "Krishna", "Ramesh", "Siva", "Narasimha",
    "Balaji", "Prasad", "Srikanth", "Murali", "Hari", "Gopal", "Mahesh",
    "Rajesh", "Dinesh", "Anil", "Vijay", "Satish", "Kishore", "Srinivas",
    "Mohan", "Ashok", "Kiran", "Raju", "Shankar", "Naresh", "Venu",
]
LAST_NAMES = [
    "Reddy", "Naidu", "Rao", "Varma", "Kumar", "Babu", "Raju",
    "Goud", "Sharma", "Chandra", "Swamy", "Prasad", "Murthy",
    "Yadav", "Kadam", "Krishnamurthy", "Nair", "Pillai",
]

OFFENSE_TYPES = ["NDPL", "ID_LIQUOR", "SPURIOUS", "GANJA", "DPL"]
OFFENSE_WEIGHTS = [0.25, 0.30, 0.15, 0.20, 0.10]

VEHICLE_TYPES = ["Truck", "Auto Rickshaw", "Motorcycle", "Car", "Van", "Tractor"]
VEHICLE_PREFIXES = ["AP39", "AP05", "AP28", "AP16", "AP22", "AP37", "AP09", "TS09"]

ROUTES = [
    "Vijayawada-Guntur Highway", "NH-16 Visakhapatnam-Srikakulam",
    "Kurnool-Nandyal Road", "Chittoor-Tirupati Corridor", "NH-44 Anantapuramu",
    "Vizianagaram-Parvathipuram Route", "East Godavari-Kakinada Road",
    "Srisailam-Kurnool Route", "Nellore-Tirupati Highway",
]

AP_SECTIONS = [
    "Sec 8(2) AP Excise Act", "Sec 23 AP Excise Act", "Sec 47 NDPS Act",
    "Sec 15 AP Excise Act", "Sec 8(1) AP Excise Act", "Sec 54 NDPS Act",
]

CASE_TEMPLATES = {
    "NDPL": [
        "Accused {name} was found transporting {qty} liters of Non-Duty Paid Liquor (arrack) concealed in a {vehicle} on {route}. Total seized value Rs.{value}. FIR registered under {section}.",
        "Raid conducted at premises of accused {name}. Found {qty} liters of NDPL stored illegally in earthen pots. Seized and FIR registered under {section}.",
        "Based on specific intelligence, accused {name} intercepted at checkpost with {qty} liters of NDPL concealed in {vehicle}. Co-accused absconding.",
    ],
    "ID_LIQUOR": [
        "Accused {name} found selling Indian Made Foreign Liquor (IMFL) without valid license from premises. {qty} bottles of IMFL seized worth Rs.{value}. Arrested under {section}.",
        "Complaint received about illegal liquor sale at outlet of accused {name}. {qty} bottles seized. License not renewed. FIR under {section}.",
        "ID Liquor {qty} liters worth Rs.{value} seized from premises of accused operating without excise permit. {section} invoked.",
    ],
    "SPURIOUS": [
        "Spurious liquor manufacturing unit discovered at location operated by accused {name}. {qty} liters of spurious liquor containing methanol seized and destroyed. {section} invoked. Public health warning issued.",
        "Multiple persons hospitalized after consuming spurious liquor. Accused {name} arrested. {qty} liters of adulterated spirit seized from {vehicle}. {section}.",
        "Accused {name} was manufacturing spurious liquor using industrial spirit. {qty} liters seized. Manufacturing equipment confiscated. Kingpin suspected to be operating network across district.",
    ],
    "GANJA": [
        "Accused {name} found transporting {qty} kg of Ganja concealed in false compartment of {vehicle} on {route}. Organized interstate smuggling network suspected. {section} invoked.",
        "Ganja cultivation of {qty} kg discovered at location used by accused {name}. Crop destroyed. Accused arrested under {section}.",
        "Transit check intercepted accused {name} with {qty} kg Ganja worth Rs.{value}. Vehicle {vehicle} also seized. Part of larger smuggling syndicate.",
    ],
    "DPL": [
        "Accused {name} found selling Duty Paid Liquor beyond permitted hours at outlet. {qty} bottles excess stock found. {section} invoked.",
        "Violation of excise license conditions at outlet of accused {name}. {qty} liters excess stock found without proper documentation.",
        "Accused {name} operating outlet beyond permitted area. {qty} liters DPL found in unlicensed premises. {section}.",
    ],
}

COURT_STATUSES = ["Chargesheet Filed", "Trial Ongoing", "Convicted", "Acquitted", "Pending"]

DISTRICT_CENTROIDS = {
    "Visakhapatnam": (17.6868, 83.2185), "Vizianagaram": (18.1066, 83.3956),
    "Srikakulam": (18.2949, 83.8978), "East Godavari": (17.0007, 82.0),
    "West Godavari": (16.9174, 81.3342), "Krishna": (16.61, 80.72),
    "Guntur": (16.3067, 80.4365), "Prakasam": (15.34, 79.52),
    "Sri Potti Sri Ramulu Nellore": (14.4426, 79.9865), "Chittoor": (13.2172, 79.1003),
    "YSR": (14.4673, 78.8242), "Kurnool": (15.8281, 78.0373),
    "Anantapuramu": (14.6819, 77.6006), "Tirupati": (13.6288, 79.4192),
    "NTR": (16.5193, 80.6305), "Bapatla": (15.9049, 80.4673),
    "Palnadu": (16.25, 79.65), "Eluru": (16.7131, 81.095),
    "Kakinada": (16.9891, 82.2475), "Anakapalli": (17.691, 83.0049),
    "Alluri Sitharama Raju": (17.9, 82.55), "Parvathipuram Manyam": (18.7831, 83.426),
    "Nandyal": (15.4786, 78.4833), "Dr. B.R. Ambedkar Konaseema": (16.8, 81.75),
}


def _veh():
    prefix = random.choice(VEHICLE_PREFIXES)
    letters = "".join(random.choices("ABCDEFGHJKLMNPRSTUVWXYZ", k=2))
    return f"{prefix}{letters}{random.randint(1000, 9999)}"


def _nic(yr):
    return f"{yr}{random.randint(10,99):02d}{random.randint(10,28):02d}{random.randint(1000000,9999999):07d}"


def _date(start=2020, end=2026):
    s = datetime(start, 1, 1)
    e = datetime(end, 2, 28)
    return s + timedelta(days=random.randint(0, (e - s).days))


def _coords(district):
    base = DISTRICT_CENTROIDS.get(district, (15.9, 79.7))
    return (round(base[0] + random.uniform(-0.3, 0.3), 4),
            round(base[1] + random.uniform(-0.3, 0.3), 4))


def _narrative(offense, name, vehicle, qty, section):
    tmpl = random.choice(CASE_TEMPLATES[offense])
    return tmpl.format(
        name=name, qty=qty, vehicle=vehicle,
        route=random.choice(ROUTES), value=qty * random.randint(200, 2000),
        section=section,
    )


def run():
    # Load real vendor codes from risk_scores to seed linkages
    risk_path = PROC / "risk_scores.csv"
    vendor_codes = []
    if risk_path.exists():
        risk_df = pd.read_csv(risk_path)
        vendor_codes = risk_df.sort_values("risk_score", ascending=False).head(200)[
            "vendor_code"
        ].astype(str).tolist()

    # ── Generate 200 unique persons (60 repeat offenders) ────────────
    n_persons = 200
    n_repeat = 60
    persons = []
    for i in range(n_persons):
        dob_yr = random.randint(1965, 2000)
        name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
        persons.append({
            "person_id": f"AP{100000 + i:06d}",
            "person_name": name,
            "age": 2026 - dob_yr,
            "nic": _nic(dob_yr),
            "home_district": random.choice(DISTRICTS),
            "is_repeat": i < n_repeat,
        })

    # ── Generate FIR records ─────────────────────────────────────────
    firs = []
    fir_idx = 0
    for p in persons:
        n_firs = random.randint(3, 8) if p["is_repeat"] else 1
        for _ in range(n_firs):
            offense = random.choices(OFFENSE_TYPES, weights=OFFENSE_WEIGHTS)[0]
            dt = _date()
            district = random.choice([p["home_district"]] * 3 + DISTRICTS)
            vehicle = random.choice(VEHICLE_TYPES)
            qty = random.randint(5, 500)
            section = random.choice(AP_SECTIONS)
            lat, lng = _coords(district)
            vendor = (
                random.choice(vendor_codes)
                if vendor_codes and random.random() < (0.5 if p["is_repeat"] else 0.15)
                else None
            )
            firs.append({
                "fir_id": f"FIR/{dt.year}/{random.randint(1,999):03d}/{fir_idx:04d}",
                "date": dt.strftime("%Y-%m-%d"),
                "year": dt.year,
                "month": dt.month,
                "district": district,
                "person_id": p["person_id"],
                "person_name": p["person_name"],
                "age": p["age"],
                "nic": p["nic"],
                "offense_type": offense,
                "section": section,
                "vehicle_number": _veh() if random.random() < 0.65 else None,
                "vehicle_type": vehicle if random.random() < 0.65 else None,
                "seized_qty": qty,
                "seized_unit": "kg" if offense == "GANJA" else "liters",
                "seized_value_inr": qty * random.randint(200, 2000),
                "linked_vendor_code": vendor,
                "location_lat": lat,
                "location_lng": lng,
                "court_status": random.choice(COURT_STATUSES),
                "arresting_officer": f"SI {random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}",
                "case_description": _narrative(offense, p["person_name"], vehicle, qty, section),
                "is_repeat_offender": p["is_repeat"],
            })
            fir_idx += 1

    fir_df = pd.DataFrame(firs)
    fir_df.to_csv(PROC / "fir_records.csv", index=False)
    print(f"[FIR] Generated {len(fir_df)} records | {n_repeat} repeat offenders | "
          f"{fir_df['linked_vendor_code'].notna().sum()} vendor linkages")

    # ── Generate seizure records ──────────────────────────────────────
    fir_ids = fir_df["fir_id"].tolist()
    person_ids = fir_df["person_id"].tolist()
    seizures = []
    for i in range(300):
        dt = _date()
        district = random.choices(
            DISTRICTS,
            weights=[3 if d in BORDER_DISTRICTS else 1 for d in DISTRICTS]
        )[0]
        offense = random.choices(OFFENSE_TYPES, weights=OFFENSE_WEIGHTS)[0]
        qty = random.randint(10, 2000)
        lat, lng = _coords(district)
        seizures.append({
            "seizure_id": f"SZ/{dt.year}/{i:04d}",
            "date": dt.strftime("%Y-%m-%d"),
            "year": dt.year,
            "month": dt.month,
            "district": district,
            "route": random.choice(ROUTES),
            "vehicle_number": _veh(),
            "vehicle_type": random.choice(VEHICLE_TYPES),
            "driver_name": f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}",
            "item_seized": offense,
            "quantity": qty,
            "unit": "kg" if offense == "GANJA" else "liters",
            "value_inr": qty * random.randint(200, 2000),
            "seizure_lat": lat,
            "seizure_lng": lng,
            "linked_fir_id": random.choice(fir_ids) if random.random() < 0.55 else None,
            "linked_person_id": random.choice(person_ids) if random.random() < 0.65 else None,
            "checkpoint": random.choice(["Checkpost", "Patrolling", "Tip-off", "Nakabandi"]),
            "officer": f"CI {random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}",
        })

    seizure_df = pd.DataFrame(seizures)
    seizure_df.to_csv(PROC / "seizure_records.csv", index=False)
    print(f"[Seizure] Generated {len(seizure_df)} records across {seizure_df['district'].nunique()} districts")

    return fir_df, seizure_df


if __name__ == "__main__":
    run()
