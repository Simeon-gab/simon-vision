-- 004: soft-delete for zones.
--
-- vision_events.zone_id references zones, so a zone with history can never
-- be hard-deleted (and must not be: rollups need its name forever). The
-- dashboard therefore retires zones by setting active=false; the edge box
-- only loads active zones (edge/pipeline/config_sync.py); the rollup keeps
-- mapping names for inactive ones.

alter table zones
  add column if not exists active boolean not null default true;

create index if not exists idx_zones_camera_active on zones (camera_id, active);
