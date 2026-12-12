create table if not exists public.operational_records (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  external_id text not null,
  record_type text not null check (record_type in ('supplier','material','bom','procurement','production','inspection','certificate','packing','transport','vessel','port_milestone','cutoff','shipment')),
  name text not null,
  duration_days integer check (duration_days is null or duration_days >= 0),
  depends_on text[] not null default '{}',
  planned_start date, planned_finish date, due_date date,
  actual_start date, actual_finish date,
  status text not null default 'planned' check (status in ('planned','actual')),
  provenance text not null check (provenance in ('VERIFIED','USER_INPUT','TYPICAL','UNVERIFIABLE')),
  source text not null,
  metadata jsonb not null default '{}',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (shipment_id, external_id)
);
create table if not exists public.operational_dependencies (
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  source_external_id text not null, target_external_id text not null,
  relationship text not null default 'prerequisite',
  primary key (shipment_id, source_external_id, target_external_id, relationship)
);
create table if not exists public.operational_impact_reports (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  report_json jsonb not null,
  confirmed_at timestamptz not null default now()
);
create index if not exists operational_records_shipment_idx on public.operational_records(shipment_id);
create index if not exists operational_reports_shipment_idx on public.operational_impact_reports(shipment_id, confirmed_at desc);
alter table public.operational_records enable row level security;
alter table public.operational_dependencies enable row level security;
alter table public.operational_impact_reports enable row level security;
