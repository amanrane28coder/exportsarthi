create table if not exists public.vachan_processing_records (
  document_id uuid primary key references public.documents(id) on delete cascade,
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  content_sha256 char(64) not null,
  processing_status text not null check (
    processing_status in (
      'uploaded',
      'processing',
      'extracted',
      'needs_review',
      'unsupported_format',
      'failed'
    )
  ),
  parser_version text not null,
  attempt_count integer not null default 0 check (attempt_count >= 0),
  full_text text not null default '',
  source_segments jsonb not null default '[]'::jsonb,
  extraction_json jsonb,
  error_detail text,
  storage_reference text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (shipment_id, content_sha256)
);

create table if not exists public.vachan_document_versions (
  document_id uuid primary key references public.documents(id) on delete cascade,
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  document_type text not null,
  predecessor_document_id uuid references public.documents(id) on delete set null,
  attachment_of_document_id uuid references public.documents(id) on delete set null,
  sender text,
  attachment_names jsonb not null default '[]'::jsonb,
  received_at timestamptz not null,
  received_at_source text not null check (
    received_at_source in ('user_input', 'email_header', 'upload_time')
  ),
  message_id text,
  subject text,
  relationship_status text not null check (
    relationship_status in ('explicit', 'inferred', 'unlinked')
  ),
  created_at timestamptz not null default now(),
  check (predecessor_document_id is null or predecessor_document_id <> document_id),
  check (attachment_of_document_id is null or attachment_of_document_id <> document_id)
);

create table if not exists public.vachan_amendment_decisions (
  id uuid primary key default gen_random_uuid(),
  shipment_id uuid not null references public.shipments(id) on delete cascade,
  amendment_id uuid not null references public.amendments(id) on delete cascade,
  decision text not null check (
    decision in ('confirm_supersession', 'reject_supersession', 'needs_review')
  ),
  reviewer_note text,
  actor text not null,
  decided_at timestamptz not null default now()
);

create index if not exists vachan_versions_shipment_received_idx
  on public.vachan_document_versions (shipment_id, received_at, created_at);
create index if not exists vachan_amendment_decisions_history_idx
  on public.vachan_amendment_decisions (shipment_id, decided_at);

alter table public.vachan_processing_records enable row level security;
alter table public.vachan_document_versions enable row level security;
alter table public.vachan_amendment_decisions enable row level security;

create or replace function public.reject_vachan_amendment_decision_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'vachan_amendment_decisions is append-only';
end;
$$;

drop trigger if exists vachan_amendment_decisions_append_only
  on public.vachan_amendment_decisions;
create trigger vachan_amendment_decisions_append_only
before update or delete on public.vachan_amendment_decisions
for each row execute function public.reject_vachan_amendment_decision_mutation();
