alter table public.operational_events
  add column if not exists planning_date date,
  add column if not exists deadline date;

create table if not exists public.operational_schedule_inputs (
  shipment_id uuid primary key references public.shipments(id) on delete cascade,
  planning_date date not null,
  deadline date not null,
  holidays date[] not null default '{}',
  updated_at timestamptz not null default now()
);

alter table public.operational_schedule_inputs enable row level security;
