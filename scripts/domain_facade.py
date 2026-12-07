"""Build exec facades from domain-named modules (source order preserved)."""

from __future__ import annotations

import ast
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Reuse line-limit splitter from ordered split script.
sys.path.insert(0, str(ROOT / "scripts"))
from split_py_module_ordered import (  # noqa: E402
    MAX_FILE_LINES,
    _node_start,
    _split_oversized_part,
)

INIT_TEMPLATE = '''"""Facade: exec-load domain modules in source order."""

from __future__ import annotations

from pathlib import Path

_PKG = Path(__file__).resolve().parent
_PARTS = {parts!r}
_MERGE_CONT = {merge!r}


def _load() -> None:
    import sys

    ns = sys.modules[__name__].__dict__
    _merge = _MERGE_CONT
    for part in _PARTS:
        path = _PKG / f"{{part}}.py"
        source = path.read_text(encoding="utf-8")
        cont = _merge.get(part)
        if cont:
            source += (_PKG / f"{{cont}}.py").read_text(encoding="utf-8")
        ns["__file__"] = str(path)
        exec(compile(source, str(path), "exec"), ns)  # noqa: S102


_load()
'''


def _node_name(node: ast.AST) -> str | None:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return node.name
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if isinstance(t, ast.Name):
                return t.id
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return node.target.id
    return None


def _header_and_nodes(text: str) -> tuple[str, list[ast.AST]]:
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    nodes = list(tree.body)
    if not nodes:
        return text, []
    first = _node_start(nodes[0])
    header = "".join(lines[: first - 1])
    return header, nodes


def split_by_domain_starts(
    source_path: Path,
    pkg_dir: Path,
    domain_starts: list[tuple[str, str]],
) -> None:
    """domain_starts: [(module_stem, first_top_level_name_in_this_module), ...]."""
    text = source_path.read_text(encoding="utf-8")
    header, nodes = _header_and_nodes(text)
    lines = text.splitlines(keepends=True)

    start_names = [s[1] for s in domain_starts]
    buckets: dict[str, list[ast.AST]] = {stem: [] for stem, _ in domain_starts}
    domain_idx = 0

    for node in nodes:
        name = _node_name(node)
        if name and name in start_names:
            idx = start_names.index(name)
            if idx > domain_idx:
                domain_idx = idx
        stem = domain_starts[domain_idx][0]
        buckets[stem].append(node)

    if pkg_dir.exists():
        for old in pkg_dir.glob("*.py"):
            if old.name != "__init__.py":
                old.unlink()
    else:
        pkg_dir.mkdir(parents=True)

    parts: list[str] = []
    merge_cont: dict[str, str] = {}
    for stem, _ in domain_starts:
        group = buckets[stem]
        if not group:
            continue
        body = "".join(
            "".join(lines[_node_start(n) - 1 : n.end_lineno]) for n in group
        )
        part_path = pkg_dir / f"{stem}.py"
        part_path.write_text(header + body, encoding="utf-8")
        cont = _split_oversized_part(part_path)
        if cont:
            merge_cont[stem] = cont
        parts.append(stem)

    (pkg_dir / "__init__.py").write_text(
        INIT_TEMPLATE.format(parts=parts, merge=merge_cont),
        encoding="utf-8",
    )
    print(f"domain-split {source_path.name} -> {pkg_dir.relative_to(ROOT)}: {parts}")


def rename_part_files(pkg_dir: Path, mapping: dict[str, str]) -> None:
    """Rename part_XX.py to domain stems; update __init__ _PARTS and _MERGE_CONT."""
    if not any((pkg_dir / f"{old}.py").is_file() for old in mapping):
        return
    merge: dict[str, str] = {}
    init = pkg_dir / "__init__.py"
    if init.exists():
        tree = ast.parse(init.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id == "_MERGE_CONT":
                        merge = ast.literal_eval(node.value)
                        break

    new_merge: dict[str, str] = {}
    for old_part, new_part in mapping.items():
        old_path = pkg_dir / f"{old_part}.py"
        new_path = pkg_dir / f"{new_part}.py"
        if old_path.is_file():
            old_path.rename(new_path)
        cont_key = merge.get(old_part)
        if cont_key:
            old_cont = pkg_dir / f"{cont_key}.py"
            new_cont_stem = f"{new_part}_cont"
            new_cont = pkg_dir / f"{new_cont_stem}.py"
            if old_cont.is_file():
                old_cont.rename(new_cont)
                new_merge[new_part] = new_cont_stem

    parts = [mapping.get(p, p) for p in mapping.keys()]
    # preserve order from mapping keys order
    ordered = list(mapping.values())
    (pkg_dir / "__init__.py").write_text(
        INIT_TEMPLATE.format(parts=ordered, merge=new_merge),
        encoding="utf-8",
    )
    print(f"renamed parts in {pkg_dir.relative_to(ROOT)} -> {ordered}")


def main() -> None:
    configs: list[tuple[Path, Path, list[tuple[str, str]]]] = [
        (
            ROOT / "services/docx_layout.py.bak_split",
            ROOT / "services/docx_layout",
            [
                ("text", "load_template"),
                ("tables", "duplicate_table_row"),
                ("letterhead", "set_metadata_label_value"),
            ],
        ),
        (
            ROOT / "services/test_report_pdf.py.bak_split",
            ROOT / "services/test_report_pdf",
            [
                ("models", "_register_report_fonts"),
                ("build_data", "build_test_report_data"),
                ("pdf_generate", "generate_test_report_pdf_bytes"),
                ("styles", "_report_styles"),
                ("story", "_make_numbered_canvas_class"),
                ("finalize", "_render_pdf"),
            ],
        ),
        (
            ROOT / "services/test_packages.py.bak_split",
            ROOT / "services/test_packages",
            [
                ("models", "TestPackage"),
                ("labels", "is_other_parameters_label"),
                ("validation", "validate_test_keys"),
                ("resolve", "search_packages"),
                ("crud", "create_package"),
            ],
        ),
        (
            ROOT / "services/requests.py.bak_split",
            ROOT / "services/requests",
            [
                ("models", "SampleRow"),
                ("formatting", "storage_temperature_select_value"),
                ("sample_codes", "assign_derived_sample_codes"),
                ("resolve_tests", "_tests_with_logo_json_for_save"),
                ("persist", "save_test_request"),
                ("validation", "validate_request"),
            ],
        ),
        (
            ROOT / "services/protocols/test_catalog.py.bak_split",
            ROOT / "services/protocols/test_catalog",
            [
                ("types", "CATEGORY_FOOD"),
                ("calculators", "_calc_appearance"),
                ("catalog_defs", "TEST_CATALOG"),
                ("accessors", "get_test"),
            ],
        ),
        (
            ROOT / "ui/components.py.bak_split",
            ROOT / "ui/components",
            [
                ("food_package_ui", "_bool_to_yn_choice"),
                ("chrome", "inject_styles"),
                ("reception_state", "should_clear_ctr_form_on_mode_change"),
                ("customer_ui", "customer_picker_keys"),
                ("forms_meta", "render_customer_details_form"),
                ("sample_editor", "_default_sample_rows"),
                ("ctr_state", "clear_ctr_form_state"),
                ("collect_form", "collect_form"),
            ],
        ),
    ]

    for src, pkg, starts in configs:
        if not src.is_file():
            print("skip missing", src)
            continue
        split_by_domain_starts(src, pkg, starts)

    proto = ROOT / "services/protocol_docx"
    rename_part_files(
        proto,
        {
            "part_01": "text_style",
            "part_02": "water_readings",
            "part_03": "formulas_doc_ops",
            "part_04": "layout_sync",
            "part_05": "water_micro_finalize",
            "part_06": "letterhead_page1",
            "part_07": "worksheet_fill",
            "part_08": "fill",
        },
    )
    core = proto / "core.py"
    if core.is_file():
        text = core.read_text(encoding="utf-8")
        text = text.replace(
            "_PARTS = ['part_01', 'part_02', 'part_03', 'part_04', 'part_05', 'part_06', 'part_07', 'part_08']",
            "_PARTS = ['text_style', 'water_readings', 'formulas_doc_ops', 'layout_sync', "
            "'water_micro_finalize', 'letterhead_page1', 'worksheet_fill', 'fill']",
        )
        core.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
