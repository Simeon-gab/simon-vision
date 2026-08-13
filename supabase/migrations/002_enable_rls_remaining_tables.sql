-- Lock down the remaining public tables. No anon policies are defined on
-- purpose: the edge box and dashboard use the service key (bypasses RLS);
-- nothing should be readable with the anon/publishable key.
-- Applied to project ohbwlkdwyqxtfqumqjxz on 2026-08-13.
alter table sites            enable row level security;
alter table cameras          enable row level security;
alter table zones            enable row level security;
alter table edge_heartbeats  enable row level security;
