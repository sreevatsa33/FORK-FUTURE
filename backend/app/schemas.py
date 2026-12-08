from pydantic import BaseModel, Field

class AnalyzeRequest(BaseModel):
    repo_path: str = Field(min_length=1, max_length=2048)

class ScenarioRequest(BaseModel):
    repo_path: str = Field(min_length=1, max_length=2048)
    title: str = Field(min_length=3, max_length=100)
    decision: str = Field(min_length=10, max_length=2000)
    base_ref: str | None = None

class CompareRequest(BaseModel):
    repo_path: str = Field(min_length=1, max_length=2048)
    scenario_id: str = Field(min_length=1, max_length=100)
