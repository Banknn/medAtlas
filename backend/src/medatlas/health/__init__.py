"""Health module: reports whether the application can serve requests.

An operational module, not a domain module. It exists to establish the layer layout that every
domain module follows: controller -> service -> repo -> PostgreSQL.
"""
