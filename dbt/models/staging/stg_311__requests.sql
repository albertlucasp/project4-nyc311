-- Grain: one row per ticket per capture run (unique_key, _run_id).
-- The same ticket appears once in every run that caught it; that repetition is the history.

with source as (
    select * from {{ source('raw', 'nyc311_baseline') }}
    union all
    select * from {{ source('raw', 'nyc311_nightly') }}
),

renamed as (
    select
    --identifier
        unique_key,

    --business time (NYC local time; the source has no time zone)
        cast(created_date as timestamp) as created_date,
        cast(closed_date as timestamp) as closed_date,
        cast(due_date as timestamp) as due_date,
        cast(resolution_action_updated_date as timestamp) as resolution_action_updated_date,

    --request
        nullif(trim(agency), '') as agency,
        nullif(trim(agency_name), '') as agency_name,
        nullif(trim(complaint_type), '') as complaint_type,
        nullif(trim(descriptor), '') as descriptor,
        nullif(trim(descriptor_2), '') as descriptor_2,
        nullif(trim(status), '') as status,
        nullif(trim(resolution_description), '') as resolution_description,
        nullif(trim(open_data_channel_type), '') as open_data_channel_type,

    --location
        nullif(trim(location_type), '') as location_type,
        nullif(trim(incident_zip), '') as incident_zip,
        nullif(trim(incident_address), '') as incident_address,
        nullif(trim(street_name), '') as street_name,
        nullif(trim(cross_street_1), '') as cross_street_1,
        nullif(trim(cross_street_2), '') as cross_street_2,
        nullif(trim(intersection_street_1), '') as intersection_street_1,
        nullif(trim(intersection_street_2), '') as intersection_street_2,
        nullif(trim(address_type), '') as address_type,
        nullif(trim(city), '') as city,
        nullif(trim(landmark), '') as landmark,
        nullif(trim(facility_type), '') as facility_type,
        nullif(trim(community_board), '') as community_board,
        nullif(trim(council_district), '') as council_district,
        nullif(trim(police_precinct), '') as police_precinct,
        nullif(trim(bbl), '') as bbl,
        case when trim(borough) in ('', 'Unspecified') then null else trim(borough) end as borough,
        cast(x_coordinate_state_plane as integer) as x_coordinate_state_plane,
        cast(y_coordinate_state_plane as integer) as y_coordinate_state_plane,
        cast(latitude as double) as latitude,
        cast(longitude as double) as longitude,
        nullif(trim(park_facility_name), '') as park_facility_name,
        case when trim(park_borough) in ('', 'Unspecified') then null else trim(park_borough) end as park_borough,

    --vehicle, taxi, bridge (empty for most requests)
        nullif(trim(vehicle_type), '') as vehicle_type,
        nullif(trim(taxi_company_borough), '') as taxi_company_borough,
        nullif(trim(taxi_pick_up_location), '') as taxi_pick_up_location,
        nullif(trim(bridge_highway_name), '') as bridge_highway_name,
        nullif(trim(bridge_highway_direction), '') as bridge_highway_direction,
        nullif(trim(road_ramp), '') as road_ramp,
        nullif(trim(bridge_highway_segment), '') as bridge_highway_segment,

    --metadata (added by our capture, not by NYC)
        cast(_updated_at as timestamptz) as _updated_at,
        _run_id,
        cast(_logical_date as date) as _logical_date,
        cast(_extracted_at as timestamptz) as _extracted_at
    from source
)

select
    *,

    --data-quality flags (design: staging flags these, time-to-close excludes them)
    coalesce(closed_date < created_date, false) as is_closed_before_created,
    (status = 'Closed' and closed_date is null) as is_closed_without_date,
    (status <> 'Closed' and closed_date is not null) as is_dated_but_not_closed
from renamed
