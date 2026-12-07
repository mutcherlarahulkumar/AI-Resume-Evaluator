from pathlib import Path

from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_core.document_loaders import BaseLoader


class Loader:
    def __init__(self, file_path: str, encoding: str = "utf-8"):
        self.file_path = file_path
        self.encoding = encoding

    def get_loader(self) -> BaseLoader:
        if Path(self.file_path).suffix.lower() == ".pdf":
            return PyPDFLoader(self.file_path)
        return TextLoader(self.file_path, encoding=self.encoding)
