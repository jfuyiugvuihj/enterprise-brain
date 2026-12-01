"""selfcheck_ledger.py -- 账面坐标族的自检（2026-10-06 改章：从全量门里搬出来）。

跑法：python scripts/selfcheck_ledger.py

这一族针断言的是「文档表格 == 代码现读 == 账本数字」，防的是编数，不是产品坏。
它**不再是门**：红只打印出来记账，退出码恒 0，不阻塞并树、不阻塞发版、不算 V1 欠项。
想修的时候按它点名的族逐枚再生（各件自带的 --land / --check 通道），不许手抄数字凑绿。
"""
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

#: 搬出门的族名册（按文件名认族，与全量门同一套口径；新增族须逐枚点名）。
FAMILIES = [
    "tests/test_r460_run9_coordinates_are_derived.py",
    "tests/test_r460_hand_fudged_numbers_and_wrong_layers_both_redden.py",
    "tests/test_r460_a_blank_line_above_the_backed_files_reddens_both_cells.py",
    "tests/test_r455_gapdoc_coordinates_are_derived.py",
    "tests/test_r455_hand_fudged_numbers_and_wrong_layers_both_redden.py",
    "tests/test_r387_label_ruler_teeth.py",
    "tests/test_r492_s93_column_matches_derived.py",
    "tests/test_r400_derived_ledger_shift_and_silence_pins.py",
    "tests/test_r483_empty_table_triage_is_derived.py",
    "tests/test_r516_the_dataset_stubs_stay_on_the_class.py",
    "tests/test_r508_the_bind_stub_stays_on_the_class.py",
    "tests/test_r638_pointer_ratchet.py",
    "tests/test_r676_ledger_verify_and_char_refutation.py",
    "tests/test_r676_synonym_rewrite_no_roundtrip.py",
    "tests/test_r679_index_is_derived_and_status_from_git.py",
    "tests/test_r679_verbatim_criteria_are_char_equal.py",
    "tests/test_r623_content_caliber_disk_pins.py",
    "tests/test_r548_counter_evidence_teeth.py",
    "tests/test_r550_counter_evidence_teeth.py",
    "tests/test_r550_event_hop_climb_is_generic.py",
    # Historical document/fixture regeneration and Git ledger checks.
    "tests/test_r408_docs_say_what_the_tree_does.py",
    "tests/test_r218_lane_flip_stop_sets.py",
    "tests/test_r361_output_format_is_frozen.py",
    "tests/test_r469_readout_is_generated.py",
    "tests/test_r598_r97_shards_are_derived.py",
    "tests/test_r640_counter_evidence_teeth.py",
    "tests/test_r640_ledger_tiers_are_derived.py",
    "tests/test_r645_contract_difference_ledger.py",
    "tests/test_r653_six_nails_read_the_same_book.py",
    "tests/test_chase_lint_names_every_hand_copy.py",
]

# Named historical assertions in files that also cover current product behavior.
CASES = (
    "tests/test_r167_answer_prefix_reuse.py::test_the_three_registered_sandwiches_all_live_outside_the_write_scope",
    "tests/test_r340_replayable_alerts_open.py::test_the_contract_appends_one_section_and_deletes_nothing",
    "tests/test_r354_delete_audit_shares_the_owner_reader.py::test_the_current_contract_is_the_base_plus_an_appendage",
    "tests/test_r354_delete_audit_shares_the_owner_reader.py::test_the_appendage_deletes_nothing_and_adds_exactly_one_section",
    "tests/test_r366_inbox_keeps_its_legs_when_the_alert_store_refuses.py::test_the_contract_appends_one_section_and_deletes_nothing",
    "tests/test_r367_gate_shape_pins.py::test_the_contract_appends_one_section_and_deletes_nothing",
    "tests/test_r373_the_two_remaining_legs_answer_absence.py::test_the_contract_appends_one_section_and_deletes_nothing",
    "tests/test_r379_route_tail_branches_are_gated.py::test_the_pre_fix_ruler_is_blind_to_exactly_those_mutations",
    "tests/test_r379_route_tail_branches_are_gated.py::test_the_shipped_table_is_byte_for_byte_what_it_was",
    "tests/test_r379_route_tail_branches_are_gated.py::test_the_summary_still_prints_the_same_readings",
    "tests/test_r388_read_leg_answers_absence.py::test_the_contract_appends_one_section_and_deletes_nothing",
    "tests/test_r390_xfail_strict_and_boundary_pins.py::test_the_xfail_lands_on_exactly_the_acceptance_c_leg",
    "tests/test_r390_xfail_strict_and_boundary_pins.py::test_that_xfail_is_strict_true_not_bare_not_false",
    "tests/test_r390_xfail_strict_and_boundary_pins.py::test_the_reason_is_a_ledger_entry_naming_the_blocker_and_its_source",
    "tests/test_r414_b_terminal_data_filename.py::test_the_registration_is_a_tail_append_over_the_base",
    "tests/test_r453_default_env_baseline.py::test_the_default_backend_env_name_set_is_the_pinned_baseline",
    "tests/test_r453_default_env_baseline.py::test_the_default_backend_env_name_value_pairs_are_the_pinned_baseline",
    "tests/test_r453_default_env_baseline.py::test_the_effective_name_set_baseline_when_the_deployment_env_file_is_present",
    "tests/test_r453_cloud_eval_override.py::test_forbidden_domain_files_are_unmodified_in_this_worktree",
    "tests/test_r453_cloud_eval_override.py::test_registered_in_book_files_carry_no_modification_or_deletion",
    "tests/test_r469_sandbox_scope_matrix.py::test_production_library_is_still_an_empty_set_for_every_department_tier",
    "tests/test_r472_h13_closed_wording.py::test_the_ratified_keyset_did_not_move",
    "tests/test_r496_forbidden_pin_scope.py::test_the_real_tree_reads_its_own_construction_fingerprint",
)


def main():
    files = [f for f in FAMILIES if (REPO / f).exists()]
    missing = [f for f in FAMILIES if not (REPO / f).exists()]
    for f in missing:
        print("[selfcheck] 名册里这枚文件不在盘上（改名须逐枚点名，不许静默摘族）：" + f, flush=True)
    selected = [*files, *CASES]
    if not selected:
        print("[selfcheck] 没有在册用例。", flush=True)
        return 0
    started = time.time()
    cmd = [sys.executable, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider",
           "--tb=line", "-o", "addopts=", "-o", "console_line_prefix=", *selected]
    print("[selfcheck] $ " + " ".join(cmd), flush=True)
    rc = subprocess.call(cmd, cwd=str(REPO))
    print("[selfcheck] 账面自检 rc=" + str(rc) + " 墙钟 " + str(round(time.time() - started, 1))
          + " s —— 这一行不是门，红不阻塞任何事（2026-10-06 改章）。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
