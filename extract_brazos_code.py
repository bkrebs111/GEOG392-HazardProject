import geopandas as gpd

#load fema data
gpd_path = r"C:\Users\gtola\Documents\Brazos_Hazard_Data\NRI_GDB_CensusTracts.gdb"
tracts = gpd.read_file(gpd_path, layer='NRI_CensusTracts')
#filter for Brazos County
brazos_tracts = tracts[(tracts['STATEFIPS'] == '48') &(tracts['COUNTYFIPS'] == '041')].copy()

#display results
print("Brazos County Census Tracts:")
print(brazos_tracts[["STATE","COUNTY", "TRACT", "NRI_ID"]])

print("\nTotal number of Brazos County Census Tracts:", len(brazos_tracts))

# save county data
brazos_tracts.to_file(r"C:\Users\gtola\Documents\Brazos_Hazard_Data\Brazos_County_Tracts.gpkg",driver='GPKG')

print("\nBrazos County Census Tracts saved to Brazos_County_Tracts.gpkg")