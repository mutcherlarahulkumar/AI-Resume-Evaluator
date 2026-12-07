from uuid import uuid4

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient, ContentSettings

CONTENT_TYPES = {".txt": "text/plain; charset=utf-8", ".pdf": "application/pdf"}


class BlobStorage:
    def __init__(self, connection_string: str, container_name: str):
        # short timeout/retries so a wrong account name fails in seconds, not minutes
        service = BlobServiceClient.from_connection_string(
            connection_string, connection_timeout=10, retry_total=2
        )
        self.container = service.get_container_client(container_name)
        try:
            self.container.create_container()
        except ResourceExistsError:
            pass

    def upload(self, data: bytes, extension: str) -> str:
        # random name: no overwrites, no user-controlled paths
        blob = self.container.upload_blob(
            name=f"{uuid4().hex}{extension}",
            data=data,
            content_settings=ContentSettings(content_type=CONTENT_TYPES[extension]),
        )
        return blob.url
