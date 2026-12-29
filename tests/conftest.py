"""Configuration commune des tests : jamais de LLM, d'embeddings réels, de Langfuse
réel ni de base vectorielle réelle.

Les variables sont posées avant tout import de server.core.config : le fichier .env (chargé avec setdefault)
ne peut donc pas réactiver Langfuse pendant les tests, même si des clés y sont renseignées.
"""
import os

os.environ["EMBED_MODEL"] = "fake"
os.environ["LANGFUSE_PUBLIC_KEY"] = ""
os.environ["LANGFUSE_SECRET_KEY"] = ""
os.environ["VECTOR_DB_URL"] = ""  # index en mémoire ; PostgreSQL seulement avec TEST_VECTOR_DB_URL (test_vector_store)
