import geopandas as gpd
from matplotlib.patches import Rectangle
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.patheffects as path_effects
import os

# ==========================================
# 1. LOAD BRAZOS COUNTY DATA
# ==========================================
file_path = r"C:\Users\gtola\Documents\Brazos_Hazard_Data\Brazos_County_Tracts.gpkg"

brazos = gpd.read_file(file_path)

# ==========================================
# 2. DEFINE HAZARD VARIABLES
# ==========================================

hazards = [
    "WFIR_RISKS",  # Wildfire
    "IFLD_RISKS",  # Inland flooding
    "HWAV_RISKS"   # Heat wave
]

# Convert hazard fields to numeric
for hazard in hazards:
    brazos[hazard] = pd.to_numeric(
        brazos[hazard],
        errors="coerce"
    )

# ==========================================
# 3. NORMALIZE HAZARD SCORES
# ==========================================

for hazard in hazards:

    minimum = brazos[hazard].min()
    maximum = brazos[hazard].max()

    if pd.isna(minimum) or pd.isna(maximum):
        raise ValueError(f"Missing values prevent normalization of {hazard}")

    if maximum == minimum:
        raise ValueError(f"{hazard} has no variation.")

    brazos[hazard + "_NORM"] = (
        (brazos[hazard] - minimum) /
        (maximum - minimum)
    ) * 100

# ==========================================
# 4. ASSIGN HAZARD WEIGHTS
# ==========================================

wildfire_weight = 0.333
flood_weight = 0.333
heat_weight = 0.334

# ==========================================
# 5. CALCULATE COMPOSITE HAZARD INDEX
# ==========================================

normalized_fields = [
    "WFIR_RISKS_NORM",
    "IFLD_RISKS_NORM",
    "HWAV_RISKS_NORM"
]

# Require all three hazard scores
# to be present for a composite score.
valid = brazos[normalized_fields].notna().all(axis=1)

brazos["COMPOSITE_HAZARD"] = float("nan")  # Initialize with NaN

brazos.loc[valid, "COMPOSITE_HAZARD"] = (
    brazos.loc[valid, "WFIR_RISKS_NORM"] * wildfire_weight
    + brazos.loc[valid, "IFLD_RISKS_NORM"] * flood_weight
    + brazos.loc[valid, "HWAV_RISKS_NORM"] * heat_weight
)

# ==========================================
# 6. RANK CENSUS TRACTS
# ==========================================

brazos["HAZARD_RANK"] = (
    brazos["COMPOSITE_HAZARD"]
    .rank(ascending=False, method="min")
)

# ==========================================
# 7. DISPLAY RESULTS
# ==========================================

print("\nBRAZOS COUNTY COMPOSITE HAZARD INDEX")

print(
    brazos[
        [
            "TRACT",
            "WFIR_RISKS_NORM",
            "IFLD_RISKS_NORM",
            "HWAV_RISKS_NORM",
            "COMPOSITE_HAZARD",
            "HAZARD_RANK"
        ]
    ].sort_values("HAZARD_RANK").to_string(index=False)
)

print("\nCOMPOSITE HAZARD STATISTICS")

print(brazos["COMPOSITE_HAZARD"].describe())

print("\nTracts with valid composite scores:", valid.sum())
print("Tracts missing one or more hazard scores:", (~valid).sum())

# ==========================================
# 8. CREATE TEXAS COUNTY BACKGROUND
# ==========================================

# Reload original FEMA census tract database
gpd_path = r"C:\Users\gtola\Documents\Brazos_Hazard_Data\NRI_GDB_CensusTracts.gdb"

tracts = gpd.read_file(
    gpd_path,
    layer="NRI_CensusTracts"
)

# Extract all Texas census tracts
texas_tracts = tracts[
    tracts["STATEFIPS"] == "48"
].copy()

# Dissolve census tracts into county boundaries
texas_counties = texas_tracts.dissolve(
    by=["STATE", "COUNTY", "COUNTYFIPS"]
).reset_index()

# Identify Brazos County
brazos_county = texas_counties[
    texas_counties["COUNTYFIPS"] == "041"
].copy()

# Match coordinate reference systems
texas_counties = texas_counties.to_crs(brazos.crs)
brazos_county = brazos_county.to_crs(brazos.crs)

print("\n--- MAP DIAGNOSTICS ---")

print("Texas CRS:", texas_counties.crs)
print("Brazos CRS:", brazos.crs)

print("Texas county count:", len(texas_counties))
print("Brazos county count:", len(brazos_county))
print("Brazos tract count:", len(brazos))

print("Regional bounds:", brazos.total_bounds)
print("Texas bounds:", texas_counties.total_bounds)

print("Hazard fields:")
print(brazos[
    ["WFIR_RISKS_NORM",
     "IFLD_RISKS_NORM",
     "HWAV_RISKS_NORM",
     "COMPOSITE_HAZARD"]
].describe())

# ==========================================
#9. TWO-PANEL HAZARD MAP FUNCTION
# ==========================================

def create_hazard_map(field, title, legend_label, filename):

    fig, (ax_main, ax_texas) = plt.subplots(
        1, 2,
        figsize=(20, 12),
        gridspec_kw={"width_ratios": [1.7, 1]}
    )

    # ======================================
    # LEFT PANEL: REGIONAL HAZARD MAP
    # ======================================

    # Plot surrounding Texas counties
    texas_counties.plot(
        ax=ax_main,
        color="#E6E6E6",
        edgecolor="#777777",
        linewidth=0.5,
        zorder=1
    )

    # Plot Brazos census tracts
    brazos.plot(
        column=field,
        cmap="YlOrRd",
        vmin=0,
        vmax=100,
        linewidth=0.7,
        edgecolor="black",
        legend=True,
        ax=ax_main,
        zorder=2,
        missing_kwds={
            "color": "lightgrey",
            "label": "Missing data"
        },
        legend_kwds={
            "label": legend_label,
            "orientation": "vertical",
            "shrink": 0.7
        }
    )

    # IDENTIFY AND LABEL TOP 5 TRACTS
    top_tracts = (
        brazos.dropna(subset=[field])
        .nlargest(5, field)
        .copy()
        .reset_index(drop=True)
    )

        # Create label positions inside each census tract
    top_tracts["label_point"] = (
        top_tracts.geometry.representative_point()
    )

    # Draw numbered circles on the map
    for rank, tract in top_tracts.iterrows():

        x = tract["label_point"].x
        y = tract["label_point"].y

        ax_main.annotate(
            text=str(rank + 1),
            xy=(x, y),
            ha="center",
            va="center",
            fontsize=6,
            fontweight="bold",
            color="white",
            bbox=dict(
                boxstyle="circle,pad=0.12",
                facecolor="black",
                edgecolor="white",
                linewidth=0.6
            ),
            zorder=10
        )

    print("\nTOP 5 HIGHEST-RISK CENSUS TRACTS")
    print(title)

    print(
        top_tracts[["TRACT", field]]
        .rename(columns={
            "TRACT": "Census Tract",
            field: "Risk Score"
        })
        .to_string(index=False)
    )
    # Set regional extent
    minx, miny, maxx, maxy = brazos.total_bounds

    buffer_x = (maxx - minx) * 0.10
    buffer_y = (maxy - miny) * 0.10

    ax_main.set_xlim(minx - buffer_x, maxx + buffer_x)
    ax_main.set_ylim(miny - buffer_y, maxy + buffer_y)

    ax_main.set_title(
        title + "\nBrazos County and Surrounding Counties",
        fontsize=14,
        fontweight="bold"
    )

    ax_main.set_axis_off()

    # ======================================
    # RIGHT PANEL: TEXAS LOCATOR MAP
    # ======================================

    texas_counties.plot(
        ax=ax_texas,
        color="#E6E6E6",
        edgecolor="#777777",
        linewidth=0.45,
        zorder=1
    )

    # Highlight Brazos County
    brazos_county.plot(
        ax=ax_texas,
        color="red",
        edgecolor="black",
        linewidth=1.2,
        zorder=2
    )

    # Add regional locator rectangle
    locator = Rectangle(
        (minx - buffer_x, miny - buffer_y),
        (maxx - minx) + 2 * buffer_x,
        (maxy - miny) + 2 * buffer_y,
        linewidth=2,
        edgecolor="blue",
        facecolor="none",
        linestyle="--",
        zorder=5
    )

    ax_texas.add_patch(locator)

    # Set Texas extent
    tx_minx, tx_miny, tx_maxx, tx_maxy = (
        texas_counties.total_bounds
    )

    ax_texas.set_xlim(tx_minx, tx_maxx)
    ax_texas.set_ylim(tx_miny, tx_maxy)

    ax_texas.set_aspect("equal")

    ax_texas.set_title(
        "Texas – Brazos County Location",
        fontsize=14,
        fontweight="bold"
    )

    ax_texas.set_axis_off()

    # ======================================
    # FINAL FORMATTING
    # ======================================

    fig.suptitle(
        title + " | Brazos County, Texas",
        fontsize=19,
        fontweight="bold"
    )

    plt.tight_layout(rect=[0, 0, 1, 0.94])

    # Save map
    map_path = os.path.join(output_folder, filename)

    plt.savefig(
        map_path,
        dpi=300,
        bbox_inches="tight",
        facecolor="white"
    )

    plt.show()
    plt.close(fig)

    print("Map successfully saved:", map_path)

# ==========================================
#11. DEFINE INDIVIDUAL HAZARD MAPS
# ==========================================

output_folder = r"C:\Users\gtola\Documents\Brazos_Hazard_Data"

hazard_maps = {
    "WFIR_RISKS_NORM": {
        "title": "Wildfire Risk",
        "filename": "Brazos_Wildfire_Risk_Map.png",
        "legend": "Normalized Wildfire Risk (0-100)"
    },

    "IFLD_RISKS_NORM": {
        "title": "Inland Flooding Risk",
        "filename": "Brazos_Flooding_Risk_Map.png",
        "legend": "Normalized Inland Flooding Risk (0-100)"
    },

    "HWAV_RISKS_NORM": {
        "title": "Heat Wave Risk",
        "filename": "Brazos_Heatwave_Risk_Map.png",
        "legend": "Normalized Heat Wave Risk (0-100)"
    }
}

for field, info in hazard_maps.items():

    create_hazard_map(
        field=field,
        title=info["title"],
        legend_label=info["legend"],
        filename=info["filename"]
    )
# ==========================================
# 12. CREATE COMPOSITE HAZARD MAP
# ==========================================

create_hazard_map(
    field="COMPOSITE_HAZARD",
    title="Three-Hazard Composite Risk Index",
    legend_label="Normalized Composite Hazard Index (0-100)",
    filename="Brazos_Composite_Hazard_Map.png"
)
# ==========================================
# 13. EXPORT FINAL MAP AND DATA
# ==========================================

brazos.to_file(
    output_folder + r"\Brazos_Composite_Hazard.gpkg",
    driver="GPKG"
)

brazos.drop(columns="geometry").to_csv(
    output_folder + r"\Brazos_Composite_Hazard.csv",
    index=False
)
print("\nCOMPOSITE HAZARD ANALYSIS COMPLETE!")