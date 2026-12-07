from rag_pipeline.chat_model import ChatModel
from rag_pipeline.embeddings import GroqEmbeddings
from rag_pipeline.models import AskRequest, AskResponse, IngestRequest, IngestResponse
from rag_pipeline.pinecone import VectorStore
from rag_pipeline.spitter import Splitter


class RAGPipeline:
    def __init__(self, index_name: str = "resume"):
        self.store = VectorStore(index_name, GroqEmbeddings())
        self.chat = ChatModel()

    def ingest(self, request: IngestRequest) -> IngestResponse:
        docs = Splitter(request.file_path).split()
        if request.source:
            for doc in docs:
                doc.metadata["source"] = request.source
        return IngestResponse(chunk_ids=self.store.add(docs))

    def ask(self, request: AskRequest) -> AskResponse:
        docs = self.store.search(request.question, k=request.k)
        context = "\n\n".join(doc.page_content for doc in docs)
        return self.chat.answer(request.question, context)
