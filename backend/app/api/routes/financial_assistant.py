from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.services.financial_assistant_service import answer_question, get_financial_insights

router = APIRouter(prefix='/assistant', tags=['Financial Assistant'])


class AssistantQuestion(BaseModel):
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=1, max_length=500)

    @field_validator('question')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('Question cannot be blank.')
        return value.strip()


@router.get('/insights')
def insights(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return get_financial_insights(db, current_user.id)


@router.post('/ask')
def ask(data: AssistantQuestion, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return answer_question(db, current_user.id, data.question)


@router.post('/chat')
def nlp_chat(data: AssistantQuestion, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    from app.services.financial_nlp_service import chat
    return chat(db, current_user.id, data.question)
