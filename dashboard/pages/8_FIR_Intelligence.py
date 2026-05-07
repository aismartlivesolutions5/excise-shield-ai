"""
FIR Intelligence: Person risk profiles, kingpin network, NLP analysis.
"""
import sys, json, ast
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
import numpy as np

st.set_page_config(page_title="FIR Intelligence", page_icon="🔍", layout="wide")
st.title("🔍 FIR Intelligence & Repeat Offender Detection")
st.caption("Person-level risk profiling | PageRank kingpin detection | NLP narrative analysis")

PROC = Path(__file__).parents[2] / "data" / "processed"


@st.cache_data(ttl=300)
def load():
    profiles = pd.read_csv(PROC / "person_risk_profiles.csv") if (PROC / "person_risk_profiles.csv").exists() else None
    firs = pd.read_csv(PROC / "fir_records.csv") if (PROC / "fir_records.csv").exists() else None
    nlp = pd.read_csv(PROC / "fir_nlp_analysis.csv") if (PROC / "fir_nlp_analysis.csv").exists() else None
    network = None
    net_path = PROC / "fir_network.json"
    if net_path.exists():
        with open(net_path) as f:
            network = json.load(f)
    return profiles, firs, nlp, network


profiles, firs, nlp, network = load()

if profiles is None or profiles.empty:
    st.warning("Run: `python scripts/score_daily.py` to generate FIR intelligence data.")
    st.stop()

# ── KPIs ─────────────────────────────────────────────────────────────────────
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Persons Tracked", len(profiles))
k2.metric("Kingpins Identified", len(profiles[profiles["risk_band"] == "Kingpin"]))
k3.metric("High-Risk Persons", len(profiles[profiles["risk_band"] == "High"]))
k4.metric("Repeat Offenders", int(profiles["is_repeat_offender"].sum()))
k5.metric("Vendor Linkages", int(profiles["linked_vendor_count"].sum()))

st.markdown("---")

# ── Tab layout ────────────────────────────────────────────────────────────────
tab1, tab2, tab3, tab4 = st.tabs(["👤 Person Risk Table", "🕸️ Kingpin Network", "🔬 NLP Analysis", "📋 FIR Records"])

# ── Tab 1: Person Risk Table ──────────────────────────────────────────────────
with tab1:
    st.markdown("### Person Risk Profiles")
    col1, col2, col3 = st.columns(3)
    band_filter = col1.selectbox("Risk Band", ["All", "Kingpin", "High", "Medium", "Low"])
    district_filter = col2.text_input("District filter", "")
    offense_filter = col3.selectbox("Dominant Offense", ["All", "NDPL", "ID_LIQUOR", "SPURIOUS", "GANJA", "DPL"])

    disp = profiles.copy()
    if band_filter != "All":
        disp = disp[disp["risk_band"] == band_filter]
    if district_filter:
        disp = disp[disp["district"].str.lower().str.contains(district_filter.lower())]
    if offense_filter != "All":
        disp = disp[disp["dominant_offense"] == offense_filter]

    disp = disp.sort_values("person_risk_score", ascending=False)
    show_cols = ["person_name", "district", "total_firs", "dominant_offense",
                 "person_risk_score", "risk_band", "pagerank_score", "linked_vendor_count",
                 "last_fir_date", "total_seized_value_inr"]
    show_cols = [c for c in show_cols if c in disp.columns]

    st.dataframe(
        disp[show_cols].reset_index(drop=True).rename(columns={
            "person_name": "Name", "district": "District", "total_firs": "FIRs",
            "dominant_offense": "Main Offense", "person_risk_score": "Risk Score",
            "risk_band": "Band", "pagerank_score": "PageRank",
            "linked_vendor_count": "Linked Outlets", "last_fir_date": "Last FIR",
            "total_seized_value_inr": "Total Seized (₹)",
        }).style.background_gradient(subset=["Risk Score"], cmap="RdYlGn_r"),
        use_container_width=True, height=400,
    )

    # District breakdown
    st.markdown("### Person Risk by District")
    dist_counts = profiles.groupby("district")["person_risk_score"].agg(["count", "mean"]).reset_index()
    dist_counts.columns = ["District", "Count", "Avg Risk"]
    fig = px.bar(dist_counts.sort_values("Avg Risk", ascending=False).head(20),
                 x="District", y="Avg Risk", color="Count",
                 color_continuous_scale="Reds", title="Average Person Risk Score by District")
    fig.update_layout(height=300)
    st.plotly_chart(fig, use_container_width=True)

# ── Tab 2: Kingpin Network ────────────────────────────────────────────────────
with tab2:
    st.markdown("### Kingpin Network Graph (PageRank Centrality)")
    st.caption("Larger nodes = higher PageRank (network centrality). Red = person. Blue = linked vendor outlet.")

    if network and network.get("kingpins"):
        kingpins = network["kingpins"]

        # KPI row
        kc1, kc2, kc3 = st.columns(3)
        kc1.metric("Kingpins Detected", len(kingpins))
        kc2.metric("Total Network Nodes", network.get("total_persons", 0) + network.get("total_vendors_linked", 0))
        kc3.metric("Vendor Outlets Linked", network.get("total_vendors_linked", 0))

        # Kingpin table
        kdf = pd.DataFrame(kingpins)
        if not kdf.empty:
            st.dataframe(
                kdf[["person_name", "district", "total_firs", "dominant_offense",
                      "person_risk_score", "pagerank_score", "kingpin_score", "linked_vendor_count"]].rename(columns={
                    "person_name": "Name", "district": "District", "total_firs": "FIRs",
                    "dominant_offense": "Offense", "person_risk_score": "Risk",
                    "pagerank_score": "PageRank", "kingpin_score": "Kingpin Score",
                    "linked_vendor_count": "Outlets Linked",
                }).style.background_gradient(subset=["Kingpin Score"], cmap="Reds"),
                use_container_width=True, height=280,
            )

        # Network graph — top 20 persons + their vendor links
        nodes_data = network.get("nodes", [])
        edges_data = network.get("edges", [])

        persons = [n for n in nodes_data if n.get("node_type") == "person"][:20]
        vendors = [n for n in nodes_data if n.get("node_type") == "vendor"]
        person_ids = {p["id"] for p in persons}
        # Only edges touching our top 20 persons
        edges_sub = [e for e in edges_data if e.get("source") in person_ids or e.get("target") in person_ids][:200]

        # Build positions — persons in inner ring, vendors in outer
        np.random.seed(99)
        n_p = len(persons)
        pos = {}
        for i, p in enumerate(persons):
            angle = 2 * np.pi * i / n_p
            pos[p["id"]] = (1.5 * np.cos(angle), 1.5 * np.sin(angle))

        vendor_ids_in_edges = set()
        for e in edges_sub:
            if e.get("target") not in person_ids:
                vendor_ids_in_edges.add(e.get("target"))
            if e.get("source") not in person_ids:
                vendor_ids_in_edges.add(e.get("source"))

        vid_list = list(vendor_ids_in_edges)
        for i, vid in enumerate(vid_list):
            angle = 2 * np.pi * i / max(len(vid_list), 1)
            pos[vid] = (2.6 * np.cos(angle), 2.6 * np.sin(angle))

        fig = go.Figure()
        ex, ey = [], []
        for e in edges_sub:
            s, t = e.get("source"), e.get("target")
            if s in pos and t in pos:
                ex += [pos[s][0], pos[t][0], None]
                ey += [pos[s][1], pos[t][1], None]

        fig.add_trace(go.Scatter(x=ex, y=ey, mode="lines",
                                 line=dict(width=0.8, color="rgba(180,180,180,0.35)"),
                                 hoverinfo="none", showlegend=False))

        # Vendor nodes
        vx = [pos[v][0] for v in vid_list if v in pos]
        vy = [pos[v][1] for v in vid_list if v in pos]
        fig.add_trace(go.Scatter(x=vx, y=vy, mode="markers",
                                 marker=dict(size=7, color="#4488FF", opacity=0.7),
                                 hovertext=[f"Outlet: {v}" for v in vid_list if v in pos],
                                 hoverinfo="text", name="Vendor Outlet"))

        # Person nodes
        px_vals = [pos[p["id"]][0] for p in persons if p["id"] in pos]
        py_vals = [pos[p["id"]][1] for p in persons if p["id"] in pos]
        psizes = [max(14, float(p.get("risk_score", 50)) / 4) for p in persons if p["id"] in pos]
        pcolors = [float(p.get("risk_score", 50)) for p in persons if p["id"] in pos]
        phover = [f"<b>{p.get('name','?')}</b><br>FIRs: {p.get('total_firs',0)}<br>Risk: {p.get('risk_score',0):.0f}<br>PageRank: {p.get('pagerank',0):.3f}"
                  for p in persons if p["id"] in pos]

        fig.add_trace(go.Scatter(x=px_vals, y=py_vals, mode="markers",
                                 hovertext=phover, hoverinfo="text",
                                 marker=dict(size=psizes, color=pcolors,
                                             colorscale="Reds", cmin=30, cmax=100,
                                             showscale=True,
                                             colorbar=dict(title="Risk", thickness=12, len=0.6),
                                             line=dict(color="white", width=1.5)),
                                 name="Person"))

        fig.update_layout(
            height=520, plot_bgcolor="rgba(15,15,25,1)", paper_bgcolor="rgba(15,15,25,1)",
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-3.2, 3.2]),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False, range=[-3.2, 3.2]),
            margin=dict(l=5, r=5, t=5, b=5), hovermode="closest", font=dict(color="white"),
            legend=dict(bgcolor="rgba(0,0,0,0.5)"),
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Kingpin network not computed yet. Run `python scripts/score_daily.py`.")

# ── Tab 3: NLP Analysis ───────────────────────────────────────────────────────
with tab3:
    st.markdown("### NLP Analysis of FIR Narratives")
    if nlp is not None and not nlp.empty:
        n1, n2, n3 = st.columns(3)
        n1.metric("FIRs Analyzed", len(nlp))
        if "is_high_severity_nlp" in nlp.columns:
            n2.metric("High Severity (NLP)", int(nlp["is_high_severity_nlp"].sum()))
        if "nlp_severity_score" in nlp.columns:
            n3.metric("Avg Severity Score", f"{nlp['nlp_severity_score'].mean():.3f}")

        if "nlp_severity_score" in nlp.columns:
            fig = px.histogram(nlp, x="nlp_severity_score", nbins=20, color_discrete_sequence=["#FF4B4B"],
                               title="Distribution of NLP Severity Scores",
                               labels={"nlp_severity_score": "Severity Score"})
            fig.update_layout(height=280)
            st.plotly_chart(fig, use_container_width=True)

        # High-severity table
        if "is_high_severity_nlp" in nlp.columns:
            high_sev = nlp[nlp["is_high_severity_nlp"] == True].sort_values("nlp_severity_score", ascending=False)
            st.markdown(f"#### High-Severity FIRs ({len(high_sev)} records)")
            show = ["fir_id", "date", "district", "person_name", "offense_type",
                    "nlp_severity_score", "nlp_sections"]
            show = [c for c in show if c in high_sev.columns]
            st.dataframe(high_sev[show].head(30).reset_index(drop=True), use_container_width=True, height=300)

        # Offense frequency by NLP detection
        if "offense_type" in nlp.columns:
            offense_counts = nlp["offense_type"].value_counts().reset_index()
            offense_counts.columns = ["Offense Type", "Count"]
            fig2 = px.pie(offense_counts, values="Count", names="Offense Type",
                          title="FIR Distribution by Offense Type",
                          color_discrete_sequence=px.colors.sequential.Reds_r)
            fig2.update_layout(height=300)
            st.plotly_chart(fig2, use_container_width=True)
    else:
        st.info("NLP analysis not run yet. Run `python scripts/score_daily.py`.")

# ── Tab 4: FIR Records ────────────────────────────────────────────────────────
with tab4:
    st.markdown("### FIR Records")
    if firs is not None and not firs.empty:
        c1, c2 = st.columns(2)
        off_sel = c1.selectbox("Offense Type", ["All"] + sorted(firs["offense_type"].unique().tolist()))
        dist_sel = c2.text_input("District", "")
        df_fir = firs.copy()
        if off_sel != "All":
            df_fir = df_fir[df_fir["offense_type"] == off_sel]
        if dist_sel:
            df_fir = df_fir[df_fir["district"].str.lower().str.contains(dist_sel.lower())]
        df_fir = df_fir.sort_values("seized_value_inr", ascending=False)

        cols = ["fir_id", "date", "district", "person_name", "offense_type",
                "seized_qty", "seized_unit", "seized_value_inr", "court_status", "is_repeat_offender"]
        cols = [c for c in cols if c in df_fir.columns]
        st.dataframe(df_fir[cols].head(200).reset_index(drop=True), use_container_width=True, height=400)

        # Timeline
        firs_timeline = firs.copy()
        firs_timeline["date"] = pd.to_datetime(firs_timeline["date"], errors="coerce")
        firs_timeline["year_month"] = firs_timeline["date"].dt.to_period("M").astype(str)
        monthly = firs_timeline.groupby(["year_month", "offense_type"]).size().reset_index(name="count")
        fig = px.line(monthly, x="year_month", y="count", color="offense_type",
                      title="FIR Trend Over Time by Offense Type")
        fig.update_layout(height=280, xaxis_title="Month", yaxis_title="FIR Count")
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("FIR records not generated yet.")

st.info("""
**Data Note:** FIR records use AI-generated synthetic data seeded by real retailer vendor codes and district distributions from the AP Excise dataset.
Full system activates when real FIR/offender records from the departmental database are integrated.
""")
