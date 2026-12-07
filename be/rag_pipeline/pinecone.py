from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_pinecone import PineconeVectorStore
from pinecone import Pinecone, ServerlessSpec

load_dotenv()


class VectorStore:
    def __init__(self, index_name: str, embeddings: Embeddings, dimension: int = 768):
        pc = Pinecone()  # reads PINECONE_API_KEY from env
        if not pc.has_index(index_name):
            pc.create_index(
                name=index_name,
                dimension=dimension,  # must match the embedding model (nomic-embed-text-v1_5 = 768)
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1"),  # free tier region
            )
        self.store = PineconeVectorStore(index=pc.Index(index_name), embedding=embeddings)

    def add(self, documents: list[Document]) -> list[str]:
        return self.store.add_documents(documents)

    def search(self, query: str, k: int = 4) -> list[Document]:
        return self.store.similarity_search(query, k=k)
