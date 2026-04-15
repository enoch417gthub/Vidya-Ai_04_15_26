# app/api/routes/chat.py
# ============================================================
# /api/chat endpoints — handles student questions
# POST /api/chat/ask -> returns full answer (blocking)
# POST /api/chat/stream -> returns streaming response (SSE)
# ============================================================
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from loguru import logger
import json
from typing import Optional
from app.core.rag_pipeline import answer_question, answer_question_streaming

router = APIRouter()


class ChatRequest(BaseModel):
    '''Request body for the chat endpoints'''
    question: str           # The student's question
    grade: str              # e.g. 'grade_10'
    subject: str            # e.g. 'physics'
    part: Optional[str] = None  # Optional sub-part (e.g. 'First_Flight')
    language: str = 'en'    # Response language code


@router.post('/ask')
async def ask_question(req: ChatRequest):
    '''
    Answer a student question using RAG.
    Returns the full answer + source citations in one response.
    '''
    try:
        logger.info(f'Chat request: {req.question[:60]} [{req.grade}/{req.subject}] part={req.part}')

        answer, sources = answer_question(
            question=req.question,
            grade=req.grade,
            subject=req.subject,
            part=req.part,
        )

        # Log the answer for debugging
        logger.info(f'Answer generated: {answer[:100]}...' if len(answer) > 100 else f'Answer generated: {answer}')

        # Format sources for the UI citation panel
        formatted_sources = [
            {
                'source': s.get('source', 'Unknown'),
                'page': s.get('page_number', '?'),
                'excerpt': s['content'][:200] + '...' if len(s['content']) > 200 else s['content'],
                'score': round(s.get('rrf_score', 0), 4)
            }
            for s in sources
        ]

        return {
            'answer': answer,
            'sources': formatted_sources,
            'question': req.question
        }

    except FileNotFoundError as e:
        logger.error(f'File not found: {e}')
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f'Chat error: {e}')
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f'Internal AI error: {str(e)}')