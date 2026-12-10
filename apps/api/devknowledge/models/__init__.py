"""SQLAlchemy ORM models.

Types use ``with_variant`` so the same models work with PostgreSQL in production
(native CITEXT/JSONB/ARRAY/enum types from migrations) and SQLite in tests.
Enums use ``native_enum=False`` for portability; the production schema still creates
native PostgreSQL enum types in the migration.
"""
