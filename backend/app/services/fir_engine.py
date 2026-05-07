"""
FIR Intelligence Engine
- Person risk profiling from FIR history (frequency, severity, recency, court status)
- NetworkX bipartite graph: Persons <-> Vendors
- PageRank centrality to identify kingpins
"""
import json
import logging
import numpy as np
import pandas as pd
from pathlib import Path

logger = logging.getLogger(__name__)
PROCESSED_DIR = Path(__file__).parents[3] / "data" / "processed"

OFFENSE_SEVERITY = {
    "SPURIOUS": 1.0,
    "NDPL": 0.9,
    "GANJA": 0.85,
    "ID_LIQUOR": 0.7,
    "DPL": 0.5,
}
COURT_WEIGHT = {
    "Convicted": 1.0,
    "Chargesheet Filed": 0.85,
    "Trial Ongoing": 0.7,
    "Pending": 0.5,
    "Acquitted": 0.1,
}


def build_person_risk_profiles(fir_df: pd.DataFrame) -> pd.DataFrame:
    today = pd.Timestamp.now().normalize()
    fir_df = fir_df.copy()
    fir_df["date"] = pd.to_datetime(fir_df["date"], errors="coerce")
    fir_df["days_ago"] = (today - fir_df["date"]).dt.days.clip(0, 3650)
    fir_df["severity_w"] = fir_df["offense_type"].map(OFFENSE_SEVERITY).fillna(0.5)
    fir_df["court_w"] = fir_df["court_status"].map(COURT_WEIGHT).fillna(0.5)
    fir_df["recency_w"] = np.exp(-fir_df["days_ago"] / 730)  # 2-year half-life

    profiles = []
    for person_id, grp in fir_df.groupby("person_id"):
        n = len(grp)
        freq_score = min(n / 8, 1.0) * 40       # up to 40 pts
        sev_score = grp["severity_w"].mean() * 30  # up to 30 pts
        recency_score = grp["recency_w"].max() * 20  # up to 20 pts
        court_score = grp["court_w"].max() * 10   # up to 10 pts
        risk = round(freq_score + sev_score + recency_score + court_score, 1)

        dominant = grp["offense_type"].value_counts().index[0]
        vendors = grp["linked_vendor_code"].dropna().astype(str).unique().tolist()
        profiles.append({
            "person_id": person_id,
            "person_name": grp["person_name"].iloc[0],
            "age": int(grp["age"].iloc[0]),
            "nic": grp["nic"].iloc[0] if "nic" in grp.columns else "",
            "district": grp["district"].mode().iloc[0],
            "total_firs": n,
            "dominant_offense": dominant,
            "first_fir_date": grp["date"].min().strftime("%Y-%m-%d"),
            "last_fir_date": grp["date"].max().strftime("%Y-%m-%d"),
            "total_seized_value_inr": int(grp["seized_value_inr"].sum()),
            "person_risk_score": risk,
            "risk_band": (
                "Kingpin" if risk >= 75 else
                "High" if risk >= 55 else
                "Medium" if risk >= 35 else "Low"
            ),
            "linked_vendors": str(vendors),
            "linked_vendor_count": len(vendors),
            "is_repeat_offender": n >= 3,
            "pagerank_score": 0.0,
            "kingpin_score": 0.0,
        })

    return pd.DataFrame(profiles).sort_values("person_risk_score", ascending=False)


def build_fir_network(fir_df: pd.DataFrame, profiles: pd.DataFrame) -> dict:
    try:
        import networkx as nx
    except ImportError:
        logger.warning("networkx not installed — pip install networkx")
        return {"nodes": [], "edges": [], "kingpins": [],
                "total_persons": 0, "total_vendors_linked": 0}

    G = nx.DiGraph()

    # Add person nodes
    profile_map = profiles.set_index("person_id").to_dict("index")
    for pid, data in profile_map.items():
        G.add_node(pid, node_type="person",
                   name=data["person_name"], risk_score=float(data["person_risk_score"]),
                   risk_band=data["risk_band"], total_firs=int(data["total_firs"]),
                   district=data["district"])

    # Add vendor nodes + person→vendor edges from FIR linkages
    for _, row in fir_df.iterrows():
        pid = row["person_id"]
        vid = row.get("linked_vendor_code")
        if pd.notna(vid) and str(vid).strip() and str(vid) != "nan":
            vid = str(vid)
            if not G.has_node(vid):
                G.add_node(vid, node_type="vendor", name=f"Vendor {vid}")
            if G.has_edge(pid, vid):
                G[pid][vid]["weight"] += 1
            else:
                G.add_edge(pid, vid, weight=1, edge_type="fir_link")

    # Co-offense edges: persons in the same district within 30 days
    fir_sorted = fir_df.copy()
    fir_sorted["date_dt"] = pd.to_datetime(fir_sorted["date"], errors="coerce")
    for district, grp in fir_sorted.groupby("district"):
        rows = grp.sort_values("date_dt")[["person_id", "date_dt"]].values
        for i in range(len(rows) - 1):
            p1, d1 = rows[i]
            p2, d2 = rows[i + 1]
            if p1 != p2 and abs((d2 - d1).days) <= 30:
                if not G.has_edge(p1, p2):
                    G.add_edge(p1, p2, weight=0.3, edge_type="co_district")

    # PageRank
    try:
        pr = nx.pagerank(G, alpha=0.85, max_iter=200)
        for nid, score in pr.items():
            G.nodes[nid]["pagerank"] = round(score * 1000, 4)
        # Update profiles
        profiles["pagerank_score"] = profiles["person_id"].map(
            lambda x: round(pr.get(x, 0) * 1000, 4)
        )
    except Exception as e:
        logger.warning("PageRank failed: %s", e)
        pr = {}

    # Combined kingpin score
    max_risk = profiles["person_risk_score"].max() or 1
    max_pr = profiles["pagerank_score"].max() or 1
    profiles["kingpin_score"] = (
        (profiles["person_risk_score"] / max_risk) * 60 +
        (profiles["pagerank_score"] / max_pr) * 40
    ).round(2)

    nodes = [{"id": nid, **{k: (float(v) if isinstance(v, (np.floating, np.integer)) else v)
                             for k, v in data.items()}}
             for nid, data in list(G.nodes(data=True))[:600]]
    edges = [{"source": u, "target": v,
               "weight": float(d.get("weight", 1)),
               "edge_type": d.get("edge_type", "unknown")}
             for u, v, d in list(G.edges(data=True))[:1200]]

    kingpins = (
        profiles.sort_values("kingpin_score", ascending=False).head(15)[[
            "person_id", "person_name", "district", "total_firs",
            "person_risk_score", "pagerank_score", "kingpin_score",
            "dominant_offense", "linked_vendor_count",
        ]].to_dict(orient="records")
    )

    logger.info("FIR network: %d nodes, %d edges | %d kingpins identified",
                G.number_of_nodes(), G.number_of_edges(), len(kingpins))
    return {
        "nodes": nodes,
        "edges": edges,
        "kingpins": kingpins,
        "total_persons": sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == "person"),
        "total_vendors_linked": sum(1 for _, d in G.nodes(data=True) if d.get("node_type") == "vendor"),
    }


def run_fir_pipeline(fir_df: pd.DataFrame) -> tuple:
    logger.info("Building person risk profiles from %d FIR records...", len(fir_df))
    profiles = build_person_risk_profiles(fir_df)

    logger.info("Building FIR network graph...")
    network = build_fir_network(fir_df, profiles)

    profiles.to_csv(PROCESSED_DIR / "person_risk_profiles.csv", index=False)
    with open(PROCESSED_DIR / "fir_network.json", "w") as f:
        json.dump(network, f, default=str)

    logger.info("FIR pipeline done: %d persons | %d kingpins | %d vendor links",
                len(profiles), len(network["kingpins"]), network["total_vendors_linked"])
    return profiles, network
