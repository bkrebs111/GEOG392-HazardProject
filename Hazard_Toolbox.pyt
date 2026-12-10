
import arcpy
import os
import math


class Toolbox:
    def __init__(self):
        self.label = "Brazos County Hazard Analysis"
        self.alias = "HazardAnalysis"
        self.tools = [HazardAnalysis]


class HazardAnalysis:
    def __init__(self):
        self.label = "Weighted Hazard Risk Analysis"
        self.description = (
            "Calculates weighted natural hazard risk "
            "and population exposure in Brazos County."
        )
        self.canRunInBackground = False

    def getParameterInfo(self):

        # Hazard weight parameters
        wildfire = arcpy.Parameter(
            displayName="Wildfire Weight (%)",
            name="wildfire_weight",
            datatype="GPDouble",
            parameterType="Required",
            direction="Input"
        )
        wildfire.value = 40

        heat = arcpy.Parameter(
            displayName="Heat Wave Weight (%)",
            name="heat_weight",
            datatype="GPDouble",
            parameterType="Required",
            direction="Input"
        )
        heat.value = 30

        flood = arcpy.Parameter(
            displayName="Inland Flooding Weight (%)",
            name="flood_weight",
            datatype="GPDouble",
            parameterType="Required",
            direction="Input"
        )
        flood.value = 30

        # Output parameters
        folder = arcpy.Parameter(
            displayName="Output Folder",
            name="output_folder",
            datatype="DEFolder",
            parameterType="Required",
            direction="Input"
        )

        gdb = arcpy.Parameter(
            displayName="Output Geodatabase Name",
            name="gdb_name",
            datatype="GPString",
            parameterType="Required",
            direction="Input"
        )
        gdb.value = "Brazos_Hazards.gdb"

        # Optional critical facility inputs
        schools = arcpy.Parameter(
            displayName="Public Schools (Optional)",
            name="schools",
            datatype="GPFeatureLayer",
            parameterType="Optional",
            direction="Input"
        )

        hospitals = arcpy.Parameter(
            displayName="Hospitals (Optional)",
            name="hospitals",
            datatype="GPFeatureLayer",
            parameterType="Optional",
            direction="Input"
        )

        fire = arcpy.Parameter(
            displayName="Fire and EMS Stations (Optional)",
            name="fire_ems",
            datatype="GPFeatureLayer",
            parameterType="Optional",
            direction="Input"
        )

        for parameter in [schools, hospitals, fire]:
            parameter.filter.list = ["Point"]

        return [
            wildfire, heat, flood, folder, gdb,
            schools, hospitals, fire
        ]

    def isLicensed(self):
        return True

    def updateParameters(self, parameters):
        return

    def updateMessages(self, parameters):

        # Validate hazard weights
        if all(p.value is not None for p in parameters[:3]):

            weights = [
                float(p.value) for p in parameters[:3]
            ]

            for i, weight in enumerate(weights):
                if not 0 <= weight <= 100:
                    parameters[i].setErrorMessage(
                        "Weight must be between 0 and 100."
                    )

            if abs(sum(weights) - 100) > 0.000001:
                parameters[2].setErrorMessage(
                    "All three weights must total 100%."
                )

        return

    def execute(self, parameters, messages):

        arcpy.env.overwriteOutput = True

        # Read user inputs
        wildfire_weight = float(parameters[0].value)
        heat_weight = float(parameters[1].value)
        flood_weight = float(parameters[2].value)

        output_folder = parameters[3].valueAsText
        gdb_name = parameters[4].valueAsText

        weights = [
            wildfire_weight, heat_weight, flood_weight
        ]

        if (
            not all(0 <= w <= 100 for w in weights)
            or abs(sum(weights) - 100) > 0.000001
        ):
            arcpy.AddError("Invalid hazard weights.")
            raise arcpy.ExecuteError

        if not gdb_name.lower().endswith(".gdb"):
            gdb_name += ".gdb"

        output_gdb = os.path.join(
            output_folder, gdb_name
        )

        # Create output geodatabase
        if arcpy.Exists(output_gdb):
            arcpy.AddError(
                "Geodatabase already exists. "
                "Choose a new geodatabase name."
            )
            raise arcpy.ExecuteError

        arcpy.management.CreateFileGDB(
            output_folder, gdb_name
        )

        arcpy.AddMessage("Output geodatabase created.")

        # FEMA National Risk Index
        NRI = (
            "https://services.arcgis.com/"
            "XG15cJAlne2vxtgt/arcgis/rest/services/"
            "National_Risk_Index_Census_Tracts/"
            "FeatureServer/0"
        )

        # Extract Brazos County census tracts
        arcpy.AddMessage("Retrieving FEMA hazard data...")

        where_clause = (
            "STATE = 'Texas' AND COUNTY = 'Brazos'"
        )

        arcpy.management.MakeFeatureLayer(
            NRI, "Brazos_Layer", where_clause
        )

        Brazos_Tracts = os.path.join(
            output_gdb, "Brazos_Census_Tracts"
        )

        arcpy.management.CopyFeatures(
            "Brazos_Layer", Brazos_Tracts
        )

        total_tracts = int(
            arcpy.management.GetCount(Brazos_Tracts)[0]
        )

        if total_tracts == 0:
            arcpy.AddError("No Brazos County tracts found.")
            raise arcpy.ExecuteError

        arcpy.AddMessage(
            f"Census tracts retrieved: {total_tracts}"
        )

        # Create working feature class
        Composite_Risk = os.path.join(
            output_gdb, "Composite_Risk"
        )

        arcpy.management.CopyFeatures(
            Brazos_Tracts, Composite_Risk
        )

        # Hazard fields
        hazard_fields = [
            "WFIR_RISKS",
            "HWAV_RISKS",
            "IFLD_RISKS"
        ]

        normalized_fields = [
            "Wildfire_Norm",
            "Heat_Norm",
            "Flood_Norm"
        ]

        # Normalize hazard scores
        arcpy.AddMessage("Normalizing hazard scores...")

        for original, normalized in zip(
            hazard_fields, normalized_fields
        ):

            with arcpy.da.SearchCursor(
                Composite_Risk, [original]
            ) as cursor:

                values = [row[0] for row in cursor]

            if any(
                v is None or not math.isfinite(v) or v < 0
                for v in values
            ):
                arcpy.AddError(
                    f"Invalid or missing values in {original}."
                )
                raise arcpy.ExecuteError

            minimum = min(values)
            maximum = max(values)

            arcpy.management.AddField(
                Composite_Risk, normalized, "DOUBLE"
            )

            with arcpy.da.UpdateCursor(
                Composite_Risk, [original, normalized]
            ) as cursor:

                for row in cursor:

                    if maximum == minimum:
                        row[1] = 0.0

                    else:
                        row[1] = (
                            (row[0] - minimum) /
                            (maximum - minimum)
                        ) * 100

                    cursor.updateRow(row)

            arcpy.AddMessage(
                f"{normalized} calculated."
            )

        # Calculate composite risk
        arcpy.AddMessage(
            "Calculating weighted composite risk..."
        )

        arcpy.management.AddField(
            Composite_Risk, "Composite_Score", "DOUBLE"
        )

        with arcpy.da.UpdateCursor(
            Composite_Risk,
            normalized_fields + ["Composite_Score"]
        ) as cursor:

            for row in cursor:

                row[3] = (
                    row[0] * wildfire_weight / 100 +
                    row[1] * heat_weight / 100 +
                    row[2] * flood_weight / 100
                )

                cursor.updateRow(row)

        # Record the weights used
        weight_fields = [
            "Wildfire_Wt", "Heat_Wt", "Flood_Wt"
        ]

        for field, weight in zip(weight_fields, weights):

            arcpy.management.AddField(
                Composite_Risk, field, "DOUBLE"
            )

            arcpy.management.CalculateField(
                Composite_Risk, field, str(weight), "PYTHON3"
            )

        # Rank census tracts
        arcpy.AddMessage("Ranking census tracts...")

        arcpy.management.AddField(
            Composite_Risk, "Risk_Rank", "LONG"
        )

        with arcpy.da.SearchCursor(
            Composite_Risk, ["OID@", "Composite_Score"]
        ) as cursor:

            tract_scores = [row for row in cursor]

        tract_scores.sort(
            key=lambda row: (-row[1], row[0])
        )

        rankings = {}

        for rank, row in enumerate(
            tract_scores, start=1
        ):
            rankings[row[0]] = rank

        with arcpy.da.UpdateCursor(
            Composite_Risk, ["OID@", "Risk_Rank"]
        ) as cursor:

            for row in cursor:

                row[1] = rankings[row[0]]
                cursor.updateRow(row)

        # Select highest-risk 25 percent
        top_count = math.ceil(total_tracts * 0.25)

        Highest_Risk = os.path.join(
            output_gdb, "Highest_Risk_Tracts"
        )

        arcpy.analysis.Select(
            Composite_Risk,
            Highest_Risk,
            f"Risk_Rank <= {top_count}"
        )

        arcpy.AddMessage(
            f"Highest-risk census tracts: {top_count}"
        )

        # Create individual hazard feature classes
        hazard_layers = [
            "Wildfire_Risk",
            "Heat_Wave_Risk",
            "Inland_Flood_Risk"
        ]

        for layer in hazard_layers:

            arcpy.management.CopyFeatures(
                Composite_Risk,
                os.path.join(output_gdb, layer)
            )

            arcpy.AddMessage(f"{layer} created.")

        # Calculate population exposure
        arcpy.AddMessage(
            "Calculating population exposure..."
        )

        with arcpy.da.SearchCursor(
            Composite_Risk, ["POPULATION"]
        ) as cursor:

            total_population = sum(
                row[0] for row in cursor
                if row[0] is not None
            )

        with arcpy.da.SearchCursor(
            Highest_Risk, ["POPULATION"]
        ) as cursor:

            exposed_population = sum(
                row[0] for row in cursor
                if row[0] is not None
            )

        arcpy.AddMessage(
            f"Total population: {int(total_population)}"
        )

        arcpy.AddMessage(
            "Population in highest-risk tracts: "
            f"{int(exposed_population)}"
        )

        if total_population > 0:

            exposure_percent = (
                exposed_population / total_population
            ) * 100

            arcpy.AddMessage(
                f"Population exposure: "
                f"{exposure_percent:.2f}%"
            )

        # Calculate population density
        Population_Density = os.path.join(
            output_gdb, "Population_Density"
        )

        arcpy.management.CopyFeatures(
            Composite_Risk, Population_Density
        )

        arcpy.management.AddField(
            Population_Density, "Area_SqMi", "DOUBLE"
        )

        arcpy.management.AddField(
            Population_Density, "Pop_Density", "DOUBLE"
        )

        with arcpy.da.UpdateCursor(
            Population_Density,
            [
                "SHAPE@", "POPULATION",
                "Area_SqMi", "Pop_Density"
            ]
        ) as cursor:

            for row in cursor:

                row[2] = row[0].getArea(
                    "GEODESIC", "SQUAREMILES"
                )

                if row[1] is not None and row[2] > 0:
                    row[3] = row[1] / row[2]

                else:
                    row[3] = None

                cursor.updateRow(row)

        arcpy.AddMessage(
            "Population density calculated."
        )

        # Optional critical facility analysis
        facility_inputs = [
            (parameters[5].valueAsText, "Public_Schools"),
            (parameters[6].valueAsText, "Hospitals"),
            (parameters[7].valueAsText, "Fire_EMS")
        ]

        for source, name in facility_inputs:

            if source:

                arcpy.AddMessage(f"Analyzing {name}...")

                county_facilities = os.path.join(
                    output_gdb, name
                )

                arcpy.analysis.Clip(
                    source,
                    Brazos_Tracts,
                    county_facilities
                )

                facility_join = os.path.join(
                    output_gdb, name + "_Risk"
                )

                arcpy.analysis.SpatialJoin(
                    county_facilities,
                    Composite_Risk,
                    facility_join,
                    "JOIN_ONE_TO_ONE",
                    "KEEP_COMMON",
                    match_option="INTERSECT"
                )

                exposed_facilities = os.path.join(
                    output_gdb, name + "_High_Risk"
                )

                arcpy.analysis.Select(
                    facility_join,
                    exposed_facilities,
                    f"Risk_Rank <= {top_count}"
                )

                facility_count = int(
                    arcpy.management.GetCount(
                        exposed_facilities
                    )[0]
                )

                arcpy.AddMessage(
                    f"{name} in highest-risk tracts: "
                    f"{facility_count}"
                )

            else:

                arcpy.AddMessage(
                    f"No {name} input provided. Skipping."
                )

        # Export results
        csv_output = os.path.join(
            output_folder,
            gdb_name[:-4] + "_Results.csv"
        )

        arcpy.conversion.ExportTable(
            Population_Density, csv_output
        )

        arcpy.AddMessage("CSV results exported.")
        arcpy.AddMessage("Hazard analysis complete.")
        arcpy.AddMessage(f"Output: {output_gdb}")

        return
