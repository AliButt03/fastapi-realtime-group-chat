from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Group name cannot be blank")
        return normalized


class GroupRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_by_id: int
    created_at: datetime


class GroupListItem(GroupRead):
    is_member: bool


class GroupMembershipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    group_id: int
    user_id: int
    role: str
    joined_at: datetime
