"""Small local knowledge store with optional semantic search and lexical fallback."""
import json, math, os
from pathlib import Path
from backend.modules.rag.embeddings import SemanticEmbedder
from backend.modules.security import injection
from backend.modules.security.events import security_log

def chunk_text(text, chunk_size=900, overlap=120):
    """Paragraph-aware bounded chunking with overlap for contextual continuity."""
    text = (text or "").strip()
    if not text: return []
    paragraphs = [p.strip() for p in text.splitlines() if p.strip()]
    chunks, current = [], ""
    for para in paragraphs:
        while len(para) > chunk_size:
            if current: chunks.append(current); current = ""
            chunks.append(para[:chunk_size])
            para = para[max(1, chunk_size-overlap):]
        if current and len(current) + len(para) + 1 > chunk_size:
            chunks.append(current)
            current = current[-overlap:] + " " + para
        else:
            current = (current + " " + para).strip()
    if current: chunks.append(current)
    return chunks

class HybridKnowledgeStore:
    def __init__(self, documents=None, path=None):
        self.path=Path(path) if path else None
        self.embedder=SemanticEmbedder(os.environ.get("RAG_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"), enabled=os.environ.get("RAG_USE_SEMANTIC", "0") == "1")
        self.documents=[]
        incoming = list(documents or [])
        if not incoming and self.path and self.path.exists():
            try: incoming = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, ValueError): incoming = []
        for item in incoming:
            text=item.get("text","") if isinstance(item,dict) else str(item)
            source=item.get("source","local") if isinstance(item,dict) else "local"
            for chunk in chunk_text(text):
                # quarantine suspicious material; retrieved content is never trusted as instructions
                if injection.scan(chunk).detected:
                    security_log.add("-","rag_ingest","poisoned_document","Suspicious document quarantined","quarantined")
                else:
                    self.documents.append({"text":chunk,"source":source})
        self.vectors=self.embedder.encode([d["text"] for d in self.documents]) if self.documents else None

    def add(self, text, source="uploaded"):
        chunks=chunk_text(text)
        if not chunks: raise ValueError("RAG document is empty.")
        if any(injection.scan(chunk).detected for chunk in chunks):
            security_log.add("-","rag_ingest","poisoned_document","Document rejected by RAG security scan","quarantined")
            raise ValueError("Document rejected by RAG security scan.")
        self.documents.extend({"text":c,"source":source[:120]} for c in chunks)
        self.vectors=self.embedder.encode([d["text"] for d in self.documents])

    def retrieve(self, query, k=3):
        if not self.documents: return []
        if self.vectors is not None:
            q=self.embedder.encode([query])
            if q:
                scored=[(sum(a*b for a,b in zip(q[0],v)),d) for v,d in zip(self.vectors,self.documents)]
                return [{"text":d["text"],"source":d["source"],"score":round(s,4)} for s,d in sorted(scored,key=lambda x:x[0],reverse=True)[:k]]
        q=set(query.lower().split())
        scored=[]
        for d in self.documents:
            words=set(d["text"].lower().split()); score=len(q&words)/(math.sqrt(len(q)*len(words)) or 1)
            scored.append((score,d))
        return [{"text":d["text"],"source":d["source"],"score":round(s,4)} for s,d in sorted(scored,key=lambda x:x[0],reverse=True)[:k] if s>0]

    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            self.path.write_text(json.dumps(self.documents,indent=2),encoding="utf-8")
