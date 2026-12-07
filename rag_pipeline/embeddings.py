from dotenv import load_dotenv
from groq import Groq
from langchain_core.embeddings import Embeddings

load_dotenv()


class GroqEmbeddings(Embeddings):
    def __init__(self, model: str = "nomic-embed-text-v1_5"):
        self.model = model
        self.client = Groq()  # reads GROQ_API_KEY from env

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        response = self.client.embeddings.create(model=self.model, input=texts)
        return [item.embedding for item in response.data]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]