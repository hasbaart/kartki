import os
import pandas as pd
import numpy as np

SEASONS = ["2223", "2324", "2425", "2526", "2627"]

LEAGUES_FD = {
    "SP1": "Hiszpania - LaLiga",
    "D1":  "Niemcy - Bundesliga",
    "D2":  "Niemcy - 2. Bundesliga",
    "I1":  "Włochy - Serie A",
    "I2":  "Włochy - Serie B",
    "N1":  "Holandia - Eredivisie",
    "B1":  "Belgia - First Division A",
    "G1":  "Grecja - Super League 1",
    "F1":  "Francja - Ligue 1",
    "T1":  "Turcja - Süper Lig",
    "P1":  "Portugalia - Liga Portugal",
}

CSV_CACHE_FILE = "baza_pelna_5lat.csv"


def pobierz_baze_csv(progress_callback=None) -> pd.DataFrame:
    """Pobiera 5 sezonów CSV z Football-Data.co.uk wraz z faulami, kartkami i sędziami."""
    frames = []
    total = len(LEAGUES_FD) * len(SEASONS)
    step = 0

    for code, league
