from datetime import date
from decimal import Decimal

from app.models import IncentiveSchedule, RegulatorySource, StatutoryRule


REGULATORY_SOURCES = [
    RegulatorySource(
        id="dgft",
        authority="Directorate General of Foreign Trade",
        base_url="https://www.dgft.gov.in/",
        official_hosts=["dgft.gov.in", "www.dgft.gov.in", "content.dgft.gov.in"],
        source_types=["notifications", "foreign-trade-policy", "incentive-schedules"],
    ),
    RegulatorySource(
        id="cbic",
        authority="Central Board of Indirect Taxes and Customs",
        base_url="https://www.cbic.gov.in/",
        official_hosts=["cbic.gov.in", "www.cbic.gov.in"],
        source_types=["customs-notifications", "tariff", "drawback"],
    ),
    RegulatorySource(
        id="rbi",
        authority="Reserve Bank of India",
        base_url="https://www.rbi.org.in/",
        official_hosts=["rbi.org.in", "www.rbi.org.in"],
        source_types=["circulars", "notifications", "foreign-exchange"],
    ),
    RegulatorySource(
        id="icegate",
        authority="Indian Customs Electronic Gateway",
        base_url="https://www.icegate.gov.in/",
        official_hosts=["icegate.gov.in", "www.icegate.gov.in"],
        source_types=["customs-procedures"],
    ),
    RegulatorySource(
        id="apeda",
        authority="Agricultural and Processed Food Products Export Development Authority",
        base_url="https://apeda.gov.in/",
        official_hosts=["apeda.gov.in", "www.apeda.gov.in"],
        source_types=["product-requirements", "export-guidance"],
    ),
    RegulatorySource(
        id="mpeda",
        authority="Marine Products Export Development Authority",
        base_url="https://mpeda.gov.in/",
        official_hosts=["mpeda.gov.in", "www.mpeda.gov.in"],
        source_types=["seafood-export-guidance"],
    ),
]

INITIAL_RODTEP_CONTINUATION_RULE = StatutoryRule(
    id="dgft-rodtep-continuation-41-2026-27",
    rule_family_id="dgft-rodtep-continuation",
    version_number=1,
    rule_name="RoDTEP continuation through 31 December 2026",
    jurisdiction="India",
    publication_date=date(2026, 9, 30),
    effective_from=None,
    effective_to=date(2026, 12, 31),
    source_url="https://content.dgft.gov.in/Website/dgftprod/be0b7ef2-e1e3-48a1-adc8-529ba4de48c5/RODTEP%20NOTIFICATION.pdf",
    notification_reference="DGFT Notification No. 41/2026-27 dated 30.09.2026",
    verified_on=date(2026, 12, 12),
    requirement="The RoDTEP scheme is stated to continue through 31 December 2026.",
    conditions=[
        "The notification says existing Appendix 4R/4RE rates and value caps continue unchanged.",
        "The effective-from interpretation is unresolved and requires human legal review.",
    ],
    source_excerpt=(
        "The Remission of Duties and Taxes on Exported Products (RoDTEP) Scheme "
        "shall continue up to 31st December 2026."
    ),
    source_status="verified",
    review_status="proposed",
)

INITIAL_RODTEP_SCHEDULE = IncentiveSchedule(
    id="dgft-appendix-4r-03061610-2024",
    scheme="RoDTEP",
    hs_code_scope=["03061610"],
    destination_scope=[],
    eligible_export_types=["DTA"],
    effective_from=date(2024, 10, 10),
    effective_to=date(2026, 12, 31),
    publication_date=date(2024, 9, 30),
    notification_reference="DGFT Notification No. 32 dated 30.09.2024; continued by DGFT Notification No. 41/2026-27",
    source_url="https://content.dgft.gov.in/Website/Appendix+4R+wef+10th+October+2024.pdf",
    supporting_source_urls=[
        "https://www.dgft.gov.in/CP/?opt=rodtep",
        "https://content.dgft.gov.in/Website/dgftprod/be0b7ef2-e1e3-48a1-adc8-529ba4de48c5/RODTEP%20NOTIFICATION.pdf",
        "https://content.dgft.gov.in/Website/dgftprod/a56241f4-bcf6-4bc4-99c1-70051f7c19eb/Changes%20in%20Tariff%20Items%20under%20RoDTEP%20Schedule%204R%20and%204RE%20consequent%20to%20the%20amendment%20of%20the%20First%20Schedule%20to%20the%20Customs%20Tariff%20Act.pdf",
        "https://content.dgft.gov.in/Changes+to+be+made+in+Appendix+4R+and+Appendix+4RE.pdf",
    ],
    source_excerpt="03061610  Accelerated Freeze Dried  Kg  2.2%  69",
    unit="kg",
    currency="INR",
    rate_percent=Decimal("2.2"),
    cap_per_unit=Decimal("69"),
    verified_on=date(2026, 12, 12),
    source_status="verified",
    review_status="proposed",
    reviewer_note=(
        "The DGFT Appendix 4R row and the 2026 continuation notice were checked "
        "against primary-source PDFs. The schedule remains proposed pending "
        "independent human approval; no destination-specific rate is stated."
    ),
)


def regulatory_sources() -> list[RegulatorySource]:
    return [source.model_copy(deep=True) for source in REGULATORY_SOURCES]


def initial_incentive_schedules() -> list[IncentiveSchedule]:
    return [INITIAL_RODTEP_SCHEDULE.model_copy(deep=True)]


def initial_tithi_rules() -> list[StatutoryRule]:
    return [INITIAL_RODTEP_CONTINUATION_RULE.model_copy(deep=True)]
