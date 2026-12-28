"Centralized reporting, logging, and output routing package."

from core.report.logger import (
    Verbosity,
    configure_report,
    is_quiet,
    is_verbose,
    log_detail,
    log_error,
    log_stage,
    log_warn,
)
from core.report.outputs import (
    RichColumnSpec,
    TaskResult,
    build_task_result,
    emit_execution_summary,
    format_table,
    print_console_summary,
    print_rich_table,
    print_stack_report,
    update_local_readme,
    write_github_step_summary,
)

__all__ = [
    'RichColumnSpec',
    'TaskResult',
    'Verbosity',
    'build_task_result',
    'configure_report',
    'emit_execution_summary',
    'format_table',
    'is_quiet',
    'is_verbose',
    'log_detail',
    'log_error',
    'log_stage',
    'log_warn',
    'print_console_summary',
    'print_rich_table',
    'print_stack_report',
    'update_local_readme',
    'write_github_step_summary',
]
