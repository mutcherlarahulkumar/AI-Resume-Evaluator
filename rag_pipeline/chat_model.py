from dotenv import load_dotenv
from groq import Groq

from rag_pipeline.models import AskResponse

load_dotenv()

SYSTEM_PROMPT = (
    "Answer the question using only the provided context. "
    "If the context does not contain the answer, say you don't know."
)


class ChatModel:
    def __init__(self, model: str = "llama-3.3-70b-versatile"):
        self.model = model
        self.client = Groq()  # reads GROQ_API_KEY from env

    def answer(self, question: str, context: str) -> AskResponse:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {question}"},
            ],
        )
        return AskResponse(answer=response.choices[0].message.content or "")
