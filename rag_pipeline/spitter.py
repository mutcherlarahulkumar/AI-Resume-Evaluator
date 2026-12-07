from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from rag_pipeline.loader import Loader


class Splitter:
    def __init__(self, file_path: str, chunk_size: int = 200, chunk_overlap: int = 50):
        self.file_path = file_path
        self.text_splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    def split(self) -> list[Document]:
        documents = Loader(self.file_path).get_loader().load()
        return self.text_splitter.split_documents(documents)
