create extension if not exists pgcrypto;

create table if not exists public.shipments (
  id uuid primary key default gen_random_uuid(),
  shipment_reference text unique,
  canonical_json jsonb not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  document_type text not null,
  filename text not null,
  mime_type text,
  storage_reference text,
  processing_status text not null,
  uploaded_at timestamptz not null default now()
);

create table if not exists public.source_references (
  id uuid primary key default gen_random_uuid(),
  document_id uuid not null references public.documents(id) on delete cascade,
  page_number integer,
  start_character integer,
  end_character integer,
  quoted_text text not null,
  normalized_bbox jsonb
);

create table if not exists public.extracted_facts (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  document_id uuid references public.documents(id) on delete set null,
  fact_json jsonb not null
);

create table if not exists public.obligations (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  obligation_json jsonb not null
);

alter table public.shipments enable row level security;
alter table public.documents enable row level security;
alter table public.source_references enable row level security;
alter table public.extracted_facts enable row level security;
alter table public.obligations enable row level security;
