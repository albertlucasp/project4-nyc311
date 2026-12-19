-- Grain: The same schemas as stg with row_hash
-- row_hash build under all business field; metadata left out: _run_id, _extracted_at, _logical_date, _updated_at
with hashed as (
    select
        *,
        md5(
            concat_ws('|',
               coalesce(cast(unique_key as varchar), '<null>'),
               coalesce(cast(created_date as varchar), '<null>'),
               coalesce(cast(closed_date as varchar), '<null>'),
               coalesce(cast(due_date as varchar), '<null>'),
               coalesce(cast(resolution_action_updated_date as varchar), '<null>'),
               coalesce(cast(agency as varchar), '<null>'),
               coalesce(cast(agency_name as varchar), '<null>'),
               coalesce(cast(complaint_type as varchar), '<null>'),
               coalesce(cast(descriptor as varchar), '<null>'),
               coalesce(cast(descriptor_2 as varchar), '<null>'),
               coalesce(cast(status as varchar), '<null>'),
               coalesce(cast(resolution_description as varchar), '<null>'),
               coalesce(cast(open_data_channel_type as varchar), '<null>'),
               coalesce(cast(location_type as varchar), '<null>'),
               coalesce(cast(incident_zip as varchar), '<null>'),
               coalesce(cast(incident_address as varchar), '<null>'),
               coalesce(cast(street_name as varchar), '<null>'),
               coalesce(cast(cross_street_1 as varchar), '<null>'),
               coalesce(cast(cross_street_2 as varchar), '<null>'),
               coalesce(cast(intersection_street_1 as varchar), '<null>'),
               coalesce(cast(intersection_street_2 as varchar), '<null>'),
               coalesce(cast(address_type as varchar), '<null>'),
               coalesce(cast(city as varchar), '<null>'),
               coalesce(cast(landmark as varchar), '<null>'),
               coalesce(cast(facility_type as varchar), '<null>'),
               coalesce(cast(community_board as varchar), '<null>'),
               coalesce(cast(council_district as varchar), '<null>'),
               coalesce(cast(police_precinct as varchar), '<null>'),
               coalesce(cast(bbl as varchar), '<null>'),
               coalesce(cast(borough as varchar), '<null>'),
               coalesce(cast(x_coordinate_state_plane as varchar), '<null>'),
               coalesce(cast(y_coordinate_state_plane as varchar), '<null>'),
               coalesce(cast(latitude as varchar), '<null>'),
               coalesce(cast(longitude as varchar), '<null>'),
               coalesce(cast(park_facility_name as varchar), '<null>'),
               coalesce(cast(park_borough as varchar), '<null>'),
               coalesce(cast(vehicle_type as varchar), '<null>'),
               coalesce(cast(taxi_company_borough as varchar), '<null>'),
               coalesce(cast(taxi_pick_up_location as varchar), '<null>'),
               coalesce(cast(bridge_highway_name as varchar), '<null>'),
               coalesce(cast(bridge_highway_direction as varchar), '<null>'),
               coalesce(cast(road_ramp as varchar), '<null>'),
               coalesce(cast(bridge_highway_segment as varchar), '<null>')
            )
        ) as row_hash
    from {{ ref('stg_311__requests') }}
),

prev_hash as (
    select
        *,
        lag(row_hash) over (partition by unique_key order by _run_id) as previous_hash
    from hashed
)

select *
from prev_hash
where previous_hash is null
    or row_hash <> previous_hash