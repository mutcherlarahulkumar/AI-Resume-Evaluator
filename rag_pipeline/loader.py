from langchain_community.document_loaders import TextLoader


class Loader:
    def __init__(self, file_path: str, encoding: str = "utf-8"):
        self.file_path = file_path
        self.encoding = encoding

    def get_loader(self) -> TextLoader:
        return TextLoader(self.file_path, encoding=self.encoding)
