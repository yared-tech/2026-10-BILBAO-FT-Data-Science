# -*- coding: utf-8 -*-
import re
import json
import pandas as pd
import numpy as np

# ==============================================================================
# 0. CARGA DE LAS 3 TABLAS ORIGINALES DEL EXCEL (Idéntico a Definicion_EDA - v2.ipynb)
# ==============================================================================
excel_path = "./Project Y/src/data/Supplementary_Tables.xlsx"
try:
    df_1 = pd.read_excel(excel_path, sheet_name="TableS1_New samples", skiprows=3)
    df_2 = pd.read_excel(excel_path, sheet_name="TableS6_Ancestry estimates", skiprows=3)
    df_3 = pd.read_excel(excel_path, sheet_name="TableS5_mtDNA & Y haplogroups", skiprows=6).iloc[:, :6]
except FileNotFoundError:
    excel_path = "Supplementary_Tables - v2.xlsx"
    df_1 = pd.read_excel(excel_path, sheet_name="TableS1_New samples", skiprows=3)
    df_2 = pd.read_excel(excel_path, sheet_name="TableS6_Ancestry estimates", skiprows=3)
    df_3 = pd.read_excel(excel_path, sheet_name="TableS5_mtDNA & Y haplogroups", skiprows=6).iloc[:, :6]

# Nombres exactos de las 7 columnas de ancestralidad en df_2 (TableS6_Ancestry estimates)
COL_UK = 'UK\n"British-like"/"North Atlantic"'
COL_DK = 'Denmark\n"Danish-like"'
COL_SE = 'Sweden\n"Swedish-like"'
COL_NO = 'Norway\n"Norwegian-like"'
COL_PL = 'Poland\n"Polish-like"'
COL_IT = 'Italy\n"Southern European-like"'
COL_FI = 'Finland\n"Finnish-like"'

COLS_FORANEAS = [COL_UK, COL_PL, COL_IT, COL_FI]
COLS_ESCANDINAVAS = [COL_NO, COL_DK, COL_SE]
COLS_7_ANC = [COL_NO, COL_UK, COL_DK, COL_SE, COL_PL, COL_FI, COL_IT]

# ==============================================================================
# 1. PREPARACIÓN DEL MAPA INTERACTIVO (n=442)
# ==============================================================================
df_mapa = pd.merge(
    df_1, df_2,
    left_on="Sample.1", right_on="Sample",
    how="left", suffixes=("", "_anc")
)

markers = []
for _, row in df_mapa.iterrows():
    if pd.notnull(row[COL_NO]):
        anc_str = (
            f"NO: {row[COL_NO]*100:.0f}% | DK: {row[COL_DK]*100:.0f}% | "
            f"SE: {row[COL_SE]*100:.0f}% | UK: {row[COL_UK]*100:.0f}% | "
            f"Eslavo/Fin: {(row[COL_PL]+row[COL_FI])*100:.0f}% | Sur Eur: {row[COL_IT]*100:.0f}%"
        )
    else:
        anc_str = "Sin cobertura (>0.5x) para ChromoPainter"

    markers.append({
        "id": str(row["Sample.1"]),
        "country": str(row["Country"]),
        "site": f"{row['MajorDivision']} ({row['MinorDivision']})",
        "lat": round(float(row["Lat"]), 4) if pd.notnull(row["Lat"]) else None,
        "lon": round(float(row["Lon"]), 4) if pd.notnull(row["Lon"]) else None,
        "age": str(row["Age"]),
        "sex": str(row["Sex"]),
        "y_hap": str(row["Y_haplogroup"]) if pd.notnull(row["Y_haplogroup"]) else "N/A",
        "mt_hap": str(row["mtDNA_haplogroup"]) if pd.notnull(row["mtDNA_haplogroup"]) else "N/A",
        "anc": anc_str
    })

# ==============================================================================
# 2. PREPARACIÓN DE LA GRÁFICA 1 (n=160 Escandinavia | n=226 <1.0x | n=129 Diáspora)
# ==============================================================================
df_m12 = pd.merge(
    df_1, df_2,
    left_on="Sample.1", right_on="Sample",
    how="inner", suffixes=("_meta", "_anc")
)
df_m12["Foreign_Ancestry_Pct"] = (df_m12[COLS_FORANEAS].sum(axis=1) * 100).round(1)

# 1A: Muestra Principal Escandinavia (n=160)
df_scand_160 = df_m12[df_m12["Country"].isin(["Denmark", "Sweden", "Norway"])].copy()
xScand160 = df_scand_160["Foreign_Ancestry_Pct"].tolist()

# 1B (Modo 1): Peor Trazabilidad / Baja Cobertura < 1.0x en df_1 (n=226)
df_low_cov_226 = df_1[df_1["AvgDepth(X)"] < 1.0].copy()
xLowCov226 = df_low_cov_226["AvgDepth(X)"].round(3).tolist()

# 1B (Modo 2): Restantes con ChromoPainter fuera de Escandinavia (n=129)
df_rest_129 = df_m12[~df_m12["Country"].isin(["Denmark", "Sweden", "Norway"])].copy()
xRest129Full = df_rest_129["Foreign_Ancestry_Pct"].tolist()

# ==============================================================================
# 3. PREPARACIÓN DE LA GRÁFICA 2 (12 Países, n=283)
# ==============================================================================
countries_g2 = [
    "Greenland", "Iceland", "Ireland", "Faroes", "UK",
    "Norway", "Denmark", "Sweden",
    "Estonia", "Russia", "Ukraine", "Poland"
]
df_g2 = df_m12[df_m12["Country"].isin(countries_g2)].copy()
df_g2_means = (df_g2.groupby("Country")[COLS_7_ANC].mean().reindex(countries_g2) * 100).round(1)

dom_label_map = {
    COL_NO: "Norway", COL_UK: "UK", COL_DK: "Denmark",
    COL_SE: "Sweden", COL_PL: "Poland", COL_FI: "Finland", COL_IT: "Italy"
}

indivData = []
for _, row in df_g2.iterrows():
    vals = {
        "NO": round(float(row[COL_NO]) * 100, 1),
        "UK": round(float(row[COL_UK]) * 100, 1),
        "DK": round(float(row[COL_DK]) * 100, 1),
        "SE": round(float(row[COL_SE]) * 100, 1),
        "PL": round(float(row[COL_PL]) * 100, 1),
        "FI": round(float(row[COL_FI]) * 100, 1),
        "IT": round(float(row[COL_IT]) * 100, 1),
    }
    dom_col = max(COLS_7_ANC, key=lambda c: row[c])
    indivData.append({
        "id": str(row["Sample.1"]),
        "sex": str(row["Sex"]),
        "country": str(row["Country"]),
        "site": str(row["MajorDivision"]),
        **vals,
        "dom": dom_label_map[dom_col],
        "dom_val": round(float(row[dom_col]) * 100, 1),
        "west": round(vals["NO"] + vals["UK"], 1),
        "east": round(vals["SE"] + vals["PL"] + vals["FI"], 1),
        "south": round(vals["DK"] + vals["IT"], 1)
    })

# ==============================================================================
# 4. PREPARACIÓN DE LA GRÁFICA 3 (10 Regiones Escandinavas por MajorDivision, n=155)
# ==============================================================================
regiones_g3 = [
    ("Nor_North", "Noruega Norte", False),
    ("Nor_Mid",   "Noruega Centro", False),
    ("Nor_South", "Noruega Sur", False),
    ("Skara",     "Skara (Interior SE)", False),
    ("Sealand",   "Selandia (Isla DK)", True),
    ("Funen",     "Fionia (Isla DK)", True),
    ("Langeland", "Langeland (Isla DK)", True),
    ("Jutland",   "Jutlandia (DK)", True),
    ("Oland",     "Öland (Isla SE)", True),
    ("Gotland",   "Gotland (Isla SE)", True)
]

rawData_g3 = []
for maj_div, label_es, is_south in regiones_g3:
    sub = df_scand_160[df_scand_160["MajorDivision"] == maj_div].copy()
    rawData_g3.append({
        "region": label_es,
        "is_south": is_south,
        "n": len(sub),
        "text": [f"{r['Sample.1']} ({r['Sex']})" for _, r in sub.iterrows()],
        "x_foraneo": ((sub[COL_UK] + sub[COL_PL] + sub[COL_IT] + sub[COL_FI]) * 100).round(1).tolist(),
        "x_sureur":  (sub[COL_IT] * 100).round(1).tolist(),
        "x_eslavo":  ((sub[COL_PL] + sub[COL_FI]) * 100).round(1).tolist(),
        "x_uk":      (sub[COL_UK] * 100).round(1).tolist()
    })

# ==============================================================================
# 5. PREPARACIÓN DE LA GRÁFICA 4 (8 Yacimientos Clave, n=194 | n=132 con CP)
# ==============================================================================
df_m13 = pd.merge(
    df_1, df_3,
    left_on="Sample.1", right_on="SampleID",
    how="inner", suffixes=("_t1", "_t5")
)
df_m132 = pd.merge(
    df_m13, df_2,
    left_on="Sample.1", right_on="Sample",
    how="left"
)

all_rel_text = " ".join(df_1["Relatedness"].dropna().astype(str).tolist())
referenced_kin_ids = set(re.findall(r"VK\d+", all_rel_text))

yacimientos_g4 = [
    ("Saaremaa",           "Salme (Estonia) [Barco Guerra]",        "Incursión / Guerra"),
    ("Oxford, England",    "Oxford (Inglaterra) [Fosa Masacre]",    "Incursión / Guerra"),
    ("Dorset, England",    "Dorset (Inglaterra) [Fosa Ejecución]",  "Incursión / Guerra"),
    ("Skara",              "Skara (Suecia) [Guarnición/Ciudad]",    "Guarnición / Ciudad"),
    ("Faroes",             "Islas Feroe [Pioneros Atlántico]",      "Pioneros / Colonia"),
    ("Eastern Settlement", "Groenlandia [Colonia Estable]",         "Pioneros / Colonia"),
    ("Hofstadir",          "Islandia (Hofstaðir) [Colonia Estable]","Pioneros / Colonia"),
    ("Gotland",            "Gotland (Suecia) [Puerto Comercial]",   "Puerto Comercial")
]

lineageData = []
indivG4 = []

for site_idx, (maj_div, site_label, cat_label) in enumerate(yacimientos_g4):
    sub = df_m132[df_m132["MajorDivision"] == maj_div].copy()
    y_clades = int(sub["Y chromosomal haplogroups"].dropna().astype(str).str.strip().str[:2].nunique())
    mt_clades = int(sub["mtDNA haplogroups"].dropna().astype(str).str.strip().str[:2].nunique())

    lineageData.append({
        "site": site_label,
        "cat": cat_label,
        "n": len(sub),
        "y_clades": y_clades,
        "mt_clades": mt_clades,
        "ratio": round(mt_clades / y_clades, 2) if y_clades > 0 else 0.0
    })

    for pos_idx, (_, row) in enumerate(sub.iterrows(), 1):
        sample_id = str(row["Sample.1"])
        has_cp = bool(pd.notnull(row[COL_NO]))
        rel_val = str(row["Relatedness"]) if pd.notnull(row["Relatedness"]) else ""
        is_kin = bool(
            (rel_val != "" and rel_val.lower() not in ["nan", "outlier"])
            or (sample_id in referenced_kin_ids)
        )
        indivG4.append({
            "id": sample_id,
            "site_idx": site_idx,
            "site": site_label,
            "cat": cat_label,
            "sex": "Male" if str(row["Sex_t1"]).startswith("Male") else "Female",
            "y_hap": str(row["Y chromosomal haplogroups"]) if pd.notnull(row["Y chromosomal haplogroups"]) else "N/A (Mujer)",
            "mt_hap": str(row["mtDNA haplogroups"]) if pd.notnull(row["mtDNA haplogroups"]) else "N/A",
            "rel": rel_val if rel_val else "Sin parentesco directo detectado",
            "depth": round(float(row["AvgDepth(X)"]), 2) if pd.notnull(row["AvgDepth(X)"]) else 0.0,
            "has_cp": has_cp,
            "scand": round(float(row[COL_NO] + row[COL_DK] + row[COL_SE]) * 100, 1) if has_cp else None,
            "foraneo": round(float(row[COL_UK] + row[COL_PL] + row[COL_FI] + row[COL_IT]) * 100, 1) if has_cp else None,
            "pos_in_site": pos_idx,
            "is_kin": is_kin
        })