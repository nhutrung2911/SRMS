from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional, Tuple, Type
from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria


class TenantContextMissingError(RuntimeError):
    """Raised when a tenant-scoped ORM query or write executes without an active workspace_id."""


class TenantIsolationViolationError(RuntimeError):
    """Raised when code attempts to persist a record belonging to a different workspace_id."""


_current_workspace_id: ContextVar[Optional[int]] = ContextVar("current_workspace_id", default=None)
_bypass_tenant_guard: ContextVar[bool] = ContextVar("bypass_tenant_guard", default=False)
_registered_models: Tuple[Type, ...] = ()
_shared_or_tenant_models: Tuple[Type, ...] = ()
_listeners_registered: bool = False


def get_current_workspace_id() -> Optional[int]:
    return _current_workspace_id.get()


def set_current_workspace(workspace_id: Optional[int]) -> None:
    _current_workspace_id.set(workspace_id)


def reset_tenant_context() -> None:
    _current_workspace_id.set(None)
    _bypass_tenant_guard.set(False)


@contextmanager
def tenant_context(workspace_id: int):
    tok_ws = _current_workspace_id.set(int(workspace_id))
    tok_bp = _bypass_tenant_guard.set(False)
    try:
        yield
    finally:
        _current_workspace_id.reset(tok_ws)
        _bypass_tenant_guard.reset(tok_bp)


@contextmanager
def unscoped_tenant_context():
    """Explicitly opt out of tenant scoping ONLY for cross-tenant auth/bootstrap lookups."""
    tok = _bypass_tenant_guard.set(True)
    try:
        yield
    finally:
        _bypass_tenant_guard.reset(tok)


def require_workspace_id(user=None) -> int:
    """Mandatory helper returning an integer workspace_id or raising TenantContextMissingError."""
    if user is not None and getattr(user, "workspace_id", None) is not None:
        return int(user.workspace_id)
    ws_id = _current_workspace_id.get()
    if ws_id is None:
        raise TenantContextMissingError("Tenant workspace_id context is required for this operation.")
    return int(ws_id)


def _iter_from_tables(clause):
    """Recursively yield leaf Table / Alias objects from a SQLAlchemy FROM / JOIN tree."""
    if clause is None:
        return
    if hasattr(clause, "left") and hasattr(clause, "right"):
        yield from _iter_from_tables(clause.left)
        yield from _iter_from_tables(clause.right)
        return
    if hasattr(clause, "name") and hasattr(clause, "c"):
        yield clause
        return
    elem = getattr(clause, "element", None)
    if elem is not None and elem is not clause:
        if hasattr(clause, "c") and hasattr(elem, "name"):
            yield clause
        else:
            yield from _iter_from_tables(elem)


def _find_tenant_froms(statement, tenant_table_names: set[str]) -> list:
    """Return all Table/Alias references in a statement whose underlying table is tenant-scoped."""
    found = []
    seen_ids = set()
    try:
        roots = list(getattr(statement, "get_final_froms", lambda: [])())
        if hasattr(statement, "table") and statement.table is not None:
            roots.append(statement.table)
        for root in roots:
            for tbl in _iter_from_tables(root):
                base_name = getattr(tbl, "name", None) or getattr(getattr(tbl, "element", None), "name", None)
                if base_name in tenant_table_names and id(tbl) not in seen_ids:
                    if "workspace_id" in tbl.c:
                        seen_ids.add(id(tbl))
                        found.append(tbl)
    except Exception:
        return []
    return found


def _make_tenant_criterion(ws_id: int):
    """True closure so SQLAlchemy's statement cache keys on ws_id (NOT default arg!)."""
    def _criterion(cls):
        return cls.workspace_id == ws_id
    return _criterion


def _make_shared_or_tenant_criterion(ws_id: int):
    """True closure for nullable workspace_id models (global NULL + tenant's own)."""
    def _criterion(cls):
        return (cls.workspace_id == ws_id) | (cls.workspace_id.is_(None))
    return _criterion


def register_tenant_guards(
    tenant_models: Tuple[Type, ...],
    shared_or_tenant_models: Tuple[Type, ...] = (),
) -> None:
    """
    Attaches SQLAlchemy ORM event listeners to:
    1. Enforce workspace_id filtering on all SELECT/UPDATE/DELETE queries for tenant models
       and shared-or-tenant models (Category/Brand: NULL=global + ws_id=tenant)
       using both SQL-level WHERE clauses (covering joins & column projections) and
       with_loader_criteria (fail-closed: raises TenantContextMissingError if missing).
    2. Auto-assign workspace_id on INSERT in before_flush and block cross-tenant writes.
    """
    global _registered_models, _shared_or_tenant_models, _listeners_registered
    _registered_models = tuple(tenant_models)
    _shared_or_tenant_models = tuple(shared_or_tenant_models)
    if _listeners_registered:
        return

    all_guarded_models = _registered_models + _shared_or_tenant_models
    tenant_table_names = {m.__tablename__ for m in all_guarded_models}
    table_to_model = {m.__tablename__: m for m in all_guarded_models}

    @event.listens_for(Session, "do_orm_execute")
    def _enforce_tenant_filter(execute_state):
        if _bypass_tenant_guard.get() or execute_state.execution_options.get("skip_tenant_filter"):
            return

        if not (execute_state.is_select or execute_state.is_update or execute_state.is_delete):
            return

        stmt = execute_state.statement
        matched_tables = _find_tenant_froms(stmt, tenant_table_names)
        if not matched_tables:
            return

        ws_id = _current_workspace_id.get()
        if ws_id is None:
            ws_id = execute_state.session.info.get("workspace_id")
        if ws_id is None:
            raise TenantContextMissingError(
                "Refused tenant-scoped ORM query without an active workspace_id context."
            )

        ws_int = int(ws_id)
        if execute_state.is_select:
            # 1) SQL-level WHERE on every referenced tenant/shared table (covers column projections & JOINs).
            # For NOT NULL tenant tables, IS NULL only matches non-matching LEFT OUTER JOIN rows.
            # For nullable shared-or-tenant tables (Category, Brand), IS NULL includes global standard items.
            for tbl in matched_tables:
                col = tbl.c.workspace_id
                stmt = stmt.where((col == ws_int) | (col.is_(None)))
            # 2) ORM loader criteria for entity & relationship loads (using true closure for cache safety)
            crit = _make_tenant_criterion(ws_int)
            shared_crit = _make_shared_or_tenant_criterion(ws_int)
            opts = [
                with_loader_criteria(model, crit, include_aliases=True)
                for model in _registered_models
            ] + [
                with_loader_criteria(model, shared_crit, include_aliases=True)
                for model in _shared_or_tenant_models
            ]
            execute_state.statement = stmt.options(*opts)
        elif execute_state.is_update or execute_state.is_delete:
            target_tbl = getattr(stmt, "table", None)
            if target_tbl is not None and target_tbl.name in table_to_model:
                model = table_to_model[target_tbl.name]
                # Even for shared-or-tenant models, bulk UPDATE/DELETE only ever touches tenant's own rows
                execute_state.statement = stmt.where(model.workspace_id == ws_int)

    @event.listens_for(Session, "before_flush")
    def _enforce_tenant_on_insert(session, flush_context, instances):
        if _bypass_tenant_guard.get():
            return

        ws_id = _current_workspace_id.get()
        if ws_id is None:
            ws_id = session.info.get("workspace_id")
        for obj in session.new:
            if isinstance(obj, _registered_models):
                obj_ws = getattr(obj, "workspace_id", None)
                if obj_ws is None:
                    if ws_id is None:
                        raise TenantContextMissingError(
                            f"Cannot insert {type(obj).__name__} without an active workspace_id context."
                        )
                    obj.workspace_id = ws_id
                elif ws_id is not None and int(obj_ws) != int(ws_id):
                    raise TenantIsolationViolationError(
                        f"Cross-tenant insert blocked for {type(obj).__name__}: "
                        f"object workspace_id={obj_ws} != active workspace_id={ws_id}."
                    )
            elif isinstance(obj, _shared_or_tenant_models):
                obj_ws = getattr(obj, "workspace_id", None)
                if obj_ws is not None and ws_id is not None and int(obj_ws) != int(ws_id):
                    raise TenantIsolationViolationError(
                        f"Cross-tenant insert blocked for {type(obj).__name__}: "
                        f"object workspace_id={obj_ws} != active workspace_id={ws_id}."
                    )

    _listeners_registered = True
