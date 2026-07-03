"""
Reporte de coincidencias por CUIT entre usuarios e inversores.

Cruza `users.csv` e `investors.csv` por la columna `cuit` y genera:
  - reporte_cuit.pdf          -> reporte con metricas y visualizaciones (en espanol)
  - cuit_coincidentes.csv     -> CUIT presentes en ambos archivos
  - inversores_no_usuarios.csv-> inversores cuyo CUIT no es usuario
  - usuarios_no_inversores.csv-> usuarios cuyo CUIT no es inversor
  - cuit_usuarios_duplicados.csv -> CUIT repetidos dentro de users.csv

Ejecutar con:  uv run python analyze.py
"""

from pathlib import Path
from datetime import datetime

import pandas as pd
import matplotlib

matplotlib.use("Agg")  # backend sin ventana, apto para generar PDF
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib_venn import venn2, venn2_circles

# --------------------------------------------------------------------------- #
# Paleta (validada para daltonismo con la skill dataviz)
# --------------------------------------------------------------------------- #
C_INVERSORES = "#2a78d6"  # azul   -> entidad "Inversores"
C_USUARIOS = "#1baf7a"    # aqua   -> entidad "Usuarios"
C_COINCIDEN = "#4a3aa7"   # violeta-> interseccion (coincidencias)

INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRID = "#e1e0d9"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "text.color": INK_PRIMARY,
    "axes.edgecolor": INK_MUTED,
    "axes.labelcolor": INK_SECONDARY,
    "xtick.color": INK_SECONDARY,
    "ytick.color": INK_SECONDARY,
    "figure.facecolor": "#fcfcfb",
    "axes.facecolor": "#fcfcfb",
})

BASE_DIR = Path(__file__).resolve().parent


def fmt(n: int) -> str:
    """Formatea enteros con separador de miles al estilo espanol (25.525)."""
    return f"{n:,}".replace(",", ".")


def normalize_cuit(series: pd.Series) -> pd.Series:
    """Deja solo digitos; vacios/'null' quedan como cadena vacia."""
    s = series.astype(str).str.strip()
    s = s.str.replace(r"\D", "", regex=True)  # conserva solo digitos
    return s


# --------------------------------------------------------------------------- #
# 1. Carga y normalizacion
# --------------------------------------------------------------------------- #
# na_filter=False -> "null"/vacios quedan como texto y se limpian manualmente.
investors = pd.read_csv(BASE_DIR / "investors.csv", dtype=str, na_filter=False)

# users.csv trae un encabezado de 4 columnas pero 5 campos por fila (una 5ta
# columna sin nombre, casi siempre "0"). Sin nombres explicitos, pandas usaria
# el primer campo como indice y desplazaria todas las columnas (cuit <- dni).
# Por eso fijamos los nombres reales e ignoramos el encabezado original.
users = pd.read_csv(
    BASE_DIR / "users.csv", dtype=str, na_filter=False,
    header=0, names=["id", "cuit", "dni", "name", "extra"],
)

investors["cuit_norm"] = normalize_cuit(investors["cuit"])
users["cuit_norm"] = normalize_cuit(users["cuit"])

# Descarta filas sin CUIT valido
investors_valid = investors[investors["cuit_norm"] != ""].copy()
users_valid = users[users["cuit_norm"] != ""].copy()

# Deduplicacion por CUIT: cada CUIT cuenta como UN registro para las metricas,
# aunque aparezca en varias lineas (una linea de inversor duplicada = 1). Se
# conserva la primera aparicion. Las lineas duplicadas se reportan aparte (sec. 3).
investors_unicos = investors_valid.drop_duplicates("cuit_norm", keep="first")
usuarios_unicos = users_valid.drop_duplicates("cuit_norm", keep="first")

inv_cuits = set(investors_unicos["cuit_norm"])
user_cuits = set(usuarios_unicos["cuit_norm"])

# --------------------------------------------------------------------------- #
# 2. Metricas por CUIT unico (base de conjuntos)
# --------------------------------------------------------------------------- #
coincidentes = inv_cuits & user_cuits
solo_inversores = inv_cuits - user_cuits
solo_usuarios = user_cuits - inv_cuits

usuarios_que_son_inversores = len(coincidentes)
inversores_que_son_usuarios = len(coincidentes)
inversores_no_usuarios = len(solo_inversores)
usuarios_no_inversores = len(solo_usuarios)

total_inversores = len(inv_cuits)
total_usuarios = len(user_cuits)
universo = len(inv_cuits | user_cuits)

# --------------------------------------------------------------------------- #
# 3. CUIT duplicados dentro de cada archivo (informativo; no afecta metricas)
# --------------------------------------------------------------------------- #
def duplicados(df, other_cuits):
    """CUIT que aparecen en mas de una linea del archivo, con sus nombres."""
    vc = df["cuit_norm"].value_counts()
    reps = vc[vc > 1]
    filas = []
    for cuit, cnt in reps.items():
        nombres = " | ".join(sorted(df.loc[df["cuit_norm"] == cuit, "name"].unique()))
        filas.append({
            "cuit": cuit,
            "cantidad_ocurrencias": int(cnt),
            "coincide_con_otro": "Si" if cuit in other_cuits else "No",
            "nombres": nombres,
        })
    return pd.DataFrame(
        filas, columns=["cuit", "cantidad_ocurrencias", "coincide_con_otro", "nombres"]
    )

dup_inv = duplicados(investors_valid, user_cuits)      # duplicados del lado inversores
dup_users = duplicados(users_valid, inv_cuits)         # duplicados del lado usuarios

# --------------------------------------------------------------------------- #
# 4. Exportacion de CSVs por segmento (nombres y encabezados en espanol)
# --------------------------------------------------------------------------- #
inv_by_cuit = investors_valid.drop_duplicates("cuit_norm").set_index("cuit_norm")["name"]
usr_names_by_cuit = (
    users_valid.groupby("cuit_norm")["name"].apply(lambda s: " | ".join(sorted(s.unique())))
)

# Coincidentes: CUIT en ambos, con nombre de inversor y de usuario
matched_df = pd.DataFrame({"cuit": sorted(coincidentes)})
matched_df["nombre_inversor"] = matched_df["cuit"].map(inv_by_cuit)
matched_df["nombre_usuario"] = matched_df["cuit"].map(usr_names_by_cuit)
matched_df.to_csv(BASE_DIR / "cuit_coincidentes.csv", index=False)

# Inversores que no son usuarios
inv_only_df = (
    investors_valid[investors_valid["cuit_norm"].isin(solo_inversores)]
    [["cuit_norm", "name", "type", "investor_id"]]
    .rename(columns={
        "cuit_norm": "cuit",
        "name": "nombre_inversor",
        "type": "tipo",
        "investor_id": "id_inversor",
    })
)
inv_only_df.to_csv(BASE_DIR / "inversores_no_usuarios.csv", index=False)

# Usuarios que no son inversores
usr_only_df = (
    users_valid[users_valid["cuit_norm"].isin(solo_usuarios)]
    [["cuit_norm", "name", "dni", "id"]]
    .rename(columns={
        "cuit_norm": "cuit",
        "name": "nombre_usuario",
        "id": "id_usuario",
    })
)
usr_only_df.to_csv(BASE_DIR / "usuarios_no_inversores.csv", index=False)

# Duplicados por archivo (encabezados especificos por lado)
dup_users.rename(
    columns={"coincide_con_otro": "coincide_con_inversor", "nombres": "nombres_usuario"}
).to_csv(BASE_DIR / "cuit_usuarios_duplicados.csv", index=False)

# Solo se escribe el CSV de inversores duplicados si existe alguno
if len(dup_inv):
    dup_inv.rename(
        columns={"coincide_con_otro": "coincide_con_usuario", "nombres": "nombres_inversor"}
    ).to_csv(BASE_DIR / "cuit_inversores_duplicados.csv", index=False)

# --------------------------------------------------------------------------- #
# 5. Resumen por consola (en espanol)
# --------------------------------------------------------------------------- #
print("=" * 64)
print("COINCIDENCIAS POR CUIT  (base: CUIT unico)")
print("=" * 64)
print(f"Usuarios que son inversores    : {fmt(usuarios_que_son_inversores)}")
print(f"Inversores que son usuarios    : {fmt(inversores_que_son_usuarios)}")
print(f"Inversores que no son usuarios : {fmt(inversores_no_usuarios)}")
print(f"Usuarios que no son inversores : {fmt(usuarios_no_inversores)}")
print("-" * 64)
print(f"Inversores unicos (CUIT)       : {fmt(total_inversores)}  "
      f"(de {fmt(len(investors_valid))} lineas)")
print(f"Usuarios unicos (CUIT)         : {fmt(total_usuarios)}  "
      f"(de {fmt(len(users_valid))} lineas)")
print(f"CUIT duplicados en inversores  : {len(dup_inv)}")
print(f"CUIT duplicados en usuarios    : {len(dup_users)}")
print("=" * 64)

# --------------------------------------------------------------------------- #
# 6. Generacion del PDF
# --------------------------------------------------------------------------- #
FIGSIZE = (11, 8.5)
generado = datetime.now().strftime("%Y-%m-%d %H:%M")

with PdfPages(BASE_DIR / "reporte_cuit.pdf") as pdf:

    # ---- Pagina 1: Resumen + tabla KPI + nota de duplicados ---------------- #
    fig = plt.figure(figsize=FIGSIZE)
    fig.text(0.06, 0.93, "Reporte de coincidencias por CUIT",
             fontsize=22, fontweight="bold", color=INK_PRIMARY)
    fig.text(0.06, 0.885, "Usuarios vs Inversores", fontsize=13, color=INK_SECONDARY)
    fig.text(0.06, 0.855, f"Generado: {generado}", fontsize=9, color=INK_MUTED)

    fig.text(0.06, 0.79,
             f"Inversores unicos (por CUIT):  {fmt(total_inversores)}        "
             f"Usuarios unicos (por CUIT):  {fmt(total_usuarios)}",
             fontsize=11, color=INK_SECONDARY)

    # Tabla de las 4 metricas solicitadas
    ax = fig.add_axes([0.06, 0.42, 0.88, 0.30])
    ax.axis("off")
    filas = [
        ["Usuarios que son inversores", fmt(usuarios_que_son_inversores)],
        ["Inversores que son usuarios", fmt(inversores_que_son_usuarios)],
        ["Inversores que no son usuarios", fmt(inversores_no_usuarios)],
        ["Usuarios que no son inversores", fmt(usuarios_no_inversores)],
    ]
    tabla = ax.table(
        cellText=filas,
        colLabels=["Metrica", "Valor"],
        colWidths=[0.72, 0.28],
        cellLoc="left",
        loc="upper center",
    )
    tabla.auto_set_font_size(False)
    tabla.set_fontsize(13)
    tabla.scale(1, 2.1)
    # Encabezado
    for c in (0, 1):
        cell = tabla[0, c]
        cell.set_facecolor("#efefe9")
        cell.set_text_props(fontweight="bold", color=INK_PRIMARY)
    # Cuerpo: valor en negrita y borde suave; el color de entidad va en la leyenda
    for i in range(1, len(filas) + 1):
        tabla[i, 0].set_edgecolor(GRID)
        tabla[i, 1].set_edgecolor(GRID)
        tabla[i, 0].set_facecolor("#fcfcfb")
        tabla[i, 1].set_facecolor("#fcfcfb")
        tabla[i, 0].set_text_props(color=INK_PRIMARY)
        tabla[i, 1].set_text_props(color=INK_PRIMARY, fontweight="bold")
    # Leyenda de colores (identidad por entidad)
    fig.text(0.06, 0.38,
             "Color:  ", fontsize=10, color=INK_SECONDARY)
    handles = [
        plt.Line2D([0], [0], marker="s", linestyle="", markersize=11, color=C_COINCIDEN,
                   label="Coincidencia (ambos)"),
        plt.Line2D([0], [0], marker="s", linestyle="", markersize=11, color=C_INVERSORES,
                   label="Solo inversores"),
        plt.Line2D([0], [0], marker="s", linestyle="", markersize=11, color=C_USUARIOS,
                   label="Solo usuarios"),
    ]
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.11, 0.35),
               ncol=3, frameon=False, fontsize=10)

    # Nota de duplicados
    lineas_nota = [
        "Cada CUIT cuenta una sola vez: una linea de inversor duplicada se cuenta "
        "como uno; los duplicados no inflan ninguna metrica.",
        f"CUIT duplicados detectados -> inversores: {len(dup_inv)}  ·  "
        f"usuarios: {len(dup_users)}.",
    ]
    if len(dup_users):
        det_u = "; ".join(
            f"{r.cuit} (x{r.cantidad_ocurrencias})" for r in dup_users.itertuples()
        )
        lineas_nota.append(f"Usuarios duplicados: {det_u}.")
    if len(dup_inv):
        det_i = "; ".join(
            f"{r.cuit} (x{r.cantidad_ocurrencias})" for r in dup_inv.itertuples()
        )
        lineas_nota.append(f"Inversores duplicados: {det_i}.")
    nota = "\n  ".join(lineas_nota)
    fig.text(0.06, 0.10, nota, fontsize=10, color=INK_SECONDARY, va="bottom",
             bbox=dict(boxstyle="round,pad=0.6", facecolor="#f4f3ee", edgecolor=GRID))
    pdf.savefig(fig)
    plt.close(fig)

    # ---- Pagina 2: Diagrama de Venn --------------------------------------- #
    fig, ax = plt.subplots(figsize=FIGSIZE)
    ax.set_title("Interseccion por CUIT: Inversores vs Usuarios",
                 fontsize=16, fontweight="bold", color=INK_PRIMARY, pad=20)
    v = venn2(
        subsets=(inversores_no_usuarios, usuarios_no_inversores, len(coincidentes)),
        set_labels=("Inversores", "Usuarios"),
        set_colors=(C_INVERSORES, C_USUARIOS),
        alpha=0.75,
        ax=ax,
    )
    venn2_circles(
        subsets=(inversores_no_usuarios, usuarios_no_inversores, len(coincidentes)),
        linewidth=1.0, color="white", ax=ax,
    )
    # Reescribe los numeros con formato espanol
    for rid, val in (("10", inversores_no_usuarios),
                     ("01", usuarios_no_inversores),
                     ("11", len(coincidentes))):
        lbl = v.get_label_by_id(rid)
        if lbl is not None:
            lbl.set_text(fmt(val))
            lbl.set_fontsize(13)
            lbl.set_fontweight("bold")
            lbl.set_color("white")
    for sid in ("A", "B"):
        lbl = v.get_label_by_id(sid)
        if lbl is not None:
            lbl.set_fontsize(13)
            lbl.set_color(INK_PRIMARY)
    ax.text(0.5, -0.02,
            f"Coincidencias: {fmt(len(coincidentes))}  ·  "
            f"Solo inversores: {fmt(inversores_no_usuarios)}  ·  "
            f"Solo usuarios: {fmt(usuarios_no_inversores)}",
            transform=ax.transAxes, ha="center", fontsize=10, color=INK_SECONDARY)
    pdf.savefig(fig)
    plt.close(fig)

    # ---- Pagina 3: Barras de las 4 metricas ------------------------------- #
    fig, ax = plt.subplots(figsize=FIGSIZE)
    etiquetas = [
        "Usuarios que\nson inversores",
        "Inversores que\nson usuarios",
        "Inversores que\nno son usuarios",
        "Usuarios que\nno son inversores",
    ]
    valores = [usuarios_que_son_inversores, inversores_que_son_usuarios,
               inversores_no_usuarios, usuarios_no_inversores]
    colores = [C_COINCIDEN, C_COINCIDEN, C_INVERSORES, C_USUARIOS]
    y = range(len(etiquetas))
    barras = ax.barh(y, valores, color=colores, height=0.62)
    ax.set_yticks(list(y))
    ax.set_yticklabels(etiquetas, fontsize=11, color=INK_PRIMARY)
    ax.invert_yaxis()
    ax.set_xlabel("Cantidad de CUIT unicos", fontsize=11, color=INK_SECONDARY)
    ax.set_title("Coincidencias por CUIT: las cuatro metricas",
                 fontsize=16, fontweight="bold", color=INK_PRIMARY, pad=16)
    ax.set_xlim(0, max(valores) * 1.15)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for spine in ("top", "right", "left"):
        ax.spines[spine].set_visible(False)
    for rect, val in zip(barras, valores):
        ax.text(rect.get_width() + max(valores) * 0.01,
                rect.get_y() + rect.get_height() / 2,
                fmt(val), va="center", ha="left",
                fontsize=12, fontweight="bold", color=INK_PRIMARY)
    pdf.savefig(fig)
    plt.close(fig)

    # ---- Pagina 4: Dona de composicion + tabla de duplicados -------------- #
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=FIGSIZE,
                                   gridspec_kw={"width_ratios": [1.1, 1]})
    fig.suptitle("Composicion del universo y CUIT duplicados",
                 fontsize=16, fontweight="bold", color=INK_PRIMARY, y=0.96)

    # Dona: 3 regiones del universo (por CUIT unico)
    partes = [inversores_no_usuarios, len(coincidentes), usuarios_no_inversores]
    etq = ["Solo inversores", "Coincidencias", "Solo usuarios"]
    cols = [C_INVERSORES, C_COINCIDEN, C_USUARIOS]
    wedges, _ = ax1.pie(partes, colors=cols, startangle=90,
                        wedgeprops=dict(width=0.42, edgecolor="#fcfcfb", linewidth=2))
    ax1.set_title(f"Universo total: {fmt(universo)} CUIT unicos",
                  fontsize=11, color=INK_SECONDARY)
    leyenda = [f"{e}: {fmt(p)} ({p / universo * 100:.1f}%)" for e, p in zip(etq, partes)]
    ax1.legend(wedges, leyenda, loc="center", bbox_to_anchor=(0.5, -0.08),
               ncol=1, frameon=False, fontsize=10)
    ax1.set_aspect("equal")

    # Tabla de duplicados por archivo (cada CUIT se cuenta una sola vez)
    ax2.axis("off")
    ax2.set_title("CUIT duplicados por archivo", fontsize=11,
                  color=INK_SECONDARY, pad=10)
    cell_text = []
    for r in dup_inv.itertuples():
        cell_text.append(["Inversores", r.cuit, fmt(r.cantidad_ocurrencias), r.coincide_con_otro])
    for r in dup_users.itertuples():
        cell_text.append(["Usuarios", r.cuit, fmt(r.cantidad_ocurrencias), r.coincide_con_otro])
    if not cell_text:
        ax2.text(0.5, 0.5, "Sin CUIT duplicados", ha="center", va="center",
                 fontsize=12, color=INK_SECONDARY)
    else:
        ncols = 4
        t = ax2.table(
            cellText=cell_text,
            colLabels=["Archivo", "CUIT", "Ocurrencias", "¿En el otro?"],
            colWidths=[0.26, 0.34, 0.24, 0.22],
            cellLoc="center",
            loc="center",
        )
        t.auto_set_font_size(False)
        t.set_fontsize(9)
        t.scale(1, 1.8)
        for c in range(ncols):
            hc = t[0, c]
            hc.set_facecolor("#efefe9")
            hc.set_text_props(fontweight="bold", color=INK_PRIMARY)
        for i in range(1, len(cell_text) + 1):
            for c in range(ncols):
                t[i, c].set_edgecolor(GRID)
    pdf.savefig(fig)
    plt.close(fig)

print("\nArchivos generados:")
for f in ["reporte_cuit.pdf", "cuit_coincidentes.csv", "inversores_no_usuarios.csv",
          "usuarios_no_inversores.csv", "cuit_usuarios_duplicados.csv"]:
    print(f"  - {f}")
