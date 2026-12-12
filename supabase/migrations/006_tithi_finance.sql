alter table public.statutory_rules
  add column if not exists rule_family_id text,
  add column if not exists version_number integer not null default 1,
  add column if not exists previous_version_id text references public.statutory_rules(id),
  add column if not exists supersedes_rule_id text references public.statutory_rules(id),
  add column if not exists publication_date date,
  add column if not exists review_status text not null default 'approved',
  add column if not exists reviewer_id text,
  add column if not exists conditions jsonb not null default '[]'::jsonb;

alter table public.statutory_rules
  alter column effective_from drop not null;

update public.statutory_rules
set rule_family_id = id
where rule_family_id is null;

alter table public.statutory_rules
  alter column rule_family_id set not null;

alter table public.statutory_rules
  add constraint statutory_rules_review_status_check
  check (review_status in ('proposed', 'approved', 'rejected', 'needs_review'));

alter table public.statutory_rules
  drop constraint if exists statutory_rules_source_status_check;
alter table public.statutory_rules
  add constraint statutory_rules_source_status_check
  check (source_status in ('unverified', 'verified', 'disputed', 'stale'));

create index if not exists statutory_rules_family_version_idx
  on public.statutory_rules (rule_family_id, version_number);
create index if not exists statutory_rules_notification_idx
  on public.statutory_rules (notification_reference);

create table if not exists public.regulatory_sources (
  id text primary key,
  source_json jsonb not null
);

create table if not exists public.incentive_schedules (
  id text primary key,
  scheme text not null,
  schedule_json jsonb not null
);

create index if not exists incentive_schedules_scheme_idx
  on public.incentive_schedules (scheme);

alter table public.regulatory_sources enable row level security;
alter table public.incentive_schedules enable row level security;

insert into public.regulatory_sources (id, source_json) values
  ('dgft', '{"id":"dgft","authority":"Directorate General of Foreign Trade","base_url":"https://www.dgft.gov.in/","official_hosts":["dgft.gov.in","www.dgft.gov.in","content.dgft.gov.in"],"source_types":["notifications","foreign-trade-policy","incentive-schedules"]}'),
  ('cbic', '{"id":"cbic","authority":"Central Board of Indirect Taxes and Customs","base_url":"https://www.cbic.gov.in/","official_hosts":["cbic.gov.in","www.cbic.gov.in"],"source_types":["customs-notifications","tariff","drawback"]}'),
  ('rbi', '{"id":"rbi","authority":"Reserve Bank of India","base_url":"https://www.rbi.org.in/","official_hosts":["rbi.org.in","www.rbi.org.in"],"source_types":["circulars","notifications","foreign-exchange"]}'),
  ('icegate', '{"id":"icegate","authority":"Indian Customs Electronic Gateway","base_url":"https://www.icegate.gov.in/","official_hosts":["icegate.gov.in","www.icegate.gov.in"],"source_types":["customs-procedures"]}'),
  ('apeda', '{"id":"apeda","authority":"Agricultural and Processed Food Products Export Development Authority","base_url":"https://apeda.gov.in/","official_hosts":["apeda.gov.in","www.apeda.gov.in"],"source_types":["product-requirements","export-guidance"]}'),
  ('mpeda', '{"id":"mpeda","authority":"Marine Products Export Development Authority","base_url":"https://mpeda.gov.in/","official_hosts":["mpeda.gov.in","www.mpeda.gov.in"],"source_types":["seafood-export-guidance"]}')
on conflict (id) do nothing;

insert into public.statutory_rules (
  id,
  rule_name,
  jurisdiction,
  rule_family_id,
  version_number,
  hs_code_scope,
  destination_scope,
  publication_date,
  effective_from,
  effective_to,
  source_url,
  notification_reference,
  verified_on,
  rule_definition,
  source_status,
  review_status,
  reviewer_id,
  conditions
) values (
  'dgft-rodtep-continuation-41-2026-27',
  'RoDTEP continuation through 31 December 2026',
  'India',
  'dgft-rodtep-continuation',
  1,
  '[]'::jsonb,
  '[]'::jsonb,
  '2026-09-30',
  null,
  '2026-12-31',
  'https://content.dgft.gov.in/Website/dgftprod/be0b7ef2-e1e3-48a1-adc8-529ba4de48c5/RODTEP%20NOTIFICATION.pdf',
  'DGFT Notification No. 41/2026-27 dated 30.09.2026',
  '2026-12-12',
  '{
    "id":"dgft-rodtep-continuation-41-2026-27",
    "rule_family_id":"dgft-rodtep-continuation",
    "version_number":1,
    "previous_version_id":null,
    "supersedes_rule_id":null,
    "rule_name":"RoDTEP continuation through 31 December 2026",
    "jurisdiction":"India",
    "hs_code_scope":[],
    "destination_scope":[],
    "publication_date":"2026-09-30",
    "effective_from":null,
    "effective_to":"2026-12-31",
    "source_url":"https://content.dgft.gov.in/Website/dgftprod/be0b7ef2-e1e3-48a1-adc8-529ba4de48c5/RODTEP%20NOTIFICATION.pdf",
    "notification_reference":"DGFT Notification No. 41/2026-27 dated 30.09.2026",
    "verified_on":"2026-12-12",
    "requirement":"The RoDTEP scheme is stated to continue through 31 December 2026.",
    "conditions":[
      "The notification says existing Appendix 4R/4RE rates and value caps continue unchanged.",
      "The effective-from interpretation is unresolved and requires human legal review."
    ],
    "source_excerpt":"The Remission of Duties and Taxes on Exported Products (RoDTEP) Scheme shall continue up to 31st December 2026.",
    "evidence_required":[],
    "severity":"warning",
    "source_status":"verified",
    "review_status":"proposed",
    "reviewer_id":null,
    "reviewer_note":null
  }'::jsonb,
  'verified',
  'proposed',
  null,
  '[
    "The notification says existing Appendix 4R/4RE rates and value caps continue unchanged.",
    "The effective-from interpretation is unresolved and requires human legal review."
  ]'::jsonb
)
on conflict (id) do nothing;

insert into public.incentive_schedules (
  id,
  scheme,
  schedule_json
) values (
  'dgft-appendix-4r-03061610-2024',
  'RoDTEP',
  '{
    "id":"dgft-appendix-4r-03061610-2024",
    "scheme":"RoDTEP",
    "hs_code_scope":["03061610"],
    "destination_scope":[],
    "eligible_export_types":["DTA"],
    "effective_from":"2024-10-10",
    "effective_to":"2026-12-31",
    "publication_date":"2024-09-30",
    "notification_reference":"DGFT Notification No. 32 dated 30.09.2024; continued by DGFT Notification No. 41/2026-27",
    "source_url":"https://content.dgft.gov.in/Website/Appendix+4R+wef+10th+October+2024.pdf",
    "supporting_source_urls":[
      "https://www.dgft.gov.in/CP/?opt=rodtep",
      "https://content.dgft.gov.in/Website/dgftprod/be0b7ef2-e1e3-48a1-adc8-529ba4de48c5/RODTEP%20NOTIFICATION.pdf",
      "https://content.dgft.gov.in/Website/dgftprod/a56241f4-bcf6-4bc4-99c1-70051f7c19eb/Changes%20in%20Tariff%20Items%20under%20RoDTEP%20Schedule%204R%20and%204RE%20consequent%20to%20the%20amendment%20of%20the%20First%20Schedule%20to%20the%20Customs%20Tariff%20Act.pdf",
      "https://content.dgft.gov.in/Changes+to+be+made+in+Appendix+4R+and+Appendix+4RE.pdf"
    ],
    "source_excerpt":"03061610 Accelerated Freeze Dried Kg 2.2% 69",
    "unit":"kg",
    "currency":"INR",
    "rate_percent":"2.2",
    "cap_per_unit":"69",
    "exclusions":[],
    "excluded_schemes":[],
    "stackable_with":[],
    "verified_on":"2026-12-12",
    "source_status":"verified",
    "review_status":"proposed",
    "reviewer_id":null,
    "reviewer_note":"Primary-source extraction verified; legal activation awaits independent human review. Appendix 4R does not state a destination-specific rate."
  }'::jsonb
)
on conflict (id) do nothing;
