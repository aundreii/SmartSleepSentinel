from app.numeric_validation import whole_number
from datetime import date, datetime, timezone
from pydantic import field_validator, BaseModel, ConfigDict, Field, model_validator

TEXT_FIELDS = ['gender', 'work_schedule', 'smoking_status', 'caffeine_use', 'alcohol_use', 'physical_activity_level']
VERSION = 'baseline-v1'

class ProfileInput(BaseModel):
    validate_numbers = field_validator('age', 'chronotype_score', mode='before')(whole_number)
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    name: str | None = Field(default=None, min_length=2, max_length=100)
    birthdate: date | None = None
    age: int | None = Field(default=None, ge=0, le=120)
    gender: str = Field(default='', max_length=80)
    height_cm: float | None = Field(default=None, gt=0, le=300)
    weight_kg: float | None = Field(default=None, gt=0, le=700)
    work_schedule: str = Field(default='', max_length=1500)
    smoking_status: str = Field(default='', max_length=100)
    caffeine_use: str = Field(default='', max_length=100)
    alcohol_use: str = Field(default='', max_length=100)
    physical_activity_level: str = Field(default='', max_length=100)
    chronotype_score: float | None = None
    baseline_confirmed: bool = False

    @field_validator('height_cm', 'weight_kg', mode='before')
    @classmethod
    def validate_measurement(cls, value):
        if isinstance(value, bool):
            raise ValueError('Enter a positive height or weight.')
        return value

    @model_validator(mode='after')
    def validate_profile(self):
        if self.name is not None:
            self.name=self.name.strip()
            if len(self.name)<2:
                raise ValueError('Enter a name of at least two characters.')
        if self.work_schedule.startswith('['):
            import json, re
            try:
                shifts = json.loads(self.work_schedule)
                days = set()
                for shift in shifts:
                    if set(shift) != {'day', 'start', 'end'} or shift['day'] not in ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'] or shift['day'] in days:
                        raise ValueError()
                    days.add(shift['day'])
                    if any(not isinstance(shift[k], str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', shift[k]) for k in ['start','end']):
                        raise ValueError()
            except (ValueError, TypeError, KeyError):
                raise ValueError('Select valid workdays and provide a start and end time for each day.')
        if self.birthdate and self.birthdate > date.today():
            raise ValueError('Birthdate cannot be in the future.')
        if self.baseline_confirmed:
            if self.birthdate is None and self.age is None:
                raise ValueError('Enter your birthdate or age.')
        return self

def complete(row):
    if not row or row.get('baseline_version') != VERSION or not row.get('baseline_completed_at'):
        return False
    try:
        ProfileInput.model_validate({**{key: (row.get(key) or '') if key in TEXT_FIELDS else row.get(key) for key in ProfileInput.model_fields if key != 'baseline_confirmed'}, 'baseline_confirmed': True}, context={'saved_profile': True})
    except (ValueError, TypeError):
        return False
    return True

def snapshot(row):
    fields = ['birthdate','age','gender','height_cm','weight_kg','bmi','work_schedule','smoking_status','caffeine_use','alcohol_use','physical_activity_level','chronotype_score','baseline_version','baseline_completed_at']
    result = {key: row.get(key) for key in fields}
    if row.get('birthdate'):
        birthday = date.fromisoformat(str(row['birthdate'])[:10])
        today = date.today()
        result['age'] = today.year - birthday.year - ((today.month,today.day) < (birthday.month,birthday.day))
    return result
