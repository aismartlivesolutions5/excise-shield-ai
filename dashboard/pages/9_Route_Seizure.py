"""
Route & Seizure Intelligence: vehicle watchlist, route risk, seizure map.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[2]))

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

st.set_page_config(page_title="Route & Seizure Intel", page_icon="🚛", layout="wide")
st.title("🚛 Route & Seizure Intelligence")
st.caption("Vehicle seizure tracking | Route corridor risk | Repeat-vehicle watchlist")

PROC = Path(__file__).parents[2] / "data" / "processed"


@st.cache_data(ttl=300)
def load():
    routes = pd.read_csv(PROC / "route_risk.csv") if (PROC / "route_risk.csv").exists() else None
    vehicles = pd.read_csv(PROC / "vehicle_risk.csv") if (PROC / "vehicle_risk.csv").exists() else None
    seizures = pd.read_csv(PROC / "seizure_records.csv") if (PROC / "seizure_records.csv").exists() else None
    return routes, vehicles, seizures


routes, vehicles, seizures = load()

if routes is None and vehicles is None:
    st.warning("Run: `python scripts/score_daily.py` to generate seizure intelligence data.")
    st.stop()

# ── KPIs ─────────────────────────────────────────────────────────────────────
k1, k2, k3, k4 = st.columns(4)
if seizures is not None:
    k1.metric("Total Seizures", len(seizures))
    k1.metric("Total Value Seized", f"₹{seizures['value_inr'].sum()/1e6:.1f}M")
if routes is not None:
    k2.metric("High-Risk Routes", len(routes[routes["risk_band"].isin(["Critical", "High"])]))
    k2.metric("Districts Monitored", len(routes))
if vehicles is not None:
    k3.metric("Vehicles Tracked", len(vehicles))
    k3.metric("Repeat Vehicles", int(vehicles["is_repeat_vehicle"].sum()))

st.markdown("---")

tab1, tab2, tab3, tab4 = st.tabs(["🗺️ Route Risk Map", "🚘 Vehicle Watchlist", "📊 Seizure Analytics", "📋 Seizure Records"])

# ── Tab 1: Route Risk Map ─────────────────────────────────────────────────────
with tab1:
    st.markdown("### Route / District Risk Scores")
    if routes is not None:
        # Risk band color map
        BAND_COLOR = {"Critical": "#FF0000", "High": "#FF6600", "Medium": "#FFAA00", "Low": "#00AA44"}

        # Table
        disp_cols = ["district", "total_seizures", "dominant_crime", "recent_6m_seizures",
                     "avg_seizure_value_inr", "route_risk_score", "risk_band", "last_seizure_date"]
        disp_cols = [c for c in disp_cols if c in routes.columns]
        st.dataframe(
            routes[disp_cols].sort_values("route_risk_score", ascending=False)
            .reset_index(drop=True)
            .rename(columns={
                "district": "District/Route", "total_seizures": "Seizures",
                "dominant_crime": "Main Crime", "recent_6m_seizures": "Last 6M",
                "avg_seizure_value_inr": "Avg Value (₹)", "route_risk_score": "Risk Score",
                "risk_band": "Band", "last_seizure_date": "Last Seizure",
            }).style.background_gradient(subset=["Risk Score"], cmap="RdYlGn_r"),
            use_container_width=True, height=350,
        )

        # Bar chart
        fig = px.bar(
            routes.sort_values("route_risk_score", ascending=False).head(20),
            x="district", y="route_risk_score",
            color="risk_band",
            color_discrete_map=BAND_COLOR,
            title="Top 20 High-Risk Districts/Routes",
            labels={"district": "District", "route_risk_score": "Route Risk Score"},
        )
        fig.update_layout(height=320, xaxis_tickangle=-45)
        st.plotly_chart(fig, use_container_width=True)

        # Trend chart
        if "trend_vs_prior" in routes.columns:
            fig2 = px.scatter(
                routes, x="route_risk_score", y="trend_vs_prior",
                size="total_seizures", color="dominant_crime",
                hover_name="district",
                title="Route Risk vs. Recent Trend (bubble = seizure volume)",
                labels={"route_risk_score": "Risk Score", "trend_vs_prior": "6M Trend (vs prior 6M)"},
            )
            fig2.add_hline(y=0, line_dash="dash", line_color="gray")
            fig2.update_layout(height=320)
            st.plotly_chart(fig2, use_container_width=True)

# ── Tab 2: Vehicle Watchlist ──────────────────────────────────────────────────
with tab2:
    st.markdown("### Vehicle Repeat Offender Watchlist")
    if vehicles is not None:
        repeat_only = st.checkbox("Show repeat vehicles only", value=True)
        df_v = vehicles[vehicles["is_repeat_vehicle"] == True] if repeat_only else vehicles
        df_v = df_v.sort_values("vehicle_risk_score", ascending=False)

        disp_v = ["vehicle_number", "vehicle_type", "total_seizures", "dominant_crime",
                  "districts_active", "total_value_seized_inr", "vehicle_risk_score", "last_seizure_date"]
        disp_v = [c for c in disp_v if c in df_v.columns]
        st.dataframe(
            df_v[disp_v].head(200).reset_index(drop=True)
            .rename(columns={
                "vehicle_number": "Vehicle No.", "vehicle_type": "Type",
                "total_seizures": "Times Seized", "dominant_crime": "Main Crime",
                "districts_active": "Active Districts", "total_value_seized_inr": "Total Value (₹)",
                "vehicle_risk_score": "Risk Score", "last_seizure_date": "Last Seizure",
            }).style.background_gradient(subset=["Risk Score"], cmap="Reds"),
            use_container_width=True, height=380,
        )

        # Vehicle type breakdown
        vtype = vehicles.groupby("vehicle_type")["total_seizures"].sum().reset_index()
        fig = px.pie(vtype, values="total_seizures", names="vehicle_type",
                     title="Seizures by Vehicle Type",
                     color_discrete_sequence=px.colors.sequential.RdBu)
        fig.update_layout(height=280)
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Vehicle data not available.")

# ── Tab 3: Seizure Analytics ──────────────────────────────────────────────────
with tab3:
    st.markdown("### Seizure Analytics")
    if seizures is not None:
        seizures["date"] = pd.to_datetime(seizures["date"], errors="coerce")
        seizures["year_month"] = seizures["date"].dt.to_period("M").astype(str)

        # Monthly trend
        monthly = seizures.groupby(["year_month", "item_seized"])["value_inr"].sum().reset_index()
        fig = px.area(monthly, x="year_month", y="value_inr", color="item_seized",
                      title="Monthly Seizure Value by Crime Type (₹)",
                      labels={"year_month": "Month", "value_inr": "Value (₹)", "item_seized": "Crime Type"})
        fig.update_layout(height=320)
        st.plotly_chart(fig, use_container_width=True)

        # District heatmap
        dist_item = seizures.groupby(["district", "item_seized"])["quantity"].sum().reset_index()
        dist_pivot = dist_item.pivot(index="district", columns="item_seized", values="quantity").fillna(0)
        fig2 = px.imshow(dist_pivot, aspect="auto", color_continuous_scale="Reds",
                         title="Seizure Quantity Heatmap (District × Crime Type)")
        fig2.update_layout(height=420)
        st.plotly_chart(fig2, use_container_width=True)

        # Checkpoint breakdown
        if "checkpoint" in seizures.columns:
            chk = seizures["checkpoint"].value_counts().reset_index()
            chk.columns = ["Checkpoint Type", "Count"]
            fig3 = px.bar(chk, x="Checkpoint Type", y="Count",
                          color="Count", color_continuous_scale="Blues",
                          title="Seizures by Checkpoint Type")
            fig3.update_layout(height=260)
            st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info("Seizure records not available.")

# ── Tab 4: Seizure Records ────────────────────────────────────────────────────
with tab4:
    st.markdown("### Seizure Records")
    if seizures is not None:
        c1, c2 = st.columns(2)
        item_sel = c1.selectbox("Item Seized", ["All"] + sorted(seizures["item_seized"].unique().tolist()))
        dist_sel = c2.text_input("District filter", "")

        df_s = seizures.copy()
        if item_sel != "All":
            df_s = df_s[df_s["item_seized"] == item_sel]
        if dist_sel:
            df_s = df_s[df_s["district"].str.lower().str.contains(dist_sel.lower())]
        df_s = df_s.sort_values("value_inr", ascending=False)

        show = ["seizure_id", "date", "district", "route", "vehicle_number", "vehicle_type",
                "item_seized", "quantity", "unit", "value_inr", "checkpoint", "officer"]
        show = [c for c in show if c in df_s.columns]
        st.dataframe(df_s[show].head(200).reset_index(drop=True), use_container_width=True, height=400)
    else:
        st.info("No seizure records available.")

st.info("""
**Data Note:** Seizure and vehicle data use AI-generated synthetic records seeded by AP district/crime distributions.
Full system integrates with AP Excise Department's live seizure and checkpoint database for real-time intelligence.
""")
