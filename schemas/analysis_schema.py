# schemas/analysis_schema.py
from pydantic import BaseModel
from typing import List, Dict

class ClassDistributionItem(BaseModel):
    class_id: int
    class_name: str
    count: int

class AnalysisResult(BaseModel):
    total_labels: int
    class_distribution: List[ClassDistributionItem]
