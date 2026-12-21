"""Optional local semantic embeddings. Install sentence-transformers to enable."""
class SemanticEmbedder:
    def __init__(self, model_name="sentence-transformers/all-MiniLM-L6-v2", enabled=False):
        self.model_name=model_name
        self.enabled=enabled
        self.model=None
    def available(self):
        if not self.enabled:
            return False
        try:
            from sentence_transformers import SentenceTransformer
            if self.model is None: self.model=SentenceTransformer(self.model_name)
            return True
        except Exception:
            return False
    def encode(self, texts):
        if not self.available(): return None
        vectors=self.model.encode(texts, normalize_embeddings=True)
        return vectors.tolist()
