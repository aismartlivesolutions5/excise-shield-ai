import React, { useEffect, useMemo, useState } from "react";
import {
  ActivityIndicator,
  FlatList,
  RefreshControl,
  SafeAreaView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";

const API_BASE = "http://127.0.0.1:8000";

export default function App() {
  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [band, setBand] = useState("Critical");
  const [district, setDistrict] = useState("");

  async function loadAlerts() {
    setLoading(true);
    const response = await fetch(`${API_BASE}/api/v1/alerts/today?limit=100`);
    setAlerts(await response.json());
    setLoading(false);
  }

  useEffect(() => {
    loadAlerts();
  }, []);

  const filtered = useMemo(() => {
    return alerts.filter((alert) => {
      const bandOk = !band || alert.risk_band === band;
      const districtOk = !district || String(alert.district || "").toLowerCase().includes(district.toLowerCase());
      return bandOk && districtOk;
    });
  }, [alerts, band, district]);

  async function submitOutcome(alert, outcome) {
    await fetch(`${API_BASE}/api/v1/officer-feedback`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        alert_id: alert.alert_id,
        officer_id: "FIELD-NATIVE-DEMO",
        action_taken: "Native mobile inspection update",
        outcome,
        notes: "",
      }),
    });
  }

  return (
    <SafeAreaView style={styles.screen}>
      <View style={styles.header}>
        <Text style={styles.eyebrow}>ExciseShield Field</Text>
        <Text style={styles.title}>Officer Alert Queue</Text>
      </View>

      <View style={styles.filters}>
        <View style={styles.bandRow}>
          {["Critical", "High", "Medium", ""].map((item) => (
            <TouchableOpacity
              key={item || "All"}
              style={[styles.bandButton, band === item && styles.bandButtonActive]}
              onPress={() => setBand(item)}
            >
              <Text style={styles.bandText}>{item || "All"}</Text>
            </TouchableOpacity>
          ))}
        </View>
        <TextInput
          value={district}
          onChangeText={setDistrict}
          placeholder="Filter district"
          placeholderTextColor="#8293a0"
          style={styles.input}
        />
      </View>

      {loading ? (
        <ActivityIndicator style={styles.loader} size="large" />
      ) : (
        <FlatList
          data={filtered}
          keyExtractor={(item) => item.alert_id}
          refreshControl={<RefreshControl refreshing={loading} onRefresh={loadAlerts} />}
          contentContainerStyle={styles.list}
          renderItem={({ item }) => (
            <View style={styles.card}>
              <View style={styles.cardTop}>
                <View style={styles.cardTitleWrap}>
                  <Text style={styles.vendor}>{item.vendor_name || "Unknown vendor"}</Text>
                  <Text style={styles.cardTitle}>{item.entity_id}</Text>
                </View>
                <Text style={styles.score}>{Math.round(item.risk_score)}</Text>
              </View>
              <Text style={styles.activity}>{item.probable_activity}</Text>
              <Text style={styles.meta}>District: {item.district}</Text>
              <Text style={styles.meta}>Route: {item.route_name || "Pending route data"}</Text>
              <Text style={styles.meta}>Offender: {item.linked_offender_id || "Pending FIR data"}</Text>
              <Text style={styles.meta}>Check post: {item.checkpost_name || "Pending"}</Text>
              <Text style={styles.action}>{item.recommended_action}</Text>
              <View style={styles.actions}>
                <TouchableOpacity style={styles.outcomeButton} onPress={() => submitOutcome(item, "Seizure Found")}>
                  <Text style={styles.outcomeText}>Seizure</Text>
                </TouchableOpacity>
                <TouchableOpacity style={styles.secondaryButton} onPress={() => submitOutcome(item, "Clean Inspection")}>
                  <Text style={styles.outcomeText}>Clean</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}
        />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#101418" },
  header: { padding: 18, borderBottomWidth: 1, borderBottomColor: "#26313a", backgroundColor: "#151b21" },
  eyebrow: { color: "#8da2b3", fontSize: 12, letterSpacing: 1.2, textTransform: "uppercase" },
  title: { color: "#eef2f4", fontSize: 24, fontWeight: "800", marginTop: 4 },
  filters: { padding: 14, gap: 10 },
  bandRow: { flexDirection: "row", gap: 8 },
  bandButton: { paddingVertical: 10, paddingHorizontal: 12, borderRadius: 8, backgroundColor: "#1b232b" },
  bandButtonActive: { backgroundColor: "#d7263d" },
  bandText: { color: "#fff", fontWeight: "700" },
  input: { minHeight: 44, borderRadius: 8, paddingHorizontal: 12, color: "#eef2f4", backgroundColor: "#1b232b" },
  loader: { marginTop: 40 },
  list: { padding: 14, gap: 12 },
  card: { padding: 14, borderRadius: 8, borderWidth: 1, borderColor: "#2b3742", backgroundColor: "#171f27" },
  cardTop: { flexDirection: "row", justifyContent: "space-between", gap: 12 },
  cardTitleWrap: { flex: 1 },
  vendor: { color: "#8da2b3", fontSize: 12 },
  cardTitle: { color: "#eef2f4", fontSize: 18, fontWeight: "800", marginTop: 2 },
  score: { color: "#fff", fontWeight: "900", backgroundColor: "#d7263d", paddingVertical: 6, paddingHorizontal: 10, borderRadius: 999 },
  activity: { color: "#ccd6dd", marginTop: 12, marginBottom: 8 },
  meta: { color: "#aebbc5", marginTop: 3 },
  action: { color: "#eef2f4", fontWeight: "700", marginTop: 10 },
  actions: { flexDirection: "row", gap: 10, marginTop: 12 },
  outcomeButton: { flex: 1, alignItems: "center", padding: 11, backgroundColor: "#d7263d", borderRadius: 8 },
  secondaryButton: { flex: 1, alignItems: "center", padding: 11, backgroundColor: "#2b3742", borderRadius: 8 },
  outcomeText: { color: "#fff", fontWeight: "800" },
});
