"""
Project-wide constraints for NYC 311 pipeline
"""
from datetime import timedelta

DATASET_URL = "https://data.cityofnewyork.us/api/v3/views/erm2-nwe9/query.json"
METADATA_URL = "https://data.cityofnewyork.us/api/views/erm2-nwe9.json"
PAGE_SIZE = 50000
OVERLAP = timedelta(days=2) # each run covers the last 3 days : 1 day + 2 day of overlap, this happen because the data isnt arrived yet & the job runs very late (so it already ask for the next day data)

COLUMNS = (
    "unique_key",
    "created_date",
    "closed_date",
    "agency",
    "agency_name",
    "complaint_type",
    "descriptor",
    "descriptor_2",
    "location_type",
    "incident_zip",
    "incident_address",
    "street_name",
    "cross_street_1",
    "cross_street_2",
    "intersection_street_1",
    "intersection_street_2",
    "address_type",
    "city",
    "landmark",
    "facility_type",
    "status",
    "due_date",
    "resolution_description",
    "resolution_action_updated_date",
    "community_board",
    "council_district",
    "police_precinct",
    "bbl",
    "borough",
    "x_coordinate_state_plane",
    "y_coordinate_state_plane",
    "open_data_channel_type",
    "park_facility_name",
    "park_borough",
    "vehicle_type",
    "taxi_company_borough",
    "taxi_pick_up_location",
    "bridge_highway_name",
    "bridge_highway_direction",
    "road_ramp",
    "bridge_highway_segment",
    "latitude",
    "longitude",
)