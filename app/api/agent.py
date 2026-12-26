"""AI Agent chat and SSE streaming endpoints."""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.orchestrator import AgentChatResponse, AgentOrchestrator
from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User

agent_router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


class AgentChatRequest(BaseModel):
    """Natural-language request to the Twiggy Genie agent."""

    message: str = Field(min_length=1, max_length=1000)


@agent_router.post("/chat", response_model=AgentChatResponse)
async def agent_chat(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AgentChatResponse:
    """Run the Twiggy Genie agent and return a structured response."""
    return await AgentOrchestrator.handle_message(
        db=db,
        user=current_user,
        message=payload.message,
    )


@agent_router.post("/chat/stream")
async def agent_chat_stream(
    payload: AgentChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Stream agent planning, tool calls, and final response over SSE."""
    return StreamingResponse(
        AgentOrchestrator.stream_message(
            db=db,
            user=current_user,
            message=payload.message,
        ),
        media_type="text/event-stream",
    )

