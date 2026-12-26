from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator


class Account(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    app_id: str = Field(min_length=1)
    token: SecretStr = Field(min_length=1)


class Config(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)
    gewe_bots: list[Account] = []
    gewe_callback_url: str = ""
    gewe_media_url: str = ""
    gewe_self_message: bool = False
    gewe_check_interval: int = Field(60, gt=0)
    gewe_message_expire: int = Field(300, ge=0)
    gewe_group_sync_interval: int = Field(0, ge=0)
    gewe_group_refresh_interval: float = Field(30, ge=0)
    gewe_group_debounce: float = Field(1, ge=0)
    gewe_database: Path = Path("data/gewe.db")

    @model_validator(mode="after")
    def unique(self):
        if len({b.app_id for b in self.gewe_bots}) != len(self.gewe_bots):
            raise ValueError("重复的 app_id")
        return self
