from pydantic import BaseModel, ConfigDict, Field


class SummaryNotification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group_id: int = Field(gt=0)
    message_id: int = Field(gt=0)
