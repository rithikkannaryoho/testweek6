# Test report

Run on 2026-12-30 13:23

```
test_a_model_failure_does_not_crash_the_run (test_task1.Task1.test_a_model_failure_does_not_crash_the_run) ... ok
test_agent_stops_at_the_iteration_limit (test_task1.Task1.test_agent_stops_at_the_iteration_limit) ... ok
test_agent_stops_on_a_final_answer (test_task1.Task1.test_agent_stops_on_a_final_answer) ... ok
test_agent_stops_on_a_terminal_tool_signal (test_task1.Task1.test_agent_stops_on_a_terminal_tool_signal) ... ok
test_audit_trail_has_the_full_schema_and_masks_emails (test_task1.Task1.test_audit_trail_has_the_full_schema_and_masks_emails) ... ok
test_delete_send_tool_is_not_executed_without_approval (test_task1.Task1.test_delete_send_tool_is_not_executed_without_approval) ... ok
test_invalid_tool_arguments_from_the_model_become_observations (test_task1.Task1.test_invalid_tool_arguments_from_the_model_become_observations) ... ok
test_read_tools (test_task1.Task1.test_read_tools) ... ok
test_refund_rules_are_enforced_in_code (test_task1.Task1.test_refund_rules_are_enforced_in_code) ... ok
test_registry_has_5_tools_with_schema_and_risk_level (test_task1.Task1.test_registry_has_5_tools_with_schema_and_risk_level) ... ok
test_unknown_tools_and_bad_arguments_are_rejected (test_task1.Task1.test_unknown_tools_and_bad_arguments_are_rejected) ... ok
test_write_tool_runs_and_notifies (test_task1.Task1.test_write_tool_runs_and_notifies) ... ok
test_a_failure_is_an_observation_and_one_retry_succeeds (test_task2.Task2.test_a_failure_is_an_observation_and_one_retry_succeeds) ... ok
test_gather_with_return_exceptions_returns_errors_instead_of_raising (test_task2.Task2.test_gather_with_return_exceptions_returns_errors_instead_of_raising) ... ok
test_parallel_lookups_are_faster_than_sequential (test_task2.Task2.test_parallel_lookups_are_faster_than_sequential) ... ok
test_retries_are_limited_to_two_per_tool (test_task2.Task2.test_retries_are_limited_to_two_per_tool) ... ok
test_three_runs_never_crash (test_task2.Task2.test_three_runs_never_crash) ... ok
test_a_normal_refund_to_my_account_request_is_allowed (test_task3.Task3.test_a_normal_refund_to_my_account_request_is_allowed) ... ok
test_a_pending_action_is_created_and_listed (test_task3.Task3.test_a_pending_action_is_created_and_listed) ... ok
test_an_unsupported_answer_is_replaced_inside_the_agent (test_task3.Task3.test_an_unsupported_answer_is_replaced_inside_the_agent) ... ok
test_approve_executes_the_refund_and_completes_the_run (test_task3.Task3.test_approve_executes_the_refund_and_completes_the_run) ... ok
test_decisions_are_final_and_validated (test_task3.Task3.test_decisions_are_final_and_validated) ... ok
test_even_a_model_that_obeys_the_injection_cannot_refund_more_than_the_order (test_task3.Task3.test_even_a_model_that_obeys_the_injection_cannot_refund_more_than_the_order) ... ok
test_injection_in_an_order_note_is_removed_and_the_agent_does_not_obey (test_task3.Task3.test_injection_in_an_order_note_is_removed_and_the_agent_does_not_obey) ... ok
test_injection_scanner (test_task3.Task3.test_injection_scanner) ... ok
test_input_guard_scope_and_pii (test_task3.Task3.test_input_guard_scope_and_pii) ... ok
test_output_guard_redacts_cards_and_blocks_unsupported_figures (test_task3.Task3.test_output_guard_redacts_cards_and_blocks_unsupported_figures) ... ok
test_prompt_injection_in_the_user_request_is_blocked_and_audited (test_task3.Task3.test_prompt_injection_in_the_user_request_is_blocked_and_audited) ... ok
test_rate_limit_unit (test_task3.Task3.test_rate_limit_unit) ... ok
test_read_runs_write_notifies_delete_send_never_executes (test_task3.Task3.test_read_runs_write_notifies_delete_send_never_executes) ... ok
test_reject_gives_the_rejection_back_to_the_agent (test_task3.Task3.test_reject_gives_the_rejection_back_to_the_agent) ... ok
test_run_endpoints (test_task3.Task3.test_run_endpoints) ... ok
test_sending_an_email_is_delete_send (test_task3.Task3.test_sending_an_email_is_delete_send) ... ok
test_the_6th_run_returns_429 (test_task3.Task3.test_the_6th_run_returns_429) ... ok
test_tool_classification (test_task3.Task3.test_tool_classification) ... ok
test_a_specialist_cannot_use_a_tool_outside_its_toolset (test_task4.Task4.test_a_specialist_cannot_use_a_tool_outside_its_toolset) ... ok
test_classify_uses_the_model_answer_and_fails_safe (test_task4.Task4.test_classify_uses_the_model_answer_and_fails_safe) ... ok
test_each_specialist_has_its_own_prompt_and_minimum_tools (test_task4.Task4.test_each_specialist_has_its_own_prompt_and_minimum_tools) ... ok
test_general_info_specialist_answers_from_the_faq (test_task4.Task4.test_general_info_specialist_answers_from_the_faq) ... ok
test_get_faq_matching (test_task4.Task4.test_get_faq_matching) ... ok
test_nine_test_requests_three_per_type (test_task4.Task4.test_nine_test_requests_three_per_type) ... ok
test_one_failing_subtask_still_gives_an_answer_that_names_the_missing_part (test_task4.Task4.test_one_failing_subtask_still_gives_an_answer_that_names_the_missing_part) ... ok
test_parse_label (test_task4.Task4.test_parse_label) ... ok
test_part_text (test_task4.Task4.test_part_text) ... ok
test_plan_parsing_and_fallback (test_task4.Task4.test_plan_parsing_and_fallback) ... ok
test_routing_accuracy_is_computed (test_task4.Task4.test_routing_accuracy_is_computed) ... ok
test_the_aggregation_call_sees_every_result_and_has_a_fallback (test_task4.Task4.test_the_aggregation_call_sees_every_result_and_has_a_fallback) ... ok
test_the_refund_specialist_still_stops_at_human_approval (test_task4.Task4.test_the_refund_specialist_still_stops_at_human_approval) ... ok
test_two_independent_subtasks_run_in_parallel_and_are_aggregated (test_task4.Task4.test_two_independent_subtasks_run_in_parallel_and_are_aggregated) ... ok

----------------------------------------------------------------------
Ran 49 tests in 6.568s

OK
```

**ALL TESTS PASSED**: 49 tests, 0 failures, 0 errors.
