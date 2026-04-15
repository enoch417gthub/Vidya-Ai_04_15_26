# app/core/rag_pipeline.py
# ============================================================
# RAG (Retrieval-Augmented Generation) pipeline
# Flow: question -> retrieve chunks -> build prompt -> LLM -> answer
# ============================================================
import os
from typing import List, Dict, Tuple, Optional
from loguru import logger
from app.core.retriever import hybrid_search
from app.core.llm_engine import generate_response, generate_streaming


def get_index_path(grade: str, subject: str) -> str:
    '''
    Build the path to the FAISS index for a given grade + subject.
    e.g. grade='grade_10', subject='physics' ->
    ./knowledge_base/grade_10/physics/physics.faiss
    '''
    kb_dir = os.getenv('KNOWLEDGE_BASE_DIR', './knowledge_base')
    index_path = os.path.join(kb_dir, grade, subject, f'{subject}.faiss')
    
    # If the index doesn't exist at the subject level, try to find it in subfolders
    if not os.path.exists(index_path):
        logger.warning(f'Index not found at {index_path}, searching in subfolders...')
        # Search for any .faiss file in the subject directory
        subject_dir = os.path.join(kb_dir, grade, subject)
        if os.path.isdir(subject_dir):
            for root, dirs, files in os.walk(subject_dir):
                for file in files:
                    if file.endswith('.faiss'):
                        found_path = os.path.join(root, file)
                        logger.info(f'Found index at: {found_path}')
                        return found_path
    
    return index_path


def filter_chunks_by_part(chunks: List[Dict], part: Optional[str]) -> List[Dict]:
    '''
    If part is provided, filter chunks to only those whose source filename
    contains the part name (e.g., 'First_Flight').
    '''
    if not part:
        return chunks

    filtered = []
    for chunk in chunks:
        source = chunk.get('source', '')
        # Check if the part name appears in the source filename (with or without underscores)
        part_normalized = part.lower().replace('_', ' ').replace('-', ' ')
        source_normalized = source.lower().replace('_', ' ').replace('-', ' ')
        
        if part_normalized in source_normalized:
            filtered.append(chunk)

    # If filtering removes all chunks, return original chunks as fallback
    if not filtered:
        logger.warning(f'No chunks found for part "{part}". Using all {len(chunks)} chunks.')
        return chunks

    logger.info(f'Filtered {len(filtered)} chunks for part "{part}" (from {len(chunks)} total)')
    return filtered


def build_rag_prompt(question: str, context_chunks: List[Dict], subject: str, part: Optional[str] = None) -> str:
    '''
    Build the final prompt sent to the LLM.
    Uses LLaMA 3 instruction format: <|begin_of_text|>...<|start_header_id|>...
    '''
    # Format retrieved chunks into a readable context block
    context_parts = []
    for i, chunk in enumerate(context_chunks[:10]):  # Limit to 10 chunks for prompt size
        src = chunk.get('source', 'Unknown source')
        page = chunk.get('page_number', '?')
        content = chunk['content'].strip()[:800]  # Limit each chunk to 800 chars
        context_parts.append(f'[Source {i+1}: {src}, Page {page}]\n{content}')

    context_text = '\n\n'.join(context_parts)

    # Build book/part context string if provided
    book_context = ''
    if part:
        book_context = f' The student is studying from: {part.replace("_", " ")}.'

    # System instruction for the LLM
    system_msg = f'''You are VIDYA AI, a helpful and accurate tutor for {subject} students.
Use ONLY the information provided in the context below to answer the question.
If the answer is not in the context, say: 'Based on the uploaded materials, I cannot find information about this topic. Please ask something else from your {subject} textbook.'
Be clear and educational. Always mention which source your answer came from.{book_context}'''

    # LLaMA 3 instruction format
    prompt = f'''<|begin_of_text|><|start_header_id|>system<|end_header_id|>
{system_msg}<|eot_id|>
<|start_header_id|>user<|end_header_id|>
CONTEXT FROM UPLOADED MATERIALS:
{context_text}

STUDENT QUESTION: {question}<|eot_id|>
<|start_header_id|>assistant<|end_header_id|>'''

    return prompt


def answer_question(
    question: str,
    grade: str,
    subject: str,
    part: Optional[str] = None,
    top_k: int = 6
) -> Tuple[str, List[Dict]]:
    '''
    Main RAG function — given a question, returns an answer + source citations.
    '''
    index_path = get_index_path(grade, subject)
    logger.info(f'Using index path: {index_path}')
    
    # Check if index exists
    if not os.path.exists(index_path):
        logger.error(f'FAISS index not found: {index_path}')
        return (f'No knowledge base found for {grade}/{subject}. Please upload documents first.', [])

    # Step 1: Retrieve top-k relevant chunks
    logger.info(f'Retrieving context for: {question[:60]}...')
    chunks = hybrid_search(index_path, question, top_k=top_k)
    logger.info(f'Retrieved {len(chunks)} chunks')

    # Step 1b: Filter chunks by part if provided
    chunks = filter_chunks_by_part(chunks, part)

    if not chunks:
        return (f'I could not find relevant information about "{question[:50]}" in the uploaded materials. Please try a different question.', [])

    # Step 2: Build the RAG prompt
    prompt = build_rag_prompt(question, chunks, subject, part)
    logger.info(f'Prompt built, length: {len(prompt)} characters')

    # Step 3: Generate the answer
    logger.info('Generating LLM response...')
    try:
        answer = generate_response(prompt, max_tokens=int(os.getenv('LLM_MAX_TOKENS', 512)))
        logger.info(f'LLM response generated, length: {len(answer)} characters')
        
        # If answer is empty, provide fallback
        if not answer or len(answer.strip()) < 10:
            answer = "I'm having trouble generating a response. Please try rephrasing your question."
    except Exception as e:
        logger.error(f'LLM generation failed: {e}')
        answer = f"Error generating response: {str(e)}"

    return answer, chunks


def answer_question_streaming(question: str, grade: str, subject: str, part: Optional[str] = None):
    '''Streaming version — yields answer tokens for live UI display'''
    index_path = get_index_path(grade, subject)
    
    if not os.path.exists(index_path):
        yield f'No knowledge base found for {grade}/{subject}. Please upload documents first.'
        return
    
    chunks = hybrid_search(index_path, question, top_k=6)
    chunks = filter_chunks_by_part(chunks, part)

    if not chunks:
        yield f'I could not find relevant information about that topic in the uploaded materials.'
        return

    prompt = build_rag_prompt(question, chunks, subject, part)
    yield from generate_streaming(prompt)