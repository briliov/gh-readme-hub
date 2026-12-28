"Output channels for console and CI/CD reporting."

from core.report.outputs.ci import (
    TaskResult,
    build_task_result,
    emit_execution_summary,
    update_local_readme,
    write_github_step_summary,
)
from core.report.outputs.console import (
    RichColumnSpec,
    format_table,
    print_console_summary,
    print_rich_table,
    print_stack_report,
)

__all__ = [
    'RichColumnSpec',
    'TaskResult',
    'build_task_result',
    'emit_execution_summary',
    'format_table',
    'print_console_summary',
    'print_rich_table',
    'print_stack_report',
    'update_local_readme',
    'write_github_step_summary',
]
