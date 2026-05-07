-- ExciseShield AI / LiquorWatch AI Supabase schema
-- Run this once in Supabase SQL Editor.
-- The service-role key can load data after these tables exist, but it cannot
-- create this schema through the public REST API.

create extension if not exists pgcrypto;
create extension if not exists postgis;
create extension if not exists vector;

create table if not exists public.officers (
  officer_id text primary key,
  full_name text,
  role text not null default 'station_officer',
  station_id text,
  district text,
  phone text,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.officer_auth_users (
  user_id uuid primary key,
  officer_id text not null references public.officers(officer_id) on delete cascade,
  role text not null default 'station_officer',
  station_id text,
  district text,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index if not exists officer_auth_users_officer_idx on public.officer_auth_users (officer_id);
create index if not exists officer_auth_users_scope_idx on public.officer_auth_users (role, station_id, district);

create table if not exists public.retailers (
  vendor_code text primary key,
  vendor_name text,
  address text,
  district text,
  circle text,
  depot_code text,
  vendor_type text,
  status text,
  lat double precision,
  lng double precision,
  geom geometry(Point, 4326),
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists retailers_geom_idx on public.retailers using gist (geom);
create index if not exists retailers_district_idx on public.retailers (district);

create table if not exists public.station_master (
  station_id text primary key,
  station_name text,
  district text,
  circle text,
  lat double precision,
  lng double precision,
  geom geometry(Point, 4326),
  official_boundary_available boolean not null default false,
  boundary_source text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

alter table public.station_master add column if not exists circle text;
alter table public.station_master add column if not exists lat double precision;
alter table public.station_master add column if not exists lng double precision;
alter table public.station_master add column if not exists geom geometry(Point, 4326);
alter table public.station_master add column if not exists official_boundary_available boolean not null default false;
alter table public.station_master add column if not exists boundary_source text;
alter table public.station_master add column if not exists source_status text;
alter table public.station_master add column if not exists payload jsonb not null default '{}'::jsonb;

create index if not exists station_master_geom_idx on public.station_master using gist (geom);
create index if not exists station_master_district_idx on public.station_master (district);

create table if not exists public.risk_scores (
  vendor_code text primary key references public.retailers(vendor_code) on delete cascade,
  district text,
  risk_score numeric,
  risk_band text,
  is_anomaly boolean,
  recommended_action text,
  reason_codes jsonb not null default '[]'::jsonb,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists risk_scores_band_idx on public.risk_scores (risk_band);
create index if not exists risk_scores_score_idx on public.risk_scores (risk_score desc);

create table if not exists public.station_watchlist (
  station_id text primary key,
  station_name text,
  district text,
  lat double precision,
  lng double precision,
  geom geometry(Point, 4326),
  case_count integer,
  linked_offenders integer,
  linked_kingpins integer,
  top_crime_type text,
  station_risk_score numeric,
  risk_band text,
  official_boundary_available boolean not null default false,
  boundary_source text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

alter table public.station_watchlist add column if not exists lat double precision;
alter table public.station_watchlist add column if not exists lng double precision;
alter table public.station_watchlist add column if not exists geom geometry(Point, 4326);
alter table public.station_watchlist add column if not exists official_boundary_available boolean not null default false;
alter table public.station_watchlist add column if not exists boundary_source text;

create index if not exists station_watchlist_geom_idx on public.station_watchlist using gist (geom);

create table if not exists public.daily_alerts (
  alert_id text primary key,
  generated_date date,
  entity_type text,
  entity_id text,
  vendor_name text,
  district text,
  risk_score numeric,
  risk_band text,
  probable_activity text,
  route_id text,
  route_name text,
  linked_case_id text,
  linked_offender_id text,
  linked_kingpin_id text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists daily_alerts_date_score_idx on public.daily_alerts (generated_date desc, risk_score desc);

create table if not exists public.route_watchlist (
  route_id text primary key,
  route_name text,
  route_type text,
  from_area text,
  to_area text,
  case_count integer,
  linked_offenders integer,
  linked_kingpins integer,
  top_crime_type text,
  route_risk_score numeric,
  risk_band text,
  recommended_action text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.checkpost_watchlist (
  checkpost_name text primary key,
  case_count integer,
  top_crime_type text,
  linked_offenders integer,
  checkpost_score numeric,
  risk_band text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.storage_point_watchlist (
  storage_point_id text primary key,
  storage_type text,
  case_count integer,
  linked_offenders integer,
  linked_kingpins integer,
  storage_score numeric,
  risk_band text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.case_intelligence (
  case_id text primary key,
  case_date date,
  crime_type text,
  district text,
  station_id text,
  station_name text,
  vendor_code text,
  offender_id text,
  family_id text,
  kingpin_id text,
  vehicle_reg_no text,
  route_id text,
  route_name text,
  checkpost_name text,
  storage_point_id text,
  time_band text,
  lat double precision,
  lng double precision,
  geom geometry(Point, 4326),
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists case_intelligence_geom_idx on public.case_intelligence using gist (geom);
create index if not exists case_intelligence_district_idx on public.case_intelligence (district);
create index if not exists case_intelligence_offender_idx on public.case_intelligence (offender_id);

create or replace function public.set_point_geom()
returns trigger
language plpgsql
as $$
begin
  if new.lat is not null and new.lng is not null then
    new.geom := st_setsrid(st_makepoint(new.lng, new.lat), 4326);
  end if;
  return new;
end;
$$;

drop trigger if exists retailers_set_geom on public.retailers;
create trigger retailers_set_geom
before insert or update of lat, lng on public.retailers
for each row execute function public.set_point_geom();

drop trigger if exists station_master_set_geom on public.station_master;
create trigger station_master_set_geom
before insert or update of lat, lng on public.station_master
for each row execute function public.set_point_geom();

drop trigger if exists station_watchlist_set_geom on public.station_watchlist;
create trigger station_watchlist_set_geom
before insert or update of lat, lng on public.station_watchlist
for each row execute function public.set_point_geom();

drop trigger if exists case_intelligence_set_geom on public.case_intelligence;
create trigger case_intelligence_set_geom
before insert or update of lat, lng on public.case_intelligence
for each row execute function public.set_point_geom();

create table if not exists public.offender_profiles (
  offender_id text primary key,
  offender_name text,
  nic_id text,
  family_id text,
  kingpin_id text,
  repeat_score numeric,
  risk_band text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.kingpin_profiles (
  kingpin_id text primary key,
  linked_offenders integer,
  linked_cases integer,
  centrality_score numeric,
  risk_band text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.entity_links (
  link_id text primary key,
  source_type text,
  source_id text,
  target_type text,
  target_id text,
  link_type text,
  weight numeric,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists entity_links_source_idx on public.entity_links (source_type, source_id);
create index if not exists entity_links_target_idx on public.entity_links (target_type, target_id);

create table if not exists public.product_compliance (
  product_id text primary key,
  product_code text,
  brand_code text,
  brand_name text,
  size_ml integer,
  approval_status text,
  product_risk_score numeric,
  risk_band text,
  recommended_action text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create index if not exists product_compliance_brand_idx on public.product_compliance using gin (to_tsvector('simple', coalesce(brand_name, '')));

create table if not exists public.label_master_exceptions (
  exception_id text primary key,
  application_no text,
  brand_name text,
  label_type text,
  exception_type text,
  source_status text,
  payload jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

create table if not exists public.raid_feedback (
  id uuid primary key default gen_random_uuid(),
  timestamp timestamptz not null default now(),
  alert_id text,
  officer_id text,
  action_taken text,
  outcome text,
  notes text,
  payload jsonb not null default '{}'::jsonb
);

create table if not exists public.live_enforcement_events (
  event_id text primary key,
  received_at timestamptz not null default now(),
  event_time timestamptz,
  event_type text,
  case_id text,
  crime_type text,
  district text,
  station_id text,
  vendor_code text,
  offender_id text,
  vehicle_reg_no text,
  route_id text,
  checkpost_name text,
  storage_point_id text,
  lat double precision,
  lng double precision,
  geom geometry(Point, 4326),
  source_system text,
  source_status text,
  payload jsonb not null default '{}'::jsonb
);

create index if not exists live_events_time_idx on public.live_enforcement_events (received_at desc);
create index if not exists live_events_geom_idx on public.live_enforcement_events using gist (geom);

drop trigger if exists live_enforcement_events_set_geom on public.live_enforcement_events;
create trigger live_enforcement_events_set_geom
before insert or update of lat, lng on public.live_enforcement_events
for each row execute function public.set_point_geom();

create table if not exists public.audit_log (
  id uuid primary key default gen_random_uuid(),
  timestamp timestamptz not null default now(),
  actor text not null default 'system',
  action text not null,
  entity_type text,
  entity_id text,
  details jsonb not null default '{}'::jsonb
);

create table if not exists public.chat_sessions (
  session_id uuid primary key default gen_random_uuid(),
  officer_id text,
  title text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.chat_messages (
  message_id uuid primary key default gen_random_uuid(),
  session_id uuid references public.chat_sessions(session_id) on delete cascade,
  officer_id text,
  role text not null check (role in ('user', 'assistant', 'system')),
  content text not null,
  cards jsonb not null default '[]'::jsonb,
  sources jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.knowledge_documents (
  document_id uuid primary key default gen_random_uuid(),
  title text not null,
  source_type text,
  source_uri text,
  content text,
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table if not exists public.knowledge_chunks (
  chunk_id uuid primary key default gen_random_uuid(),
  document_id uuid references public.knowledge_documents(document_id) on delete cascade,
  chunk_text text not null,
  embedding vector(1536),
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists knowledge_chunks_embedding_idx on public.knowledge_chunks using ivfflat (embedding vector_cosine_ops) with (lists = 100);

create or replace view public.vw_today_high_risk_locations as
select
  station_name as location,
  'Excise station zone'::text as location_type,
  district,
  station_risk_score as risk_score,
  risk_band,
  top_crime_type as probable_activity,
  case_count,
  linked_offenders,
  source_status
from public.station_watchlist
order by station_risk_score desc
limit 10;

create or replace view public.vw_urgent_shops as
select
  rs.vendor_code,
  r.vendor_name,
  rs.district,
  r.circle,
  rs.risk_score,
  rs.risk_band,
  rs.recommended_action,
  rs.reason_codes,
  rs.payload,
  rs.updated_at
from public.risk_scores rs
left join public.retailers r on r.vendor_code = rs.vendor_code
where rs.risk_band in ('Critical', 'High')
order by rs.risk_score desc
limit 5;

create or replace view public.vw_route_warnings as
select
  route_id,
  route_name,
  route_risk_score as risk_score,
  risk_band,
  top_crime_type as probable_activity,
  recommended_action,
  source_status
from public.route_watchlist
order by route_risk_score desc
limit 5;

alter table public.officers enable row level security;
alter table public.officer_auth_users enable row level security;
alter table public.retailers enable row level security;
alter table public.risk_scores enable row level security;
alter table public.station_master enable row level security;
alter table public.station_watchlist enable row level security;
alter table public.daily_alerts enable row level security;
alter table public.route_watchlist enable row level security;
alter table public.checkpost_watchlist enable row level security;
alter table public.storage_point_watchlist enable row level security;
alter table public.case_intelligence enable row level security;
alter table public.offender_profiles enable row level security;
alter table public.kingpin_profiles enable row level security;
alter table public.entity_links enable row level security;
alter table public.product_compliance enable row level security;
alter table public.label_master_exceptions enable row level security;
alter table public.raid_feedback enable row level security;
alter table public.live_enforcement_events enable row level security;
alter table public.audit_log enable row level security;
alter table public.chat_sessions enable row level security;
alter table public.chat_messages enable row level security;
alter table public.knowledge_documents enable row level security;
alter table public.knowledge_chunks enable row level security;

create or replace function public.current_officer_role()
returns text
language sql
stable
security definer
set search_path = public
as $$
  select coalesce(au.role, o.role)
  from public.officer_auth_users au
  join public.officers o on o.officer_id = au.officer_id
  where au.user_id = auth.uid()
    and au.active = true
    and o.active = true
  limit 1
$$;

create or replace function public.current_officer_station()
returns text
language sql
stable
security definer
set search_path = public
as $$
  select coalesce(au.station_id, o.station_id)
  from public.officer_auth_users au
  join public.officers o on o.officer_id = au.officer_id
  where au.user_id = auth.uid()
    and au.active = true
    and o.active = true
  limit 1
$$;

create or replace function public.current_officer_district()
returns text
language sql
stable
security definer
set search_path = public
as $$
  select coalesce(au.district, o.district)
  from public.officer_auth_users au
  join public.officers o on o.officer_id = au.officer_id
  where au.user_id = auth.uid()
    and au.active = true
    and o.active = true
  limit 1
$$;

create or replace function public.current_officer_id()
returns text
language sql
stable
security definer
set search_path = public
as $$
  select au.officer_id
  from public.officer_auth_users au
  join public.officers o on o.officer_id = au.officer_id
  where au.user_id = auth.uid()
    and au.active = true
    and o.active = true
  limit 1
$$;

create or replace function public.is_active_officer()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.officer_auth_users au
    join public.officers o on o.officer_id = au.officer_id
    where au.user_id = auth.uid()
      and au.active = true
      and o.active = true
  )
$$;

create or replace function public.can_read_district(row_district text)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select public.current_officer_role() in ('admin', 'state_analyst')
    or row_district is null
    or row_district = public.current_officer_district()
$$;

create or replace function public.can_read_station(row_station_id text, row_district text)
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select public.current_officer_role() in ('admin', 'state_analyst', 'district_supervisor')
    and public.can_read_district(row_district)
    or row_station_id is null
    or row_station_id = public.current_officer_station()
$$;

-- Drop permissive hackathon policies if this schema is reapplied.
drop policy if exists demo_read_retailers on public.retailers;
drop policy if exists demo_read_risk_scores on public.risk_scores;
drop policy if exists demo_read_station_master on public.station_master;
drop policy if exists demo_read_station_watchlist on public.station_watchlist;
drop policy if exists demo_read_daily_alerts on public.daily_alerts;
drop policy if exists demo_read_route_watchlist on public.route_watchlist;
drop policy if exists demo_read_checkpost_watchlist on public.checkpost_watchlist;
drop policy if exists demo_read_storage_point_watchlist on public.storage_point_watchlist;
drop policy if exists demo_read_case_intelligence on public.case_intelligence;
drop policy if exists demo_read_offender_profiles on public.offender_profiles;
drop policy if exists demo_read_kingpin_profiles on public.kingpin_profiles;
drop policy if exists demo_read_entity_links on public.entity_links;
drop policy if exists demo_read_product_compliance on public.product_compliance;
drop policy if exists demo_read_label_master_exceptions on public.label_master_exceptions;
drop policy if exists demo_insert_raid_feedback on public.raid_feedback;
drop policy if exists demo_insert_chat_sessions on public.chat_sessions;
drop policy if exists demo_read_chat_sessions on public.chat_sessions;
drop policy if exists demo_insert_chat_messages on public.chat_messages;
drop policy if exists demo_read_chat_messages on public.chat_messages;

drop policy if exists officers_read_scope on public.officers;
drop policy if exists officer_auth_self_read on public.officer_auth_users;
drop policy if exists station_master_read_scope on public.station_master;
drop policy if exists retailers_read_scope on public.retailers;
drop policy if exists risk_scores_read_scope on public.risk_scores;
drop policy if exists station_watchlist_read_scope on public.station_watchlist;
drop policy if exists daily_alerts_read_scope on public.daily_alerts;
drop policy if exists route_watchlist_read_active on public.route_watchlist;
drop policy if exists checkpost_watchlist_read_active on public.checkpost_watchlist;
drop policy if exists storage_point_watchlist_read_active on public.storage_point_watchlist;
drop policy if exists case_intelligence_read_scope on public.case_intelligence;
drop policy if exists offender_profiles_read_active on public.offender_profiles;
drop policy if exists kingpin_profiles_read_active on public.kingpin_profiles;
drop policy if exists entity_links_read_active on public.entity_links;
drop policy if exists product_compliance_read_active on public.product_compliance;
drop policy if exists label_master_exceptions_read_active on public.label_master_exceptions;
drop policy if exists raid_feedback_insert_scope on public.raid_feedback;
drop policy if exists live_events_read_scope on public.live_enforcement_events;
drop policy if exists live_events_insert_active on public.live_enforcement_events;
drop policy if exists chat_sessions_read_scope on public.chat_sessions;
drop policy if exists chat_sessions_insert_scope on public.chat_sessions;
drop policy if exists chat_messages_read_scope on public.chat_messages;
drop policy if exists chat_messages_insert_scope on public.chat_messages;
drop policy if exists knowledge_documents_read_active on public.knowledge_documents;
drop policy if exists knowledge_chunks_read_active on public.knowledge_chunks;
drop policy if exists audit_log_read_admin on public.audit_log;

create policy officers_read_scope on public.officers
for select using (
  public.current_officer_role() in ('admin', 'state_analyst')
  or officer_id = public.current_officer_id()
  or district = public.current_officer_district()
);

create policy officer_auth_self_read on public.officer_auth_users
for select using (user_id = auth.uid() or public.current_officer_role() = 'admin');

create policy station_master_read_scope on public.station_master
for select using (public.is_active_officer() and public.can_read_station(station_id, district));

create policy retailers_read_scope on public.retailers
for select using (public.is_active_officer() and public.can_read_district(district));

create policy risk_scores_read_scope on public.risk_scores
for select using (public.is_active_officer() and public.can_read_district(district));

create policy station_watchlist_read_scope on public.station_watchlist
for select using (public.is_active_officer() and public.can_read_station(station_id, district));

create policy daily_alerts_read_scope on public.daily_alerts
for select using (public.is_active_officer() and public.can_read_district(district));

create policy route_watchlist_read_active on public.route_watchlist
for select using (public.is_active_officer());

create policy checkpost_watchlist_read_active on public.checkpost_watchlist
for select using (public.is_active_officer());

create policy storage_point_watchlist_read_active on public.storage_point_watchlist
for select using (public.is_active_officer());

create policy case_intelligence_read_scope on public.case_intelligence
for select using (public.is_active_officer() and public.can_read_station(station_id, district));

create policy offender_profiles_read_active on public.offender_profiles
for select using (public.is_active_officer());

create policy kingpin_profiles_read_active on public.kingpin_profiles
for select using (public.is_active_officer());

create policy entity_links_read_active on public.entity_links
for select using (public.is_active_officer());

create policy product_compliance_read_active on public.product_compliance
for select using (public.is_active_officer());

create policy label_master_exceptions_read_active on public.label_master_exceptions
for select using (public.is_active_officer());

create policy raid_feedback_insert_scope on public.raid_feedback
for insert with check (
  public.is_active_officer()
  and (officer_id is null or officer_id = public.current_officer_id() or public.current_officer_role() = 'admin')
);

create policy live_events_read_scope on public.live_enforcement_events
for select using (public.is_active_officer() and public.can_read_station(station_id, district));

create policy live_events_insert_active on public.live_enforcement_events
for insert with check (public.is_active_officer() or auth.role() = 'service_role');

create policy chat_sessions_read_scope on public.chat_sessions
for select using (
  public.current_officer_role() in ('admin', 'state_analyst')
  or officer_id = public.current_officer_id()
);

create policy chat_sessions_insert_scope on public.chat_sessions
for insert with check (
  public.is_active_officer()
  and (officer_id is null or officer_id = public.current_officer_id())
);

create policy chat_messages_read_scope on public.chat_messages
for select using (
  public.current_officer_role() in ('admin', 'state_analyst')
  or officer_id = public.current_officer_id()
);

create policy chat_messages_insert_scope on public.chat_messages
for insert with check (
  public.is_active_officer()
  and (officer_id is null or officer_id = public.current_officer_id())
);

create policy knowledge_documents_read_active on public.knowledge_documents
for select using (public.is_active_officer());

create policy knowledge_chunks_read_active on public.knowledge_chunks
for select using (public.is_active_officer());

create policy audit_log_read_admin on public.audit_log
for select using (public.current_officer_role() in ('admin', 'state_analyst'));
