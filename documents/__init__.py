from __future__ import annotations

import documents.docx_builder as _db

if hasattr(_db, "build_docx"):
    build_docx = _db.build_docx
elif hasattr(_db, "build_referat_docx"):
    build_docx = _db.build_referat_docx
else:
    _candidates = [
        getattr(_db, name)
        for name in dir(_db)
        if name.startswith("build_") and callable(getattr(_db, name))
    ]
    if _candidates:
        build_docx = _candidates[0]
    else:
        def build_docx(*args, **kwargs):
            raise NotImplementedError("build_docx documents.docx_builder ichida topilmadi.")

__all__ = ["build_docx"]
