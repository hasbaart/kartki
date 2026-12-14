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

# Stylizacja ciemnego interfejsu w stylu SofaScore / LiveScore
st.markdown(
    """
    <style>
    .stApp {
        background-color: #0b1120;
        color: #f1f5f9;
    }
    .sofa-card {
        background-color: #162032;
        border: 1px solid #26354d;
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 12px;
    }
    .sofa-header {
        font-size: 13px;
        color: #94a3b8;
        text-transform: uppercase;
        letter-spacing: 0.6px;
        margin-bottom: 6px;
    }
    .sofa-match-title {
        font-size: 20px;
        font-weight: 700;
        color: #ffffff;
        margin-bottom: 4px;
    }
    .badge-green {
        background-color: #065f46;
        color: #6ee7b7;
        padding: 3px 8px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 60
