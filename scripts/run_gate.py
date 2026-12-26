#!/usr/bin/env python
"""Run the repository's full regression gate, parallel when xdist is available.

Measured on this box (32 logical cores, 274 test files, 4101 passed / 39 skipped):

    serial                     246.9 s  (second run; first run 255.7 s -- no cold-start tax)
    -n 8  --dist loadfile       83.0 s / 90.0 s over two repeats, same 4101/39, zero failures
    -n 16 --dist loadfile       99.0 s  (worse: oversubscription, so 8 is the knee)

``loadfile`` is not a style choice. Six files drive a nested pytest run and 29 spawn a
subprocess, a container or a git call; ``--dist load`` would split one file's tests across
workers and turn those into false reds. ``worksteal`` was not measured.

Worker count is memory-bound here, not core-bound, and this box has already died once from
getting it wrong: on 09-24 at 10:18 the Resource-Exhaustion-Detector logged three python.exe
processes at ~2 GB each while a ``-n 16`` gate was running next to five agents' own test runs,
and at 10:20 the host rebooted dirty (Kernel-Power 41) and killed four in-flight agents. Every
worker of this suite imports torch/pandas, so budget ~2 GB per worker and read the free-memory
figure before trusting ``-n``. The default below throttles itself for that reason.

The flags deliberately do NOT live in ``pyproject.toml`` as ``addopts``: the nested pytest
invocations above inherit ``addopts``, so a global ``-n 8`` fans out recursively, and a
three-test file would still pay for eight interpreters. Opt in here, not globally.

pytest-xdist is an undeclared environment package on this box (so is pytest itself -- neither
is in ``pyproject.toml``), so this script falls back to a serial run instead of pretending the
gate got slower. Install it with:

    uv pip install --python .venv/Scripts/python.exe pytest-xdist
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import time
from pathlib import Path
import ctypes
import ctypes.wintypes as wt

ROOT = Path(__file__).resolve().parents[1]
#: --continue-on-collection-errors（10-07 回滚演练挖出来的形状）：码与测试一旦脱节，
#: 贴错那一侧的文件会在 import 期就炸，pytest 默认把整批中止——门交回一个 rc=2 而不是
#: 逐枚点名的红，等于把「坏在哪一枚」这条信息吃掉。演练实测：退掉 200e47f 的产品码后，
#: 一枚牙正红（14 failed／1 passed），另一枚牙直接 collection error 并把整批打断。
BASE_ARGS = ["-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header",
             "--continue-on-collection-errors"]

#: 2026-10-06 改章：账面坐标族永久退出全量门。名册的唯一真源是
#: ``scripts/selfcheck_ledger.py::FAMILIES``，这里只做减法、禁止再抄一份名单——
#: 抄一次就多一本账，而多一本账正是这把刀要砍掉的东西。
SELFCHECK = ROOT / "scripts" / "selfcheck_ledger.py"

# Chroma and its migration switches were retired once PGVector became the sole store.
# Filter mixed modules by case so their PGVector, permission and integrity assertions run.
RETIRED_TEST_MODULES = (
    "tests/test_r120_dual_write_passthrough.py",
    "tests/test_r44_hot_index_chroma.py",
    "tests/test_r44_hot_index_coverage.py",
    "tests/test_r44_hot_index_paging.py",
    "tests/test_r79_warm_backoff.py",
    "tests/test_r625_chroma_write_sites_are_named_one_by_one.py",
    "tests/test_r633_dual_write_off_precondition_teeth.py",
    "tests/test_r639_undo_survives_a_missing_pg_leg.py",
    "tests/test_r650_corpus_leg_names_its_refusal.py",
    "tests/test_r659_topk_leg_names_its_refusal.py",
    "tests/test_r677_hot_set_yield_leg.py",
    "tests/test_test_isolation_guards.py",
)
RETIRED_TEST_CASES = {
    "tests/test_r125_status_vector_census.py": (
        "test_the_census_reads_a_real_chroma_store_with_the_windows_it_asks_for",
    ),
    "tests/test_r79_vector_store.py": (
        "test_the_open_corpus_really_has_no_identical_vectors",
        "test_hot_and_external_store_return_the_same_top_k_in_the_same_order",
        "test_the_pinned_corpus_actually_contains_cross_document_exact_ties",
        "test_tied_candidates_keep_the_same_distance_profile_and_a_stable_order",
        "test_a_tie_group_larger_than_k_is_where_the_two_legs_diverge_by_design",
        "test_the_warm_read_path_narrows_nothing_at_all",
    ),
    "tests/test_r79_hot_index_observability.py": (
        "test_the_route_numbers_come_from_the_same_ledger_as_the_process",
        "test_the_last_bypass_reason_reaches_the_operator",
        "test_the_configured_values_are_visible_next_to_the_counters",
        "test_a_warm_failure_shows_as_cooldown_on_the_route",
    ),
    "tests/test_r158_retrieval_outcome_is_legible.py": (
        "test_a_store_without_vectors_is_attributed_to_the_keyword_scan",
        "test_the_hot_leg_is_attributed_to_hot_index_and_the_store_is_never_queried",
        "test_the_hot_leg_answering_rows_is_not_counted_as_a_chroma_answer",
    ),
    "tests/test_r165_search_shape_reaches_the_health_outlet.py": (
        "test_a_zero_from_the_hot_leg_is_not_blamed_on_the_vector_store",
    ),
    "tests/test_r269_exit_codes.py": (
        "test_site8_real_dir_without_the_collection_is_two",
        "test_empty_library_is_precondition_not_difference",
    ),
    "tests/test_r382_untouched_defaults_pins.py": (
        "test_factory_default_still_reads_from_the_retiring_engine",
        "test_no_deployment_surface_switches_the_read_backend",
    ),
    "tests/test_r386_hnsw_ef_search_is_set_before_the_ranking_sql.py": (
        "test_the_switch_was_not_flipped_by_this_ticket",
    ),
    "tests/test_r387_production_label_leg.py": (
        "test_the_two_vector_ledgers_are_empty_together",
    ),
    "tests/test_r145_vector_mirror_set_audit_is_read_only.py": (
        "test_collection_default_is_the_name_the_writer_uses",
    ),
    "tests/test_r626_legacy_silent_empty_teeth.py": (
        "test_the_live_volume_may_be_copied_but_is_never_opened",
    ),
    "tests/test_r58_pgvector_dual_write.py": (
        "test_switch_defaults_to_off",
        "test_switch_off_sends_no_postgres_statement",
        "test_open_vector_mirror_hook_follows_the_switch",
        "test_chroma_failure_rolls_back_postgres",
        "test_postgres_leg_is_written_before_chroma",
        "test_delete_document_dual_deletes",
        "test_add_refuses_when_snapshot_loses_vectors",
    ),
    "tests/test_r59_chroma_untouched_on_pg_reads.py": (
        "test_a_refused_corpus_leg_falls_back_and_says_so",
        "test_the_default_state_opens_no_connection_for_a_corpus",
    ),
    "tests/test_r59_pg_zero_rows_degrade.py": (
        "test_a_refused_pg_leg_still_falls_back_to_the_legacy_semantic_leg",
        "test_an_unrecognised_backend_value_leaves_the_read_path_alone",
        "test_rolling_back_takes_one_environment_variable",
        "test_the_default_ships_on_the_legacy_engine",
    ),
    "tests/test_r21_embedding_fail_closed.py": (
        "test_a_backend_that_stores_no_vectors_asks_the_embedding_model_nothing",
        "test_the_keyword_only_backend_never_claims_to_hold_vectors",
    ),
    "tests/test_offline_runtime_fallbacks.py": (
        "test_document_retriever_persists_documents_without_chromadb",
    ),
    "tests/test_r120_p3_collection_default.py": (
        "test_the_write_path_creates_exactly_one_collection_name",
        "test_the_scripts_default_collection_is_the_one_the_writer_creates",
        "test_the_default_collection_is_not_the_postgres_database_name",
        "test_the_scripts_default_chroma_dir_is_the_directory_the_writer_opens",
        "test_nothing_in_the_delivery_surface_renames_those_two_defaults",
        "test_every_repository_path_named_in_the_runbook_exists",
    ),
    "tests/test_r231_index_backend_env.py": (
        "test_an_unknown_env_value_stays_on_the_shipped_engine_and_says_so",
        "test_case_and_padding_are_normalized_without_a_warning[ Chroma ]",
        "test_case_and_padding_are_normalized_without_a_warning[CHROMA]",
        "test_removing_the_env_line_is_the_rollback",
        "test_the_env_moves_the_reads_at_call_time_not_at_import",
        "test_the_environment_outranks_the_module_constant",
        "test_the_r59b_warning_sentence_is_byte_for_byte_the_same",
        "test_the_shipped_state_still_answers_the_legacy_engine",
    ),
    "tests/test_r231_no_half_switch.py": (
        "test_the_ledger_and_the_read_path_cannot_be_set_apart[-None-chroma]",
        "test_the_ledger_and_the_read_path_cannot_be_set_apart[None-None-chroma]",
        "test_the_ledger_and_the_read_path_cannot_be_set_apart[chroma-pgvector-chroma]",
        "test_the_ledger_and_the_read_path_cannot_be_set_apart[pg_vetcor-None-chroma]",
        "test_the_ledger_and_the_read_path_cannot_be_set_apart[pg_vetcor-pgvector-chroma]",
        "test_the_published_record_survives_a_reload_with_the_same_backend[-None-chroma]",
        "test_the_published_record_survives_a_reload_with_the_same_backend[None-None-chroma]",
        "test_the_published_record_survives_a_reload_with_the_same_backend[chroma-pgvector-chroma]",
        "test_the_published_record_survives_a_reload_with_the_same_backend[pg_vetcor-None-chroma]",
        "test_the_published_record_survives_a_reload_with_the_same_backend[pg_vetcor-pgvector-chroma]",
    ),
    "tests/test_r236_hot_index_scope_backend.py": (
        "test_only_the_first_axis_moved[chroma-pgvector-chroma]",
        "test_only_the_first_axis_moved[pg_vetcor-None-chroma]",
        "test_only_the_first_axis_moved[pg_vetcor-pgvector-chroma]",
        "test_the_hot_index_scope_key_moves_with_the_read_path[-None-chroma]",
        "test_the_hot_index_scope_key_moves_with_the_read_path[None-None-chroma]",
        "test_the_hot_index_scope_key_moves_with_the_read_path[chroma-pgvector-chroma]",
        "test_the_hot_index_scope_key_moves_with_the_read_path[pg_vetcor-None-chroma]",
        "test_the_hot_index_scope_key_moves_with_the_read_path[pg_vetcor-pgvector-chroma]",
    ),
    "tests/test_r525_pgvector_leg_env_subprocess.py": (
        "test_the_control_run_stays_on_the_legacy_engine",
        "test_the_registered_source_count_pin_cannot_see_a_stripped_pg_exit",
    ),
    "tests/test_r592_chat_entry_routes_by_the_switch.py": (
        "test_the_chat_entry_ships_on_the_legacy_face",
        "test_flipping_the_knob_back_returns_to_the_legacy_face_in_one_process",
    ),
    "tests/test_r592_one_knob_one_default.py": (
        "test_the_shipped_default_is_still_the_legacy_engine",
        "test_no_env_leaves_the_reader_on_the_legacy_engine",
        "test_the_two_legs_are_told_apart_in_one_process",
    ),
}


def retired_test_prefixes() -> tuple[str, ...]:
    return (
        *(f"{path}::" for path in RETIRED_TEST_MODULES),
        *(f"{path}::{case}" for path, cases in RETIRED_TEST_CASES.items() for case in cases),
    )


def _ledger_manifest():
    spec = importlib.util.spec_from_file_location("_selfcheck_ledger", SELFCHECK)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ledger_family_paths():
    """账面族里此刻真在盘上的文件（不在的一律不传，免得把改名当成出门）。"""
    manifest = _ledger_manifest()
    return [str(ROOT / name) for name in getattr(manifest, "FAMILIES", []) if (ROOT / name).is_file()]


def ledger_test_cases():
    """混合文件只移出检查历史契约字节的用例，其余现役行为照常回归。"""
    return getattr(_ledger_manifest(), "CASES", ())


class MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def memory_headroom_gb() -> tuple[float, float]:
    """(free physical, free page-file) in GiB; -1.0 for either when it cannot be asked.

    The second figure is the commit-charge headroom. It is not a nicer spelling of the first:
    a process can hold several GB of committed memory that is not resident, so free physical RAM
    can look healthy while the commit limit is already spent.
    """
    try:
        stat = MemoryStatusEx()
        stat.dwLength = ctypes.sizeof(MemoryStatusEx)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return -1.0, -1.0
        return stat.ullAvailPhys / 1024 ** 3, stat.ullAvailPageFile / 1024 ** 3
    except Exception:
        return -1.0, -1.0


def free_memory_gb() -> float:
    """Available physical memory, or -1.0 when the question cannot be asked."""
    return memory_headroom_gb()[0]


def fit_workers() -> tuple[int, str]:
    """Worker count from the *smaller* of free physical RAM and commit-charge headroom.

    One worker of this suite costs about 2 GB of committed memory (torch + pandas per
    interpreter). Asking only free physical RAM is the wrong single question: on 09-30 08:10 the
    gate picked -n 6 from a healthy-looking physical figure, an outside CUDA trainer then spent
    the commit charge while it was already running, and the workers died of 0xe0000008 with an
    error cascade at 88-89% -- a charge-exhaustion shape that free physical memory cannot see.
    Nothing here may fall back silently, so the reason string goes out on the [run_gate] line.
    """
    free_phys, free_page = memory_headroom_gb()
    if free_phys < 0 or free_page < 0:
        return 4, ("GlobalMemoryStatusEx gave no answer "
                   f"(phys={free_phys:.1f} GB, commit={free_page:.1f} GB), defaulting to -n 4")
    headroom = min(free_phys, free_page)
    limiter = "commit charge" if free_page < free_phys else "free physical"
    readings = f"phys {free_phys:.1f} GB, commit {free_page:.1f} GB"
    if headroom < 4:
        return 1, f"serial: headroom {headroom:.1f} GB is under one worker's 4 GB (limiter: {limiter}; {readings})"
    return max(2, min(8, int(headroom // 2))), (
        f"headroom {headroom:.1f} GB, 2 GB per worker (limiter: {limiter}; {readings})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-n", "--workers", type=int, default=0,
                        help="xdist workers (default 0 = pick from free memory; 8 needs ~16 GB free)")
    parser.add_argument("--serial", action="store_true", help="force the serial gate")
    parser.add_argument("--include-ledger", action="store_true",
                        help="把账面坐标族一起跑（默认减掉它们；那一族的红走 scripts/selfcheck_ledger.py）")
    parser.add_argument("--dry-run", action="store_true",
                        help="只打印将要执行的命令与被减掉的名册，不落一次测试")
    # Anything argparse does not own (paths, -k, -m, --lf, ...) goes straight to pytest, in order.
    opts, extra = parser.parse_known_args()
    # pytest 会清理指定目录。放在项目内还会让检查副本参与后续源码扫描。
    for index, arg in enumerate(extra):
        if arg == "--":
            break
        if arg == "--basetemp":
            value = extra[index + 1] if index + 1 < len(extra) else ""
        elif arg.startswith("--basetemp="):
            value = arg.partition("=")[2]
        else:
            continue
        folder = (ROOT / value).resolve()
        if folder.is_relative_to(ROOT) or ROOT.is_relative_to(folder):
            parser.error("请将 --basetemp 指向项目之外的独立临时子目录，或省略此参数。")
    if opts.workers <= 0:
        opts.workers, why = fit_workers()
    else:
        why = f"explicit -n {opts.workers}"

    cmd = [sys.executable, *BASE_ARGS, *extra]
    dropped = [] if opts.include_ledger else ledger_family_paths()
    for path in dropped:
        cmd += ["--ignore", path]
    dropped_cases = () if opts.include_ledger else ledger_test_cases()
    for case in dropped_cases:
        cmd += ["--deselect", case]
    for path in RETIRED_TEST_MODULES:
        cmd += ["--ignore", str(ROOT / path)]
    # An explicitly selected file bypasses pytest's --ignore.
    for prefix in retired_test_prefixes():
        cmd += ["--deselect", prefix]
    parallel = importlib.util.find_spec("xdist") is not None and not opts.serial and opts.workers > 1
    if parallel:
        cmd += ["-n", str(opts.workers), "--dist", "loadfile"]
        mode = f"xdist -n {opts.workers} --dist loadfile"
    else:
        reason = "forced" if opts.serial else ("pytest-xdist is not installed" if opts.workers > 1 else "1 worker")
        mode = f"serial ({reason})"

    print(f"[run_gate] {mode} [{why}]", flush=True)
    print(f"[run_gate] $ {' '.join(cmd)}", flush=True)
    print(f"[run_gate] 退役功能覆盖已归档：{len(RETIRED_TEST_MODULES)} 个文件，"
          f"另有 {sum(map(len, RETIRED_TEST_CASES.values()))} 项具名用例。", flush=True)
    print(f"[run_gate] 账面族出门 {len(dropped)} 个文件、{len(dropped_cases)} 项具名用例（2026-10-06 改章：这一族不阻塞并树与发版，"
          "红走 scripts/selfcheck_ledger.py；要连它一起跑用 --include-ledger）", flush=True)
    if opts.dry_run:
        for path in dropped:
            print(f"[run_gate]   减掉 {Path(path).relative_to(ROOT)}", flush=True)
        print("[run_gate] dry-run：没跑任何测试", flush=True)
        return 0
    started = time.time()
    code = subprocess.call(cmd, cwd=ROOT)
    print(f"[run_gate] {mode}: {time.time() - started:.1f} s, exit={code}", flush=True)
    if not parallel and not opts.serial and opts.workers > 1:
        print("[run_gate] hint: uv pip install --python .venv/Scripts/python.exe pytest-xdist", flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
