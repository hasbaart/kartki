import difflib
import json
import os
import urllib.request
from datetime import datetime
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(
    page_title="Polowanie na kartki",
    page_icon="🟨",
    layout="wide",
)
SEASONS = ["2223", "2324", "2425", "2526", "2627"]
FD_LEAGUES = {
    "Niemcy - Bundesliga": "D1",
    "Niemcy - 2. Bundesliga": "D2",
    "Hiszpania - LaLiga": "SP1",
    "Włochy - Serie A": "I1",
    "Anglia - Premier League": "E0",
    "Anglia - Championship": "E1",
    "Włochy - Serie B": "I2",
    "Holandia - Eredivisie": "N1",
    "Belgia - First Division A": "B1",
    "Francja - Ligue 1": "F1",
    "Turcja - Süper Lig": "T1",
    "Portugalia - Liga Portugal": "P1",
}
ID_TO_NAME = {
    106: "Polska - Ekstraklasa",
    107: "Polska - 1. Liga",
    2: "UEFA - Liga Mistrzów",
    3: "UEFA - Liga Europy",
    848: "UEFA - Liga Konferencji",
    78: "Niemcy - Bundesliga",
    79: "Niemcy - 2. Bundesliga",
    80: "Niemcy - 3. Liga",
    140: "Hiszpania - LaLiga",
    141: "Hiszpania - LaLiga 2",
    135: "Włochy - Serie A",
    136: "Włochy - Serie B",
    39: "Anglia - Premier League",
    40: "Anglia - Championship",
    41: "Anglia - League One",
    61: "Francja - Ligue 1",
    88: "Holandia - Eredivisie",
    144: "Belgia - First Division A",
    94: "Portugalia - Liga Portugal",
    203: "Turcja - Süper Lig",
    218: "Austria - Bundesliga",
    207: "Szwajcaria - Super League",
    345: "Czechy - Chance Liga",
    179: "Szkocja - Premiership",
    119: "Dania - Superliga",
    113: "Szwecja - Allsvenskan",
    103: "Norwegia - Eliteserien",
    71: "Brazylia - Serie A",
    128: "Argentyna - Liga Profesional",
    253: "USA - MLS",
}
NAME_TO_ID = {v: k for k, v in ID_TO_NAME.items()}
CSV_F = "baza_pelna_5lat.csv"
REF_F = "baza_sedziowie.csv"
API_CACHE_F = "baza_apifb_stats.csv"
TODAY_F = "mecze_dzis.csv"

RYNKI_KARTKI = [
    "Cały mecz: Over 3.5 YC",
    "Cały mecz: Over 4.5 YC",
    "Cały mecz: Over 5.5 YC",
    "Cały mecz: Over 6.5 YC",
    "Cały mecz: Over 2.5 YC",
    "Cały mecz: Under 3.5 YC",
    "Cały mecz: Under 4.5 YC",
    "Obie drużyny: Over 0.5 YC (BTTS Kartki)",
    "Obie drużyny: Over 1.5 YC (po min. 2 kartki)",
    "Gospodarze: Over 1.5 YC",
    "Gospodarze: Over 2.5 YC",
    "Goście: Over 1.5 YC",
    "Goście: Over 2.5 YC",
    "Czerwona kartka w meczu: TAK",
    "Inny / Własny rynek",
]

def safe_read(p):
    try:
        return pd.read_csv(p) if os.path.exists(p) else pd.DataFrame()
    except Exception:
        return pd.DataFrame()


def map_tm(api_n, tms):
    if not tms:
        return api_n
    if api_n in tms:
        return api_n
    c = api_n
    for pref in ["FC ", "1. ", "CF ", "SC ", "SV ", "AC "]:
        c = c.replace(pref, "")
    c = c.strip()
    m = difflib.get_close_matches(c, tms, n=1, cutoff=0.45)
    if m:
        return m[0]
    ws = [w.lower() for w in c.split() if len(w) > 3]
    for t in tms:
        if any(w in t.lower() for w in ws):
            return t
    return tms[0]


def fjson(u, key=""):
    h = {"User-Agent": "Mozilla/5.0"}
    if key:
        h["x-apisports-key"] = key.strip()
    req = urllib.request.Request(u, headers=h)
    raw = urllib.request.urlopen(req, timeout=25).read().decode("utf-8")
    return json.loads(raw)


def pobierz_mecze_dnia(date_str, key, force=False):
    if not force:
        df_t = safe_read(TODAY_F)
        if not df_t.empty and str(df_t["QueryDate"].iloc[0]) == date_str:
            return df_t
    if not key:
        st.error("Brak klucza API_FOOTBALL_KEY w Streamlit Secrets!")
        return pd.DataFrame()
    try:
        u = f"https://v3.football.api-sports.io/fixtures?date={date_str}"
        data = fjson(u, key)
        if data.get("errors"):
            st.error(f"Błąd z API-Football: {data['errors']}")
            return pd.DataFrame()
        rows = []
        for it in data.get("response", []):
            fx = it.get("fixture", {})
            lg = it.get("league", {})
            lid = int(lg.get("id", 0))
            def_name = f"{lg.get('country', '')}: {lg.get('name', '')}"
            lname = ID_TO_NAME.get(lid, def_name)
            tms = it.get("teams", {})
            hn = tms.get("home", {}).get("name", "")
            an = tms.get("away", {}).get("name", "")
            dt = fx.get("date", "").replace("T", " ")[11:16]
            ref = (fx.get("referee") or "").split(",")[0].strip()
            if hn and an:
                rows.append({
                    "QueryDate": date_str,
                    "EventID": str(fx.get("id", "")),
                    "LeagueID": lid,
                    "League": lname,
                    "Tracked": 1 if lid in ID_TO_NAME else 0,
                    "Time": dt,
                    "HomeTeam": hn,
                    "AwayTeam": an,
                    "Referee": ref,
                })
        if not rows:
            return pd.DataFrame()
        df_out = pd.DataFrame(rows).sort_values(
            ["Tracked", "Time"], ascending=[False, True]
        )
        df_out.to_csv(TODAY_F, index=False, encoding="utf-8-sig")
        return df_out
    except Exception as e:
        st.error(f"Błąd połączenia z API-Football: {e}")
        return pd.DataFrame()


@st.cache_data(ttl=1800)
def get_tab_apifb(lid, key):
    if not key or not lid:
        return pd.DataFrame()
    for sz in [2026, 2025]:
        try:
            u = f"https://v3.football.api-sports.io/standings?league={lid}&season={sz}"
            resp = fjson(u, key).get("response", [])
            if not resp:
                continue
            rows = []
            for grp in resp[0].get("league", {}).get("standings", []):
                for e in grp:
                    g = e.get("all", {}).get("goals", {})
                    rows.append({
                        "Poz": e.get("rank", 0),
                        "Drużyna": e.get("team", {}).get("name", ""),
                        "M": e.get("all", {}).get("played", 0),
                        "Pkt": e.get("points", 0),
                        "Gole": f"{g.get('for', 0)}:{g.get('against', 0)}",
                    })
            if rows:
                return pd.DataFrame(rows)
        except Exception:
            continue
    return pd.DataFrame()


def fetch_apifb_league_history(lname, lid, key, seasons=(2025, 2026), max_req=20, cb=None):
    if not key or not lid:
        return 0
    ex = safe_read(API_CACHE_F)
    done = set()
    if not ex.empty and "HasStats" in ex.columns:
        done = set(ex[ex["HasStats"] == 1]["EventID"].astype(str))
    all_fx = []
    for sz in seasons:
        try:
            u = f"https://v3.football.api-sports.io/fixtures?league={lid}&season={sz}&status=FT"
            for it in fjson(u, key).get("response", []):
                fx = it.get("fixture", {})
                ref = (fx.get("referee") or "").split(",")[0].strip()
                all_fx.append({
                    "EventID": str(fx.get("id", "")),
                    "League": lname,
                    "Date": fx.get("date", "")[:10],
                    "HomeTeam": it.get("teams", {}).get("home", {}).get("name", ""),
                    "AwayTeam": it.get("teams", {}).get("away", {}).get("name", ""),
                    "FTHG": it.get("goals", {}).get("home", 0),
                    "FTAG": it.get("goals", {}).get("away", 0),
                    "Referee": ref or "Brak",
                    "HF": np.nan, "AF": np.nan,
                    "HY": np.nan, "AY": np.nan,
                    "HR": np.nan, "AR": np.nan,
                    "Total_YC": np.nan, "Total_RC": np.nan,
                    "Total_Fouls": np.nan, "HasStats": 0,
                })
        except Exception:
            continue
    if not all_fx:
        return 0
    df_new = pd.DataFrame(all_fx).sort_values("Date", ascending=False)
    if not ex.empty:
        df_new = pd.concat([df_new, ex[ex["League"] == lname]], ignore_index=True)
        df_new = df_new.drop_duplicates(subset=["EventID"], keep="last")
    mask = (df_new["HasStats"] == 0) & (~df_new["EventID"].astype(str).isin(done))
    need = df_new[mask].head(max_req)
    for i, (idx, row) in enumerate(need.iterrows()):
        if cb:
            cb((i + 1) / max(1, len(need)), f"Statystyki {i + 1}/{len(need)}")
        try:
            u = f"https://v3.football.api-sports.io/fixtures/statistics?fixture={row['EventID']}"
            st_d = fjson(u, key).get("response", [])
            if len(st_d) >= 2:
                def gst(o, tp):
                    for x in o.get("statistics", []):
                        if x.get("type") == tp:
                            return float(x["value"] or 0)
                    return 0.0
                hy, ay = gst(st_d[0], "Yellow Cards"), gst(st_d[1], "Yellow Cards")
                hr, ar = gst(st_d[0], "Red Cards"), gst(st_d[1], "Red Cards")
                hf, af = gst(st_d[0], "Fouls"), gst(st_d[1], "Fouls")
                cols_s = [
                    "HF", "AF", "HY", "AY", "HR", "AR",
                    "Total_YC", "Total_RC", "Total_Fouls", "HasStats",
                ]
                vals_s = [hf, af, hy, ay, hr, ar, hy + ay, hr + ar, hf + af, 1]
                df_new.loc[idx, cols_s] = vals_s
        except Exception:
            continue
    rest = ex[ex["League"] != lname] if not ex.empty else pd.DataFrame()
    out = pd.concat([df_new, rest], ignore_index=True).drop_duplicates(subset=["EventID"])
    out.to_csv(API_CACHE_F, index=False, encoding="utf-8-sig")
    return len(need)
def sync_refs_fd(lname, lid, dfl, key, seasons=(2022, 2023, 2024, 2025, 2026)):
    if not key:
        return 0
    ex = safe_read(REF_F)
    tms_csv = sorted(dfl["HomeTeam"].dropna().unique())
    dfl_c = dfl.copy()
    dfl_c["DT"] = pd.to_datetime(
        dfl_c["Date"], dayfirst=True, errors="coerce"
    ).dt.strftime("%Y-%m-%d")
    rows = []
    for sz in seasons:
        try:
            u = f"https://v3.football.api-sports.io/fixtures?league={lid}&season={sz}&status=FT"
            for it in fjson(u, key).get("response", []):
                fx = it.get("fixture", {})
                ref = (fx.get("referee") or "").split(",")[0].strip()
                if not ref:
                    continue
                dt_iso = fx.get("date", "")[:10]
                hn = map_tm(it.get("teams", {}).get("home", {}).get("name", ""), tms_csv)
                an = map_tm(it.get("teams", {}).get("away", {}).get("name", ""), tms_csv)
                m_csv = dfl_c[
                    (dfl_c["DT"] == dt_iso)
                    & (dfl_c["HomeTeam"] == hn)
                    & (dfl_c["AwayTeam"] == an)
                ]
                if m_csv.empty:
                    continue
                r0 = m_csv.iloc[0]
                rows.append({
                    "EventID": str(fx.get("id", "")),
                    "League": lname,
                    "Date": dt_iso,
                    "HomeTeam": hn,
                    "AwayTeam": an,
                    "Referee": ref,
                    "HF": r0["HF"], "AF": r0["AF"],
                    "HY": r0["HY"], "AY": r0["AY"],
                    "HR": r0["HR"], "AR": r0["AR"],
                    "Total_YC": r0["Total_YC"],
                    "Total_RC": r0["Total_RC"],
                    "Total_Fouls": r0["Total_Fouls"],
                })
        except Exception:
            continue
    if rows:
        out = pd.concat([pd.DataFrame(rows), ex], ignore_index=True)
        out.drop_duplicates(subset=["EventID"]).to_csv(
            REF_F, index=False, encoding="utf-8-sig"
        )
    return len(rows)


def build_fd_csv(cb=None):
    fr, tot, stp = [], len(FD_LEAGUES) * len(SEASONS), 0
    cols = [
        "Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG",
        "Referee", "HF", "AF", "HY", "AY", "HR", "AR",
    ]
    for ln, c in FD_LEAGUES.items():
        for s in SEASONS:
            stp += 1
            if cb:
                cb(stp / tot, f"{ln} ({s})")
            try:
                u = f"https://www.football-data.co.uk/mmz4281/{s}/{c}.csv"
                d = pd.read_csv(u, encoding="latin1")
                d = d[[x for x in cols if x in d.columns]].copy()
                if "Referee" not in d.columns:
                    d["Referee"] = "Brak w CSV"
                d["League"], d["Season"] = ln, s
                fr.append(d)
            except Exception:
                continue
    if not fr:
        return pd.DataFrame()
    full = pd.concat(fr, ignore_index=True)
    full["Referee"] = full["Referee"].fillna("Brak w CSV")
    for c in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        full[c] = pd.to_numeric(full[c], errors="coerce") if c in full.columns else np.nan
    full["Total_Fouls"] = full["HF"] + full["AF"]
    full["Total_YC"] = full["HY"] + full["AY"]
    full["Total_RC"] = full["HR"] + full["AR"]
    full["PD"] = pd.to_datetime(full["Date"], dayfirst=True, errors="coerce")
    full = full.sort_values("PD", ascending=False).drop(columns=["PD"])
    full.to_csv(CSV_F, index=False, encoding="utf-8-sig")
    return full


def r_stats(dfl, rdf, liga, ref, gosp, gosc):
    if not ref or ref in ["Brak w CSV", "Brak"]:
        return {}
    if not rdf.empty and liga in rdf["League"].values:
        src = rdf[rdf["League"] == liga]
    else:
        src = dfl
    last_name = ref.split()[-1]
    sub = src[src["Referee"].str.contains(last_name, case=False, na=False)]
    sub = sub.dropna(subset=["Total_YC"])
    if sub.empty:
        return {}
    yc = sub["Total_YC"].mean()
    f = sub["Total_Fouls"].mean()
    rc_sum = int(sub["Total_RC"].fillna(0).sum()) if "Total_RC" in sub.columns else 0
    lg_yc = round(src["Total_YC"].dropna().mean(), 2) if not src["Total_YC"].dropna().empty else 4.2
    lg_f = round(src["Total_Fouls"].dropna().mean(), 1) if not src["Total_Fouls"].dropna().empty else 24.0
    m_h = sub[(sub["HomeTeam"] == gosp) | (sub["AwayTeam"] == gosp)]
    m_a = sub[(sub["HomeTeam"] == gosc) | (sub["AwayTeam"] == gosc)]
    m_both = sub[
        ((sub["HomeTeam"] == gosp) & (sub["AwayTeam"] == gosc))
        | ((sub["HomeTeam"] == gosc) & (sub["AwayTeam"] == gosp))
    ]
    c_all = ["Date", "HomeTeam", "AwayTeam", "HY", "AY", "Total_YC", "Total_RC", "Total_Fouls"]
    cols_show = [c for c in c_all if c in sub.columns]
    return {
        "m": len(sub),
        "yc_sum": int(sub["Total_YC"].sum()),
        "rc_sum": rc_sum,
        "yc": round(yc, 2),
        "lg_yc": lg_yc,
        "f": round(f, 1) if pd.notna(f) else 0.0,
        "lg_f": lg_f,
        "fc": round(f / yc, 2) if (pd.notna(f) and yc > 0) else 0.0,
        "o35": round((sub["Total_YC"] > 3.5).mean() * 100, 1),
        "o45": round((sub["Total_YC"] > 4.5).mean() * 100, 1),
        "s3a": f"{m_h['Total_YC'].mean():.2f} ({len(m_h)}m)" if len(m_h) else "Brak",
        "s3b": f"{m_a['Total_YC'].mean():.2f} ({len(m_a)}m)" if len(m_a) else "Brak",
        "df_all": sub[cols_show],
        "df_h": m_h[cols_show],
        "df_a": m_a[cols_show],
        "df_both": m_both[cols_show],
    }


def t_stats(dfl, tm, n=5):
    m = dfl[(dfl["HomeTeam"] == tm) | (dfl["AwayTeam"] == tm)]
    m = m.dropna(subset=["Total_YC"]).head(n)
    if m.empty:
        return {}
    yw, yr, fw, fr, rw, rr = [], [], [], [], [], []
    for _, r in m.iterrows():
        h = r["HomeTeam"] == tm
        yw.append(r["HY"] if h else r["AY"])
        yr.append(r["AY"] if h else r["HY"])
        fw.append(r["HF"] if h else r["AF"])
        fr.append(r["AF"] if h else r["HF"])
        rw.append(r.get("HR", 0) if h else r.get("AR", 0))
        rr.append(r.get("AR", 0) if h else r.get("HR", 0))
    sy, syo = pd.Series(yw).dropna(), pd.Series(yr).dropna()
    sf, sfo = pd.Series(fw).dropna(), pd.Series(fr).dropna()
    srw, srr = pd.Series(rw).fillna(0), pd.Series(rr).fillna(0)
    sry = sy.mean() if not sy.empty else 0.0
    sy_opp = syo.mean() if not syo.empty else 0.0
    srf = sf.mean() if not sf.empty else 0.0
    srf_opp = sfo.mean() if not sfo.empty else 0.0
    t_cols = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]
    return {
        "yc": round(sry, 2),
        "yc_opp": round(sy_opp, 2),
        "ycm": round((sy + syo).mean(), 2) if not sy.empty else 0.0,
        "o15": int(round((sy > 1.5).mean() * 100, 0)) if not sy.empty else 0,
        "fp": round(srf, 1),
        "fw": round(srf_opp, 1),
        "fc_own": round(srf / sry, 2) if sry > 0 else 0.0,
        "fc_opp": round(srf_opp / sy_opp, 2) if sy_opp > 0 else 0.0,
        "rc_own": round(srw.mean(), 2),
        "rc_opp": round(srr.mean(), 2),
        "tab": m[t_cols],
    }


def run_ai(key, txt):
    sp = (
        "Jesteś Senior Data Scientistem i Analitykiem Value Bettingu. "
        "BEZWZGLĘDNY ZAKAZ HALUCYNACJI: korzystaj WYŁĄCZNIE z twardych liczb; "
        "jeśli sekcja ma BRAK DANYCH, nie zgaduj, przypisz wagę 0. "
        "Wykonaj: 1) PROMPT A (S1-S9 + tabela jakości danych). "
        "2) PROMPT B: 4 Prawa (Hitchens, Ockham, Loss Aversion: Kelly 25% max 3%, Owczy Pęd). "
        "Wagi: M1 Sędzia 30%, M2 Taktyka & F/C 20%, M3 Tabela 20%, M4 H2H 15%, M5 Smart Money 15%. "
        "BET tylko gdy EV > +5%, pewność WYSOKA/ŚREDNIA w min. 3/5 modułach, max 2 BRAK DANYCH. "
        "Zakończ KARTĄ WERDYKTU (MECZ, TYP, KURS, SZANSA %, IMPLIED %, EV %, STAWKA, REKOMENDACJA)."
    )
    mods = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-3-flash-preview"]
    errs = []
    for mod in mods:
        try:
            u = f"https://generativelanguage.googleapis.com/v1beta/models/{mod}:generateContent?key={key}"
            body = {
                "contents": [{"parts": [{"text": f"INSTRUKCJA:\n{sp}\n\nDANE:\n{txt}"}]}],
                "generationConfig": {"temperature": 0.1, "maxOutputTokens": 4096},
            }
            req = urllib.request.Request(
                u,
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            res = json.loads(urllib.request.urlopen(req, timeout=45).read().decode("utf-8"))
            return f"*Model: `{mod}`*\n\n" + res["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            errs.append(f"{mod}: {e}")
    raise RuntimeError(" | ".join(errs[:4]))


st.title("🟨 Polowanie na kartki")
apifb_key = st.secrets.get("API_FOOTBALL_KEY", "")
df_fd = safe_read(CSV_F)
df_fd = safe_read(CSV_F)
st.write("CSV exists:", os.path.exists(CSV_F), "rows:", len(df_fd))
df_api = safe_read(API_CACHE_F)
rdf = safe_read(REF_F)

if df_fd.empty:
    if st.button("🔄 Pobierz bazę bazową CSV (12 lig, 5 lat)", type="primary"):
        b, t = st.progress(0), st.empty()
        build_fd_csv(lambda p, s: (b.progress(p), t.caption(s)))
        b.empty()
        t.empty()
        st.rerun()
    st.stop()

if "view" not in st.session_state:
    st.session_state.view = "feed"
if "sel_match" not in st.session_state:
    st.session_state.sel_match = None

if st.session_state.view == "ref" and st.session_state.sel_match is not None:
    sm = st.session_state.sel_match
    if st.button("← Wróć"):
        st.session_state.view = sm.get("back", "feed")
        st.rerun()
    liga, gosp, gosc, ref = sm["liga"], sm["gosp"], sm["gosc"], sm["ref"]
    if liga in FD_LEAGUES:
        dfl = df_fd[df_fd["League"] == liga].copy()
    elif not df_api.empty and liga in df_api["League"].values:
        dfl = df_api[df_api["League"] == liga].copy()
    else:
        dfl = pd.DataFrame()
    pr = r_stats(dfl, rdf, liga, ref, gosp, gosc) if (ref and not dfl.empty) else {}
    st.header(f"👨‍⚖️ {ref or 'Nieznany sędzia'}")
    st.caption(f"⚽ {liga} • Przegląd (dane do 5 lat)")
    if not pr:
        st.warning("Brak danych historycznych dla tego sędziego w bazie CSV.")
    else:
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Mecze", pr["m"])
            c2.metric("🟨 Żółte", pr["yc_sum"])
            c3.metric("🟥 Czerwone", pr["rc_sum"])
            c4.metric("F/C Ratio", pr["fc"])
        with st.container(border=True):
            ca, cb = st.columns(2)
            ca.metric(
                "🟨 Żółte kartki / mecz",
                f"{pr['yc']} / mecz",
                f"{round(pr['yc'] - pr['lg_yc'], 2):+} vs śr. ligi ({pr['lg_yc']})",
            )
            cb.metric(
                "🦵 Faule / mecz",
                f"{pr['f']} / mecz",
                f"{round(pr['f'] - pr['lg_f'], 1):+} vs śr. ligi ({pr['lg_f']})",
            )
        if not pr["df_both"].empty:
            st.subheader(f"⚔️ Mecze {gosp} vs {gosc} z tym sędzią ({len(pr['df_both'])})")
            st.dataframe(pr["df_both"], use_container_width=True, hide_index=True)
        st.subheader(f"🏠 Mecze {gosp} z tym sędzią (do 5 lat)")
        if pr["df_h"].empty:
            st.caption("Brak meczów tej drużyny z tym sędzią w bazie.")
        else:
            st.caption(f"Średnia żółtych kartek: **{pr['s3a']}**")
            st.dataframe(pr["df_h"], use_container_width=True, hide_index=True)
        st.subheader(f"✈️ Mecze {gosc} z tym sędzią (do 5 lat)")
        if pr["df_a"].empty:
            st.caption("Brak meczów tej drużyny z tym sędzią w bazie.")
        else:
            st.caption(f"Średnia żółtych kartek: **{pr['s3b']}**")
            st.dataframe(pr["df_a"], use_container_width=True, hide_index=True)
        st.subheader("📋 Ostatnie mecze sędziego ogółem")
        st.dataframe(pr["df_all"].head(15), use_container_width=True, hide_index=True)

elif st.session_state.view == "match" and st.session_state.sel_match is not None:
    sm = st.session_state.sel_match
    if st.button("← Wróć do listy meczów"):
        st.session_state.view = "feed"
        st.rerun()
    liga, lid, dtm = sm["liga"], sm["lid"], sm["dtm"]
    gosp, gosc, aref = sm["gosp"], sm["gosc"], sm.get("ref", "")
    if liga in FD_LEAGUES:
        dfl = df_fd[df_fd["League"] == liga].copy()
    elif not df_api.empty and liga in df_api["League"].values:
        dfl = df_api[df_api["League"] == liga].copy()
    else:
        dfl = pd.DataFrame()
    st.caption(f"⚽ {liga} • {dtm}")
    st.header(f"{gosp}  vs  {gosc}")
    pr_top = r_stats(dfl, rdf, liga, aref, gosp, gosc) if (aref and not dfl.empty) else {}
    with st.container(border=True):
        rs1, rs2 = st.columns([3, 1])
        txt_r = f"**👨‍⚖️ Sędzia:** {aref or 'Nieznany'}"
        if pr_top:
            txt_r += f" • śr. **{pr_top['yc']} YC**"
        rs1.markdown(txt_r)
        if aref and rs2.button("Profil sędziego →", key="ref_from_m", use_container_width=True):
            st.session_state.sel_match["back"] = "match"
            st.session_state.view = "ref"
            st.rerun()
    okno_n = st.radio(
        "Zakres formy", [5, 10],
        format_func=lambda x: f"Ostatnie {x} meczów",
        horizontal=True,
    )
    pg = t_stats(dfl, gosp, okno_n) if not dfl.empty else {}
    pa = t_stats(dfl, gosc, okno_n) if not dfl.empty else {}
    if not dfl.empty:
        h2h = dfl[
            ((dfl["HomeTeam"] == gosp) & (dfl["AwayTeam"] == gosc))
            | ((dfl["HomeTeam"] == gosc) & (dfl["AwayTeam"] == gosp))
        ].copy()
    else:
        h2h = pd.DataFrame()
    dtab = get_tab_apifb(lid, apifb_key)
    tab_cmp, tab_h2h, tab_ai = st.tabs(["📊 Porównanie zespołów", "⚔️ H2H (S2)", "🧠 Kursy & AI"])
    with tab_cmp:
        if pg and pa:
            st.markdown(
                f"**Ost. {okno_n}: {gosp[:3].upper()} {pg['yc']} — "
                f"{pa['yc']} {gosc[:3].upper()} (śr. YC)**"
            )
            comp_df = pd.DataFrame([
                {"Statystyka": "🟨 Żółte kartki otrzymane (śr.)", gosp: pg["yc"], gosc: pa["yc"]},
                {"Statystyka": "🟨 Żółte kartki w całym meczu (śr.)", gosp: pg["ycm"], gosc: pa["ycm"]},
                {"Statystyka": "📈 Mecze z Over 1.5 YC drużyny", gosp: f"{pg['o15']}%", gosc: f"{pa['o15']}%"},
                {"Statystyka": "🦵 Faule popełnione / zrobione (śr.)", gosp: pg["fp"], gosc: pa["fp"]},
                {"Statystyka": "🛡️ Faule sprowokowane / wymuszone (śr.)", gosp: pg["fw"], gosc: pa["fw"]},
                {"Statystyka": "⚖️ Faule zrobione na 1 własną YC (F/C)", gosp: pg["fc_own"], gosc: pa["fc_own"]},
                {"Statystyka": "🎯 Faule wymuszone na 1 YC rywala", gosp: pg["fc_opp"], gosc: pa["fc_opp"]},
                {"Statystyka": "🟥 Czerwone kartki własne / rywala", gosp: f"{pg['rc_own']} / {pg['rc_opp']}", gosc: f"{pa['rc_own']} / {pa['rc_opp']}"},
            ])
            st.dataframe(comp_df, use_container_width=True, hide_index=True)
            with st.expander(f"📋 Ostatnie mecze: {gosp}"):
                st.dataframe(pg["tab"], use_container_width=True, hide_index=True)
            with st.expander(f"📋 Ostatnie mecze: {gosc}"):
                st.dataframe(pa["tab"], use_container_width=True, hide_index=True)
        else:
            st.warning("Brak danych historycznych dla tych drużyn w CSV.")
    with tab_h2h:
        if h2h.empty:
            st.info("Brak bezpośrednich spotkań H2H w bazie.")
        else:
            st.metric("Śr. YC w H2H", f"{h2h['Total_YC'].mean():.2f}", f"Mecze: {len(h2h)}")
            c_h = ["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC"]
            st.dataframe(h2h[c_h], use_container_width=True, hide_index=True)
    with tab_ai:
        cb1, cb2 = st.columns([2, 1])
        wyb_rynek = cb1.selectbox("Wybierz rynek / zdarzenie", RYNKI_KARTKI)
        typ_final = (
            st.text_input("Nazwa własnego rynku", "Over 4.5 YC")
            if wyb_rynek == "Inny / Własny rynek"
            else wyb_rynek
        )
        kurs = cb2.number_input("Kurs", 1.01, 50.0, 1.90, 0.05)
        if st.button("🚀 Policz EV i Werdykt AI", type="primary", use_container_width=True):
            key = st.secrets.get("GEMINI_API_KEY", "")
            if not key:
                st.error("Brak GEMINI_API_KEY w Secrets!")
            else:
                with st.spinner("Analiza twardych danych..."):
                    hl = "BRAK DANYCH"
                    gl = "BRAK"
                    al = "BRAK"
                    ref_s = "BRAK DANYCH (M1=0)"
                    tab_s = "BRAK"
                    pkt = (
                        f"MECZ: {gosp} vs {gosc} | {liga} | "
                        f"TYP: {typ_final} @ {kurs}"
                    )
                    try:
                        st.markdown(run_ai(key, pkt))
                    except Exception as e:
                        st.error(f"Błąd AI: {e}")
import datetime as dt
import requests

TODAY_STR = dt.date.today().isoformat()  # "2026-12-15"

def get_football_api_key() -> str:
    for k in ("API_FOOTBALL_KEY", "APIFOOTBALL_KEY", "API_SPORTS_KEY", "APISPORTS_KEY", "FOOTBALL_API_KEY"):
        if k in st.secrets and st.secrets[k]:
            return str(st.secrets[k]).strip()
    return ""

API_KEY = get_football_api_key()

@st.cache_data(ttl=1800)
def fetch_today_fixtures(date_str: str, api_key: str):
    if not api_key:
        return []
    url = "https://v3.football.api-sports.io/fixtures"
    headers = {"x-apisports-key": api_key}
    resp = requests.get(url, headers=headers, params={"date": date_str}, timeout=15)
    resp.raise_for_status()
    data = resp.json().get("response", [])
    rows = []
    for item in data:
        fixture = item.get("fixture", {})
        league = item.get("league", {})
        teams = item.get("teams", {})
        rows.append({
            "fixture_id": fixture.get("id"),
            "time": (fixture.get("date") or "")[11:16],
            "league": f"{league.get('country', '')} - {league.get('name', '')}".strip(" -"),
            "home": teams.get("home", {}).get("name", ""),
            "away": teams.get("away", {}).get("name", ""),
        })
    return rows

st.subheader(f"Dzisiejsze mecze ({TODAY_STR})")

if not API_KEY:
    st.warning("Nie znaleziono klucza API w st.secrets — sprawdź nazwę klucza w ustawieniach Secrets.")
else:
    try:
        today_matches = fetch_today_fixtures(TODAY_STR, API_KEY)
        if not today_matches:
            st.info("Brak meczów na dzisiaj w API.")
        else:
            options = {
                f"{m['time']} | {m['league']} | {m['home']} vs {m['away']}": m
                for m in today_matches
            }
            chosen_label = st.selectbox("Wybierz mecz do analizy:", list(options.keys()))
            chosen = options[chosen_label]
            if st.button("Analizuj wybrany mecz", type="primary"):
                st.session_state["selected_match"] = chosen
                st.session_state["view"] = "match"
                st.rerun()
    except Exception as e:
        st.error(f"Błąd pobierania dzisiejszych meczów: {e}")
import datetime as dt
import requests

TODAY_STR = dt.date.today().isoformat()

# Rozgrywki z Twojego ekranu + puchary i turnieje reprezentacyjne
# Możesz dopisywać kolejne nazwy lub dokładne ID lig z API-Football
ALLOWED_LEAGUES = {
    "euro",
    "european championship",
    "world cup",
    "mistrzostwa świata",
    "laliga",
    "bundesliga",
    "serie a",
    "eredivisie",
    "saudi pro league",
    "pro league",
    "first division a",
    "jupiler pro league",
    "1. liga",
    "super league 1",
    "super league",
    "ligue 1",
    "primera a",
    "liga mx",
    "2. bundesliga",
    "süper lig",
    "super lig",
    "liga portugal",
    "primeira liga",
    "ekstraklasa",
    "i liga",
    "1. liga polska",
    "liga i",
    "super liga",
    "first professional league",
    "liga profesional",
    "liga de primera",
    "serie b",
    "uefa champions league",
    "liga mistrzów",
    "uefa europa league",
    "liga europy",
    "uefa europa conference league",
    "conference league",
    "liga konferencji",
}

def get_football_api_key() -> str:
    for k in ("API_FOOTBALL_KEY", "APIFOOTBALL_KEY", "API_SPORTS_KEY", "APISPORTS_KEY", "FOOTBALL_API_KEY"):
        if k in st.secrets and st.secrets[k]:
            return str(st.secrets[k]).strip()
    return ""

def is_allowed_league(league_name: str, country: str, league_id: int | None) -> bool:
    lname = (league_name or "").strip().lower()
    full_name = f"{country or ''} - {league_name or ''}".strip(" -").lower()
    return (
        (league_id in ALLOWED_LEAGUES)
        or (lname in ALLOWED_LEAGUES)
        or (full_name in ALLOWED_LEAGUES)
    )

@st.cache_data(ttl=1800)
def fetch_today_filtered_fixtures(date_str: str, api_key: str):
    if not api_key:
        return []
    url = "https://v3.football.api-sports.io/fixtures"
    headers = {"x-apisports-key": api_key}
    resp = requests.get(url, headers=headers, params={"date": date_str}, timeout=15)
    resp.raise_for_status()
    data = resp.json().get("response", [])
    rows = []
    for item in data:
        fixture = item.get("fixture", {})
        league = item.get("league", {})
        teams = item.get("teams", {})
        lid = league.get("id")
        lname = league.get("name", "")
        country = league.get("country", "")
        if not is_allowed_league(lname, country, lid):
            continue
        rows.append({
            "fixture_id": fixture.get("id"),
            "time": (fixture.get("date") or "")[11:16],
            "league": f"{country} - {lname}".strip(" -"),
            "home": teams.get("home", {}).get("name", ""),
            "away": teams.get("away", {}).get("name", ""),
        })
    return rows

st.subheader(f"Dzisiejsze mecze ({TODAY_STR})")

API_KEY = get_football_api_key()

if not API_KEY:
    st.warning("Brak API_FOOTBALL_KEY w st.secrets.")
else:
    try:
        matches = fetch_today_filtered_fixtures(TODAY_STR, API_KEY)
        if not matches:
            st.info("Brak dzisiejszych meczów z wybranych rozgrywek.")
        else:
            for idx, m in enumerate(matches):
                with st.container(border=True):
                    c1, c2 = st.columns([4, 1])
                    with c1:
                        st.markdown(f"**{m['time']}** · {m['league']}")
                        st.markdown(f"### {m['home']} vs {m['away']}")
                    with c2:
                        if st.button("Analizuj", key=f"btn_match_{m['fixture_id']}_{idx}", use_container_width=True):
                            st.session_state["selected_match"] = m
                            st.session_state["view"] = "match"
                            st.rerun()
    except Exception as e:
        st.error(f"Błąd pobierania dzisiejszych meczów: {e}")
