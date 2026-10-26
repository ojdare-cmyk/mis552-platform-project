"""Shared data contracts. Every feature reads and writes these shapes, so
pieces built by different people plug together. Change a field only after
the team agrees in the group chat."""
from pydantic import BaseModel

class JobCard(BaseModel):           # made by Ch2 Snap & Scope
    job_id: str
    description: str
    zip_code: str
    trade: str                      # plumbing | electrical | hvac | appliance | handyman | roofing
    issue: str
    severity: str                   # emergency | urgent | routine
    est_hours: float
    parts: list[str] = []
    safety_flags: list[str] = []

class TriageResult(BaseModel):      # made by Ch3 Safety & Triage
    label: str                      # emergency | urgent | routine | diy_safe
    passed_judge: bool
    reason: str

class Pro(BaseModel):
    pro_id: str
    name: str
    trade: str
    zip_code: str
    rating: float
    licensed_roc: bool              # holds an AZ Registrar of Contractors license
    hourly_rate: float
    bio: str

class PastJob(BaseModel):
    job_id: str
    trade: str
    issue: str
    zip_code: str
    final_price: float

class PriceRange(BaseModel):        # made by Ch4 Fair Price
    low: float
    high: float
    comparables: list[str]          # past job ids, shown as citations

class Deal(BaseModel):              # shared state for Ch6 negotiation
    job_id: str
    pro_id: str
    price: float
    scope: str
    when: str
    approved_by_human: bool = False
