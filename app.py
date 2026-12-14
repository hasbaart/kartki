import streamlit as st
import pandas as pd
from data_engine import (
    pobierz_baze_csv,
    wczytaj_baze,
    profil_sedziego,
    profil_druzyny,
    CSV_CACHE_FILE,
)

st.set_page_config(
    page_title="Cards & Fouls Live Analyzer",
    page_icon="🟨",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CSS_STYLE = (
    "<style>"
    ".stApp { background-color: #0b1120; color: #f1f5f9; }"
    ".sofa-card { background-color: #162032; border: 1px solid #26354d; border-radius: 12px; padding: 14px 16px; margin-bottom: 12px; }"
    ".sofa-header { font-size: 13px; color: #94a3b8; text-transform: uppercase; letter-spacing: 0.6px; margin-bottom: 6px; }"
    ".sofa-match-title { font-size: 20px; font-weight: 700; color: #ffffff; margin-bottom: 4px; }"
    ".badge-green { background-color: #065f46; color: #6ee7b7; padding: 3px 8px; border-radius: 6px; font-size: 12px; font-weight: 600; }"
    ".badge-yellow { background-color: #78350f; color: #fcd34d; padding: 3px 8px; border-radius: 6px; font-size: 12px; font-weight: 600; }"
    ".badge-red { background-color: #7f1d1d; color: #fca5a5; padding: 3px 8px; border-radius: 6px; font-size: 12px; font-weight: 600; }"
    "</style>"
)
st.markdown(CSS_STYLE, unsafe_allow_html=True)

col_logo, col_btn = st.columns([3, 1])
with col_logo:
    st.markdown("### 🟨 Tactical Cards & Fouls Hub")
with col_btn:
    if st.button("🔄 Aktualizuj CSV (5 lat)", use_container_width=True):
        bar = st.progress(0)
        status_txt = st.empty()

        def update_ui(pct, text):
            bar.progress(pct)
            status_txt.caption(text)

        pobierz_baze_csv(progress_callback=update_ui)
        bar.empty()
        status_txt.empty()
        st.rerun()

df = wczytaj_baze()

if df.empty:
    empty_html = (
        '<div class="sofa-card">'
        '<div class="sofa-match-title">Brak lokalnej bazy CSV</div>'
        '<div style="color:#94a3b8;">Kliknij przycisk <b>„Aktualizuj CSV (5 lat)”</b> powyżej, aby pobrać dane o kartkach, faulach i sędziach z ostatnich 5 sezonów.</div>'
        '</div>'
    )
    st.markdown(empty_html, unsafe_allow_html=True)
    st.stop()

st.markdown('<div class="sofa-header">1. Wybierz rozgrywki i zestawienie meczu</div>', unsafe_allow_html=True)
wybrana_liga = st.selectbox("Liga", sorted(df["League"].dropna().unique()), label_visibility="collapsed")
df_liga = df[df["League"] == wybrana_liga].copy()

druzyny = sorted(df_liga["HomeTeam"].dropna().unique())
sedziowie = sorted(df_liga["Referee"].dropna().unique())

c1, c2, c3 = st.columns(3)
with c1:
    gosp = st.selectbox("Gospodarze", druzyny, index=0)
with c2:
    gosc = st.selectbox("Goście", druzyny, index=min(1, len(druzyny) - 1))
with c3:
    sedzia = st.selectbox("Sędzia spotkania", sedziowie)

p_ref = profil_sedziego(df_liga, sedzia)
p_gosp = profil_druzyny(df_liga, gosp, ile_ostatnich=10)
p_gosc = profil_druzyny(df_liga, gosc, ile_ostatnich=10)

fc_val = p_ref.get("fc_ratio", 0)
if fc_val > 0 and fc_val < 5.0:
    ref_badge = f'<span class="badge-green">RYGORYSTYCZNY (F/C: {fc_val})</span>'
elif fc_val <= 6.8:
    ref_badge = f'<span class="badge-yellow">ŚREDNI (F/C: {fc_val})</span>'
else:
    ref_badge = f'<span class="badge-red">POBŁAŻLIWY (F/C: {fc_val})</span>'

card_html = (
    f'<div class="sofa-card">'
    f'<div class="sofa-header">{wybrana_liga} • Analiza z CSV (5 sezonów)</div>'
    f'<div class="sofa-match-title">{gosp} vs {gosc}</div>'
    f'<div style="margin-top:6px;">👨‍⚖️ Sędzia: <b>{sedzia}</b> &nbsp; {ref_badge}</div>'
    f'</div>'
)
st.markdown(card_html, unsafe_allow_html=True)

tab_ref, tab_teams, tab_h2h, tab_csv = st.tabs([
    "👨‍⚖️ Sędzia (S3)",
    "👟 Drużyny & Faule (S4)",
    "⚔️ Head-to-Head (S2)",
    "📥 Eksport CSV"
])

with tab_ref:
    if p_ref:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Śr. Żółtych (YC)", f"{p_ref['sr_yc']}", f"Mecze: {p_ref['mecze']}")
        m2.metric("Śr. Fauli / mecz", f"{p_ref['sr_fauli']}", f"F/C: {p_ref['fc_ratio']}")
        m3.metric("Over 3.5 YC", f"{p_ref['over_3_5']}%")
        m4.metric("Over 4.5 YC", f"{p_ref['over_4_5']}%")

        st.caption(
            f"Rozkład kartek arbitra: Gospodarze śr. **{p_ref['sr_yc_gosp']} YC** vs Goście śr. **{p_ref['sr_yc_gosc']} YC** | "
            f"Ostatnie 5 meczów (YC): **{p_ref['ostatnie_5_yc']}**"
        )

        sub_ref = df_liga[df_liga["Referee"] == sedzia]
        m_gosp_ref = sub_ref[(sub_ref["HomeTeam"] == gosp) | (sub_ref["AwayTeam"] == gosp)]
        m_gosc_ref = sub_ref[(sub_ref["HomeTeam"] == gosc) | (sub_ref["AwayTeam"] == gosc)]
        m_h2h_ref = sub_ref[
            ((sub_ref["HomeTeam"] == gosp) & (sub_ref["AwayTeam"] == gosc)) |
            ((sub_ref["HomeTeam"] == gosc) & (sub_ref["AwayTeam"] == gosp))
        ]

        ca, cb, cc = st.columns(3)
        ca.metric(f"S3A: {gosp} z tym sędzią", f"{m_gosp_ref['Total_YC'].mean():.2f} YC" if len(m_gosp_ref) else "Brak", f"Próba: {len(m_gosp_ref)}")
        cb.metric(f"S3B: {gosc} z tym sędzią", f"{m_gosc_ref['Total_YC'].mean():.2f} YC" if len(m_gosc_ref) else "Brak", f"Próba: {len(m_gosc_ref)}")
        cc.metric("S3C: Bezpośrednie H2H z arbitrem", f"{m_h2h_ref['Total_YC'].mean():.2f} YC" if len(m_h2h_ref) else "Brak", f"Próba: {len(m_h2h_ref)}")

        if not m_h2h_ref.empty:
            st.markdown("**Bezpośrednie mecze tych drużyn prowadzone przez tego sędziego (S3C):**")
            st.dataframe(m_h2h_ref[["Date", "HomeTeam", "AwayTeam", "HF", "AF", "HY", "AY", "Total_YC", "Total_RC"]], use_container_width=True, hide_index=True)

with tab_teams:
    col_h, col_a = st.columns(2)
    with col_h:
        st.markdown(f"#### 🏠 {gosp} (ostatnie {p_gosp.get('probka', 0)} m.)")
        if p_gosp:
            st.metric("Śr. YC własne / w meczu", f"{p_gosp['sr_yc_wlasne']} / {p_gosp['sr_yc_mecz']}")
            st.metric("Faule popełnione / wymuszone", f"{p_gosp['sr_faule_popelnione']} / {p_gosp['sr_faule_wymuszone']}")
            st.metric("Współczynnik F/C drużyny", f"{p_gosp['fc_druzyny']} fauli na kartkę")
            st.dataframe(p_gosp["tabela_ostatnie"], use_container_width=True, hide_index=True)

    with col_a:
        st.markdown(f"#### ✈️ {gosc} (ostatnie {p_gosc.get('probka', 0)} m.)")
        if p_gosc:
            st.metric("Śr. YC własne / w meczu", f"{p_gosc['sr_yc_wlasne']} / {p_gosc['sr_yc_mecz']}")
            st.metric("Faule popełnione / wymuszone", f"{p_gosc['sr_faule_popelnione']} / {p_gosc['sr_faule_wymuszone']}")
            st.metric("Współczynnik F/C drużyny", f"{p_gosc['fc_druzyny']} fauli na kartkę")
            st.dataframe(p_gosc["tabela_ostatnie"], use_container_width=True, hide_index=True)

with tab_h2h:
    h2h = df_liga[
        ((df_liga["HomeTeam"] == gosp) & (df_liga["AwayTeam"] == gosc)) |
        ((df_liga["HomeTeam"] == gosc) & (df_liga["AwayTeam"] == gosp))
    ].copy()

    if h2h.empty:
        st.warning("Brak bezpośrednich spotkań H2H w ostatnich 5 sezonach (PRÓBKA ZBYT MAŁA).")
    else:
        h1, h2, h3, h4 = st.columns(4)
        h1.metric("Mecze H2H (5 lat)", len(h2h))
        h2.metric("Śr. YC łącznie", f"{h2h['Total_YC'].mean():.2f}")
        h3.metric("Śr. Fauli łącznie", f"{h2h['Total_Fouls'].mean():.1f}")
        h4.metric("Over 3.5 / 4.5 YC", f"{(h2h['Total_YC'] > 3.5).mean()*100:.0f}% / {(h2h['Total_YC'] > 4.5).mean()*100:.0f}%")

        st.dataframe(
            h2h[["Date", "HomeTeam", "AwayTeam", "FTHG", "FTAG", "Referee", "HF", "AF", "Total_Fouls", "HY", "AY", "Total_YC", "Total_RC"]],
            use_container_width=True,
            hide_index=True,
        )

with tab_csv:
    st.markdown("Pobierz surowy plik CSV z połączonymi 5 sezonami (kartki, faule, sędziowie, kursy) do własnej obróbki:")
    with open(CSV_CACHE_FILE, "rb") as f:
        st.download_button(
            label="📥 Pobierz baza_pelna_5lat.csv",
            data=f,
            file_name=CSV_CACHE_FILE,
            mime="text/csv",
        )
