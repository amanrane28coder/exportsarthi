create table if not exists public.amendments (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  amendment_json jsonb not null
);

create table if not exists public.feasibility_plans (
  shipment_id uuid primary key references public.shipments(id) on delete cascade,
  plan_json jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists public.evaluations (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  evaluation_json jsonb not null,
  evaluated_at timestamptz not null
);

create table if not exists public.audit_events (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid references public.shipments(id) on delete cascade,
  event_type text not null,
  previous_value jsonb,
  new_value jsonb,
  actor text not null,
  occurred_at timestamptz not null default now()
);

create index if not exists documents_shipment_uploaded_idx
  on public.documents (shipment_id, uploaded_at);
create index if not exists extracted_facts_shipment_idx
  on public.extracted_facts (shipment_id);
create index if not exists obligations_shipment_idx
  on public.obligations (shipment_id);
create index if not exists amendments_shipment_idx
  on public.amendments (shipment_id);
create index if not exists evaluations_shipment_time_idx
  on public.evaluations (shipment_id, evaluated_at desc);
create index if not exists exposures_shipment_idx
  on public.financial_exposures (shipment_id);
create index if not exists audit_events_shipment_time_idx
  on public.audit_events (shipment_id, occurred_at desc);

alter table public.amendments enable row level security;
alter table public.feasibility_plans enable row level security;
alter table public.evaluations enable row level security;
alter table public.audit_events enable row level security;

create or replace function public.reject_audit_event_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'audit_events is append-only';
end;
$$;

drop trigger if exists audit_events_append_only on public.audit_events;
create trigger audit_events_append_only
before update or delete on public.audit_events
for each row execute function public.reject_audit_event_mutation();
