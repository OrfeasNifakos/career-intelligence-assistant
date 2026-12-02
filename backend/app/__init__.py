"""Career Intelligence Assistant API.

Layers (dependencies point inwards only):
    api            -> HTTP routes, request/response schemas
    services       -> use cases (ingest, retrieve, chat)
    domain         -> entities and ports, no framework imports
    infrastructure -> adapters (database, LLM, embeddings)
    core           -> config, logging, cross-cutting concerns
"""
