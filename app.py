import os
import pandas as pd
import numpy as np

SEASONS = ["2223", "2324", "2425", "2526", "2627"]

LEAGUES_FD = {
    "SP1": "Hiszpania - LaLiga",
    "D1": "Niemcy - Bundesliga",
    "D2": "Niemcy - 2. Bundesliga",
    "I1": "Włochy - Serie A",
    "I2": "Włochy - Serie B",
    "N1": "Holandia - Eredivisie",
    "B1": "Belgia - First Division A",
    "G1": "Grecja - Super League 1",
    "F1": "Francja - Ligue 1",
    "T1": "Turcja - Süper Lig",
    "P1": "Portugalia - Liga Portugal",
}

CSV_CACHE_FILE = "baza_pelna_5lat.csv"


def pobierz_baze_csv(progress_callback=None):
    frames = []
    total = len(LEAGUES_FD) * len(SEASONS)
    step = 0
    cols_check = ["Date", "Time", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "HY", "AY", "HR", "AR", "B365H", "B365D", "B365A", "PSH", "PSD", "PSA"]

    for code, league_name in LEAGUES_FD.items():
        for season in SEASONS:
            step += 1
            if progress_callback:
                progress_callback(step / total, f"Pobieranie: {league_name} ({season})")
            url = f"https://www.football-data.co.uk/mmz4281/{season}/{code}.csv"
            try:
                df = pd.read_csv(url, encoding="latin1")
                wanted = [c for c in cols_check if c in df.columns]
                df = df[wanted].copy()
                df["League"] = league_name
                df["Season"] = season
                frames.append(df)
            except Exception:
                continue

    if not frames:
        return pd.DataFrame()

    full_df = pd.concat(frames, ignore_index=True)

    for col in ["FTHG", "FTAG", "HF", "AF", "HY", "AY", "HR", "AR"]:
        if col in full_df.columns:
            full_df[col] = pd.to_numeric(full_df[col], errors="coerce")

    full_df["Total_Fouls"] = full_df["HF"] + full_df["AF"]
    full_df["Total_YC"] = full_df["HY"] + full_df["AY"]
    full_df["Total_RC"] = full_df["HR"] + full_df["AR"]
    full_df["Match_FC_Ratio"] = np.where(full_df["Total_YC"] > 0, (full_df["Total_Fouls"] / full_df["Total_YC"]).round(2), np.nan)

    full_df["ParsedDate"] = pd.to_datetime(full_df["Date"], dayfirst=True, errors="coerce")
    full_df = full_df.sort_values(by="ParsedDate", ascending=False).drop(columns=["ParsedDate"])

    full_df.to_csv(CSV_CACHE_FILE, index=False, encoding="utf-8-sig")
    return full_df


def wczytaj_baze():
    if os.path.exists(CSV_CACHE_FILE):
        return pd.read_csv(CSV_CACHE_FILE)
    return pd.DataFrame()


def profil_sedziego(df_liga, sedzia):
    sub = df_liga[df_liga["Referee"] == sedzia].dropna(subset=["Total_YC"])
    if sub.empty:
        return {}
    sr_yc = sub["Total_YC"].mean()
    sr_f = sub["Total_Fouls"].mean()
    return {
        "mecze": len(sub),
        "sr_yc": round(sr_yc, 2),
        "sr_yc_gosp": round(sub["HY"].mean(), 2),
        "sr_yc_gosc": round(sub["AY"].mean(), 2),
        "sr_rc": round(sub["Total_RC"].mean(), 2),
        "sr_fauli": round(sr_f, 1) if pd.notna(sr_f) else 0.0,
        "fc_ratio": round(sr_f / sr_yc, 2) if (pd.notna(sr_f) and sr_yc > 0) else 0.0,
        "over_3_5": round((sub["Total_YC"] > 3.5).mean() * 100, 1),
        "over_4_5": round((sub["Total_YC"] > 4.5).mean() * 100, 1),
        "ostatnie_5_yc": sub["Total_YC"].head(5).astype(int).tolist(),
    }


def profil_druzyny(df_liga, druzyna, ile_ostatnich=10):
    mecze = df_liga[(df_liga["HomeTeam"] == druzyna) | (df_liga["AwayTeam"] == druzyna)].head(ile_ostatnich)
    if mecze.empty:
        return {}

    yc_wlasne, yc_rywala, f_wlasne, f_rywala = [], [], [], []
    for _, row in mecze.iterrows():
        if row["HomeTeam"] == druzyna:
            yc_wlasne.append(row["HY"])
            yc_rywala.append(row["AY"])
            f_wlasne.append(row["HF"])
            f_rywala.append(row["AF"])
        else:
            yc_wlasne.append(row["AY"])
            yc_rywala.append(row["HY"])
            f_wlasne.append(row["AF"])
            f_rywala.append(row["HF"])

    s_yc = pd.Series(yc_wlasne).dropna()
    s_yc_opp = pd.Series(yc_rywala).dropna()
    s_f = pd.Series(f_wlasne).dropna()
    s_f_opp = pd.Series(f_rywala).dropna()

    sr_yc = s_yc.mean() if not s_yc.empty else 0.0
    sr_f = s_f.mean() if not s_f.empty else 0.0

    return {
        "probka": len(mecze),
        "sr_yc_wlasne": round(sr_yc, 2),
        "sr_yc_rywala": round(s_yc_opp.mean(), 2) if not s_yc_opp.empty else 0.0,
        "sr_yc_mecz": round((s_yc + s_yc_opp).mean(), 2) if not s_yc.empty else 0.0,
        "sr_faule_popelnione": round(sr_f, 1),
        "sr_faule_wymuszone": round(s_f_opp.mean(), 1) if not s_f_opp.empty else 0.0,
        "fc_druzyny": round(sr_f / sr_yc, 2) if sr_yc > 0 else 0.0,
        "tabela_ostatnie": mecze[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "HF", "AF", "HY", "AY", "Total_YC", "Referee"]],
    }
