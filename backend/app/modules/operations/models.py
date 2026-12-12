from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID, uuid4
from pydantic import BaseModel, ConfigDict, Field

RecordType = Literal["supplier","material","bom","procurement","production","inspection","certificate","packing","transport","vessel","port_milestone","cutoff","shipment"]
Provenance = Literal["VERIFIED","USER_INPUT","TYPICAL","UNVERIFIABLE"]

class OperationalRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: str = Field(min_length=1)
    record_type: RecordType
    name: str = Field(min_length=1)
    duration_days: int | None = Field(default=None, ge=0)
    depends_on: list[str] = Field(default_factory=list)
    planned_start: date | None = None
    planned_finish: date | None = None
    due_date: date | None = None
    actual_start: date | None = None
    actual_finish: date | None = None
    status: Literal["planned","actual"] = "planned"
    provenance: Provenance = "USER_INPUT"
    source: str = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

class OperationalRecord(OperationalRecordCreate):
    id: UUID = Field(default_factory=uuid4)
    shipment_id: UUID
    created_at: datetime
    updated_at: datetime

class ScheduleRequest(BaseModel):
    planning_date: date
    deadline: date
    holidays: list[date] = Field(default_factory=list)

class SimulateRequest(ScheduleRequest):
    record_external_id: str
    shift_days: int

class CsvImportRequest(BaseModel):
    csv_text: str = Field(min_length=1)
    source: str = Field(min_length=1)

class OperationalEventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_external_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    shift_days: int | None = None
    new_values: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(min_length=1)
    provenance: Provenance = "USER_INPUT"
    evidence: str = ""
    source_timestamp: datetime | None = None
    planning_date: date | None = None
    deadline: date | None = None

class OperationalEvent(OperationalEventCreate):
    id: UUID = Field(default_factory=uuid4)
    shipment_id: UUID
    record_type: str = ""
    old_values: dict[str, Any] = Field(default_factory=dict)
    status: Literal["PENDING", "CONFIRMED", "REJECTED"] = "PENDING"
    received_at: datetime
    decided_at: datetime | None = None
    impact_report_id: str | None = None
