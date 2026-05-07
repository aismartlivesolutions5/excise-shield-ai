# Supabase Setup

1. Open the Supabase project SQL Editor.
2. Run `supabase/schema.sql`. Re-run it after pulling changes; it now adds station master, live event ingestion, and officer Auth/RLS mapping tables.
3. Set backend environment variables:

```powershell
$env:SUPABASE_URL="https://your-project.supabase.co"
$env:SUPABASE_SERVICE_ROLE_KEY="backend-service-role-key"
$env:SUPABASE_ANON_KEY="anon-public-key"
```

4. Load generated intelligence data:

```powershell
python scripts\score_daily.py
python scripts\supabase_sync.py
```

5. To make FastAPI read from Supabase instead of local CSV/JSON files:

```powershell
$env:DATABASE_BACKEND="supabase"
python -m uvicorn backend.app.main:app --reload --port 8000
```

The service-role key must only be used by the backend or sync script. Do not put it in React or mobile client code.

## Officer Auth Mapping

For production-style RLS, create Supabase Auth users and map them to officers:

```sql
insert into public.officers (officer_id, full_name, role, station_id, district)
values ('OFFICER-001', 'Station Officer', 'station_officer', 'AP-ES-001', 'Alluri Sitharama Raju')
on conflict (officer_id) do update
set role = excluded.role, station_id = excluded.station_id, district = excluded.district;

insert into public.officer_auth_users (user_id, officer_id, role, station_id, district)
values ('00000000-0000-0000-0000-000000000000', 'OFFICER-001', 'station_officer', 'AP-ES-001', 'Alluri Sitharama Raju');
```

Replace the UUID with the real `auth.users.id`. The service-role sync bypasses RLS; client-side reads require this mapping.
