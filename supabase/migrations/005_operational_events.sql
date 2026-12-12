create table if not exists public.operational_events (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  record_external_id text not null,
  record_type text not null default '',
  event_type text not null,
  shift_days integer,
  old_values jsonb not null default '{}',
  new_values jsonb not null default '{}',
  source text not null,
  provenance text not null check (provenance in ('VERIFIED','USER_INPUT','TYPICAL','UNVERIFIABLE')),
  evidence text not null default '',
  source_timestamp timestamptz,
  status text not null default 'PENDING' check (status in ('PENDING','CONFIRMED','REJECTED')),
  received_at timestamptz not null default now(),
  decided_at timestamptz,
  impact_report_id uuid
);
create index if not exists operational_events_shipment_idx on public.operational_events(shipment_id, status, received_at desc);
alter table public.operational_events enable row level security;
